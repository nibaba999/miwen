"""查找重复文件：内容完全一样的文件（不只是名字一样）。
支持：
- 按大小分组 → 首尾 64KB 哈希 → 全文 SHA-1；
- 自动给出“建议保留”的那一份（避开下载/备份/临时目录和“副本/(1)”命名，优先更新时间较新）；
- move_to_trash()：只移到系统回收站 / 废纸篓（可随时还原），绝不直接硬删除。
"""
import hashlib
import os
import re
import subprocess
import sys

MIN_SIZE = 1024          # 太小的文件（空文件、快捷方式等）不算

_BAD_DIR_RE = re.compile(
    r"(^|[\\/])(downloads?|下载|backup|备份|bak|tmp|temp|临时|副本|新建文件夹|cache|回收|archive|归档)([\\/]|$)",
    re.I,
)
_COPY_NAME_RE = re.compile(
    r"(\(\d+\)|（\d+）|[-_\s]+副本(\s*\d+)?|[-_\s]+copy(\s*\d+)?|副本\d*)$",
    re.I,
)


def _hash(path, part=False):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        if part:                                   # 先只比开头和结尾各 64KB：大多数不同的文件到这里就分开了
            h.update(f.read(65536))
            try:
                f.seek(-65536, os.SEEK_END)
            except OSError:
                pass
            h.update(f.read(65536))
        else:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
    return h.hexdigest()


def _keep_score(path, mtime):
    """给每个重复文件打分，分数最高的推荐保留。返回 (score_tuple, 简要原因)。"""
    norm = path.replace("\\", "/")
    folder = os.path.dirname(norm)
    stem = os.path.splitext(os.path.basename(norm))[0]
    in_bad_dir = bool(_BAD_DIR_RE.search(folder))
    is_copy_name = bool(_COPY_NAME_RE.search(stem))
    reasons = []
    if not in_bad_dir:
        reasons.append("非下载/备份目录")
    if not is_copy_name:
        reasons.append("无副本标记")
    score = (
        0 if in_bad_dir else 1,
        0 if is_copy_name else 1,
        float(mtime or 0),
        -len(norm),
        norm,
    )
    return score, " · ".join(reasons) or "较新 / 路径更短"


def find(rows, stop=None, limit=300, ignored=None, only_sizes=None):
    """rows：[(id, path, size)] 或 [(id, path, size, mtime)]。
    返回重复组（按能省出的空间从大到小）：
    [{"hash": sha1, "size": 每份大小, "count": 份数, "waste": 多占的空间,
      "recommended_id": 建议保留的文件 id, "reason": 推荐原因,
      "files": [{"id", "path", "name", "mtime"}]}]
    """
    ignored = set(ignored or ())
    by_size = {}
    for row in rows:
        fid, path, size = row[0], row[1], row[2]
        mtime = row[3] if len(row) > 3 else 0
        if size and size >= MIN_SIZE:
            if only_sizes is not None and size not in only_sizes:
                continue
            by_size.setdefault(size, []).append((fid, path, mtime))
    groups = []
    for size, items in by_size.items():
        if len(items) < 2:
            continue
        for part in (True, False):
            buckets = {}
            for fid, path, mtime in items:
                if stop is not None and stop.is_set():
                    return _sorted(groups, limit)
                try:
                    buckets.setdefault(_hash(path, part), []).append((fid, path, mtime))
                except OSError:
                    continue                       # 文件读不了（被占用、U 盘拔了）：跳过
            same = [(h, v) for h, v in buckets.items() if len(v) > 1]
            if part and size <= 131072:            # 小文件：开头 + 结尾已经是全部内容
                for h, v in same:
                    if h not in ignored:
                        groups.append((h, size, v))
                break
            if part:
                items = [x for _h, v in same for x in v]
                if not items:
                    break
            else:
                for h, v in same:
                    if h not in ignored:
                        groups.append((h, size, v))
    return _sorted(groups, limit)


def _sorted(groups, limit):
    out = []
    for h, size, v in groups:
        scored = [(fid, p, mtime, *_keep_score(p, mtime)) for fid, p, mtime in v]
        best = max(scored, key=lambda x: x[3])
        files = [
            {"id": fid, "path": p, "name": os.path.basename(p), "mtime": float(mtime or 0)}
            for fid, p, mtime, _sc, _rs in sorted(scored, key=lambda x: (x[0] != best[0], x[1]))
        ]
        out.append({
            "hash": h,
            "size": size,
            "count": len(v),
            "waste": size * (len(v) - 1),
            "recommended_id": best[0],
            "reason": best[4],
            "files": files,
        })
    out.sort(key=lambda g: -g["waste"])
    return out[:limit]


def move_to_trash(paths):
    """把指定文件移到系统回收站 / 废纸篓（可随时还原）。返回 (成功列表, [(路径, 错误)])。"""
    ok, failed = [], []
    existing = []
    for p in paths:
        if not p or not os.path.exists(p):
            failed.append((p, "文件不存在"))
        else:
            existing.append(os.path.normpath(p))
    if not existing:
        return ok, failed

    if sys.platform.startswith("win"):
        import ctypes
        from ctypes import wintypes as wt

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", wt.HWND),
                ("wFunc", wt.UINT),
                ("pFrom", wt.LPCWSTR),
                ("pTo", wt.LPCWSTR),
                ("fFlags", ctypes.c_uint16),
                ("fAnyOperationsAborted", wt.BOOL),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", wt.LPCWSTR),
            ]

        FO_DELETE = 3
        FOF_SILENT = 0x0004
        FOF_NOCONFIRMATION = 0x0010
        FOF_ALLOWUNDO = 0x0040
        FOF_NOERRORUI = 0x0400

        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        for p in existing:
            op = SHFILEOPSTRUCTW()
            op.wFunc = FO_DELETE
            op.pFrom = p + "\0\0"
            op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT
            rc = shell32.SHFileOperationW(ctypes.byref(op))
            if rc == 0 and not op.fAnyOperationsAborted and not os.path.exists(p):
                ok.append(p)
            else:
                failed.append((p, "移入回收站失败（错误码 %s）" % rc))
        return ok, failed

    if sys.platform == "darwin":
        for p in existing:
            esc = p.replace("\\", "\\\\").replace('"', '\\"')
            try:
                r = subprocess.run(
                    ["osascript", "-e", 'tell application "Finder" to delete POSIX file "%s"' % esc],
                    capture_output=True, text=True, timeout=20,
                )
                if r.returncode == 0 and not os.path.exists(p):
                    ok.append(p)
                else:
                    failed.append((p, (r.stderr or "移入废纸篓失败").strip()[:120]))
            except Exception as e:
                failed.append((p, str(e)[:120]))
        return ok, failed

    for p in existing:
        failed.append((p, "当前系统不支持自动移入回收站，请手动处理"))
    return ok, failed
