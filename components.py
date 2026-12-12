"""按需下载的组件（目前是文字识别 OCR 用的 OpenCV、ONNX Runtime 和识别模型）。

“在线安装版”的安装包里不带这几个大文件，安装时再下载；以后也能在设置里补下。
- 清单 components.json 在编译时生成：每个组件是 PyPI 上的一个公开安装包（wheel），写明里面要用哪几个文件、
  大小和 SHA-256。国内镜像和国外官方源上是同一个文件，用同一个校验值核对，对不上就不用。
- 先核对程序文件夹里已有的文件：内容一致的不再下载（例如从旧版本升级、以前下载过）。
- 下载前先试一下各个源的速度，从最快的开始；中途断了或太慢，换下一个源接着下（断点续传）。
只用到标准库。源码运行或 Mac 版没有清单，视为组件齐全。
"""
import hashlib
import importlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

# (名称, 国内 / 国外, 地址前缀)
SOURCES = [
    ("清华大学镜像", "国内", "https://pypi.tuna.tsinghua.edu.cn/packages/"),
    ("阿里云镜像", "国内", "https://mirrors.aliyun.com/pypi/packages/"),
    ("Python 官方源", "国外", "https://files.pythonhosted.org/packages/"),
]
PROBE_BYTES = 256 * 1024
PROBE_SECS = 8
SLOW_BPS, SLOW_SECS = 30 * 1024, 20      # 连续 20 秒低于 30 KB/s：换下一个源
MANIFEST = "components.json"
_ready = False


class ComponentError(Exception):
    pass


class Cancelled(ComponentError):
    pass


def base_dir():
    """程序文件所在的文件夹（打包后是 _internal）。"""
    return os.environ.get("MIWEN_COMPONENTS_DIR") or getattr(sys, "_MEIPASS", None) or ""


def manifest():
    b = base_dir()
    if not b:
        return None
    try:
        with open(os.path.join(b, MANIFEST), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def edition():
    """online = 在线安装版；full = 完整版；"" = 没有清单（源码运行、Mac）。"""
    return (manifest() or {}).get("edition", "")


def _dst(f):
    return os.path.join(base_dir(), *f["dst"].split("/"))


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _have(f, full):
    p = _dst(f)
    try:
        return os.path.getsize(p) == f["size"] and (not full or _sha(p) == f["sha256"])
    except OSError:
        return False


def missing(full=False):
    """还缺哪些组件。full=True 时逐个核对内容（安装时用），否则只看文件在不在、大小对不对。"""
    return [c for c in (manifest() or {}).get("items", []) if not all(_have(f, full) for f in c["files"])]


def ready():
    """文字识别能不能用。齐了以后就记住，不再反复检查。"""
    global _ready
    if not _ready:
        _ready = not missing()
    return _ready


def status():
    m = manifest()
    if not m:
        return {"managed": False, "ready": True, "missing": [], "bytes": 0}
    miss = [] if ready() else missing()
    return {"managed": True, "ready": not miss, "edition": m.get("edition", ""),
            "missing": [c["label"] for c in miss], "bytes": sum(c["size"] for c in miss)}


# ---------------- 下载 ----------------
def _open(url, start=0, end=None, timeout=20):
    h = {"User-Agent": "MiWen-Setup", "Accept-Encoding": "identity"}
    if start or end is not None:
        h["Range"] = "bytes=%d-%s" % (start, "" if end is None else end)
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)


def rank_sources(path):
    """同时向各个源要一小段，按速度排序；连不上的排在最后。"""
    speed = {}

    def probe(i, url):
        t0 = time.time()
        try:
            with _open(url, 0, PROBE_BYTES - 1, timeout=PROBE_SECS) as r:
                n = len(r.read(PROBE_BYTES))
            speed[i] = n / max(0.001, time.time() - t0)
        except Exception:
            pass
    ts = [threading.Thread(target=probe, args=(i, s[2] + path), daemon=True) for i, s in enumerate(SOURCES)]
    for t in ts:
        t.start()
    t_end = time.time() + PROBE_SECS
    for t in ts:
        t.join(max(0, t_end - time.time()))
    got = dict(speed)
    return [SOURCES[i] for i in sorted(range(len(SOURCES)), key=lambda i: (-got.get(i, 0), i))]


def _fetch(c, sources, part, report, stop):
    """把一个组件下载到 part；每个源失败后换下一个，接着已下载的部分继续。"""
    errs = []
    for k, (name, _where, prefix) in enumerate(sources):
        last = k == len(sources) - 1
        try:
            have = os.path.getsize(part) if os.path.exists(part) else 0
            if have > c["size"]:
                os.remove(part)
                have = 0
            if have < c["size"]:
                with _open(prefix + c["path"], have) as r:
                    if have and r.status != 206:         # 不支持续传：从头来
                        have = 0
                    with open(part, "ab" if have else "wb") as f:
                        t0, n0 = time.time(), have
                        while True:
                            if stop():
                                raise Cancelled("已取消下载")
                            b = r.read(64 * 1024)
                            if not b:
                                break
                            f.write(b)
                            have += len(b)
                            if have > c["size"]:
                                raise ComponentError("文件大小不对")
                            report(have, name)
                            if time.time() - t0 > SLOW_SECS:
                                if not last and (have - n0) / (time.time() - t0) < SLOW_BPS:
                                    raise ComponentError("太慢")
                                t0, n0 = time.time(), have
            if have != c["size"]:
                raise ComponentError("下载不完整")
            if _sha(part) != c["sha256"]:
                os.remove(part)                           # 内容不对：丢掉，换个源从头下
                raise ComponentError("校验没通过")
            return
        except Cancelled:
            raise
        except Exception as e:
            errs.append("%s：%s" % (name, getattr(e, "reason", None) or e))
    raise ComponentError("下载失败（%s）" % "；".join(errs))


def _unpack(c, wheel):
    """从下载的包里只取出清单上的文件；逐个核对后再放进程序文件夹。"""
    with zipfile.ZipFile(wheel) as z:
        for f in c["files"]:
            dst = _dst(f)
            if _have(f, True):
                continue
            tmp = dst + ".new"
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with z.open(f["src"]) as r, open(tmp, "wb") as w:
                    shutil.copyfileobj(r, w, 1 << 20)
                if _sha(tmp) != f["sha256"]:
                    raise ComponentError("组件内容核对没通过：%s" % f["src"])
                os.replace(tmp, dst)
            except PermissionError:
                raise ComponentError("没有权限写入程序文件夹，请重新运行觅文的安装包来补装")
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)


def install(report=lambda done, total, text: None, stop=lambda: False):
    """补齐缺少的组件。返回 {"had": 已有的, "got": 新下载的}。出错抛 ComponentError。"""
    global _ready
    m = manifest()
    if not m:
        return {"had": [], "got": []}
    report(0, 0, "正在检查电脑上已有的组件…")
    miss = missing(full=True)
    had = [c["label"] for c in m["items"] if c not in miss]
    total, done = sum(c["size"] for c in miss), 0
    tmp = tempfile.mkdtemp(prefix="miwen-components-")
    try:
        if miss:
            report(0, total, "正在选择最快的下载源…")
            sources = rank_sources(miss[0]["path"])
        for c in miss:
            part = os.path.join(tmp, "part")
            _fetch(c, sources, part, lambda n, src, d=done, c=c: report(
                d + n, total, "正在下载：%s（来自%s）" % (c["label"], src)), stop)
            done += c["size"]
            report(done, total, "正在安装：%s" % c["label"])
            _unpack(c, part)
            os.remove(part)
    except ComponentError:
        raise
    except OSError as e:
        raise ComponentError("安装组件时出错：%s" % e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    importlib.invalidate_caches()
    _ready = False
    if not ready():
        raise ComponentError("组件没有装全，请重试")
    return {"had": had, "got": [c["label"] for c in miss]}


# ---------------- 给安装程序用 ----------------
def run_setup(path):
    """安装程序调用：MiWen.exe --setup-components <进度文件>。

    进度文件只有一行：状态|百分比|序号|说明（状态 run / done / fail）。序号一直在变，安装程序据此知道它还活着。
    安装程序里点“跳过”时会创建 <进度文件>.stop。"""
    st = {"state": "run", "pct": 0, "text": "正在准备…"}
    lock = threading.Lock()
    n = [0]

    def write():
        with lock:
            n[0] += 1
            line = "%s|%d|%d|%s" % (st["state"], st["pct"], n[0], st["text"].replace("|", " ").replace("\n", " "))
            for _ in range(20):                      # 安装程序正好在读时会写不进去，稍等再试
                try:
                    with open(path + ".tmp", "w", encoding="utf-8") as f:
                        f.write(line)
                    os.replace(path + ".tmp", path)
                    return
                except OSError:
                    time.sleep(0.05)
    over = threading.Event()

    def beat():
        while not over.wait(0.3):
            write()

    def report(done, total, text):
        st["pct"] = int(done * 100 / total) if total else 0
        st["text"] = text + ("　%.0f / %.0f MB" % (done / 1e6, total / 1e6) if total else "")
    t = threading.Thread(target=beat, daemon=True)
    t.start()
    try:
        r = install(report, lambda: os.path.exists(path + ".stop"))
        text = ("已有：%s。" % "、".join(r["had"]) if r["had"] else "") + \
               ("新下载：%s。" % "、".join(r["got"]) if r["got"] else "不需要下载。")
        end, code = ("done", 100, text), 0
    except Exception as e:
        end, code = ("fail", st["pct"], str(e) or type(e).__name__), 1
    over.set()
    t.join()
    st.update(state=end[0], pct=end[1], text=end[2])
    write()
    return code
