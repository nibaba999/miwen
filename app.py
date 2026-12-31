"""觅文：本地文件智能搜索。

搜文件名和文件里的文字（包括图片、扫描件里识别出的字），也可以用一句话让 AI 帮你找；
把找到的文件放进材料篮，一次性复制、打包、导出清单。

原则：只读。从不移动、重命名、修改或删除任何原始文件。
界面是本机网页（webui/），由系统自带的浏览器组件显示（Windows 10/11：WebView2；Mac：WebKit），不连接任何外部网站。
"""
import os
import sys


def resource_dir(sub="webui"):
    """打包后资源在临时解压目录里；源码运行时就在本文件旁边。"""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, sub)


def main():
    import multiprocessing
    multiprocessing.freeze_support()              # 读取文件的子进程从这里进入（见 readproc.py）
    if os.environ.get("MIWEN_READCHECK"):         # 打包后自检：用子进程读一个文件，结果写到“文件.out”
        import readproc
        return readproc.selfcheck(os.environ["MIWEN_READCHECK"])
    if len(sys.argv) == 3 and sys.argv[1] == "--setup-components":   # 安装程序调用：检查、下载文字识别组件
        import components
        sys.exit(components.run_setup(sys.argv[2]))
    if len(sys.argv) > 1:
        import agent
        if sys.argv[1] in agent.COMMANDS or sys.argv[1] in ("-h", "--help"):
            sys.exit(agent.main(sys.argv[1:]))    # 带参数运行 = 命令行（Mac 上 .app 里的主程序也能这样用）
    import background
    import config
    inst = background.SingleInstance(config.data_dir())
    if not inst.acquire():
        inst.ask_other_to_show()                    # 觅文已经在运行（可能在后台）：把它的窗口叫出来
        if not inst.replace_stuck():                # 它卡死了：问用户要不要结束它，重新打开
            return
    import backend
    import webview
    b = backend.Backend()
    import pathlib
    page = os.path.join(resource_dir(), "index.html")
    # 直接以本地文件打开（file://），不启动任何本机网络服务：不会触发系统防火墙 / 网络权限弹窗
    # 不能在 file:// 地址后面拼 ?v=，否则 Windows pywebview / WebView2 会把 ?v= 当成文件名报 ERR_FILE_NOT_FOUND
    url = pathlib.Path(page).as_uri()
    b.start_page = os.environ.get("MIWEN_OPEN", "")   # 启动后打开某个页面（演示 / 检查用），例如 settings:ai、search:合同
    start_bg = "--background" in sys.argv[1:]
    win = webview.create_window("觅文 · 本地文件智能搜索", url=url, js_api=backend.Bridge(b),
                                width=1360, height=860, min_size=(1000, 640), background_color="#f5f6f8",
                                hidden=start_bg and bool(b.settings.get("run_in_background", True)),
                                text_select=True)
    b.window = win
    win.events.closed += b.shutdown
    bg = background.Background(win, b, icon_path=os.path.join(resource_dir("assets"), "icon.png"))
    bg.install()                                    # 关闭窗口 = 藏到后台（设置里可关）
    if start_bg and bg.enabled():
        bg.hidden = True
        b.window_hidden = True
    inst.watch(bg.show)
    b.background = bg
    import guard
    g = guard.Guard(win, b, inst)                   # 卡死时记下原因，能恢复的自动恢复
    win.events.closed += g.stop
    win.events.loaded += g.on_loaded
    g.start()
    if os.environ.get("MIWEN_SELFCHECK"):          # 打包后自检：打印页面地址和加载情况
        import threading
        import time

        def selfcheck():
            with open(os.environ["MIWEN_SELFCHECK"], "w", encoding="utf-8") as f:
                f.write("URL %s %s\n" % (url, os.path.exists(page)))
                f.flush()
                time.sleep(8)
                try:
                    f.write("CUR %s\n" % win.get_current_url())
                    f.write("PAGE %s\n" % win.evaluate_js(
                        "JSON.stringify({api: !!(window.pywebview && window.pywebview.api), "
                        "body: document.body ? document.body.innerHTML.length : -1, href: location.href})"))
                except Exception as e:
                    f.write("ERR %r\n" % e)
        threading.Thread(target=selfcheck, daemon=True).start()
    webview.start(debug=bool(os.environ.get("MIWEN_DEBUG")), http_server=False)


if __name__ == "__main__":
    main()
