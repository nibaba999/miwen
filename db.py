"""索引数据库（SQLite）。只保存文件路径和识别出的文字，绝不改动原始文件。

存储方式（为几十万、上百万个文件设计，尽量省空间）：
- files.content：识别出的文字，zlib 压缩后只存这一份（读取时自动解压）；
- files_fts（trigram，不存原文）：文件名、别名、备注、AI 整理结果，任意片段都能命中（3 个字及以上）；
- files_cjk（汉字逐字切分 + 英文数字按词，不存原文）：文件名和内容都在这里，
  中文任意长度用短语精确匹配；英文、数字从词的开头匹配（2024 能找到 2024年、20240915）。
"""
import os
import codecs
import json
import re
import sqlite3
import time
import zlib

import query as Q
import pinyin
import textnorm

SCHEMA_VERSION = "3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY,
    path TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    ext TEXT,
    kind TEXT,
    size INTEGER,
    mtime REAL,
    method TEXT,          -- text / ocr / mixed / name / skipped / error
    ocr_conf REAL,
    content ZTEXT,        -- 压缩保存的文字（读取时自动解压成字符串）
    note TEXT,
    needs_review INTEGER DEFAULT 0,
    ai_title TEXT, ai_type TEXT, ai_people TEXT, ai_date TEXT,
    ai_summary TEXT, ai_keywords TEXT, ai_fixes TEXT, ai_at REAL,
    alias TEXT,           -- 用户自定义“虚拟文件名”，不改动原文件名
    remark TEXT,
    indexed_at REAL
);
CREATE INDEX IF NOT EXISTS idx_files_mtime ON files(mtime);
CREATE INDEX IF NOT EXISTS idx_files_ext ON files(ext);
CREATE INDEX IF NOT EXISTS idx_files_kind ON files(kind);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""

AI_COLS = ("ai_title", "ai_type", "ai_people", "ai_date", "ai_summary",
           "ai_keywords", "ai_fixes")
NAME_LIKE_COLS = ("f.name", "f.alias", "f.remark") + tuple("f." + c for c in AI_COLS)

_CJK = "㐀-䶿一-鿿豈-﫿"
_CJK_RE = re.compile("[%s]+" % _CJK)
_ALL_CJK_RE = re.compile("^[%s]+$" % _CJK)

SORT_COLS = {"name": "f.name", "path": "f.path", "size": "f.size", "mtime": "f.mtime",
             "kind": "f.kind", "type": "COALESCE(f.ai_type, f.kind)", "status": "f.needs_review"}


def cjk_split(s):
    """汉字之间加空格。整段连续汉字一次处理，比逐字替换快约 5 倍。"""
    return _CJK_RE.sub(lambda m: " " + " ".join(m[0]) + " ", s or "")


def clean_text(s):
    """去掉无法保存的“半个字符”（损坏的文档、PDF 里偶尔会有）。以前一个这样的文件会让整轮索引中断。"""
    if not s:
        return s
    try:
        s.encode("utf-8")
        return s
    except UnicodeEncodeError:
        return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")


_TOK_RE = re.compile("[%s]|[^\\W_%s]+" % (_CJK, _CJK))


def _phrase(v):
    """把搜索词变成 files_cjk 的短语查询；最后一个是英文或数字时按词开头匹配。没有可搜的字时返回 None。"""
    toks = _TOK_RE.findall(v or "")
    if not toks:
        return None
    q = '"%s"' % " ".join(toks)
    return q if _ALL_CJK_RE.match(toks[-1]) else q + "*"


def zip_text(s):
    return zlib.compress(s.encode("utf-8"), 3) if s else None


def unzip_text(v):
    if v is None or isinstance(v, str):
        return v
    try:
        return zlib.decompress(v).decode("utf-8")
    except Exception:
        return bytes(v).decode("utf-8", "ignore")      # 旧数据（未压缩）


sqlite3.register_converter("ZTEXT", unzip_text)


PAGE_SEP = "\u2029"     # 和 extractors.PAGE_SEP 一致：PDF 的分页符


def _cut(text, k):
    """命中位置前后取一段；PDF 加上“第 N 页”。"""
    a = max(k - 30, 0)
    s = text[a:a + 110]
    if PAGE_SEP in text[:k + 1] or PAGE_SEP in s:
        page = text.count(PAGE_SEP, 0, k) + 1
        # 摘要只取命中那一页的部分
        lo = text.rfind(PAGE_SEP, 0, k) + 1
        hi = text.find(PAGE_SEP, k)
        s = text[max(a, lo):min(a + 110, hi if hi >= 0 else len(text))]
        return "〔第%d页〕%s" % (page, s)
    return s


def _find_snip(s, terms):
    for t in terms:
        k = textnorm.find(s, t)
        if k:
            return _cut(s, k[0])
    return None


def _snip(v, *terms):
    """摘要：依次找关键词，取最先命中的那个词前后一段。
    压缩的文字边解压边找第一个关键词，找到就停（大文件不必全部解压）。"""
    terms = [textnorm.norm(t).lower() for t in terms if t]
    if v is None or not terms:
        return None
    if isinstance(v, str):
        return _find_snip(v, terms)
    try:
        first = terms[0]
        dz = zlib.decompressobj()
        dec = codecs.getincrementaldecoder("utf-8")("ignore")
        text, low, step = "", "", 8192
        for i in range(0, len(v) + 1, step):
            chunk = dec.decode(dz.decompress(v[i:i + step])) if i < len(v) else dec.decode(dz.flush(), final=True)
            if not chunk:
                continue
            start = max(len(low) - len(first), 0)
            text += chunk
            low += textnorm.norm(chunk).lower()
            k = low.find(first, start)
            if k >= 0:
                if k + 110 > len(text) and i + step < len(v):
                    text += dec.decode(dz.decompress(v[i + step:i + 2 * step]))
                return _cut(text, k)
        return _find_snip(text, terms)
    except Exception:
        return _find_snip(unzip_text(v) or "", terms)


def _like_escape(s):
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class DB:
    @classmethod
    def reader(cls, path):
        """只用来搜索的连接：不建表、不写入，正在建索引时也不用等。"""
        db = cls.__new__(cls)
        db.path, db.migrated, db.has_fts = path, False, True
        db.conn = sqlite3.connect(path, timeout=30, check_same_thread=False, detect_types=sqlite3.PARSE_DECLTYPES)
        db.conn.row_factory = sqlite3.Row
        db.conn.execute("PRAGMA cache_size=-32768")      # 只读搜索连接：上限 32 MB，空闲时会 shrink_memory 释放
        db.conn.execute("PRAGMA query_only=1")
        db.conn.create_function("unz", 1, unzip_text, deterministic=True)
        db.conn.create_function("snip", 5, _snip, deterministic=True)
        return db

    def __init__(self, path):
        self.path = path
        self.conn = sqlite3.connect(path, timeout=30, check_same_thread=False,
                                    detect_types=sqlite3.PARSE_DECLTYPES)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA cache_size=-16384")    # 写入连接：上限 16 MB（原来每个连接 64 MB，多个连接闲置时占很多内存）
        self.conn.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
        self.conn.create_function("unz", 1, unzip_text, deterministic=True)
        self.conn.create_function("snip", 5, _snip, deterministic=True)
        self.migrated = False
        r = self.conn.execute("SELECT v FROM meta WHERE k='schema'").fetchone()
        old = r[0] if r else None
        if old == "2":
            self._from_v2()                      # 上一版的索引：原地转换，保留 AI 结果、别名、备注
        elif old != SCHEMA_VERSION:
            for t in ("files", "files_fts", "files_cjk"):
                self.conn.execute("DROP TABLE IF EXISTS %s" % t)
        self.conn.executescript(SCHEMA)
        self._create_fts()
        self.conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('schema', ?)", (SCHEMA_VERSION,))
        self._init_pinyin()
        if not self.conn.execute("SELECT 1 FROM files LIMIT 1").fetchone():
            self.conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('norm', '1')")     # 新索引：一开始就是统一写法
        self.conn.commit()
        if old == "2":
            self.rebuild_fts()
            self.conn.execute("VACUUM")          # 把省下的空间还给磁盘

    def _init_pinyin(self):
        """文件名的拼音（全拼 + 首字母），给拼音搜索用。旧索引第一次打开时补上（几万个文件约 1 秒）。"""
        c = self.conn
        c.execute("CREATE TABLE IF NOT EXISTS name_py (id INTEGER PRIMARY KEY, py TEXT NOT NULL)")
        r = c.execute("SELECT v FROM meta WHERE k='pinyin'").fetchone()
        if r and r[0] == "1":
            return
        c.execute("DELETE FROM name_py")
        rows = []
        for fid, name in c.execute("SELECT id, name FROM files"):
            py = pinyin.of_name(name or "")
            if py:
                rows.append((fid, py))
        c.executemany("INSERT INTO name_py(id, py) VALUES (?,?)", rows)
        c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('pinyin', '1')")

    def _set_pinyin(self, fid, name):
        self.conn.execute("DELETE FROM name_py WHERE id=?", (fid,))
        py = pinyin.of_name(name or "") if name is not None else ""
        if py:
            self.conn.execute("INSERT INTO name_py(id, py) VALUES (?,?)", (fid, py))

    def _create_fts(self):
        self.has_fts = True
        c = self.conn
        for opts in (", content='', contentless_delete=1", ""):   # 不存原文（SQLite 3.43+）；更旧的版本存原文
            try:
                c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5("
                          "name, meta, tokenize='trigram'%s)" % opts)
                c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS files_cjk USING fts5("
                          "name, meta, content, tokenize='unicode61'%s)" % opts)
                return
            except sqlite3.OperationalError:
                c.execute("DROP TABLE IF EXISTS files_fts")
                c.execute("DROP TABLE IF EXISTS files_cjk")
        self.has_fts = False  # 没有 FTS5 的 SQLite：退回逐条比对（慢，但可用）

    def _from_v2(self):
        """上一版：文字明文存 3 份。转成压缩存 1 份，全文索引稍后重建。"""
        c = self.conn
        cols = [r[1] for r in c.execute("PRAGMA table_info(files)")]
        for t in ("files_fts", "files_cjk"):
            c.execute("DROP TABLE IF EXISTS %s" % t)
        for i in ("idx_files_mtime", "idx_files_ext", "idx_files_kind"):
            c.execute("DROP INDEX IF EXISTS %s" % i)
        c.execute("ALTER TABLE files RENAME TO files_v2")
        c.executescript(SCHEMA)
        new = [r[1] for r in c.execute("PRAGMA table_info(files)")]
        keep = [x for x in new if x in cols]
        c.create_function("ztext", 1, zip_text)
        sel = ", ".join("ztext(content)" if x == "content" else x for x in keep)
        c.execute("INSERT INTO files(%s) SELECT %s FROM files_v2" % (", ".join(keep), sel))
        c.execute("DROP TABLE files_v2")
        c.commit()
        self.migrated = True

    def rebuild_fts(self):
        if not self.has_fts:
            return
        c = self.conn
        c.execute("DELETE FROM files_fts")
        c.execute("DELETE FROM files_cjk")
        for (fid,) in c.execute("SELECT id FROM files").fetchall():     # 逐条读：全部读进内存会撑爆
            self._insert_fts(self.get(fid))
        c.execute("INSERT INTO files_fts(files_fts) VALUES ('optimize')")
        c.execute("INSERT INTO files_cjk(files_cjk) VALUES ('optimize')")
        c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('norm', '1')")
        c.commit()

    def normalize_index(self, progress=lambda done, total: None, stopped=lambda: False, pause=lambda: None):
        """旧索引升级：把写法不统一的文件（全角、繁体等）在搜索索引里换成统一写法。不用重读文件；中途停下，下次接着做。"""
        if self.get_meta("norm") == "1":
            return 0
        total = self.conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        at, done, changed = int(self.get_meta("norm_at") or 0), 0, 0
        while not stopped():
            ids = [r[0] for r in self.conn.execute("SELECT id FROM files WHERE id>? ORDER BY id LIMIT 200", (at,))]
            if not ids:
                self.conn.execute("DELETE FROM meta WHERE k='norm_at'")
                self.set_meta("norm", "1")
                break
            for fid in ids:
                r = self.get(fid)
                if any(textnorm.for_index(x) != x for x in (r["name"], self._meta_text(r), r["content"] or "")):
                    self._sync_fts(fid)
                    changed += 1
            at = ids[-1]
            self.set_meta("norm_at", at)          # 同时提交
            done += len(ids)
            progress(min(done, total), total)
            pause()
        return changed

    def indexed_since(self, t):
        return {r[0] for r in self.conn.execute("SELECT id FROM files WHERE indexed_at>=?", (t,))}

    def maybe_cut(self, limit):
        """文字长度正好到了旧上限的文件编号：当时可能没读全。"""
        return {r[0] for r in self.conn.execute(
            "SELECT id FROM files WHERE length(content)>? AND length(unz(content))>=?", (limit // 60, limit))}

    def size_info(self):
        """索引占用的磁盘空间（字节），以及可以回收的空闲部分。"""
        files = [self.path, self.path + "-wal"]
        total = sum(os.path.getsize(f) for f in files if os.path.exists(f))
        ps = self.conn.execute("PRAGMA page_size").fetchone()[0]
        free = self.conn.execute("PRAGMA freelist_count").fetchone()[0] * ps
        return {"bytes": total, "free": free}

    def compact(self):
        """回收删除记录留下的空间、合并全文索引碎片。"""
        if self.has_fts:
            self.conn.execute("INSERT INTO files_fts(files_fts) VALUES ('optimize')")
            self.conn.execute("INSERT INTO files_cjk(files_cjk) VALUES ('optimize')")
        self.conn.commit()
        self.conn.execute("VACUUM")
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def shrink(self):
        """尽量把 SQLite 缓存的空闲页还给操作系统（隐藏到后台或索引完成后调用）。"""
        try:
            self.conn.execute("PRAGMA shrink_memory")
        except Exception:
            pass

    def close(self):
        self.conn.close()

    def commit(self):
        self.conn.commit()

    def get_meta(self, k, default=None):
        r = self.conn.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    def set_meta(self, k, v):
        self.conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES (?, ?)", (k, str(v)))
        self.conn.commit()

    # ---------------- 写入 ----------------
    def state_map(self):
        """path → (id, size, mtime, method, note)，增量更新时用来判断文件是否变化、是否需要重读。"""
        return {r[0]: (r[1], r[2], r[3], r[4], r[5]) for r in
                self.conn.execute("SELECT path, id, size, mtime, method, note FROM files")}

    def _meta_text(self, row):
        vals = [row[c] for c in ("alias", "remark") + AI_COLS]
        return " ".join(v for v in vals if v)

    def _sync_fts(self, fid):
        if not self.has_fts:
            r = self.conn.execute("SELECT name FROM files WHERE id=?", (fid,)).fetchone()
            self._set_pinyin(fid, r[0] if r else None)
            return
        row = self.conn.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
        self._set_pinyin(fid, row["name"] if row is not None else None)
        self.conn.execute("DELETE FROM files_fts WHERE rowid=?", (fid,))
        self.conn.execute("DELETE FROM files_cjk WHERE rowid=?", (fid,))
        if row is not None:
            self._insert_fts(row)

    def _insert_fts(self, row):
        name, meta, content = (textnorm.for_index(x) for x in (row["name"], self._meta_text(row), row["content"] or ""))
        self.conn.execute("INSERT INTO files_fts(rowid, name, meta) VALUES (?,?,?)", (row["id"], name, meta))
        self.conn.execute("INSERT INTO files_cjk(rowid, name, meta, content) VALUES (?,?,?,?)",
                          (row["id"], cjk_split(name), cjk_split(meta), cjk_split(content)))

    def upsert(self, path, size, mtime, kind, method, conf, content, note, needs_review, fid=None):
        content, note = clean_text(content), clean_text(note)
        name = os.path.basename(path.rstrip("\\/")) or path
        ext = os.path.splitext(name)[1].lower() if kind != "文件夹" else ""
        now = time.time()
        if fid is None:
            r = self.conn.execute("SELECT id FROM files WHERE path=?", (path,)).fetchone()
            fid = r["id"] if r else None
        if fid is not None:
            prev = self.conn.execute("SELECT content, ai_at, needs_review, method FROM files WHERE id=?",
                                     (fid,)).fetchone()
            if prev and prev["method"] == method and method in ("ocr", "mixed") and (prev["content"] or "") == (content or ""):
                needs_review = prev["needs_review"]          # 重读后文字没变：你已经结束的复核不再冒出来
            if prev and prev["ai_at"] and (prev["content"] or "") == (content or ""):
                # 只是修改时间变了、内容没变：保留 AI 整理结果
                self.conn.execute(
                    "UPDATE files SET name=?, ext=?, kind=?, size=?, mtime=?, method=?, ocr_conf=?,"
                    " note=?, indexed_at=? WHERE id=?",
                    (name, ext, kind, size, mtime, method, conf, note, now, fid))
            else:
                # 文件内容变了：旧的 AI 结果作废（别名、备注保留）
                self.conn.execute(
                    "UPDATE files SET name=?, ext=?, kind=?, size=?, mtime=?, method=?, ocr_conf=?,"
                    " content=?, note=?, needs_review=?, indexed_at=?,"
                    " ai_title=NULL, ai_type=NULL, ai_people=NULL, ai_date=NULL,"
                    " ai_summary=NULL, ai_keywords=NULL, ai_fixes=NULL, ai_at=NULL WHERE id=?",
                    (name, ext, kind, size, mtime, method, conf, zip_text(content), note, needs_review, now, fid))
        else:
            fid = self.conn.execute(
                "INSERT INTO files(path, name, ext, kind, size, mtime, method, ocr_conf, content,"
                " note, needs_review, indexed_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (path, name, ext, kind, size, mtime, method, conf, zip_text(content), note,
                 needs_review, now)).lastrowid
        self._sync_fts(fid)
        return fid

    def set_ai(self, fid, data):
        sets = ", ".join("%s=?" % c for c in AI_COLS)
        self.conn.execute("UPDATE files SET %s, ai_at=?, needs_review=0 WHERE id=?" % sets,
                          [data.get(c) for c in AI_COLS] + [time.time(), fid])
        self._sync_fts(fid)
        self.conn.commit()

    def set_user(self, fid, alias, remark, needs_review=None):
        if needs_review is None:
            self.conn.execute("UPDATE files SET alias=?, remark=? WHERE id=?",
                              (alias or None, remark or None, fid))
        else:
            self.conn.execute("UPDATE files SET alias=?, remark=?, needs_review=? WHERE id=?",
                              (alias or None, remark or None, int(needs_review), fid))
        self._sync_fts(fid)
        self.conn.commit()

    def review_rows(self):
        """所有需复核的文件：(编号, 路径, 别名, 有没有认出字)。"""
        return [tuple(r) for r in self.conn.execute(
            "SELECT id, path, alias, (content IS NOT NULL AND length(content)>0) FROM files"
            " WHERE needs_review=1 AND kind!='文件夹' ORDER BY path")]

    def review_set(self, rows, needs_review):
        """成批改复核标记和别名。rows：[(编号, 别名)]。"""
        for fid, alias in rows:
            old = self.conn.execute("SELECT alias FROM files WHERE id=?", (fid,)).fetchone()
            if old is None:
                continue
            self.conn.execute("UPDATE files SET needs_review=?, alias=? WHERE id=?", (needs_review, alias or None, fid))
            if (old[0] or "") != (alias or ""):
                self._sync_fts(fid)
        self.conn.commit()

    def get_by_path(self, path):
        r = self.conn.execute("SELECT id, size, mtime FROM files WHERE path=?", (path,)).fetchone()
        return (r[0], r[1], r[2]) if r else None

    def remove_path(self, path):
        """移除一个路径；若是文件夹，连同其下所有记录一起移除。返回移除条数。"""
        p = path.rstrip("\\/")
        like = p.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        ids = [r[0] for r in self.conn.execute(
            "SELECT id FROM files WHERE path=? OR path LIKE ? ESCAPE '!' OR path LIKE ? ESCAPE '!'",
            (p, like + "/%", like + "\\%"))]
        if ids:
            self.remove_ids(ids)
        return len(ids)

    def remove_ids(self, ids):
        for fid in ids:
            self.conn.execute("DELETE FROM files WHERE id=?", (fid,))
            self.conn.execute("DELETE FROM name_py WHERE id=?", (fid,))
            if self.has_fts:
                self.conn.execute("DELETE FROM files_fts WHERE rowid=?", (fid,))
                self.conn.execute("DELETE FROM files_cjk WHERE rowid=?", (fid,))
        self.conn.commit()

    # ---------------- 读取 ----------------
    def get(self, fid):
        return self.conn.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()

    def get_many(self, ids, content=True):
        """content=False：不取全文（列表、导出用，几万个文件时省很多内存）。"""
        out = []
        cols = "*" if content else ", ".join(r[1] for r in self.conn.execute("PRAGMA table_info(files)")
                                             if r[1] != "content")
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            rows = self.conn.execute("SELECT %s FROM files WHERE id IN (%s)" % (cols, ",".join("?" * len(chunk))),
                                     chunk).fetchall()
            by = {r["id"]: r for r in rows}
            out += [by[x] for x in chunk if x in by]
        return out

    def stats(self):
        r = self.conn.execute(
            "SELECT COUNT(*) n, SUM(kind='文件夹') dirs, SUM(method IN ('ocr','mixed')) ocr,"
            " SUM(method IN ('text','ocr','mixed')) content, SUM(needs_review=1 AND kind!='文件夹') rev,"
            " SUM(ai_at IS NOT NULL) ai, SUM(method='error') err FROM files").fetchone()
        return {k: (r[k] or 0) for k in ("n", "dirs", "ocr", "content", "rev", "ai", "err")}

    def ids_needing_ai(self, only_review=True, skip_exts=()):
        if only_review:
            q = "SELECT id, ext FROM files WHERE needs_review=1 AND kind!='文件夹' ORDER BY mtime DESC"
        else:
            q = ("SELECT id, ext FROM files WHERE ai_at IS NULL AND method IN ('text','ocr','mixed')"
                 " AND content IS NOT NULL AND length(content)>0 ORDER BY mtime DESC")
        skip = set(skip_exts or ())
        return [r["id"] for r in self.conn.execute(q) if (r["ext"] or "") not in skip]

    # ---------------- 搜索 ----------------
    def _text_clause(self, v, scope):
        """不同写法（全角、繁体等）统一后再查；旧索引还没升级完时，原来的写法也一起查。"""
        n = textnorm.norm(v)
        c, p = self._text_clause_one(n, scope)
        if n != v and (self.get_meta("norm") != "1" or not self.has_fts or len(v) < 3):
            c2, p2 = self._text_clause_one(v, scope)
            c, p = "(%s OR %s)" % (c, c2), p + p2
        return c, p

    def _text_clause_one(self, v, scope):
        """scope: all / name / content"""
        parts, params = [], []
        if scope in ("all", "name"):
            c, p = self._name_clause(v)
            parts.append(c)
            params += p
        if scope in ("all", "content"):
            c, p = self._content_clause(v)
            parts.append(c)
            params += p
        return (parts[0] if len(parts) == 1 else "(" + " OR ".join(parts) + ")"), params

    def _name_clause(self, v):
        """文件名、别名、备注、AI 结果：任意片段；输入像拼音时，也找文件名拼音（hetong、htz → 合同章）。"""
        c, p = self._name_clause_plain(v)
        if pinyin.looks_like_pinyin(v):
            c = "(%s OR f.id IN (SELECT id FROM name_py WHERE py LIKE ?))" % c
            p = list(p) + ["%" + v.lower() + "%"]
        return c, p

    def _name_clause_plain(self, v):
        if self.has_fts and len(v) >= 3:
            return ("f.id IN (SELECT rowid FROM files_fts WHERE files_fts MATCH ?)",
                    ['"%s"' % v.replace('"', '""')])
        if self.has_fts and _ALL_CJK_RE.match(v):
            return ("f.id IN (SELECT rowid FROM files_cjk WHERE files_cjk MATCH ?)",
                    ['{name meta} : "%s"' % " ".join(v)])
        like = "%" + _like_escape(v) + "%"
        return ("(" + " OR ".join("COALESCE(%s,'') LIKE ? ESCAPE '\\'" % c for c in NAME_LIKE_COLS) + ")",
                [like] * len(NAME_LIKE_COLS))

    def _content_clause(self, v):
        """文件内容：中文短语精确匹配，英文、数字从词的开头匹配。"""
        q = _phrase(v) if self.has_fts else None
        if q and self._exact:
            q = q.rstrip("*")                # 按词开头匹配太慢：只匹配完整的词
        if q:
            return "f.id IN (SELECT rowid FROM files_cjk WHERE files_cjk MATCH ?)", ["content : " + q]
        return "COALESCE(unz(f.content),'') LIKE ? ESCAPE '\\'", ["%" + _like_escape(v) + "%"]

    def _term_clause(self, t, scope):
        k, v = t.kind, t.value
        if k == "text":
            c, p = self._text_clause(v, scope)
        elif k == "name":
            c, p = self._text_clause(v, "name")
        elif k == "content":
            c, p = self._text_clause(v, "content")
        elif k == "wild":
            pat = _like_escape(v).replace("*", "%").replace("?", "_")
            c, p = "(f.name LIKE ? ESCAPE '\\' OR COALESCE(f.alias,'') LIKE ? ESCAPE '\\')", [pat, pat]
        elif k in ("path", "pathkw"):
            c, p = ("replace(f.path, '\\', '/') LIKE ? ESCAPE '\\'",
                    ["%" + _like_escape(v.replace("\\", "/")) + "%"])
        elif k == "ext":
            c, p = "f.ext IN (%s)" % ",".join("?" * len(v)), list(v)
        elif k == "kindf":
            c, p = "f.kind=?", [v]
        elif k == "file":
            c, p = "f.kind!='文件夹'", []
        elif k == "folder":
            c, p = "f.kind='文件夹'", []
        elif k == "size":
            lo, hi = v
            parts, p = ["f.kind!='文件夹'"], []
            if lo is not None:
                parts.append("f.size>=?")
                p.append(lo)
            if hi is not None:
                parts.append("f.size<=?")
                p.append(hi)
            c = "(" + " AND ".join(parts) + ")"
        elif k == "dm":
            lo, hi = v
            parts, p = [], []
            if lo is not None:
                parts.append("f.mtime>=?")
                p.append(lo)
            if hi is not None:
                parts.append("f.mtime<?")
                p.append(hi)
            c = "(" + (" AND ".join(parts) or "1") + ")"
        elif k == "parent":
            pv = v.replace("\\", "/").rstrip("/")
            pat = _like_escape(pv) + "/%"
            sub = _like_escape(pv) + "/%/%"
            c, p = ("(replace(f.path, '\\', '/') LIKE ? ESCAPE '\\' AND replace(f.path, '\\', '/') NOT LIKE ? ESCAPE '\\')",
                    [pat, sub])
        elif k == "depth":
            op, n = v
            sql_op = {"<=": "<=", ">=": ">=", "<": "<", ">": ">", "=": "="}[op]
            c, p = ("(length(replace(f.path,'\\','/')) - length(replace(replace(f.path,'\\','/'),'/',''))) %s ?" % sql_op, [int(n)])
        elif k == "empty":
            c, p = "((f.kind!='文件夹' AND COALESCE(f.size,0)=0) OR (f.kind='文件夹' AND NOT EXISTS (SELECT 1 FROM files c WHERE replace(c.path,'\\','/') LIKE replace(f.path,'\\','/') || '/%')))", []
        elif k == "dupe":
            ids = list(getattr(self, "_dupe_ids", ()) or ())
            if ids:
                c, p = "f.id IN (%s)" % ",".join("?" * len(ids)), ids
            else:
                c, p = "0", []
        elif k == "review":
            c, p = "f.needs_review=1", []
        elif k == "ai":
            c, p = "f.ai_at IS NOT NULL", []
        else:
            c, p = "1", []
        if t.neg:
            c = "NOT COALESCE((%s), 0)" % c
        return c, p

    def build_where(self, groups, scope="all", kind=None, review_only=False):
        where, params = [], []
        for g in groups:
            cs, ps = [], []
            for t in g:
                c, p = self._term_clause(t, scope)
                cs.append(c)
                ps += p
            where.append(cs[0] if len(cs) == 1 else "(" + " OR ".join(cs) + ")")
            params += ps
        if kind:
            where.append("f.kind=?")
            params.append(kind)
        if review_only:
            where.append("f.needs_review=1")
        return (" WHERE " + " AND ".join(where)) if where else "", params

    def search(self, query="", scope="all", kind=None, review_only=False, must=None,
               any_terms=None, sort="auto", desc=None, limit=2000, cancelled=None):
        """返回 (rows, 高亮词, 总数, 耗时毫秒)。query 支持 Everything 风格语法（见 query.py）。"""
        t0 = time.perf_counter()
        groups = Q.parse(query)
        for m in must or []:
            groups.append([Q.Term("text", m)])
        if any_terms:
            groups.append([Q.Term("text", a) for a in any_terms])
        terms = Q.text_terms(groups)
        ids = None
        if terms:
            # 全文索引只查这一遍，后面排序、取摘要都用查到的编号（以前会反复查，搜短数字时要几分钟）
            ids = self._match_ids(groups, scope, kind, review_only, cancelled)
            total, where, params = len(ids), " WHERE f.id IN (SELECT value FROM json_each(?))", [json.dumps(ids)]
        else:
            where, params = self.build_where(groups, scope, kind, review_only)
            total = self.conn.execute("SELECT COUNT(*) FROM files f" + where, params).fetchone()[0]

        cols = ("f.id, f.path, f.name, f.ext, f.kind, f.size, f.mtime, f.method, f.ocr_conf,"
                " f.needs_review, f.alias, f.ai_title, f.ai_type, f.ai_people, f.ai_date, f.note,"
                " (f.content IS NOT NULL) AS hasc, NULL AS snip")
        if sort == "auto":
            sort = "relevance" if terms else "mtime"
        if sort == "relevance":
            n = max(limit * 3, 3000)
            sql = "SELECT %s FROM files f%s ORDER BY f.mtime DESC LIMIT ?" % (cols, where)
            rows = self.conn.execute(sql, params + [n]).fetchall()
            if total > n and terms:
                # 命中太多时，最近修改的一批之外，文件名命中的也要排进来
                got = {r["id"] for r in rows}
                names = " OR ".join("f.name LIKE ? ESCAPE '\\' OR f.alias LIKE ? ESCAPE '\\'" for _ in terms)
                likes = [x for t in terms for x in ["%" + _like_escape(t) + "%"] * 2]
                rows += [r for r in self.conn.execute(
                    "SELECT %s FROM files f%s AND (%s) ORDER BY f.mtime DESC LIMIT ?" % (cols, where, names),
                    params + likes + [n]) if r["id"] not in got]
            rows = sorted(rows, key=lambda r: -_score(r, terms))[:limit]
        else:
            col = SORT_COLS.get(sort, "f.mtime")
            if desc is None:
                desc = sort in ("mtime", "size")
            order = "%s %s, f.name" % (col, "DESC" if desc else "ASC")
            if sort == "name":
                order = "f.name COLLATE NOCASE %s" % ("DESC" if desc else "ASC")
            rows = self.conn.execute("SELECT %s FROM files f%s ORDER BY %s LIMIT ?" % (cols, where, order),
                                     params + [limit]).fetchall()
        if terms:
            rows = self._add_snips(rows, ([x for x in terms if x][:4] + ["", "", "", ""])[:4], cancelled)
            terms = terms + surface_forms(rows, terms)
        return rows, terms, total, (time.perf_counter() - t0) * 1000

    PREFIX_SECS = 1.5    # “按词开头匹配”最多查这么久；超时就改成只匹配完整的词（搜 1、13 这种短数字时）
    SNIP_ROWS = 300      # 只给前 300 条结果取摘要（往下翻的很少）
    SNIP_SECS = 0.6      # 取摘要最多花这么久：要解压原文，大文件多时不能拖慢出结果
    limited = False      # 上一次搜索是不是因为太慢而只匹配了完整的词
    _exact = False

    def _match_ids(self, groups, scope, kind, review_only, cancelled=None):
        """符合条件的文件编号。短数字在内容里命中的词太多时，自动退回只匹配完整的词，保证很快出结果。"""
        self.limited = False
        for exact in (False, True):
            self._exact = exact
            try:
                where, params = self.build_where(groups, scope, kind, review_only)
            finally:
                self._exact = False
            end = None if exact else time.monotonic() + self.PREFIX_SECS
            timed = [False]

            def check():
                if cancelled is not None and cancelled():
                    return 1
                if end is not None and prefix and time.monotonic() > end:
                    timed[0] = True
                    return 1
                return 0
            prefix = any(isinstance(p, str) and p.startswith("content : ") and p.endswith("*") for p in params)
            self.conn.set_progress_handler(check, 1000)
            try:
                return [r[0] for r in self.conn.execute("SELECT f.id FROM files f" + where, params)]
            except sqlite3.OperationalError as e:
                if "interrupt" not in str(e):
                    raise
                if not timed[0]:
                    raise Cancelled()
                self.limited = True
            finally:
                self.conn.set_progress_handler(None, 0)
        return []

    def _add_snips(self, rows, snip_terms, cancelled=None):
        ids = [r["id"] for r in rows[:self.SNIP_ROWS] if r["hasc"]]
        snips, end = {}, time.monotonic() + self.SNIP_SECS
        for i in range(0, len(ids), 10):
            if time.monotonic() > end:
                break
            if cancelled is not None and cancelled():
                raise Cancelled()
            chunk = ids[i:i + 10]
            for fid, s in self.conn.execute(
                    "SELECT id, snip(content, ?, ?, ?, ?) FROM files WHERE id IN (%s) AND content IS NOT NULL"
                    % ",".join("?" * len(chunk)), snip_terms + chunk):
                snips[fid] = s
        return [_Row(r, snip=snips.get(r["id"])) for r in rows]

    def all_ids(self, query="", scope="all", kind=None, review_only=False, must=None, any_terms=None):
        groups = Q.parse(query)
        for m in must or []:
            groups.append([Q.Term("text", m)])
        if any_terms:
            groups.append([Q.Term("text", a) for a in any_terms])
        return self._match_ids(groups, scope, kind, review_only)


class Cancelled(Exception):
    """搜索还没完成，用户已经改了搜索词：这次不用再查了。"""


class _Row(dict):
    """和 sqlite3.Row 一样可以 r["列名"]、r.keys()。"""
    def __init__(self, r, **extra):
        super().__init__(zip(r.keys(), tuple(r)))
        self.update(extra)


def surface_forms(rows, terms, most=12):
    """搜索词在文件里实际的其他写法（搜“2024”、文件里是“２０２４”），用来高亮。"""
    out = []
    for r in rows[:300]:
        for s in (r["name"], r["snip"] or ""):
            for t in terms:
                k = textnorm.find(s, t) if t and (not s.isascii() or "-" in s) else None
                x = s[k[0]:k[1]] if k else ""
                if x and x.lower() != t.lower() and x not in out and x not in terms:
                    out.append(x)
                    if len(out) >= most:
                        return out
    return out


def _score(row, terms):
    s = 0.0
    name = (row["alias"] or "") + " " + (row["ai_title"] or "") + " " + row["name"]
    low = textnorm.norm(name).lower()
    for t in terms:
        tl = textnorm.norm(t).lower()
        if tl in low:
            s += 10
            if textnorm.norm(row["name"]).lower().startswith(tl):
                s += 3
        if t in (row["ai_people"] or "") or t in (row["ai_type"] or ""):
            s += 6
    if row["hasc"] if "hasc" in row.keys() else row["snip"]:
        s += 2
    if row["kind"] == "文件夹":
        s -= 1
    return s


def snippet(row, terms, width=40):
    s = row["snip"] if "snip" in row.keys() else None
    if s:
        return re.sub(r"\s+", " ", s).strip()
    return row["note"] or ""
