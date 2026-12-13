"""Windows 上和窗口、快捷键、剪贴板打交道的部分（直接调用系统接口）。Mac 上只用到“复制文件”和快捷键文字的解析。

一条重要的规矩：**不在别的线程里直接改窗口的属性**（例如 form.TopMost = True）。
那样会一边占着 Python 的全局锁、一边等界面线程响应；界面线程如果正好也在等这把锁，整个程序就永远卡住。
所以窗口操作一律用 on_ui() 交给界面线程做，并且只用会放开全局锁的系统接口（ctypes）。
"""
import ctypes
import os
import queue
import sys
import threading

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

if IS_WIN:
    from ctypes import wintypes as wt
    user32 = ctypes.WinDLL("user32", use_last_error=True)      # 自己的一份，不影响其他库的参数设置
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    user32.GetForegroundWindow.restype = wt.HWND
    user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
    user32.GetAncestor.restype = wt.HWND
    user32.IsIconic.argtypes = [wt.HWND]
    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND] + [ctypes.c_int] * 4 + [wt.UINT]
    user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
    user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
    user32.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
    user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.OpenClipboard.argtypes = [wt.HWND]
    user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
    user32.SetClipboardData.restype = wt.HANDLE
    user32.RegisterClipboardFormatW.argtypes = [wt.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wt.UINT
    user32.MessageBoxW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.UINT]
    kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wt.HGLOBAL
    kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wt.HGLOBAL]
    kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel32.OpenProcess.restype = wt.HANDLE
    kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
    kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    shell32.SHObjectProperties.argtypes = [wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR]


# ================= 窗口 =================
def on_ui(form, fn):
    """把 fn 交给界面线程去做，马上返回、不等结果。"""
    from System import Action
    form.BeginInvoke(Action(fn))


def hwnd_of(form):
    return form.Handle.ToInt64()


def bring_front(form):
    """显示窗口并提到最前面（可以在任何线程里调用）。最大化的窗口保持最大化。"""
    def work():
        form.Show()
        h = hwnd_of(form)
        if user32.IsIconic(h):
            user32.ShowWindow(h, 9)                          # SW_RESTORE
        flags = 0x0001 | 0x0002 | 0x0010                     # 不改大小、不改位置、不抢焦点
        user32.SetWindowPos(h, -1, 0, 0, 0, 0, flags)        # 先置顶再取消：盖到其他窗口上面
        user32.SetWindowPos(h, -2, 0, 0, 0, 0, flags)
        user32.SetForegroundWindow(h)
        try:
            form.webview.Focus()
        except Exception:
            pass
    on_ui(form, work)


def is_front(hwnd):
    """这个窗口是不是正在最前面、正在用。"""
    f = user32.GetForegroundWindow()
    return bool(f) and user32.GetAncestor(f, 2) == hwnd and not user32.IsIconic(hwnd)


# ================= 全局快捷键 =================
MODS = {"Ctrl": 0x0002, "Alt": 0x0001, "Shift": 0x0004, "Win": 0x0008}
KEYS = {"Space": 0x20}
KEYS.update({c: ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"})
KEYS.update({"F%d" % i: 0x6F + i for i in range(1, 13)})


def parse_hotkey(text):
    """“ctrl + alt+f” → (规范写法, 修饰键, 键码)；写得不对抛 ValueError。空 = 不用快捷键，返回 ("", 0, 0)。"""
    parts = [p.strip() for p in str(text or "").split("+") if p.strip()]
    if not parts:
        return "", 0, 0
    names = {k.lower(): k for k in list(MODS) + list(KEYS)}
    norm = [names.get(p.lower()) for p in parts]
    if None in norm:
        raise ValueError("不认识的按键：" + parts[norm.index(None)])
    mods = [m for m in MODS if m in norm]
    keys = [k for k in norm if k in KEYS]
    if len(keys) != 1 or len(mods) + 1 != len(norm):
        raise ValueError("要由 Ctrl / Alt / Win 加一个字母、数字、空格或 F1～F12 组成")
    if not set(mods) & {"Ctrl", "Alt", "Win"} and not (keys[0].startswith("F") and len(keys[0]) > 1):
        raise ValueError("至少要带上 Ctrl、Alt 或 Win，免得平时打字误触")
    return "+".join(mods + keys), sum(MODS[m] for m in mods), KEYS[keys[0]]


class HotKey:
    """在自己的线程里登记一个全局快捷键。set() 可以随时更换，被别的软件占用时返回原因。"""
    WM_HOTKEY, WM_WAKE = 0x0312, 0x8001

    def __init__(self, on_press):
        self.on_press = on_press
        self.value, self.error = "", ""
        self._todo = queue.Queue()
        self._tid = 0
        self._lock = threading.Lock()
        if IS_WIN:
            ready = threading.Event()
            threading.Thread(target=self._loop, args=(ready,), daemon=True, name="miwen-hotkey").start()
            ready.wait(5)

    def set(self, text):
        """换成新的快捷键。成功返回空字符串，失败返回原因（原来的快捷键保持不变）。"""
        with self._lock:
            name, mods, vk = parse_hotkey(text)
            if not IS_WIN or not self._tid:
                return "这台电脑不支持全局快捷键"
            done, out = threading.Event(), []
            self._todo.put((name, mods, vk, out, done))
            user32.PostThreadMessageW(self._tid, self.WM_WAKE, 0, 0)
            if not done.wait(5):
                return "登记快捷键没有响应"
            self.error = out[0]
            return out[0]

    def _loop(self, ready):
        msg = wt.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)     # 让系统给这个线程建消息队列
        self._tid = kernel32.GetCurrentThreadId()
        ready.set()
        cur = 0                                                  # 正在用的编号：1 和 2 轮换
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == self.WM_HOTKEY:
                try:
                    self.on_press()
                except Exception:
                    pass
                continue
            while not self._todo.empty():
                name, mods, vk, out, done = self._todo.get()
                err = ""
                if name != self.value:
                    new = 2 if cur == 1 else 1
                    if name and not user32.RegisterHotKey(None, new, mods | 0x4000, vk):   # 0x4000：按住不重复触发
                        err = "“%s”已经被别的软件占用，请换一个" % name
                    else:
                        if cur:
                            user32.UnregisterHotKey(None, cur)
                        cur, self.value = (new if name else 0), name
                out.append(err)
                done.set()


# ================= 复制文件、属性 =================
def _global(data):
    h = kernel32.GlobalAlloc(0x0002, len(data))                 # GMEM_MOVEABLE
    p = kernel32.GlobalLock(h) if h else None
    if not p:
        raise OSError("内存不足")
    ctypes.memmove(p, data, len(data))
    kernel32.GlobalUnlock(h)
    return h


def drop_data(paths):
    """剪贴板里“文件”的数据格式（CF_HDROP）：文件头 + 以空字符分隔的完整路径。"""
    head = (20).to_bytes(4, "little") + bytes(12) + (1).to_bytes(4, "little")
    return head + ("\0".join(os.path.normpath(p) for p in paths) + "\0\0").encode("utf-16-le")


def copy_files(paths):
    """把文件放进剪贴板，相当于在资源管理器 / 访达里按“复制”。只复制，不剪切。"""
    if IS_WIN:
        import time
        for _ in range(20):                                     # 别的软件可能正占着剪贴板，稍等再试
            if user32.OpenClipboard(None):
                break
            time.sleep(0.05)
        else:
            raise OSError("剪贴板正被别的软件占用，请再试一次")
        try:
            user32.EmptyClipboard()
            effect = user32.RegisterClipboardFormatW("Preferred DropEffect")
            for fmt, data in ((15, drop_data(paths)), (effect, (1).to_bytes(4, "little"))):   # 1 = 复制
                h = _global(data)
                if not user32.SetClipboardData(fmt, h):
                    kernel32.GlobalFree(h)
                    raise OSError("写入剪贴板失败")
        finally:
            user32.CloseClipboard()
    elif IS_MAC:
        from AppKit import NSPasteboard
        from Foundation import NSURL
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        if not pb.writeObjects_([NSURL.fileURLWithPath_(p) for p in paths]):
            raise OSError("写入剪贴板失败")
    else:
        raise OSError("这个系统不支持复制文件")


def show_properties(form, path):
    """打开 Windows 的“属性”窗口。"""
    on_ui(form, lambda: shell32.SHObjectProperties(hwnd_of(form), 2, os.path.normpath(path), None))


# ================= 已经在运行的觅文没有反应时 =================
def ask_restart():
    """问用户要不要结束没有反应的觅文。"""
    return user32.MessageBoxW(None, "觅文已经在运行，但是没有反应。\n\n要结束它并重新打开吗？\n"
                              "不会影响你的文件；正在建的索引下次会接着做。\n\n"
                              "如果它刚刚才启动，可以选“否”，再等一会儿。",
                              "觅文", 0x4 | 0x30 | 0x100 | 0x10000) == 6      # 是/否，默认“否”


def kill_same_program(pid):
    """结束指定进程。先核对它确实就是觅文（程序文件和自己是同一个），不是就不动。"""
    h = kernel32.OpenProcess(0x0001 | 0x1000 | 0x00100000, False, int(pid))
    if not h:
        return False
    try:
        n = wt.DWORD(32768)
        buf = ctypes.create_unicode_buffer(n.value)
        if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return False
        if os.path.normcase(buf.value) != os.path.normcase(os.path.abspath(sys.executable)):
            return False
        return bool(kernel32.TerminateProcess(h, 1)) and kernel32.WaitForSingleObject(h, 5000) == 0
    finally:
        kernel32.CloseHandle(h)
