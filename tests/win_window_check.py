"""Windows 上用真实窗口检查：反复收起、唤出不会卡死；全局快捷键、复制文件、卡死记录能用。

用法：python tests/win_window_check.py           （只在 Windows 上；由云端编译时运行）
内部：python tests/win_window_check.py child <new|old> <临时文件夹>
  old = 1.8.0 的旧写法（在别的线程里改窗口属性），用来确认以前确实会卡死、卡死时能留下记录。它的结果只打印，不算失败。
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
ROUNDS = 300


def child(mode, tmp):
    import pathlib
    import config
    config.data_dir = lambda: tmp
    import backend
    import background
    import diag
    import guard
    import webview
    import winui
    guard.FROZEN, guard.STEP, guard.UI_SLOW = 12, 2, 4
    out = open(os.path.join(tmp, "progress.txt"), "a", encoding="utf-8", buffering=1)
    b = backend.Backend(tmp)
    win = webview.create_window("觅文窗口检查", url=pathlib.Path(ROOT, "webui", "index.html").as_uri(), js_api=backend.Bridge(b))
    b.window = win
    bg = background.Background(win, b)
    bg.install()
    b.background = bg
    g = guard.Guard(win, b)
    win.events.loaded += g.on_loaded
    g.start()

    def old_show():
        win.show()
        win.restore()
        win.on_top = True
        win.on_top = False

    def say(name, ok, detail=""):
        out.write("%s %s %s\n" % ("OK" if ok else "FAIL", name, detail))

    def ask(js, secs=30):
        """让网页执行一句，最多等这么久；等不到就把各线程的位置写下来。"""
        got = []
        t = threading.Thread(target=lambda: got.append(win.evaluate_js(js)), daemon=True)
        t.start()
        t.join(secs)
        if t.is_alive():
            out.write("等不到网页回答：%s\n%s\n" % (js, interesting(g.dump())))
            return "没有回答"
        return got[0] if got else None

    def work():
        try:
            time.sleep(6)
            say("网页在轮询", b.last_poll > 0)
            # 让网页更频繁地找后台，放大“正好撞上”的机会
            win.run_js("window.__load = [1, 2, 3].map(() => setInterval(() => window.pywebview.api.call('poll', []), 10)); 1")
            show = bg.show if mode == "new" else old_show
            t0 = time.time()
            for i in range(ROUNDS):
                win.hide()
                time.sleep(0.01)
                show()
                time.sleep(0.03)
                out.write("ROUND %d\n" % (i + 1))
            say("反复收起、唤出 %d 次" % ROUNDS, True, "%.0f 秒" % (time.time() - t0))
            if mode == "old":
                return
            # 撤掉压力，积压的请求应该很快处理完，网页照常工作
            ask("window.__load.forEach(clearInterval); 1")
            t0 = time.time()
            back = ask("1 + 1", 40)
            say("撤掉压力后网页很快恢复", back == 2, "%s，%.1f 秒" % (back, time.time() - t0))
            form = win.native
            h = winui.hwnd_of(form)
            time.sleep(2)
            say("唤出后窗口可见", bool(winui.user32.IsWindowVisible(h)))
            say("唤出后没有一直置顶", not (ctypes.windll.user32.GetWindowLongW(h, -20) & 0x8))
            # 最大化的窗口收起再唤出，仍是最大化
            winui.user32.ShowWindow(h, 3)
            time.sleep(0.5)
            win.hide()
            time.sleep(0.3)
            bg.show()
            time.sleep(0.5)
            say("最大化的窗口唤出后仍是最大化", bool(ctypes.windll.user32.IsZoomed(h)))
            # 全局快捷键
            say("登记全局快捷键", bg.hotkey.value == "Ctrl+Alt+F", bg.hotkey.error)
            hits = []
            real, bg.hotkey.on_press = bg.hotkey.on_press, lambda: hits.append(1)

            def press(*ks):
                for k in ks:
                    ctypes.windll.user32.keybd_event(k, 0, 0, 0)
                for k in reversed(ks):
                    ctypes.windll.user32.keybd_event(k, 0, 2, 0)
                time.sleep(0.7)
            press(0x11, 0x12, 0x46)
            say("按快捷键有反应", hits == [1], hits)
            say("换快捷键", bg.hotkey.set("Ctrl+Alt+G") == "" and bg.hotkey.value == "Ctrl+Alt+G")
            press(0x11, 0x12, 0x46)
            press(0x11, 0x12, 0x47)
            say("换了以后旧的失效、新的生效", hits == [1, 1], hits)
            other = winui.HotKey(lambda: None)
            say("被占用时说明原因", "占用" in other.set("Ctrl+Alt+G") and other.value == "")
            bg.hotkey.on_press = real
            win.hide()
            bg.hidden = True
            time.sleep(0.5)
            press(0x11, 0x12, 0x47)
            time.sleep(1)
            say("收起时按快捷键叫出窗口", bool(winui.user32.IsWindowVisible(h)) and not bg.hidden)
            say("叫出后光标在搜索框里", ask("document.activeElement && document.activeElement.id") == "q")
            if winui.is_front(h):
                press(0x11, 0x12, 0x47)
                say("在最前面时再按一次就收起", not winui.user32.IsWindowVisible(h))
                bg.show()
            else:
                out.write("INFO 云端桌面不允许窗口到最前面，跳过“再按一次收起”\n")
            # 复制文件
            p = os.path.join(tmp, "复制 测试.txt")
            with open(p, "w") as f:
                f.write("1")
            winui.copy_files([p])
            got = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "[Console]::OutputEncoding=[Text.Encoding]::UTF8; (Get-Clipboard -Format FileDropList).FullName"],
                                 capture_output=True, timeout=60).stdout.decode("utf-8", "replace").strip()
            say("复制文件到剪贴板", os.path.exists(got) and os.path.samefile(got, p), got)
            winui.show_properties(form, p)
            # 属性窗口的标题是“文件名 属性”
            time.sleep(3)
            names = []
            proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def each(hw, _):
                buf = ctypes.create_unicode_buffer(300)
                ctypes.windll.user32.GetWindowTextW(ctypes.c_void_p(hw), buf, 300)
                names.append(buf.value)
                return True
            ctypes.windll.user32.EnumWindows(proto(each), 0)
            say("打开属性窗口", any("复制 测试" in n for n in names))
            # 重新加载网页后继续工作
            g.reload("检查")
            time.sleep(6)
            say("重新加载网页后继续轮询", time.monotonic() - b.last_poll < 3)
            # 窗口卡住 8 秒：日志里要有位置
            winui.on_ui(form, stuck_here)
            time.sleep(13)
            with open(os.path.join(tmp, "logs", "miwen.log"), encoding="utf-8") as f:
                log = f.read()
            say("窗口卡住时日志里有位置", "没有反应" in log and "stuck_here" in log)
            say("没有误报网页异常", "没有动静" not in log)
        except Exception as e:
            import traceback
            say("检查过程出错", False, traceback.format_exc().replace("\n", " | "))
            print(e)
        finally:
            out.write("END\n")
            os._exit(0)

    def stuck_here():
        time.sleep(8)
    threading.Thread(target=work, daemon=True).start()
    diag.setup(tmp)
    webview.start(http_server=False)


def interesting(text):
    """同样的线程只留一份。"""
    seen = {}
    for part in text.split("\n\n"):
        head, _, body = part.partition("\n")
        seen.setdefault(body, [head, 0])[1] += 1
    return "\n".join("%s（同样的共 %d 个）\n%s" % (h, n, b) for b, (h, n) in seen.items())[:9000]


def run(mode):
    tmp = tempfile.mkdtemp()
    log = os.path.join(tmp, "progress.txt")
    p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "child", mode, tmp])
    last, size = time.time(), -1
    while p.poll() is None:
        time.sleep(1)
        n = os.path.getsize(log) if os.path.exists(log) else 0
        if n != size:
            last, size = time.time(), n
        if time.time() - last > 45:
            break
    stuck = p.poll() is None
    if stuck:
        p.kill()
    lines = open(log, encoding="utf-8").read().splitlines() if os.path.exists(log) else []
    rounds = sum(x.startswith("ROUND") for x in lines)
    hang = os.path.join(tmp, "logs", "hang.log")
    hang = open(hang, encoding="utf-8", errors="replace").read() if os.path.exists(hang) else ""
    return stuck, rounds, [x for x in lines if not x.startswith("ROUND")], hang


def main():
    print("== 旧写法（1.8.0），最多试 3 遍")
    for _ in range(3):
        stuck, rounds, _lines, hang = run("old")
        print("卡死：%s，完成 %d / %d 次，留下记录 %d 字" % (stuck, rounds, ROUNDS, len(hang)))
        if stuck:
            print(interesting(hang))
            break
    print("== 新写法")
    bad = 0
    for i in range(3):
        stuck, rounds, lines, hang = run("new")
        print("第 %d 遍：卡死 %s，完成 %d / %d 次" % (i + 1, stuck, rounds, ROUNDS))
        print("\n".join(lines))
        if stuck:
            print(interesting(hang))
        bad += stuck or rounds != ROUNDS or lines[-1:] != ["END"] or any(x.startswith("FAIL") for x in lines)
    print("结果：%s" % ("没有通过" if bad else "全部通过"))
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["child"]:
        child(sys.argv[2], sys.argv[3])
    else:
        sys.exit(main())
