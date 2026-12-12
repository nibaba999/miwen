"""在单独的子进程里读取文件（取文字、渲染 PDF、OCR）。

为什么不在主程序里直接读：
- 解析 PDF 的库工作时会占住整个 Python 进程，遇到复杂图纸一页要几十秒，这期间界面完全不动；
- 损坏的文件可能让解析库卡死或直接崩溃，以前会连累整个觅文。
放到子进程以后，这些情况只影响那一个文件：超时或崩溃就结束子进程、跳过这个文件，换一个新的接着读。

主程序的每个读取线程各带一个子进程。子进程每做完一步（例如一页 OCR）报告一次用掉的 CPU，
由主程序统一限速；太久没有任何动静就算卡死。
"""
import multiprocessing as mp
import os
import sys
import threading
import time

NO_RESPONSE_SECS = 180      # 这么久没有任何动静 → 认为卡死，跳过这个文件
START_SECS = 90             # 子进程启动最多等这么久（杀毒软件第一次扫描会慢）
RECYCLE = 1000              # 读这么多个文件后换一个新的子进程，防止内存越用越多


class ReadError(RuntimeError):
    pass


class StartError(RuntimeError):
    """子进程起不来：改回在主程序里读。"""


class Stopped(RuntimeError):
    """用户点了停止。"""


def child_main(conn, level):
    """子进程：等主程序发来文件路径，读完把结果发回去。"""
    import extractors
    import indexer
    try:
        if level != "fast":
            indexer.set_low_priority(True, level)
            indexer._win_process_priority(True)
        stats0 = {}

        def pace():
            conn.send(("pace", time.process_time()))
            conn.recv()
        extractors.OCR_HOOK = pace
        conn.send(("ready", time.process_time()))
        while True:
            job = conn.recv()
            if job is None:
                return
            path, settings, engine, threads = job
            extractors.OCR_ENGINE, extractors.OCR_THREADS = engine, threads
            stats0 = dict(extractors.STATS)
            try:
                r = extractors.extract(path, settings)
                out = ("ok", r.text, r.method, r.conf, r.note)
            except MemoryError:
                out = ("err", "内存不足，读不了这个文件")
            except Exception as e:
                out = ("err", str(e)[:300] or type(e).__name__)
            delta = {k: v - stats0.get(k, 0) for k, v in extractors.STATS.items()}
            conn.send(("done", time.process_time(), out, delta))
    except (EOFError, OSError, KeyboardInterrupt):
        pass                                    # 主程序已经退出


class Reader:
    """一个子进程。只在一个线程里用。"""

    def __init__(self, level="balanced"):
        ctx = mp.get_context("spawn")
        self.conn, other = ctx.Pipe()
        self.proc = ctx.Process(target=child_main, args=(other, level), daemon=True, name="miwen-reader")
        self.cpu, self.n = 0.0, 0
        try:
            self.proc.start()
        except Exception as e:
            raise StartError(str(e))
        finally:
            other.close()
        try:
            if not self.conn.poll(START_SECS) or self.conn.recv()[0] != "ready":
                raise StartError("读取进程没有响应")
        except (EOFError, OSError) as e:
            self.kill()
            raise StartError("读取进程启动失败：%s" % e)
        except StartError:
            self.kill()
            raise

    def read(self, path, settings, engine, threads, pace, stop, on_cpu):
        """返回 Result；卡死、崩溃时抛 ReadError（子进程已结束，不能再用）。"""
        import extractors
        self.n += 1
        try:
            self.conn.send((path, settings, engine, threads))
            last = time.monotonic()
            while True:
                if not self.conn.poll(0.3):
                    if stop.is_set():
                        self.kill()
                        raise Stopped()
                    if time.monotonic() - last > NO_RESPONSE_SECS:
                        self.kill()
                        raise ReadError("读取超过 %d 分钟没有反应，已跳过（文件可能损坏或内容过于复杂）"
                                        % (NO_RESPONSE_SECS // 60))
                    continue
                msg = self.conn.recv()
                on_cpu(max(0.0, msg[1] - self.cpu))
                self.cpu = msg[1]
                if msg[0] == "pace":
                    pace()
                    self.conn.send(1)
                    last = time.monotonic()
                    continue
                _, _, out, delta = msg
                for k, v in delta.items():
                    if v:
                        extractors._count(k, v)
                if out[0] == "err":
                    raise ValueError(out[1])
                return extractors.Result(*out[1:])
        except (EOFError, OSError):
            self.kill()
            raise ReadError("解析时程序崩溃，已跳过（文件可能损坏）")

    def close(self):
        try:
            self.conn.send(None)
            self.proc.join(2)
        except Exception:
            pass
        self.kill()

    def kill(self):
        try:
            if self.proc.is_alive():
                self.proc.kill()
                self.proc.join(5)
        except Exception:
            pass
        try:
            self.conn.close()
        except Exception:
            pass


class Pool:
    """每个读取线程一个子进程，用完统一关闭。"""

    def __init__(self, level):
        self.level = level
        self._tls = threading.local()
        self._all, self._lock = [], threading.Lock()
        self.broken = ""

    def read(self, *args):
        r = getattr(self._tls, "r", None)
        if r is not None and r.n >= RECYCLE:
            self._drop(r)
            r = None
        if r is None:
            r = self._tls.r = Reader(self.level)
            with self._lock:
                self._all.append(r)
        try:
            return r.read(*args)
        except (ReadError, Stopped):
            self._drop(r)
            raise

    def _drop(self, r):
        self._tls.r = None
        with self._lock:
            if r in self._all:
                self._all.remove(r)
        r.close()

    def close(self):
        with self._lock:
            rs, self._all = self._all, []
        for r in rs:
            r.close()


def available():
    return os.environ.get("MIWEN_INPROC") != "1" and bool(sys.executable)


def selfcheck(path):
    """打包后自检：子进程能不能启动、读文件。"""
    import config
    try:
        r = Reader("balanced")
        x = r.read(path, dict(config.DEFAULTS), "auto", 1, lambda: None, threading.Event(), lambda c: None)
        out = "READER OK %s %s" % (x.method, x.text[:200])
        r.close()
    except Exception as e:
        out = "READER FAIL %r" % e
    with open(path + ".out", "w", encoding="utf-8") as f:
        f.write(out)
