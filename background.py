"""关闭窗口后在后台继续运行（实时监控不中断），以及“只开一个觅文”。

- Windows：窗口关掉后，任务栏右下角（通知区域）留一个觅文图标：单击打开，右键可以“立即更新索引”或“退出”。
- Mac：窗口关掉后觅文留在程序坞里，点程序坞图标就回来；⌘Q 或程序坞右键“退出”才真正退出。
- 再次双击觅文时，不会开第二个，而是把已经在运行的那个窗口叫出来。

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
    """用一个加锁的文件判断是否已有觅文在运行；已有时留个“请显示窗口”的条子给它。"""

    def __init__(self, data_dir):
        self.dir = data_dir
        self.lock_path = os.path.join(data_dir, "instance.lock")
        self.req_path = os.path.join(data_dir, "show.request")
        self.pid_path = os.path.join(data_dir, "instance.pid")
        self._fh = None

    def acquire(self):
        """拿到锁返回 True；已有觅文在运行返回 False。"""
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
        except OSError:
            return False
        except Exception:
            return True             # 加锁这件事本身出问题时，照常启动
        try:                        # 记下进程号：万一卡死，再次打开觅文时可以结束它
            with open(self.pid_path, "w") as f:
                f.write(str(os.getpid()))
        except OSError:
            pass
        return True

    def release(self):
        """放开锁（自动重新打开觅文之前用）。"""
        if self._fh:
            self._fh.close()
            self._fh = None

    def replace_stuck(self, wait=12):
        """已有的觅文一直没理会“请显示窗口”：问用户要不要结束它。结束并接手成功返回 True。（只在 Windows 上）"""
        t0 = time.time()
        while time.time() - t0 < wait:
            if not os.path.exists(self.req_path):
                return False        # 它有反应，窗口会自己出来
            time.sleep(0.3)
        if not IS_WIN:
            return False
        import winui
        try:
            with open(self.pid_path) as f:
                pid = int(f.read())
        except (OSError, ValueError):
            return False
        if not winui.ask_restart():
            return False
        if os.path.exists(self.req_path) and not winui.kill_same_program(pid):
            return False
        for _ in range(20):
            if self.acquire():
                try:
                    os.remove(self.req_path)
                except OSError:
                    pass
                return True
            time.sleep(0.25)
        return False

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
                time.sleep(1.5)
                try:
                    if os.path.exists(self.req_path):
                        os.remove(self.req_path)
                        on_request()
                except Exception:
                    pass
        threading.Thread(target=loop, daemon=True, name="miwen-instance").start()


# ================= 后台运行 =================
class Background:
    def __init__(self, win, backend, icon_path=None):
        self.win = win
        self.b = backend
        self.icon_path = icon_path
        self.quitting = False
        self.hidden = False
        self.tray = None
        self.hotkey = None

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

    def _suspend_webview(self, suspend):
        """Windows：隐藏到后台时先暂停页面动画并隐藏控件，再挂起 WebView2 渲染和 GPU 进程；回到前台立刻恢复。"""
        if not IS_WIN:
            return
        form = getattr(self.win, "native", None)
        if form is None:
            return
        try:
            import winui

            def work():
                import diag
                try:
                    wv = form.webview
                    cwv = wv.CoreWebView2
                    if suspend:
                        if cwv is not None:
                            cwv.ExecuteScriptAsync("document.body&&document.body.classList.add('paused')")
                        wv.Visible = False
                        if cwv is not None:
                            cwv.TrySuspendAsync()
                        diag.log.info("后台已挂起 WebView2")
                    else:
                        wv.Visible = True
                        if cwv is not None:
                            cwv.Resume()
                            cwv.ExecuteScriptAsync("document.body&&document.body.classList.remove('paused')")
                        diag.log.info("前台已恢复 WebView2")
                except Exception as e:
                    diag.error("切换 WebView2 挂起状态失败", e)
            winui.on_ui(form, work)
        except Exception:
            pass

    def hide(self):
        self.hidden = True
        self.b.window_hidden = True
        try:
            self.win.hide()
        except Exception:
            pass
        self._suspend_webview(True)
        trim = getattr(self.b, "trim_memory", None)
        if trim:
            threading.Thread(target=trim, daemon=True, name="miwen-trim").start()
        if not self.b.settings.get("bg_hint_shown"):
            self.b.settings["bg_hint_shown"] = True
            try:
                import config
                config.save(self.b.settings)
            except Exception:
                pass
            self.notify("觅文还在后台运行，文件变化会继续自动更新。"
                        + ("点任务栏右下角的觅文图标就能打开；右键图标可以退出。" if IS_WIN else "点程序坞里的觅文图标就能打开；⌘Q 退出。"))

    def show(self):
        self.hidden = False
        self.b.window_hidden = False
        self._suspend_webview(False)
        form = getattr(self.win, "native", None)
        try:
            if IS_WIN and form is not None:
                import winui
                winui.bring_front(form)     # 不要改成 self.win.on_top = True：从别的线程改属性会让整个程序卡死，见 winui.py
            else:
                self.win.show()
                self.win.restore()
        except Exception as e:
            import diag
            diag.error("显示窗口出错", e)

    def toggle(self):
        """按全局快捷键：窗口不在最前面就叫出来并把光标放进搜索框；已经在最前面就收起来。"""
        import winui
        form = self.win.native
        if form is None:
            return
        h = winui.hwnd_of(form)
        if not self.hidden and winui.is_front(h):
            if self.enabled():
                self.hidden = True
                self.b.window_hidden = True
                winui.on_ui(form, lambda: form.Hide())
                self._suspend_webview(True)
                trim = getattr(self.b, "trim_memory", None)
                if trim:
                    threading.Thread(target=trim, daemon=True, name="miwen-trim").start()
            else:
                winui.on_ui(form, lambda: winui.user32.ShowWindow(h, 6))     # 最小化
            return
        self.b.emit("focus_search")
        self.show()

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
                self.tray.notify(text, "觅文")
            except Exception:
                pass

    # ---- 启动 ----
    def install(self):
        self.win.events.closing += self.on_closing
        if IS_WIN:
            self._start_tray()
            import winui
            self.hotkey = winui.HotKey(self.toggle)
            try:
                err = self.hotkey.set(self.b.settings.get("hotkey", ""))
            except ValueError as e:
                err = self.hotkey.error = str(e)
            if err:
                import diag
                diag.log.warning("全局快捷键没有启用：%s", err)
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
            pystray.MenuItem("打开觅文", lambda icon, item: self.show(), default=True),
            pystray.MenuItem("立即更新索引", update),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出觅文", lambda icon, item: self.quit()),
        )
        self.tray = pystray.Icon("MiWen", img, "觅文 · 本地文件智能搜索", menu)
        threading.Thread(target=self.tray.run, daemon=True, name="miwen-tray").start()

    def _mac_delegate(self):
        """点程序坞图标 → 显示窗口；⌘Q → 真正退出。（替换 pywebview 的程序代理，加上这两条。）"""
        try:
            import objc
            from webview.platforms import cocoa
        except Exception:
            return
        bg = self
        Base = cocoa.BrowserView.AppDelegate

        class MiWenAppDelegate(Base):
            def applicationShouldTerminate_(self, app):
                bg.quitting = True
                r = objc.super(MiWenAppDelegate, self).applicationShouldTerminate_(app)
                if not r:
                    bg.quitting = False
                return r

            def applicationShouldHandleReopen_hasVisibleWindows_(self, app, flag):
                if bg.hidden:
                    threading.Thread(target=bg.show, daemon=True).start()
                return True

        cocoa.BrowserView.AppDelegate = MiWenAppDelegate
