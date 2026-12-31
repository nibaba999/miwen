"""开机自动启动：支持 Windows（注册表）、macOS（LaunchAgents）、Linux（~/.config/autostart）。
只用标准库，不改系统级设置，只在当前用户范围内启用或关闭。
"""
import os
import sys

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
APP_NAME = "MiWen"
MAC_LABEL = "com.miwen.app"
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _command():
    """返回开机启动时要执行的命令列表。"""
    if getattr(sys, "frozen", False):
        if IS_MAC:
            p = os.path.abspath(sys.executable)
            while p and p != os.path.dirname(p):
                if p.endswith(".app"):
                    return ["/usr/bin/open", "-a", p, "--args", "--background"]
                p = os.path.dirname(p)
        return [os.path.abspath(sys.executable), "--background"]
    app_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
    return [os.path.abspath(sys.executable), app_py, "--background"]


def _mac_plist():
    return os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", MAC_LABEL + ".plist")


def _linux_desktop():
    return os.path.join(os.path.expanduser("~"), ".config", "autostart", "miwen.desktop")


def supported():
    return IS_WIN or IS_MAC or IS_LINUX


def is_enabled():
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_READ) as k:
                val, _ = winreg.QueryValueEx(k, APP_NAME)
                return bool(val)
        except OSError:
            return False
    if IS_MAC:
        return os.path.exists(_mac_plist())
    if IS_LINUX:
        return os.path.exists(_linux_desktop())
    return False


def set_enabled(on):
    """开启或关闭开机自启。成功返回 {"ok": True, "enabled": bool}，失败抛 OSError。"""
    on = bool(on)
    if IS_WIN:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                cmd = " ".join('"%s"' % x if " " in x else x for x in _command())
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, APP_NAME)
                except FileNotFoundError:
                    pass
        return {"ok": True, "enabled": on}

    if IS_MAC:
        p = _mac_plist()
        if on:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            args = "\n".join("    <string>%s</string>" % x for x in _command())
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                '<plist version="1.0">\n<dict>\n'
                '  <key>Label</key><string>%s</string>\n'
                '  <key>ProgramArguments</key>\n  <array>\n%s\n  </array>\n'
                '  <key>RunAtLoad</key><true/>\n'
                '</dict>\n</plist>\n'
            ) % (MAC_LABEL, args)
            with open(p, "w", encoding="utf-8") as f:
                f.write(xml)
        elif os.path.exists(p):
            os.remove(p)
        return {"ok": True, "enabled": on}

    if IS_LINUX:
        p = _linux_desktop()
        if on:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            cmd = " ".join('"%s"' % x if " " in x else x for x in _command())
            content = (
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=觅文\n"
                "Exec=%s\n"
                "Hidden=false\n"
                "NoDisplay=false\n"
                "X-GNOME-Autostart-enabled=true\n"
            ) % cmd
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
        elif os.path.exists(p):
            os.remove(p)
        return {"ok": True, "enabled": on}

    raise OSError("当前系统不支持开机自启")
