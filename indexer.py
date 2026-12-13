"""扫描文件夹并建立 / 增量更新索引。只读取，从不移动、改名或修改原始文件。

和 Everything 一样，所有文件和文件夹都会按名称建立索引；
支持的格式（文档、表格、PDF、图片等）还会读取 / 识别内容。
"""
import os
import shutil
import sqlite3
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import components
import extractors
import readproc
import logging
from db import unzip_text

_log = logging.getLogger("miwen")
_log.addHandler(logging.NullHandler())   # 没开日志（命令行、测试）时不往屏幕上打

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
    def __init__(self, db, settings, on_progress=None, extra_skip=(), isolate=False):
        self.isolate = isolate and readproc.available()   # 在子进程里读文件（界面用）；测试和脚本默认直接读
        self._pool = None
        self.db = db
        self.settings = settings
        self.on_progress = on_progress or (lambda msg, done, total: None)
        self.extra_skip = tuple(extra_skip)
        self._stop = threading.Event()
        self._ilock = threading.Lock()
        self._current = {}                      # 正在读取的文件 → 开始时间（多个线程同时读）
        self._recent = []                       # 最近读完的文件（新的在前）
        self._errors = []                       # 本次读取失败的文件
        self._t0 = time.time()
        self._phase = "scan"
        self._phase_t0 = self._t0
        self._counts = {"scanned": 0, "done": 0, "total": 0, "root": ""}
        self._run_cache, self._dup_src = {}, {}
        self.stats = {"new": 0, "updated": 0, "removed": 0, "errors": 0, "unchanged": 0,
                      "name_only": 0, "text": 0, "ocr": 0, "ocr_skipped": 0, "ocr_reused": 0, "chars": 0}

    def stop(self):
        self._stop.set()

    def _set_phase(self, phase):
        self._phase, self._phase_t0 = phase, time.time()

    def info(self):
        """给界面的详细进度：阶段、数量、正在读取的文件、最近读完的文件、出错的文件、预计剩余时间。"""
        now = time.time()
        with self._ilock:
            cur = sorted(self._current.items(), key=lambda kv: kv[1])
            recent = list(self._recent)
            errors = list(self._errors)
        c = self._counts
        rate = eta = None
        if self._phase == "read" and c["done"]:
            el = now - self._phase_t0
            rate = c["done"] / el if el > 0 else None
            if rate and c["done"] >= 5 and el >= 5:
                eta = (c["total"] - c["done"]) / rate
        return {
            "phase": self._phase, "elapsed": round(now - self._t0, 1),
            "scanned": c["scanned"], "done": c["done"], "total": c["total"], "root": c["root"],
            "rate": round(rate, 2) if rate else None, "eta": round(eta) if eta is not None else None,
            "stats": dict(self.stats), "stopping": self._stop.is_set(),
            "current": [{"path": p, "name": os.path.basename(p), "secs": round(now - t, 1),
                         "ocr": os.path.splitext(p)[1].lower() in extractors.IMAGE_EXT
                         and extractors._skip_ocr(p, self.settings) is None}
                        for p, t in cur],
            "recent": recent, "errors": errors,
            "speed": {"level": self.settings.get("cpu_level", "balanced"),
                      "now": SPEED.current_level(self.settings) or self.settings.get("cpu_level", "balanced"),
                      "engine": extractors.ocr_engine_name()},
        }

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
    def _extract_paced(self, p, st, f):
        """先看 CPU 用量是否超过设置的上限（超了就等一等），再读一个文件。"""
        gov = getattr(self, "gov", None)
        if gov is not None:
            gov.wait()
        return self._extract(p, st, f)

    def _extract(self, p, st, f):
        """读取一个文件的内容（可在多个线程里同时进行，不碰数据库）。返回 Result 或异常。"""
        s = self.settings
        if f.no_ocr(p):
            s = dict(s, ocr_enabled=False)
        with self._ilock:
            self._current[p] = time.time()
        try:
            if st.st_size > float(s.get("max_file_mb", 200)) * 1024 * 1024:
                return extractors.Result("", "name", note="文件过大，只索引文件名")
            h = self._ocr_key(p, st, s)
            if h:
                hit = self._reuse(p, st, h)
                if hit is not None:
                    return hit
            res = self._read_file(p, s)
            if h and len(self._run_cache) < 5000 and res.method in ("ocr", "mixed"):
                with self._ilock:
                    self._run_cache[h] = res
            return res
        except Exception as e:  # 单个文件出错不影响整体
            return e

    def _read_file(self, p, s):
        pool = self._pool
        if pool is None or pool.broken:
            return extractors.extract(p, s)
        gov = getattr(self, "gov", None)
        light = {k: v for k, v in s.items() if not k.startswith(("ai_", "agent_"))}     # 密钥不用传过去
        try:
            return pool.read(p, light, self.settings.get("ocr_engine", "auto"), extractors.OCR_THREADS,
                             gov.wait if gov else (lambda: None), self._stop, gov.add if gov else (lambda x: None))
        except readproc.StartError as e:
            pool.broken = str(e) or "启动失败"
            _log.warning("读取子进程启动失败，改为在主程序里读取：%s", e)
            return extractors.extract(p, s)

    REUSED = "内容和另一个已识别的文件完全相同，沿用识别结果"

    def _ocr_key(self, p, st, s):
        """要做 OCR 的图片 / PDF → 文件内容的指纹（用来认出内容完全相同的副本）；不需要 OCR 的返回 None。"""
        ext = os.path.splitext(p)[1].lower()
        if not s.get("ocr_enabled", True) or ext not in (extractors.IMAGE_EXT | extractors.PDF_EXT):
            return None
        if ext in extractors.IMAGE_EXT and (st.st_size < int(s.get("min_image_bytes", 15_000))
                                            or extractors._skip_ocr(p, s) is not None):
            return None
        return _file_hash(p)

    def _reuse(self, p, st, h):
        """同一轮里已经识别过、或者索引里已有内容完全相同的文件 → 直接沿用它的识别结果。"""
        with self._ilock:
            res = self._run_cache.get(h)
        if res is None:
            for cp, text, method, conf, note in self._dup_src.get(st.st_size, ()):
                if cp == p or not os.path.exists(cp):
                    continue
                try:
                    if _file_hash(cp) == h:
                        res = extractors.Result(unzip_text(text) or "", method, conf, note)
                        break
                except OSError:
                    continue
        if res is None:
            return None
        note = res.note or ""
        return extractors.Result(res.text, res.method, res.conf,
                                 (note + "；" if note else "") + self.REUSED)

    METHOD_NAMES = {"text": "读取文字", "ocr": "OCR 识别", "mixed": "文字 + OCR", "name": "只索引名称", "error": "读取失败"}

    def _note_done(self, p, res, t_start):
        """记录一个文件读完（给进度窗口看）。"""
        if isinstance(res, Exception):
            method, n, note = "error", 0, str(res)[:120] or type(res).__name__
        else:
            method, n, note = res.method, len(res.text or ""), res.note or ""
        how = self.METHOD_NAMES.get(method, method)
        if extractors.SKIP_NOTE in note:
            how = "跳过 OCR（名称已说明内容）"
        elif extractors.NEED_NOTE in note:
            how = "未做 OCR（组件还没下载）"
        elif self.REUSED in note:
            how = "沿用相同文件的识别结果"
        item = {"name": os.path.basename(p), "path": p, "method": method,
                "how": how, "chars": n, "note": note,
                "secs": round(time.time() - t_start, 1) if t_start else None, "time": time.strftime("%H:%M:%S")}
        st = self.stats
        if method in ("ocr", "mixed"):
            st["ocr"] += 1
        elif method == "text":
            st["text"] += 1
        if note and extractors.SKIP_NOTE in note or "未做 OCR" in note:
            st["ocr_skipped"] += 1
        elif self.REUSED in note:
            st["ocr_reused"] += 1
        st["chars"] += n
        with self._ilock:
            self._current.pop(p, None)
            self._recent.insert(0, item)
            del self._recent[30:]
            if method == "error":
                self._errors.insert(0, item)
                del self._errors[50:]

    def _store(self, p, st, old, res, stats):
        """把读取结果写进索引。单个文件写不进去只记为失败；磁盘满、索引损坏才中断。"""
        try:
            self._store_one(p, st, old, res, stats)
        except (sqlite3.OperationalError, MemoryError):
            raise
        except sqlite3.DatabaseError as e:
            if type(e) is sqlite3.DatabaseError:        # 索引文件损坏
                raise
            self._store_failed(p, st, old, e, stats)
        except Exception as e:
            self._store_failed(p, st, old, e, stats)

    def _store_failed(self, p, st, old, e, stats):
        try:
            self._store_one(p, st, old, RuntimeError("内容无法写入索引（%s）" % type(e).__name__), stats)
        except Exception as e2:
            stats["errors"] += 1
            _log.warning("无法写入索引 %r：%s", p, e2)

    def _store_one(self, p, st, old, res, stats):
        kind = extractors.kind_of(os.path.splitext(p)[1].lower())
        fid = old[0] if old else None
        if isinstance(res, Exception):
            stats["errors"] += 1
            msg = str(res)[:200] or type(res).__name__
            _log.warning("读取失败 %s：%s", p, msg)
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
            level = self.settings.get("cpu_level", "balanced")
            self.gov = CpuGovernor(lambda: target_cores(self.settings), self._stop)
            set_low_priority(level != "fast", level)
            win_low = level != "fast" and _win_process_priority(True)
            extractors.OCR_HOOK = self.gov.wait
            extractors.OCR_ENGINE = self.settings.get("ocr_engine", "auto")
            t0 = time.time()
            try:
                return self._run(force)
            finally:
                extractors.OCR_HOOK = None
                if win_low:
                    _win_process_priority(False)
                _log.info("索引%s：用时 %.0f 秒，CPU 档位 %s，限速等待 %.0f 秒，识别方式 %s %s，%s", "（全部重读）" if force else "",
                          time.time() - t0, level, self.gov.waited, extractors.ocr_engine_name(), dict(extractors.STATS),
                          dict(self.stats))

    def _run(self, force):
        self._stop.clear()
        s = self.settings
        f = self.filters()
        stats = self.stats
        self._set_phase("scan")
        roots = [os.path.normpath(r) for r in s.get("roots", []) if os.path.isdir(r)]
        known = self.db.state_map()
        # 读取程序升级过 → 以前读取失败的文件重试一次（之后失败的不再每次重试）
        old_ver = int(self.db.get_meta("extract_version") or 0)
        retry_errors = old_ver != extractors.VERSION
        cut_before = self.db.maybe_cut(200_000) if retry_errors and 0 < old_ver < 4 else set()   # 以前每个文件只留前 20 万字
        redone = set()                           # 升级后的重读中途停下过：已经重读的不再来一遍
        if retry_errors:
            key = "upgrade_%d" % extractors.VERSION
            since = self.db.get_meta(key)
            if since:
                redone = self.db.indexed_since(float(since))
            else:
                self.db.set_meta(key, time.time())
        if self.db.get_meta("norm") != "1":
            self.db.normalize_index(lambda d, t: self.on_progress("正在升级搜索索引（支持全角、繁体等写法）…", d, t),
                                    self._stop.is_set, self.gov.wait)
        self.on_progress("正在扫描文件夹…", 0, 0)
        content_todo, seen = [], set()
        n_scanned, last = 0, time.time()
        for root in roots:
            self._counts["root"] = root
            for p, is_dir, st in self._walk(root, f):
                if not storable(p):              # 文件名里有损坏的字符，数据库存不了：跳过，不影响其他文件
                    _log.warning("文件名含损坏字符，已跳过：%r", p)
                    stats["errors"] += 1
                    continue
                seen.add(p)
                n_scanned += 1
                if n_scanned % 200 == 0:
                    self.db.commit()             # 等待之前先提交，不占着写锁
                    self.gov.wait()
                self._counts["scanned"] = n_scanned
                old = known.get(p)
                size = None if is_dir else st.st_size
                readable = not is_dir and f.read_content(p)
                if not force and old and old[1] == size and abs((old[2] or 0) - st.st_mtime) < 0.001:   # 以前容差 1 秒：1 秒内再次保存、大小不变的修改会漏掉
                    # 文件没变，但以前只索引了名称（当时这种类型不读内容）或读取失败、现在可以读了 → 重读
                    # 反过来：这种类型现在设为只索引名称，但以前读过内容 → 去掉内容，省空间
                    drop = not is_dir and not readable and old[3] in ("text", "ocr", "mixed")
                    # 读取程序升级、这类文件的读法改进了（如旧版 doc）→ 重读一次
                    upgraded = retry_errors and old[0] not in redone and old[3] != "name" and (
                        old[0] in cut_before or extractors.reread_on_upgrade(os.path.splitext(p)[1].lower(), old[3], old[4], old_ver, s))
                    # 以前因“名称已说明内容”跳过了 OCR，现在改成全部识别 → 重读
                    want_ocr = (s.get("ocr_mode", "smart") == "all" and s.get("ocr_enabled", True)
                                and (extractors.SKIP_NOTE in (old[4] or "") or extractors.IMG_NOTE in (old[4] or "")))
                    # 以前缺文字识别组件，现在下载好了 → 补做
                    if extractors.NEED_NOTE in (old[4] or "") and s.get("ocr_enabled", True) and components.ready():
                        want_ocr = True
                    if not drop and not (readable and ((old[3] == "error" and retry_errors and old[0] not in redone) or upgraded
                                                       or (old[3] == "name" and not old[4]) or want_ocr)):
                        stats["unchanged"] += 1
                        continue
                if not readable:
                    self._index_name(p, st, is_dir, old)   # 只索引名称：很快，直接写入
                    stats["updated" if old else "new"] += 1
                    if not is_dir:
                        stats["name_only"] += 1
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
        self._counts["total"] = len(content_todo)
        self._set_phase("read")
        if self.isolate and content_todo:
            self._pool = readproc.Pool(s.get("cpu_level", "balanced"))
        try:
            self._read_all(content_todo, f, stats)
        finally:
            if self._pool is not None:
                self._pool.close()
                self._pool = None
        self.db.commit()
        stats["stopped"] = self._stop.is_set()
        if not stats["stopped"]:
            self.db.set_meta("extract_version", extractors.VERSION)
            self.db.set_meta("upgrade_%d" % extractors.VERSION, "")     # 升级重读做完了
            self._tidy()
        return stats

    def _tidy(self):
        """更新完成后：把临时日志并回索引；删掉的记录多时回收空间。"""
        try:
            self.db.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            info = self.db.size_info()
            # 大索引整理一次要很久、还要双倍空间，不自动做（设置里可以手动整理）；空出来的地方会自动重复使用
            if info["bytes"] < 1 << 30 and info["free"] > max(8 << 20, info["bytes"] // 4):
                self._set_phase("tidy")
                self.on_progress("正在压缩整理索引…", 0, 0)
                self.db.compact()
        except Exception:
            pass        # 别的连接正在读：下次再整理

    def _read_all(self, todo, f, stats):
        """多个线程同时读取 / 识别文件内容，主线程按完成顺序写入索引，并估算剩余时间。"""
        total = len(todo)
        if not total:
            return
        self._run_cache, self._dup_src = {}, {}
        sizes = {st.st_size for p, st, _o in todo
                 if os.path.splitext(p)[1].lower() in (extractors.IMAGE_EXT | extractors.PDF_EXT)}
        if sizes and self.db is not None:
            try:
                rows = [r for r in self.db.conn.execute(
                    "SELECT id, path, size FROM files WHERE method IN ('ocr','mixed')") if r[2] in sizes]
                for r in rows[:5000]:
                    full = self.db.conn.execute("SELECT path, CAST(content AS BLOB), method, ocr_conf, note FROM files WHERE id=?",
                                                (r[0],)).fetchone()
                    self._dup_src.setdefault(r[2], []).append(tuple(full))
            except Exception:
                self._dup_src = {}
        workers, threads, _target = cpu_plan(self.settings)
        extractors.OCR_THREADS = threads
        level = self.settings.get("cpu_level", "balanced")
        t0 = last_commit = time.time()
        done = 0
        it = iter(todo)
        with ThreadPoolExecutor(workers, thread_name_prefix="miwen-read",
                                initializer=set_low_priority, initargs=(level != "fast", level)) as ex:
            running = {}

            def submit_next():
                item = next(it, None)
                if item is not None and not self._stop.is_set():
                    running[ex.submit(self._extract_paced, item[0], item[1], f)] = item
            for _ in range(workers * 2):           # 少量排队，保证线程一直有活干
                submit_next()
            try:
                while running:
                    finished, _ = wait(running, timeout=1, return_when=FIRST_COMPLETED)
                    for fut in finished:
                        p, st, old = running.pop(fut)
                        res = fut.result()
                        if isinstance(res, readproc.Stopped):      # 点了停止，没读完：下次再读
                            continue
                        with self._ilock:
                            t_start = self._current.get(p)
                        self._note_done(p, res, t_start)
                        self._store(p, st, old, res, stats)
                        if time.time() - last_commit > 1:
                            self.db.commit()            # 等待之前先提交，不占着写锁
                            last_commit = time.time()
                            self._check_disk()
                        self.gov.wait()                 # 写入索引（分词）也算在限额里
                        stats["updated" if old else "new"] += 1
                        done += 1
                        self._counts["done"] = done
                        submit_next()
                        self.on_progress("正在读取内容：" + os.path.basename(p) + _eta(done, total, t0), done, total)
                    if time.time() - last_commit > 2:
                        self.db.commit()
                        last_commit = time.time()
                    if self._stop.is_set():
                        for fut in list(running):
                            if fut.cancel():
                                running.pop(fut)
                        with self._ilock:
                            self._current = {p: t for p, t in self._current.items()
                                             if any(it[0] == p for it in running.values())}
            except BaseException:
                self._stop.set()                # 出错中断：让还在读的线程尽快结束
                raise
        extractors.OCR_THREADS = 0

    MIN_FREE = 300 << 20

    def _check_disk(self):
        """索引所在的磁盘快满了就停下来，不要把用户的磁盘写爆。"""
        try:
            free = shutil.disk_usage(os.path.dirname(os.path.abspath(self.db.path))).free
        except OSError:
            return
        if free < self.MIN_FREE:
            raise RuntimeError("disk is full")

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
        stats = {"new": 0, "updated": 0, "removed": 0, "errors": 0, "unchanged": 0,
                      "name_only": 0, "text": 0, "ocr": 0, "ocr_skipped": 0, "ocr_reused": 0, "chars": 0}
        if self.isolate:
            self._pool = readproc.Pool(self.settings.get("cpu_level", "balanced"))
        try:
            return self._process_paths(paths, stats)
        finally:
            if self._pool is not None:
                self._pool.close()
                self._pool = None

    def _process_paths(self, paths, stats):
        with INDEX_LOCK:
            f = self.filters()
            for p in dict.fromkeys(os.path.normpath(x) for x in paths):
                if not storable(p) or not self._allowed(p, f):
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
                    if not storable(q):
                        continue
                    o = old if q == p else self.db.get_by_path(q)
                    size = None if qdir else qst.st_size
                    if o and o[1] == size and abs((o[2] or 0) - qst.st_mtime) < 0.001:
                        stats["unchanged"] += 1
                        continue
                    if qdir or not f.read_content(q):
                        if qdir and not f.index_names:
                            continue
                        self._index_name(q, qst, qdir, o)
                    else:
                        self._index_content(q, qst, o, f, stats)
                    stats["updated" if o else "new"] += 1
                    self.db.commit()             # 一个一个提交：移入大文件夹时不长时间占着写锁
            self.db.commit()
        return stats


CPU_LEVELS = {
    # 名称：(最多开几个线程, 整个觅文平均最多占用整台电脑 CPU 的比例；None = 不限)
    "light": (lambda c: 1, 0.08),                             # 省力：约 8%
    "balanced": (lambda c: max(1, min(4, c // 4)), 0.20),      # 均衡：约 20%
    "fast": (lambda c: max(1, c - 1), None),                  # 全速：留 1 个核心给别的程序
}


def cpu_plan(settings):
    """按“CPU 占用”设置算出：同时读几个文件、每个 OCR 用几个线程、平均最多占几个核心。"""
    cpus = os.cpu_count() or 4
    threads_fn, share = CPU_LEVELS.get(settings.get("cpu_level", "balanced"), CPU_LEVELS["balanced"])
    budget = threads_fn(cpus)
    n = int(settings.get("read_workers", 0) or 0)
    workers = n if n > 0 else budget
    threads = max(1, budget // workers)
    target = None if share is None else max(0.25, cpus * share)
    return workers, threads, target


def target_cores(settings):
    """现在允许平均占用几个核心（None = 不限）。智能调速会在你用电脑时临时降到“省力”。"""
    level = settings.get("cpu_level", "balanced")
    override = SPEED.current_level(settings)
    if override:
        level = override
    return cpu_plan(dict(settings, cpu_level=level))[2]


class CpuGovernor:
    """CPU 限速器：统计整个觅文进程用掉的 CPU 时间，超过“平均 N 个核心”就让调用的线程等一等。
    不管是读文件、OCR、写索引还是扫描文件夹，都算在里面，所以上限是硬的。"""

    WINDOW = 3.0

    def __init__(self, target_fn, stop=None):
        self.target_fn = target_fn
        self.stop = stop
        self.lock = threading.Lock()
        self.t0, self.c0 = time.monotonic(), time.process_time()
        self.waited = 0.0
        self.extra = 0.0                     # 读取子进程用掉的 CPU（秒）

    def add(self, secs):
        with self.lock:
            self.extra += secs

    def wait(self):
        for _ in range(20):                  # 最多等约 20 秒，然后先干一点再说
            target = self.target_fn()
            if not target:
                return
            with self.lock:
                now, cpu = time.monotonic(), time.process_time() + self.extra
                wall, used = now - self.t0, cpu - self.c0
                need = used / target - wall  # 还得歇多久，平均值才会降到上限以内
                if need <= 0 and wall > self.WINDOW:
                    # 窗口往前滑：保留一半历史，避免忽快忽慢
                    self.t0, self.c0 = now - wall / 2, cpu - used / 2
            if need <= 0.02:
                return
            t = min(need, 1.0)
            self.waited += t
            if self.stop is not None:
                if self.stop.wait(t):
                    return
            else:
                time.sleep(t)


class SmartSpeed:
    """智能调速：你正在用电脑（最近 2 分钟有键盘鼠标操作）或笔记本在用电池时，临时按“省力”跑。"""

    IDLE_SECS = 120

    def __init__(self):
        self._cache = (0.0, None)

    def current_level(self, settings):
        if not settings.get("smart_speed", True) or settings.get("cpu_level") == "light":
            return None
        now = time.monotonic()
        if now - self._cache[0] < 5:
            return self._cache[1]
        level = None
        try:
            if on_battery() or idle_seconds() < self.IDLE_SECS:
                level = "light"
        except Exception:
            level = None
        self._cache = (now, level)
        return level


def idle_seconds():
    """距离上次键盘 / 鼠标操作过了几秒；拿不到时返回很大的数（按“没人在用”处理）。"""
    if sys.platform.startswith("win"):
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        li = LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(li)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0
        return 1e9
    if sys.platform == "darwin":
        import Quartz
        return float(Quartz.CGEventSourceSecondsSinceLastEventType(
            Quartz.kCGEventSourceStateCombinedSessionState, Quartz.kCGAnyInputEventType))
    return 1e9


def on_battery():
    """笔记本是否正在用电池（台式机、拿不到时返回 False）。"""
    if sys.platform.startswith("win"):
        import ctypes

        class SPS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                        ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        s = SPS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return s.ACLineStatus == 0 and s.BatteryFlag != -128 and (s.BatteryFlag & 128) == 0
        return False
    if sys.platform == "darwin":
        import subprocess
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
        return "Battery Power" in out
    return False


SPEED = SmartSpeed()


def storable(path):
    try:
        path.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def worker_count(settings):
    """同时读取 / 识别的文件数（见 cpu_plan）。"""
    return cpu_plan(settings)[0]


def _file_hash(path):
    import hashlib
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _win_process_priority(low):
    """Windows：建索引期间整个觅文“低于正常”优先级（OCR 引擎自己开的线程也包括在内），结束后恢复。"""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        k = ctypes.windll.kernel32
        return bool(k.SetPriorityClass(k.GetCurrentProcess(), 0x00004000 if low else 0x00000020))
    except Exception:
        return False


def set_low_priority(on, level="balanced"):
    """把当前线程（建索引的线程）设为“后台”：电脑忙的时候先让给你正在用的程序。
    只影响建索引的线程，界面和搜索照常是正常优先级。
    Windows：低于正常优先级；Mac：后台服务等级，Apple 芯片上主要用能效核心。"""
    if not on:
        return
    try:
        if sys.platform.startswith("win"):
            import ctypes
            k = ctypes.windll.kernel32
            k.GetCurrentThread.restype = ctypes.c_void_p
            # “低于正常”，不用“后台模式”：那种模式下电脑一忙，建索引的线程几乎排不上队，
            # 而它手里可能正拿着界面也要用的锁，结果界面跟着一起卡住
            k.SetThreadPriority(ctypes.c_void_p(k.GetCurrentThread()), -1)
        elif sys.platform == "darwin":
            import ctypes
            libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            # UTILITY：比你正在用的程序优先级低。不用更低的 BACKGROUND：那样系统文字识别会被压得极慢
            # （实测 40 张图从 8 秒变成 60 秒），CPU 用量已经由限速器控制了
            libc.pthread_set_qos_class_self_np(0x11, 0)
        else:
            os.setpriority(os.PRIO_PROCESS, 0, max(os.getpriority(os.PRIO_PROCESS, 0), 10))
    except Exception:
        pass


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
