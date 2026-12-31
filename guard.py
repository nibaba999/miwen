"""盯着觅文有没有卡死：卡住时把“卡在哪里”写进日志，能自动恢复的就恢复。

三种情况：
1. 整个程序冻住（连这里的代码也跑不了）：由 Python 自带的 faulthandler 在底层线程里把各线程的位置写进 hang.log，
   下次启动时并入日志；再次双击觅文时会问要不要结束它（见 background.py）。
2. 只是窗口没有反应：记下位置；超过 1 分钟还没好就自动重新打开觅文。
3. 窗口正常、里面的网页不动了：重新加载网页。

只记程序自己的代码位置，不记文件内容和搜索内容。
"""
import faulthandler
import os
import subprocess
import sys
import threading
import time

import diag

IS_WIN = sys.platform == "win32"
STEP = 5                # 前台每隔几秒看一次
IDLE_STEP = 15           # 隐藏到后台时每隔几秒看一次（尽量不唤醒线程）
FROZEN = 25             # 整个程序冻住多少秒后记录
UI_SLOW = 15            # 窗口多少秒没反应后记录
UI_DEAD = 60            # 窗口多少秒没反应后重新打开
PAGE_DEAD = 20          # 窗口在最前面、网页却多少秒没动静，就重新加载
RESTART_GAP = 600       # 两次自动重新打开至少隔多久，避免反复重启


def brief(text, head=8000, tail=4000):
    return text if len(text) <= head + tail else text[:head] + "\n……\n" + text[-tail:]


class Guard:
    def __init__(self, win, backend, inst=None):
        self.win, self.b, self.inst = win, backend, inst
        self.path = os.path.join(backend.data_dir, "logs", "hang.log")
        self.f = None
        self._stop = threading.Event()
        self.ui_ok = self.page_base = 0.0      # 窗口上次有反应的时间；网页从什么时候开始算
        self.ui_wait = False
        self.ui_logged = False
        self.reloads = 0

    # ---------- 记录 ----------
    def last_hang(self):
        """上次冻住时留下的记录，并入日志。"""
        try:
            if os.path.getsize(self.path) > 0:
                when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(self.path)))
                with open(self.path, encoding="utf-8", errors="replace") as f:
                    diag.log.error("上次运行时整个程序在 %s 左右冻住，各线程当时的位置：\n%s", when, brief(f.read()))
                return True
        except OSError:
            pass
        return False

    def dump(self):
        """现在各线程的位置。"""
        import tempfile
        with tempfile.TemporaryFile() as f:
            faulthandler.dump_traceback(file=f, all_threads=True)
            f.seek(0)
            return brief(f.read().decode("utf-8", "replace"))

    def _wipe(self):
        try:
            self.f.truncate(0)
        except (OSError, ValueError):
            pass

    # ---------- 启动、停止 ----------
    def start(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self.last_hang()
            self.f = open(self.path, "ab", buffering=0)
            self._wipe()
        except OSError:
            self.f = None
        threading.Thread(target=self._loop, daemon=True, name="miwen-guard").start()

    def stop(self):
        self._stop.set()
        faulthandler.cancel_dump_traceback_later()
        if self.f:
            self._wipe()

    # ---------- 循环 ----------
    def _loop(self):
        self.win.events.shown.wait()
        prev = time.monotonic()
        self.reset(prev)
        while True:
            hidden = bool(getattr(self.b, "window_hidden", False))
            step = IDLE_STEP if hidden else STEP
            if self.f:
                faulthandler.dump_traceback_later(FROZEN + step, file=self.f)      # 下一圈按时回来就会重新计时
            if self._stop.wait(step):
                faulthandler.cancel_dump_traceback_later()
                return
            now = time.monotonic()
            try:
                if now - prev > step + 10:                   # 电脑睡眠过，或冻住后又恢复了
                    diag.log.info("停顿了 %d 秒后继续（电脑睡眠，或程序一度没有反应）", now - prev)
                    if self.f:
                        self._wipe()
                    self.reset(now)
                elif getattr(self.b, "window_hidden", False):
                    # 窗口藏在后台时，不再每隔几秒往界面线程投递检查任务，避免空耗 CPU
                    self.reset(now)
                else:
                    self.prune()
                    if IS_WIN:
                        self.check(now)
            except Exception as e:
                diag.error("卡死检查出错", e)
            prev = time.monotonic()

    def reset(self, now):
        self.ui_ok = self.page_base = now
        self.ui_wait = self.ui_logged = False

    def prune(self):
        """窗口库给每次调用都留一条空记录、从不清理，开几天会越积越多：在这里清掉。"""
        cb = getattr(self.win, "_callbacks", None)
        if isinstance(cb, dict):
            for k in [k for k, v in list(cb.items()) if v is None]:
                cb.pop(k, None)

    def check(self, now):
        import winui
        form = self.win.native
        if form is None:
            return

        def pong():
            self.ui_ok, self.ui_wait, self.ui_logged = time.monotonic(), False, False
        if not self.ui_wait:
            self.ui_wait = True
            winui.on_ui(form, pong)
            time.sleep(0.2)
        late = now - self.ui_ok
        if self.ui_wait and late > UI_SLOW:
            if not self.ui_logged:
                self.ui_logged = True
                diag.log.error("窗口 %d 秒没有反应，各线程的位置：\n%s", late, self.dump())
            if late > UI_DEAD:
                self.restart("窗口 %d 秒没有反应" % late)
            return
        # 网页：只在窗口正在最前面时判断（在后台时浏览器组件本来就会放慢）
        if not self.b.last_poll or self.b.dialog or not winui.is_front(winui.hwnd_of(form)):
            self.page_base = now
            return
        quiet = now - max(self.b.last_poll, self.page_base)
        if quiet > PAGE_DEAD:
            self.page_base = now
            self.reloads += 1
            if self.reloads >= 3:                            # 重新加载也没用
                self.restart("网页重新加载后仍然没有反应")
            else:
                self.reload("网页 %d 秒没有动静" % quiet)
        elif quiet < STEP:
            self.reloads = 0

    # ---------- 恢复 ----------
    def reload(self, why):
        import winui
        diag.log.error("%s，重新加载", why)
        form = self.win.native
        winui.on_ui(form, lambda: form.webview.CoreWebView2.Reload())

    def watch_webview(self):
        """网页组件自己报告出错时：网页部分崩溃 → 重新加载；整个组件没了 → 重新打开觅文。在界面线程里调用。"""
        def failed(sender, args):
            kind = str(args.ProcessFailedKind)
            diag.log.error("网页组件报告异常：%s", kind)
            if kind == "RenderProcessExited":
                self.reload("网页进程退出")
            elif kind == "BrowserProcessExited":
                threading.Thread(target=self.restart, args=("网页组件退出",), daemon=True).start()
        self.win.native.webview.CoreWebView2.ProcessFailed += failed

    def on_loaded(self):
        """网页第一次加载好以后，开始接收网页组件的异常报告；若版本刚升级，顺手清一次浏览器缓存。"""
        if IS_WIN and not getattr(self, "_hooked", False):
            self._hooked = True
            import agent
            import config
            import winui
            need_clear = self.b.settings.get("_ui_ver") != agent.VERSION

            def hook():
                try:
                    self.watch_webview()
                except Exception as e:
                    diag.error("接收网页组件异常报告失败", e)
                if need_clear:
                    try:
                        cwv = self.win.native.webview.CoreWebView2
                        cwv.CallDevToolsProtocolMethodAsync("Network.clearBrowserCache", "{}")
                        self.b.settings["_ui_ver"] = agent.VERSION
                        config.save(self.b.settings)
                        cwv.Reload()
                        diag.log.info("升级到 %s，已清理 WebView2 缓存并重新加载页面", agent.VERSION)
                    except Exception as e:
                        diag.error("清理 WebView2 缓存失败", e)
            winui.on_ui(self.win.native, hook)

    def restart(self, why):
        """结束自己并重新打开。只在打包版里做；刚重启过就不再重启。"""
        stamp = os.path.join(self.b.data_dir, "restart.stamp")
        try:
            recent = time.time() - os.path.getmtime(stamp) < RESTART_GAP
        except OSError:
            recent = False
        if recent or not getattr(sys, "frozen", False) or self._stop.is_set():
            return False
        diag.log.error("%s，自动重新打开觅文", why)
        try:
            with open(stamp, "w") as f:
                f.write(why)
        except OSError:
            return False                                   # 记不下时间就不重启，免得反复重启
        if self.f:
            faulthandler.cancel_dump_traceback_later()
            self._wipe()
        if self.inst:
            self.inst.release()
        subprocess.Popen([sys.executable], close_fds=True, env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))
        os._exit(1)
