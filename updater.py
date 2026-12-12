"""在线更新：到 GitHub 上觅文的 Release 页查看有没有新版本，下载对应的安装包并校验，然后替换安装。

只连接 GitHub（api.github.com 和它的下载地址），只发送一个普通的“查看最新版本”请求，不发送任何文件或个人信息。
下载的安装包会核对 GitHub 给出的 SHA-256 校验值，对不上就不安装。
"""
import hashlib
import json
import os
import platform
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

REPO = "nibaba999/miwen"
API = "https://api.github.com/repos/%s/releases/latest" % REPO
PAGE = "https://github.com/%s/releases/latest" % REPO
ALLOWED_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com",
                 "release-assets.githubusercontent.com", "github-releases.githubusercontent.com")
IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"


class UpdateError(Exception):
    pass


def parse_version(v):
    """'v1.3.0' → (1, 3, 0)；认不出的返回 (0,)。"""
    m = re.match(r"v?(\d+(?:\.\d+)*)", str(v or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def asset_suffix():
    """这台电脑该下载哪个安装包（按文件名结尾认，不管前面叫文索还是觅文）。"""
    if IS_WIN:
        import components
        # 在线安装版用在线安装包更新：已有的组件不用重新下载
        return ("-Windows-Online-Setup.exe", "-Windows-Setup.exe") if components.edition() == "online" \
            else "-Windows-Setup.exe"
    if IS_MAC:
        return "-Mac-AppleSilicon.dmg" if platform.machine() == "arm64" else "-Mac-Intel.dmg"
    return ""


def can_install():
    """只有打包好的程序能自己替换自己；源码运行时只提示去下载。"""
    return bool(getattr(sys, "frozen", False)) and (IS_WIN or IS_MAC)


def _check_url(url):
    host = urllib.parse.urlparse(url).hostname or ""
    if urllib.parse.urlparse(url).scheme != "https" or not any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS):
        raise UpdateError("下载地址不是 GitHub：%s" % url)


def _open(url, timeout=20):
    _check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "MiWen-Updater", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_latest(api=API):
    """读取 GitHub 上最新的正式版。"""
    try:
        with _open(api) as r:
            d = json.loads(r.read().decode("utf-8"))
    except UpdateError:
        raise
    except Exception as e:
        raise UpdateError("连不上 GitHub（%s）。可以稍后再试，或直接打开下载页。" % (getattr(e, "reason", None) or e))
    return d


def check(current, api=API, suffix=None):
    """返回 dict(current, latest, newer, notes, page, published, asset={name,size,url,sha256})。"""
    d = fetch_latest(api)
    suffix = asset_suffix() if suffix is None else suffix
    asset = None
    wanted = [x for x in ((suffix,) if isinstance(suffix, str) else suffix) if x]
    cands = [a for x in wanted for a in d.get("assets") or [] if a.get("name", "").endswith(x)]
    for a in cands[:1]:
        if a.get("browser_download_url"):
            dig = a.get("digest") or ""
            asset = {"name": a["name"], "size": a.get("size") or 0, "url": a.get("browser_download_url"),
                     "sha256": dig.split(":", 1)[1] if dig.startswith("sha256:") else ""}
            break
    latest = d.get("tag_name") or ""
    return {"current": current, "latest": latest, "newer": is_newer(latest, current),
            "name": d.get("name") or latest, "notes": d.get("body") or "", "page": d.get("html_url") or PAGE,
            "published": (d.get("published_at") or "")[:10], "asset": asset,
            "can_install": can_install() and asset is not None}


def download(asset, dest_dir, progress=None, stop=None):
    """下载安装包到 dest_dir，边下边算 SHA-256；校验通过返回文件路径。"""
    if not asset or not asset.get("url"):
        raise UpdateError("没有找到适合这台电脑的安装包")
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, os.path.basename(asset["name"]))
    tmp = path + ".part"
    h = hashlib.sha256()
    got, total, t0 = 0, int(asset.get("size") or 0), time.time()
    try:
        with _open(asset["url"], timeout=60) as r, open(tmp, "wb") as f:
            total = total or int(r.headers.get("Content-Length") or 0)
            _check_url(r.geturl())                      # 跳转后的地址也必须是 GitHub
            while True:
                if stop is not None and stop():
                    raise UpdateError("已取消下载")
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress:
                    progress(got, total, time.time() - t0)
    except UpdateError:
        _rm(tmp)
        raise
    except Exception as e:
        _rm(tmp)
        raise UpdateError("下载失败：%s" % (getattr(e, "reason", None) or e))
    if total and got != total:
        _rm(tmp)
        raise UpdateError("下载不完整（%d / %d 字节），请重试" % (got, total))
    if asset.get("sha256") and h.hexdigest().lower() != asset["sha256"].lower():
        _rm(tmp)
        raise UpdateError("安装包校验没通过（可能下载出错或被篡改），已删除，请重试")
    os.replace(tmp, path)
    return path


def _rm(p):
    try:
        os.remove(p)
    except OSError:
        pass


def mac_app_path():
    """正在运行的 .app 的位置（…/觅文.app）。"""
    p = os.path.abspath(sys.executable)
    while p and p != os.path.dirname(p):
        if p.endswith(".app"):
            return p
        p = os.path.dirname(p)
    return ""


MAC_SCRIPT = r'''#!/bin/bash
# 觅文更新：等旧程序退出 → 打开新安装包 → 换掉旧的 .app → 打开新版本
PID=@PID@; DMG=@DMG@; APP=@APP@; LOG=@LOG@
exec >>"$LOG" 2>&1
for i in $(seq 1 120); do kill -0 $PID 2>/dev/null || break; sleep 0.5; done
MNT=$(mktemp -d /tmp/miwen-update.XXXX)
if ! hdiutil attach -nobrowse -readonly -mountpoint "$MNT" "$DMG"; then open "$DMG"; exit 1; fi
SRC=$(ls -d "$MNT"/*.app | head -1)
DEST="$(dirname "$APP")/$(basename "$SRC")"
rm -rf "$DEST.new"
if ditto "$SRC" "$DEST.new"; then
  xattr -dr com.apple.quarantine "$DEST.new" 2>/dev/null
  rm -rf "$APP" && { [ "$DEST" = "$APP" ] || rm -rf "$DEST"; } && mv "$DEST.new" "$DEST"
  hdiutil detach "$MNT" -quiet
  open "$DEST"
else
  rm -rf "$DEST.new"
  hdiutil detach "$MNT" -quiet
  open "$DMG"
fi
'''


def mac_script(pid, dmg, app, log):
    return (MAC_SCRIPT.replace("@PID@", str(int(pid))).replace("@DMG@", shlex.quote(dmg))
            .replace("@APP@", shlex.quote(app)).replace("@LOG@", shlex.quote(log)))


def install(path, log_dir):
    """启动安装并返回；调用者随后退出程序，让安装程序替换文件。"""
    if IS_WIN:
        flags = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                         creationflags=flags, close_fds=True)
        return {"ok": True, "how": "installer"}
    if IS_MAC:
        app = mac_app_path()
        if not app or not os.access(os.path.dirname(app), os.W_OK):
            subprocess.Popen(["open", path])        # 没有权限替换：打开安装包，让用户自己拖进“应用程序”
            return {"ok": True, "how": "manual"}
        sh = os.path.join(tempfile.gettempdir(), "miwen-update.sh")
        with open(sh, "w") as f:
            f.write(mac_script(os.getpid(), path, app, os.path.join(log_dir, "update.log")))
        os.chmod(sh, 0o755)
        subprocess.Popen(["/bin/bash", sh], start_new_session=True, close_fds=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "how": "replace"}
    raise UpdateError("这个系统不支持自动安装，请到下载页手动下载")
