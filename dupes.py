"""查找重复文件：内容完全一样的文件（不只是名字一样）。只读取比较，不改动任何文件。"""
import hashlib
import os

MIN_SIZE = 1024          # 太小的文件（空文件、快捷方式等）不算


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


def find(rows, stop=None, limit=300):
    """rows：[(id, path, size), ...]。返回重复组（按能省出的空间从大到小）：
    [{"size": 每份大小, "count": 份数, "waste": 多占的空间, "files": [{"id", "path", "name"}]}]"""
    by_size = {}
    for fid, path, size in rows:
        if size and size >= MIN_SIZE:
            by_size.setdefault(size, []).append((fid, path))
    groups = []
    for size, items in by_size.items():
        if len(items) < 2:
            continue
        for part in (True, False):
            buckets = {}
            for fid, path in items:
                if stop is not None and stop.is_set():
                    return _sorted(groups, limit)
                try:
                    buckets.setdefault(_hash(path, part), []).append((fid, path))
                except OSError:
                    continue                       # 文件读不了（被占用、U 盘拔了）：跳过
            same = [v for v in buckets.values() if len(v) > 1]
            if part and size <= 131072:            # 小文件：开头 + 结尾已经是全部内容
                groups.extend((size, v) for v in same)
                break
            if part:
                items = [x for v in same for x in v]
                if not items:
                    break
            else:
                groups.extend((size, v) for v in same)
    return _sorted(groups, limit)


def _sorted(groups, limit):
    out = [{"size": size, "count": len(v), "waste": size * (len(v) - 1),
            "files": [{"id": fid, "path": p, "name": os.path.basename(p)} for fid, p in sorted(v, key=lambda x: x[1])]}
           for size, v in groups]
    out.sort(key=lambda g: -g["waste"])
    return out[:limit]
