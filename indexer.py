"""扫描文件夹并建立 / 增量更新索引。只读取，从不移动、改名或修改原始文件。

和 Everything 一样，所有文件和文件夹都会按名称建立索引；
支持的格式（文档、表格、PDF、图片等）还会读取 / 识别内容。
"""
import os
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import extractors

# macOS 上这些“文件夹”其实是程序包，里面成千上万个文件没有检索价值
BUNDLE_SUFFIXES = (".app", ".photoslibrary", ".bundle", ".framework", ".plugin", ".kext",
                   ".xcodeproj", ".lproj")


# 全量更新与实时监控共用一把锁，避免同时写同一条记录
INDEX_LOCK = threading.RLock()

_HIDDEN_ATTRS = 0x2 | 0x4          # Windows：FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM
_UF_HIDDEN = 0x8000                # macOS：Finder 中隐藏（chflags hidden）
SKIP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store", "icon\r"}


def parse_exts(v):
    """".json; .xml , log" → {".json", ".xml", ".log"}"""
    if isinstance(v, (list, tuple, set)):
        items = v
    else:
        items = str(v or "").replace("，", ";").replace(",", ";").replace("；", ";").replace(" ", ";").split(";")
    out = set()
    for x in items:
        x = str(x).strip().lower()
        if x:
            out.add(x if x.startswith(".") else "." + x)
    return out


def _norm(p):
    return os.path.normcase(os.path.normpath(p)).rstrip("\\/")


class Filters:
    """根据设置判断：哪些跳过、哪些只索引文件名、哪些不做 OCR。"""

    def __init__(self, settings, extra_skip=()):
        self.excl = {d.lower() for d in settings.get("exclude_dirs", [])}
        self.skip_hidden = settings.get("skip_hidden", True)
        self.name_only = parse_exts(settings.get("name_only_exts", ""))
        self.index_names = settings.get("index_all_names", True)
        self.skip_paths = [_norm(p) for p in extra_skip if p]
        self.no_ocr_paths, self.no_ocr_names = [], set()
        for d in settings.get("no_ocr_dirs", []) or []:
            d = str(d).strip()
            if not d:
                continue
            if os.sep in d or "/" in d or "\\" in d:
                self.no_ocr_paths.append(_norm(d))
            else:
                self.no_ocr_names.add(d.lower())

    def hidden(self, st):
        if not self.skip_hidden or st is None:
            return False
        if getattr(st, "st_file_attributes", 0) & _HIDDEN_ATTRS:
            return True
        return bool(getattr(st, "st_flags", 0) & _UF_HIDDEN)

    def skip_dir(self, name, path, st=None):
        nl = name.lower()
        if nl in self.excl or name.startswith("~$") or nl.endswith(BUNDLE_SUFFIXES):
            return True
        if self.skip_hidden and name.startswith("."):
            return True
        if self.skip_paths and _norm(path) in self.skip_paths:
            return True
        return self.hidden(st)

    def skip_file(self, name, st=None):
        if name.startswith("~$") or name.lower() in SKIP_NAMES:
            return True
        if self.skip_hidden and name.startswith("."):
            return True
        if not self.index_names and os.path.splitext(name)[1].lower() not in extractors.ALL_EXT:
            return True
        return self.hidden(st)

    def read_content(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext not in extractors.ALL_EXT or ext in self.name_only:
            return False
        low = path.lower()      # 多段扩展名，如 .min.js（压缩过的网页代码，没什么可搜的）
        return not any(low.endswith(e) for e in self.name_only if e.count(".") > 1)

    def no_ocr(self, path):
        np_ = _norm(path)
        if any(np_ == d or np_.startswith(d + os.sep) for d in self.no_ocr_paths):
            return True
        if self.no_ocr_names:
            parts = {x.lower() for x in os.path.normpath(os.path.dirname(path)).split(os.sep)}
            return bool(parts & self.no_ocr_names)
        return False


class Indexer:
    def __init__(self, db, settings, on_progress=None, extra_skip=()):
        self.db = db
        self.settings = settings
        self.on_progress = on_progress or (lambda msg, done, total: None)
        self.extra_skip = tuple(extra_skip)
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()

    def filters(self):
        return Filters(self.settings, self.extra_skip)

    def _walk(self, root, f=None):
        """产出 (路径, 是否文件夹, stat)。不跟随快捷方式 / 符号链接，避免重复和死循环。"""
        f = f or self.filters()
        stack = [root]
        while stack:
            if self._stop.is_set():
                return
            d = stack.pop()
            try:
                it = os.scandir(d)
            except OSError:
                continue
            with it:
                subdirs = []
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        is_dir = e.is_dir(follow_symlinks=False)
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_dir:
                        if f.skip_dir(e.name, e.path, st):
                            continue
                        subdirs.append(e.path)
                        if f.index_names:
                            yield e.path, True, st
                    elif not f.skip_file(e.name, st):
                        yield e.path, False, st
            stack.extend(sorted(subdirs, reverse=True))

    # ---------- 单个文件 ----------
    def _extract(self, p, st, f):
        """读取一个文件的内容（可在多个线程里同时进行，不碰数据库）。返回 Result 或异常。"""
        s = self.settings
        if f.no_ocr(p):
            s = dict(s, ocr_enabled=False)
        try:
            if st.st_size > float(s.get("max_file_mb", 200)) * 1024 * 1024:
                return extractors.Result("", "name", note="文件过大，只索引文件名")
            return extractors.extract(p, s)
        except Exception as e:  # 单个文件出错不影响整体
            return e

    def _store(self, p, st, old, res, stats):
        """把读取结果写进索引（只在一个线程里调用）。"""
        kind = extractors.kind_of(os.path.splitext(p)[1].lower())
        fid = old[0] if old else None
        if isinstance(res, Exception):
            stats["errors"] += 1
            msg = str(res)[:200] or type(res).__name__
            self.db.upsert(p, st.st_size, st.st_mtime, kind, "error", None, "", "读取失败：%s" % msg, 0, fid=fid)
            return
        review = 0
        if res.method in ("ocr", "mixed"):
            if not res.text.strip() or (res.conf is not None and res.conf < float(self.settings.get("low_conf", 0.85))):
                review = 1
        self.db.upsert(p, st.st_size, st.st_mtime, kind, res.method, res.conf, res.text, res.note, review, fid=fid)

    def _index_content(self, p, st, old, f, stats):
        self._store(p, st, old, self._extract(p, st, f), stats)

    def _index_name(self, p, st, is_dir, old):
        kind = "文件夹" if is_dir else extractors.kind_of(os.path.splitext(p)[1].lower())
        self.db.upsert(p, None if is_dir else st.st_size, st.st_mtime, kind, "name", None, None, None, 0,
                       fid=old[0] if old else None)

    def run(self, force=False):
        """增量更新：只处理新增或修改过的文件；已删除的从索引移除。force=True 时重新读取全部内容。"""
        with INDEX_LOCK:
            return self._run(force)

    def _run(self, force):
        self._stop.clear()
        s = self.settings
        f = self.filters()
        stats = {"new": 0, "updated": 0, "removed": 0, "errors": 0, "unchanged": 0}
        roots = [os.path.normpath(r) for r in s.get("roots", []) if os.path.isdir(r)]
        known = self.db.state_map()
        # 读取程序升级过 → 以前读取失败的文件重试一次（之后失败的不再每次重试）
        retry_errors = self.db.get_meta("extract_version") != str(extractors.VERSION)
        self.on_progress("正在扫描文件夹…", 0, 0)
        content_todo, seen = [], set()
        n_scanned, last = 0, time.time()
        for root in roots:
            for p, is_dir, st in self._walk(root, f):
                seen.add(p)
                n_scanned += 1
                old = known.get(p)
                size = None if is_dir else st.st_size
                readable = not is_dir and f.read_content(p)
                if not force and old and old[1] == size and abs((old[2] or 0) - st.st_mtime) < 1:
                    # 文件没变，但以前只索引了名称（当时这种类型不读内容）或读取失败、现在可以读了 → 重读
                    # 反过来：这种类型现在设为只索引名称，但以前读过内容 → 去掉内容，省空间
                    drop = not is_dir and not readable and old[3] in ("text", "ocr", "mixed")
                    # 读取程序升级、这类文件的读法改进了（如旧版 doc）→ 重读一次
                    upgraded = retry_errors and old[3] != "name" and (
                        os.path.splitext(p)[1].lower() in extractors.REREAD_ON_UPGRADE or "旧版 doc" in (old[4] or ""))
                    if not drop and not (readable and ((old[3] == "error" and retry_errors) or upgraded
                                                       or (old[3] == "name" and not old[4]))):
                        stats["unchanged"] += 1
                        continue
                if not readable:
                    self._index_name(p, st, is_dir, old)   # 只索引名称：很快，直接写入
                    stats["updated" if old else "new"] += 1
                else:
                    content_todo.append((p, st, old))
                if time.time() - last > 0.5:
                    self.db.commit()
                    self.on_progress("正在扫描文件夹… 已发现 %d 个" % n_scanned, 0, 0)
                    last = time.time()
            if self._stop.is_set():
                break
        self.db.commit()

        # 已删除的文件、已移出索引范围或被设置排除的 → 从索引移除；
        # 暂时连不上的文件夹（U 盘拔出、网络盘断开）里的记录保留。
        if not self._stop.is_set():
            configured = [_norm(r) + os.sep for r in s.get("roots", [])]
            available = [_norm(r) + os.sep for r in roots]
            gone = []
            for p, (fid, *_rest) in known.items():
                np_ = os.path.normcase(p)
                if not any(np_.startswith(c) for c in configured):
                    gone.append(fid)
                elif any(np_.startswith(a) for a in available) and p not in seen:
                    gone.append(fid)
            if gone:
                self.db.remove_ids(gone)
                stats["removed"] = len(gone)

        # 读取内容：先普通文档（快），后图片 / PDF（需要 OCR，慢）
        content_todo.sort(key=lambda t: os.path.splitext(t[0])[1].lower() in
                          (extractors.IMAGE_EXT | extractors.PDF_EXT))
        self._read_all(content_todo, f, stats)
        self.db.commit()
        stats["stopped"] = self._stop.is_set()
        if not stats["stopped"]:
            self.db.set_meta("extract_version", extractors.VERSION)
            self._tidy()
        return stats

    def _tidy(self):
        """更新完成后：把临时日志并回索引；删掉的记录多时回收空间。"""
        try:
            self.db.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            info = self.db.size_info()
            if info["free"] > max(8 << 20, info["bytes"] // 4):
                self.on_progress("正在压缩整理索引…", 0, 0)
                self.db.compact()
        except Exception:
            pass        # 别的连接正在读：下次再整理

    def _read_all(self, todo, f, stats):
        """多个线程同时读取 / 识别文件内容，主线程按完成顺序写入索引，并估算剩余时间。"""
        total = len(todo)
        if not total:
            return
        workers = worker_count(self.settings)
        cpus = os.cpu_count() or 4
        extractors.OCR_THREADS = max(1, cpus // workers) if workers > 1 else 0
        t0 = last_commit = time.time()
        done = 0
        it = iter(todo)
        with ThreadPoolExecutor(workers, thread_name_prefix="wensuo-read") as ex:
            running = {}

            def submit_next():
                item = next(it, None)
                if item is not None and not self._stop.is_set():
                    running[ex.submit(self._extract, item[0], item[1], f)] = item
            for _ in range(workers * 2):           # 少量排队，保证线程一直有活干
                submit_next()
            while running:
                finished, _ = wait(running, timeout=1, return_when=FIRST_COMPLETED)
                for fut in finished:
                    p, st, old = running.pop(fut)
                    self._store(p, st, old, fut.result(), stats)
                    stats["updated" if old else "new"] += 1
                    done += 1
                    submit_next()
                    self.on_progress("正在读取内容：" + os.path.basename(p) + _eta(done, total, t0), done, total)
                if time.time() - last_commit > 2:
                    self.db.commit()
                    last_commit = time.time()
                if self._stop.is_set():
                    for fut in list(running):
                        if fut.cancel():
                            running.pop(fut)
        extractors.OCR_THREADS = 0

    # ---------- 实时监控：只处理变化的路径 ----------
    def _allowed(self, path, f):
        """路径是否在索引范围内（属于某个根目录，且自身和上级文件夹都没有被排除 / 隐藏）。"""
        np_ = _norm(path)
        for r in self.settings.get("roots", []):
            nr = _norm(r)
            if np_ == nr:
                return False
            if np_.startswith(nr + os.sep):
                rel = os.path.normpath(path)[len(os.path.normpath(r)):].strip("\\/")
                cur = os.path.normpath(r)
                parts = rel.split(os.sep)
                for part in parts[:-1]:
                    cur = os.path.join(cur, part)
                    try:
                        st = os.stat(cur, follow_symlinks=False)
                    except OSError:
                        st = None
                    if f.skip_dir(part, cur, st):
                        return False
                return True
        return False

    def process_paths(self, paths):
        """新建 / 修改 / 删除 / 改名的路径 → 更新对应记录。返回统计。"""
        stats = {"new": 0, "updated": 0, "removed": 0, "errors": 0, "unchanged": 0}
        with INDEX_LOCK:
            f = self.filters()
            for p in dict.fromkeys(os.path.normpath(x) for x in paths):
                if not self._allowed(p, f):
                    continue
                try:
                    st = os.stat(p, follow_symlinks=False)
                except OSError:
                    st = None
                name = os.path.basename(p)
                is_dir = st is not None and os.path.isdir(p) and not os.path.islink(p)
                skip = st is None or os.path.islink(p) or \
                    (f.skip_dir(name, p, st) if is_dir else f.skip_file(name, st))
                if skip:
                    n = self.db.remove_path(p)        # 删除、移走或变成隐藏：连同下级一起移除
                    stats["removed"] += n
                    continue
                old = self.db.get_by_path(p)
                items = [(p, is_dir, st)]
                if is_dir:
                    items += list(self._walk(p, f))   # 新移入的文件夹：里面的文件也要索引
                for q, qdir, qst in items:
                    o = old if q == p else self.db.get_by_path(q)
                    size = None if qdir else qst.st_size
                    if o and o[1] == size and abs((o[2] or 0) - qst.st_mtime) < 1:
                        stats["unchanged"] += 1
                        continue
                    if qdir or not f.read_content(q):
                        if qdir and not f.index_names:
                            continue
                        self._index_name(q, qst, qdir, o)
                    else:
                        self._index_content(q, qst, o, f, stats)
                    stats["updated" if o else "new"] += 1
            self.db.commit()
        return stats


def worker_count(settings):
    """同时读取 / 识别的文件数。默认按 CPU 核心数：8 核 → 4 个，4 核 → 2 个；设置里可改。"""
    n = int(settings.get("read_workers", 0) or 0)
    if n <= 0:
        n = max(1, min(4, (os.cpu_count() or 2) // 2))
    return n


def _eta(done, total, t0):
    """“· 预计还需 3 分钟”（处理了一些文件后才估算）。"""
    left = total - done
    el = time.time() - t0
    if done < 5 or el < 5 or left <= 0:
        return ""
    sec = el / done * left
    if sec < 60:
        return " · 预计还需不到 1 分钟"
    if sec < 3600:
        return " · 预计还需约 %d 分钟" % round(sec / 60)
    return " · 预计还需约 %.1f 小时" % (sec / 3600)


def default_excludes():
    base = ["$RECYCLE.BIN", "System Volume Information", ".git", "node_modules", "__pycache__",
            ".venv", "venv"]
    if sys.platform == "win32":
        base += ["AppData", "Windows", "Program Files", "Program Files (x86)", "ProgramData"]
    elif sys.platform == "darwin":
        base += ["Library", ".Trash", "Applications"]
    return base
