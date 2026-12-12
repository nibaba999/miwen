"""在线更新：同时到 GitHub 和 Gitee 上觅文的发布页查看有没有新版本，从更快的一边下载安装包，校验后替换安装。

只连接 GitHub、Gitee 和它们的下载地址，只发送一个普通的“查看最新版本”请求，不发送任何文件或个人信息。
两边是同一份安装包。下载后核对 SHA-256，对不上就不安装：优先用 GitHub 给出的校验值；
连不上 GitHub 时，用 Gitee 发布页里的 SHA256SUMS.txt。没有校验值的安装包一律不用。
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
import threading
import time
import urllib.parse
import urllib.request

REPO = "nibaba999/miwen"
API = "https://api.github.com/repos/%s/releases/latest" % REPO
PAGE = "https://github.com/%s/releases/latest" % REPO
GITEE_REPO = "general-he/miwen"
GITEE_API = "https://gitee.com/api/v5/repos/%s/releases/latest" % GITEE_REPO
GITEE_PAGE = "https://gitee.com/%s/releases" % GITEE_REPO
SUMS = "SHA256SUMS.txt"
PROBE_BYTES, PROBE_SECS = 256 * 1024, 8
ALLOWED_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com",
                 "release-assets.githubusercontent.com", "github-releases.githubusercontent.com",
                 "gitee.com")          # gitee.com 包括它的下载服务器 foruda.gitee.com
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
        raise UpdateError("下载地址不是 GitHub 或 Gitee：%s" % url)


def _open(url, timeout=20):
    _check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "MiWen-Updater", "Accept": "application/vnd.github+json, */*"})
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_latest(api=API):
    """读取一个发布页上最新的正式版。"""
    with _open(api) as r:
        return json.loads(r.read().decode("utf-8"))


def _fetch_both():
    """同时问 GitHub 和 Gitee，返回 {"GitHub": 发布信息, "Gitee": …}；连不上的一边不在里面。"""
    got, errs = {}, {}

    def ask(name, api):
        try:
            d = fetch_latest(api)
            if d.get("tag_name"):
                got[name] = d
        except Exception as e:
            errs[name] = str(getattr(e, "reason", None) or e)
    ts = [threading.Thread(target=ask, args=x, daemon=True) for x in (("GitHub", API), ("Gitee", GITEE_API))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(25)
    if not got:
        raise UpdateError("连不上 GitHub 和 Gitee（%s）。可以稍后再试，或直接打开下载页。" % (errs.get("GitHub") or "没有回应"))
    return dict(got)


def _pick(d, suffix):
    """发布信息里适合这台电脑的安装包（suffix 可以是几个，按先后顺序挑）。"""
    for x in (suffix,) if isinstance(suffix, str) else suffix:
        for a in d.get("assets") or []:
            if x and (a.get("name") or "").endswith(x) and a.get("browser_download_url"):
                return a
    return None


def _read_sums(d):
    """读取发布页里的 SHA256SUMS.txt → {文件名: (校验值, 大小)}。"""
    a = _pick(d, SUMS)
    if a is None:
        return {}
    try:
        with _open(a["browser_download_url"]) as r:
            _check_url(r.geturl())
            text = r.read(100_000).decode("utf-8", "replace")
    except Exception:
        return {}
    sha, size = {}, {}
    for line in text.splitlines():
        m = re.match(r"([0-9a-fA-F]{64})\s+\*?(\S+)$", line.strip())
        n = re.match(r"# (\d+) (\S+)$", line.strip())
        if m:
            sha[m.group(2)] = m.group(1).lower()
        elif n:
            size[n.group(2)] = int(n.group(1))
    return {k: (v, size.get(k, 0)) for k, v in sha.items()}


def check(current, suffix=None):
    """返回 dict(current, latest, newer, notes, page, published, asset={name,size,sha256,urls})。
    urls 是 [(来源, 下载地址)]：两边都有同一版本时有两个，下载时挑快的。"""
    both = _fetch_both()
    suffix = asset_suffix() if suffix is None else suffix
    latest = max((d["tag_name"] for d in both.values()), key=parse_version)
    same = {k: d for k, d in both.items() if parse_version(d["tag_name"]) == parse_version(latest)}
    gh, ge = same.get("GitHub"), same.get("Gitee")
    asset = None
    a = _pick(gh, suffix) if gh else None
    if a:
        dig = a.get("digest") or ""
        asset = {"name": a["name"], "size": a.get("size") or 0, "urls": [("GitHub", a["browser_download_url"])],
                 "sha256": dig.split(":", 1)[1].lower() if dig.startswith("sha256:") else ""}
    if ge:
        b = _pick(ge, asset["name"] if asset else suffix)
        if b and asset and asset["sha256"]:
            asset["urls"].append(("Gitee", b["browser_download_url"]))      # 用 GitHub 的校验值核对 Gitee 的文件
        elif b and not asset:
            sha, size = _read_sums(ge).get(b["name"], ("", 0))
            if sha:
                asset = {"name": b["name"], "size": size, "urls": [("Gitee", b["browser_download_url"])], "sha256": sha}
    d = gh or ge
    return {"current": current, "latest": latest, "newer": is_newer(latest, current),
            "name": d.get("name") or latest, "notes": d.get("body") or "",
            "page": (d.get("html_url") or PAGE) if gh else GITEE_PAGE,
            "published": (d.get("published_at") or d.get("created_at") or "")[:10], "asset": asset,
            "sources": sorted(same), "can_install": can_install() and asset is not None}


def _rank(urls):
    """几个下载地址各试下一小段，快的排前面；连不上的排最后。"""
    if len(urls) < 2:
        return list(urls)
    speed = {}

    def probe(i, url):
        t0 = time.time()
        try:
            with _open(url, timeout=PROBE_SECS) as r:
                _check_url(r.geturl())
                n = 0
                while n < PROBE_BYTES and time.time() - t0 < PROBE_SECS:
                    b = r.read(32 * 1024)
                    if not b:
                        break
                    n += len(b)
                    speed[i] = n / max(0.001, time.time() - t0)
        except Exception:
            speed.pop(i, None)
    ts = [threading.Thread(target=probe, args=(i, u[1]), daemon=True) for i, u in enumerate(urls)]
    for t in ts:
        t.start()
    t_end = time.time() + PROBE_SECS
    for t in ts:
        t.join(max(0, t_end - time.time()))
    got = dict(speed)
    return [urls[i] for i in sorted(range(len(urls)), key=lambda i: (-got.get(i, 0), i))]


class Cancelled(UpdateError):
    pass


def download(asset, dest_dir, progress=None, stop=None):
    """从更快的一边下载安装包，失败就换另一边；校验通过返回文件路径。"""
    if not asset or not asset.get("urls"):
        raise UpdateError("没有找到适合这台电脑的安装包")
    errs = []
    for name, url in _rank(asset["urls"]):
        try:
            return _download(dict(asset, url=url), dest_dir, progress, stop)
        except Cancelled:
            raise
        except UpdateError as e:
            errs.append("%s：%s" % (name, e))
    raise UpdateError("；".join(errs))


def _download(asset, dest_dir, progress=None, stop=None):
    """下载安装包到 dest_dir，边下边算 SHA-256；校验通过返回文件路径。"""
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, os.path.basename(asset["name"]))
    tmp = path + ".part"
    h = hashlib.sha256()
    got, total, t0 = 0, int(asset.get("size") or 0), time.time()
    try:
        with _open(asset["url"], timeout=60) as r, open(tmp, "wb") as f:
            total = total or int(r.headers.get("Content-Length") or 0)
            _check_url(r.geturl())                      # 跳转后的地址也必须是 GitHub 或 Gitee
            while True:
                if stop is not None and stop():
                    raise Cancelled("已取消下载")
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
