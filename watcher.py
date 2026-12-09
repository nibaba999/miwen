"""实时监控：文件夹里有新建、修改、删除、改名时，几秒内更新索引。

使用 watchdog（Windows 用系统的 ReadDirectoryChangesW，Mac 用 FSEvents），只监听、不修改任何文件。
同一文件短时间内多次变化（例如 Word 保存时会先写临时文件）会合并成一次处理。
网络盘、U 盘等无法监听时，仍有定时增量更新兜底。
"""
import os
import threading
import time

try:
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer
    AVAILABLE = True
except Exception:  # 没装 watchdog 时退回到定时更新
    AVAILABLE = False
    FileSystemEventHandler = object


class _Handler(FileSystemEventHandler):
    def __init__(self, owner):
        self.owner = owner

    def on_any_event(self, event):
        if event.event_type in ("opened", "closed", "closed_no_write"):
            return
        self.owner.push(event.src_path)
        dest = getattr(event, "dest_path", "")
        if dest:
            self.owner.push(dest)


class Watcher:
    """roots: 要监听的文件夹；process(paths) 在后台线程中被调用，返回统计；on_update(stats) 通知界面。"""

    def __init__(self, roots, process, on_update=None, delay=2.0):
        self.roots = [r for r in roots if os.path.isdir(r)]
        self.process = process
        self.on_update = on_update or (lambda stats: None)
        self.delay = delay
        self._pending = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._observer = None
        self._thread = None
        self.watching = []
        self.failed = []
        # 系统报告的可能是真实路径（如 macOS 的 /private/var/...），换回用户设置的路径
        self._maps = []
        for r in self.roots:
            real = os.path.realpath(r)
            if os.path.normcase(real) != os.path.normcase(os.path.normpath(r)):
                self._maps.append((real.rstrip("\\/"), os.path.normpath(r).rstrip("\\/")))

    def push(self, path):
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        for real, root in self._maps:
            if path == real or path.startswith(real + os.sep):
                path = root + path[len(real):]
                break
        name = os.path.basename(path)
        if name.startswith("~$") or name.endswith((".tmp", ".crdownload", ".part")):
            return   # Office 临时文件、下载中的文件
        with self._lock:
            self._pending[path] = time.time()

    def start(self):
        if not AVAILABLE or not self.roots:
            return False
        self._observer = Observer()
        h = _Handler(self)
        for r in self.roots:
            try:
                self._observer.schedule(h, r, recursive=True)
                self.watching.append(r)
            except Exception:
                self.failed.append(r)
        if not self.watching:
            return False
        self._observer.daemon = True
        self._observer.start()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._stop.set()
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=3)
            except Exception:
                pass

    def _loop(self):
        while not self._stop.wait(0.5):
            now = time.time()
            with self._lock:
                ready = [p for p, t in self._pending.items() if now - t >= self.delay]
                for p in ready:
                    del self._pending[p]
            if not ready:
                continue
            try:
                stats = self.process(ready)
            except Exception as e:  # 出错不影响继续监听
                stats = {"error": str(e)}
            if stats and (stats.get("new") or stats.get("updated") or stats.get("removed") or stats.get("error")):
                self.on_update(stats)
