"""关闭窗口后在后台继续运行（实时监控不中断），以及“只开一个文索”。

- Windows：窗口关掉后，任务栏右下角（通知区域）留一个文索图标：单击打开，右键可以“立即更新索引”或“退出”。
- Mac：窗口关掉后文索留在程序坞里，点程序坞图标就回来；⌘Q 或程序坞右键“退出”才真正退出。
- 再次双击文索时，不会开第二个，而是把已经在运行的那个窗口叫出来。

只用本机文件互相通知，不开任何网络端口。
"""
import os
import sys
import threading
import time

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"


# ================= 只开一个 =================
class SingleInstance:
    """用一个加锁的文件判断是否已有文索在运行；已有时留个“请显示窗口”的条子给它。"""

    def __init__(self, data_dir):
        self.dir = data_dir
        self.lock_path = os.path.join(data_dir, "instance.lock")
        self.req_path = os.path.join(data_dir, "show.request")
        self._fh = None

    def acquire(self):
        """拿到锁返回 True；已有文索在运行返回 False。"""
        try:
            os.makedirs(self.dir, exist_ok=True)
            fh = open(self.lock_path, "a+")
            if IS_WIN:
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._fh = fh
            return True
        except OSError:
            return False
        except Exception:
            return True             # 加锁这件事本身出问题时，照常启动

    def ask_other_to_show(self):
        try:
            with open(self.req_path, "w") as f:
                f.write(str(time.time()))
        except OSError:
            pass

    def watch(self, on_request):
        """后台每秒看一次有没有“请显示窗口”的条子。"""
        def loop():
            while True:
                time.sleep(0.8)
                try:
                    if os.path.exists(self.req_path):
                        os.remove(self.req_path)
                        on_request()
                except Exception:
                    pass
        threading.Thread(target=loop, daemon=True, name="wensuo-instance").start()


# ================= 后台运行 =================
class Background:
    def __init__(self, win, backend, icon_path=None):
        self.win = win
        self.b = backend
        self.icon_path = icon_path
        self.quitting = False
        self.hidden = False
        self.tray = None

    # ---- 是否可用：Windows 要有托盘组件；Mac 靠程序坞 ----
    @staticmethod
    def supported():
        if IS_MAC:
            return True
        if IS_WIN:
            try:
                import pystray  # noqa: F401
                return True
            except Exception:
                return False
        return False

    def enabled(self):
        return bool(self.b.settings.get("run_in_background", True)) and self.supported()

    # ---- 窗口 ----
    def on_closing(self):
        """返回 False = 不关，只是藏起来。"""
        if self.quitting or not self.enabled():
            return True
        self.hide()
        return False

    def hide(self):
        self.hidden = True
        try:
            self.win.hide()
        except Exception:
            pass
        if not self.b.settings.get("bg_hint_shown"):
            self.b.settings["bg_hint_shown"] = True
            try:
                import config
                config.save(self.b.settings)
            except Exception:
                pass
            self.notify("文索还在后台运行，文件变化会继续自动更新。"
                        + ("点任务栏右下角的文索图标就能打开；右键图标可以退出。" if IS_WIN else "点程序坞里的文索图标就能打开；⌘Q 退出。"))

    def show(self):
        self.hidden = False
        try:
            self.win.show()
            self.win.restore()
        except Exception:
            pass
        if IS_WIN:
            try:                    # 把窗口提到最前面
                self.win.on_top = True
                self.win.on_top = False
            except Exception:
                pass

    def quit(self):
        self.quitting = True
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
        try:
            self.win.destroy()
        except Exception:
            os._exit(0)

    def notify(self, text):
        if self.tray is not None:
            try:
                self.tray.notify(text, "文索")
            except Exception:
                pass

    # ---- 启动 ----
    def install(self):
        self.win.events.closing += self.on_closing
        if IS_WIN:
            self._start_tray()
        elif IS_MAC:
            self._mac_delegate()

    def _start_tray(self):
        try:
            import pystray
            from PIL import Image
        except Exception:
            return
        try:
            img = Image.open(self.icon_path) if self.icon_path and os.path.exists(self.icon_path) \
                else Image.new("RGB", (64, 64), (22, 119, 255))
        except Exception:
            img = Image.new("RGB", (64, 64), (22, 119, 255))

        def update(icon, item):
            self.b.index_now(manual=True)

        menu = pystray.Menu(
            pystray.MenuItem("打开文索", lambda icon, item: self.show(), default=True),
            pystray.MenuItem("立即更新索引", update),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出文索", lambda icon, item: self.quit()),
        )
        self.tray = pystray.Icon("WenSuo", img, "文索 · 本地文件智能搜索", menu)
        threading.Thread(target=self.tray.run, daemon=True, name="wensuo-tray").start()

    def _mac_delegate(self):
        """点程序坞图标 → 显示窗口；⌘Q → 真正退出。（替换 pywebview 的程序代理，加上这两条。）"""
        try:
            import objc
            from webview.platforms import cocoa
        except Exception:
            return
        bg = self
        Base = cocoa.BrowserView.AppDelegate

        class WenSuoAppDelegate(Base):
            def applicationShouldTerminate_(self, app):
                bg.quitting = True
                r = objc.super(WenSuoAppDelegate, self).applicationShouldTerminate_(app)
                if not r:
                    bg.quitting = False
                return r

            def applicationShouldHandleReopen_hasVisibleWindows_(self, app, flag):
                if bg.hidden:
                    threading.Thread(target=bg.show, daemon=True).start()
                return True

        cocoa.BrowserView.AppDelegate = WenSuoAppDelegate
