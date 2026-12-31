"""跨平台高速基础索引适配器（Windows / macOS / Linux）。

统一策略：
- 第一阶段（秒级）：只收集文件名、路径、大小、修改时间、是否目录，立刻可搜索；
- 第二阶段（低优先级后台）：由 Indexer 慢慢补充文档内容和 OCR。

各平台适配：
- Windows：并行目录扫描（免管理员；不依赖 NTFS MFT，兼容 U 盘 / 网络盘 / 非 NTFS 盘）；
- macOS：并行目录扫描（免权限弹窗；实时增量由内核级 FSEvents 负责）；
- Linux：并行目录扫描（实时增量由 inotify 负责）。

同时统计“已跳过”的文件/目录数量与示例名称，让用户清楚知道为何数量与 Everything 不同。
"""
import collections
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

SAMPLE_LIMIT = 12


def backend_name():
    if sys.platform.startswith("win"):
        return "win-parallel-scandir"
    if sys.platform == "darwin":
        return "mac-parallel-scandir"
    return "posix-parallel-scandir"


def new_skip_stats():
    return {
        "exclude_dir": 0,
        "hidden_dir": 0,
        "hidden_file": 0,
        "symlink": 0,
        "temp_file": 0,
        "samples": [],
    }


def _record_skip(stats, kind, name):
    if stats is None:
        return
    stats[kind] = stats.get(kind, 0) + 1
    samples = stats["samples"]
    if kind in ("exclude_dir", "hidden_dir") and name and name not in samples and len(samples) < SAMPLE_LIMIT:
        samples.append(name)


def _scan_dir(d, filters, stats, lock):
    """扫描单个目录，返回 (entries, subdirs)。"""
    entries, subdirs = [], []
    try:
        it = os.scandir(d)
    except OSError:
        return entries, subdirs
    with it:
        for e in it:
            try:
                if e.is_symlink():
                    with lock:
                        _record_skip(stats, "symlink", e.name)
                    continue
                is_dir = e.is_dir(follow_symlinks=False)
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if is_dir:
                if filters.skip_dir(e.name, e.path, st):
                    kind = "hidden_dir" if (filters.skip_hidden and (e.name.startswith(".") or filters.hidden(st))) else "exclude_dir"
                    with lock:
                        _record_skip(stats, kind, e.name)
                    continue
                subdirs.append(e.path)
                if filters.index_names:
                    entries.append((e.path, True, st))
            else:
                if filters.skip_file(e.name, st):
                    kind = "temp_file" if (e.name.startswith("~$") or e.name.lower() in ("thumbs.db", "desktop.ini", ".ds_store", "icon\r")) else "hidden_file"
                    with lock:
                        _record_skip(stats, kind, e.name)
                    continue
                entries.append((e.path, False, st))
    return entries, subdirs


def walk_fast(root, filters, stop=None, skipped=None, workers=0):
    """跨平台并行目录遍历，按批产出 (path, is_dir, stat)。"""
    if not os.path.isdir(root):
        return
    if workers <= 0:
        workers = max(2, min(6, (os.cpu_count() or 4) // 2))
    lock = threading.Lock()
    q = collections.deque([root])
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="miwen-scan") as ex:
        while q:
            if stop is not None and stop.is_set():
                return
            batch = []
            for _ in range(min(len(q), workers * 4)):
                batch.append(q.popleft())
            if len(batch) == 1:
                results = [_scan_dir(batch[0], filters, skipped, lock)]
            else:
                results = list(ex.map(lambda d: _scan_dir(d, filters, skipped, lock), batch))
            for entries, subdirs in results:
                for item in entries:
                    yield item
                q.extend(sorted(subdirs))
