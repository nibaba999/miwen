"""觅文的“后台”：把索引、搜索、AI、材料篮、输出、设置等功能整理成一组简单的接口，
供网页界面（webui/）调用。所有接口的参数和返回值都是普通的字典 / 列表（可转成 JSON）。

原则：只读。从不移动、重命名、修改或删除任何原始文件。
"""
import re
import base64
import collections
import copy
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time

import ai
import autostart
import config
import extractors
import output
import providers
import updater
import diag
import components
import sysocr
import dupes
import query as Q
import quota
import watcher as W
from db import DB, Cancelled, snippet
import indexer
import textnorm
import winui
from indexer import Indexer, parse_exts

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"
KINDS = ["文档", "表格", "PDF", "图片", "演示", "文本", "文件夹", "其他"]


# ---------------- 系统操作（测试时可替换） ----------------
def open_path(path):
    if IS_WIN:
        os.startfile(path)  # noqa
    elif IS_MAC:
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def reveal_path(path):
    if IS_WIN:
        subprocess.Popen('explorer /select,"%s"' % os.path.normpath(path))
    elif IS_MAC:
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])


def quick_look(path):
    if IS_MAC:
        subprocess.Popen(["qlmanage", "-p", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        open_path(path)


# ---------------- 格式化 ----------------
def fmt_time(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else ""


def fmt_size(n):
    if n is None:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0


def status_of(r):
    """(状态文字, 样式)"""
    m = r["method"]
    if m == "error":
        return "读取失败", "error"
    if r["needs_review"]:
        return "需复核", "review"
    if r["ai_title"]:
        return "已 AI 整理", "ai"
    if m in ("ocr", "mixed"):
        return "OCR %d%%" % round((r["ocr_conf"] or 0) * 100), "ocr"
    if m == "text":
        return "已读内容", "text"
    return "", ""


TIME_FILTERS = {"week": "dm:本周", "month": "dm:本月", "30d": "dm:最近30天", "90d": "dm:最近3个月", "year": None}


def time_clause(key):
    if key == "year":
        return "dm:%d" % dt.date.today().year
    return TIME_FILTERS.get(key) or ""


OFFICE_THUMB = {".pptx", ".pptm", ".ppsx", ".potx"}     # PowerPoint 存盘时会带一张首页小图，直接拿来用
THUMB_KEEP = 120                                         # 内存里最多留这么多张（每张几十 KB）；不写到磁盘上
_thumbs, _thumb_lock = collections.OrderedDict(), threading.Lock()


def clear_thumbs():
    with _thumb_lock:
        _thumbs.clear()


def has_thumb(path, kind):
    return kind in ("图片", "PDF") or os.path.splitext(path)[1].lower() in OFFICE_THUMB


def thumbnail(path, kind, box=(640, 420)):
    """图片 / PDF 第一页 / PPT 首页 → data:image/jpeg;base64,…（失败返回空字符串）。看过的留在内存里。"""
    if not has_thumb(path, kind):
        return ""
    try:
        st = os.stat(path)
    except OSError:
        return ""
    key = (path, st.st_mtime, st.st_size, box)
    with _thumb_lock:
        if key in _thumbs:
            _thumbs.move_to_end(key)
            return _thumbs[key]
    data = _make_thumb(path, kind, box)
    with _thumb_lock:
        _thumbs[key] = data
        while len(_thumbs) > THUMB_KEEP:
            _thumbs.popitem(last=False)
    return data


def _make_thumb(path, kind, box):
    try:
        from PIL import Image, ImageOps
        if kind == "PDF":
            fitz = extractors._fitz()
            with extractors.FITZ_LOCK:          # 建索引的线程也在用 PDF 库，排队使用
                doc = fitz.open(path)
                try:
                    if doc.page_count == 0:
                        return ""
                    page = doc[0]
                    z = min(box[0] * 1.2 / max(page.rect.width, 1), box[1] * 1.6 / max(page.rect.height, 1), 2)
                    pix = page.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False)
                    im = Image.frombytes("RGB" if pix.n == 3 else "L", (pix.width, pix.height), pix.samples)
                finally:
                    doc.close()
        elif kind == "图片":
            im = Image.open(path)
            im.draft("RGB", box)                # 大照片按小尺寸解码，快很多
        else:
            import zipfile
            with zipfile.ZipFile(path) as z:
                name = next((n for n in z.namelist() if n.lower() in
                             ("docprops/thumbnail.jpeg", "docprops/thumbnail.jpg", "docprops/thumbnail.png")), None)
                if not name:
                    return ""
                im = Image.open(io.BytesIO(z.read(name)))
        im.thumbnail((max(box), max(box)) if kind == "图片" else (box[0], int(box[1] * 1.6)))
        im = ImageOps.exif_transpose(im)        # 手机竖着拍的照片，按拍摄方向摆正
        if im.mode in ("RGBA", "LA", "P"):      # 透明的地方垫白色，不然会变黑
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.getchannel("A"))
            im = bg
        im = im.convert("RGB")
        im.thumbnail(box if kind == "图片" else im.size)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


# 读取失败的原因 → 看得懂的说法。按顺序匹配，第一条对上的算
FAIL_REASONS = [
    ("有密码或已加密", r"password|encrypt|加密|workbook in OLE2"),
    ("文件是空的", r"0 字节|size is 0|empty|空文件|Expected BOF record; found b''"),
    ("没有权限或正被占用", r"Permission|denied|being used|WinError (5|32)\b|Errno 13"),
    ("文件不在或连不上", r"No such file|找不到指定|WinError (2|3|53|59|64|67)\b|Errno 2\b"),
    ("读取超时", r"超时|timeout|timed out"),
    ("需要 Word 或 WPS", r"未找到 Word|只索引文件名|不支持读取旧版"),
    ("文件损坏或格式不对", r"not a zip|BOF|Package not found|无法识别|不是 Word|corrupt|损坏|cannot (open|identify)|content.?type|truncated|"
                      r"KeyError|no item named|Unsupported format|syntax|XML|charmap|decode|AssertionError|旧版 Office"),
]


def fail_reason(note):
    note = re.sub("^读取失败：", "", note or "")
    return next((name for name, pat in FAIL_REASONS if re.search(pat, note, re.I)), "其他原因")


def friendly(e):
    """常见的数据库 / 系统错误换成看得懂的说明。"""
    s = str(e)
    low = s.lower()
    if "full" in low or getattr(e, "errno", None) == 28:
        return "存放索引的磁盘空间不够了。请清理磁盘，或在“设置 → 常规 → 索引存储”把索引搬到空间更大的磁盘"
    if "malformed" in low or "not a database" in low:
        return "索引文件损坏了（可能是断电或磁盘问题）。原始文件不受影响，请在“索引”页重新建立索引"
    if "locked" in low:
        return "索引正被占用，稍后会自动重试"
    return s or type(e).__name__


class Backend:
    def __init__(self, data_dir=None):
        self.data_dir = data_dir or config.data_dir()
        diag.setup(self.data_dir)
        self.settings = config.load()
        # 索引可以放在别的磁盘（设置 → 常规 → 索引存储）；那块盘没连上时暂用默认位置
        self.index_dir, self.index_warning = self.data_dir, ""
        want = self.settings.get("index_dir") or ""
        if want and os.path.isdir(want):
            self.index_dir = want
        elif want:
            self.index_warning = "索引所在的位置现在打不开（%s），暂时使用默认位置。连接那块磁盘后重新打开觅文即可。" % want
        self.db_path = os.path.join(self.index_dir, "index.db")
        self.db = DB(self.db_path)
        # 搜索单独用一个连接和一把锁：再慢的搜索也不会卡住界面的其他部分
        self.sdb = self._open_reader()
        self.slock = threading.Lock()
        self._search_seq = 0
        ai.set_usage_path(os.path.join(self.data_dir, "usage.db"))
        self.lock = threading.RLock()            # 界面调用可能来自多个线程：共用连接时加锁
        self.events = collections.deque(maxlen=500)
        self.activity = collections.deque(maxlen=60)   # 最近变化（实时监控）
        self.job = None
        self.job_kind = ""
        self.job_stop = None
        self.progress = {"text": "", "done": 0, "total": 0}
        self.last_index = None
        self.last_info = None                    # 上次索引更新的详细结果（给“索引”页看）
        self.indexer = None                      # 正在运行的索引任务（用来读详细进度）
        self.job_t0 = 0
        self.watcher = None
        self.wdb = None
        self.window = None                       # 桌面窗口（用于选择文件夹等对话框）
        self.background = None                   # 后台运行、全局快捷键（见 background.py）
        self.last_poll = 0                       # 网页上次来取事件的时间，用来判断网页有没有卡住（见 guard.py）
        self.window_hidden = False               # 窗口是否隐藏到后台（托盘 / 程序坞）
        self.dialog = False                      # 正开着“选择文件夹 / 保存”对话框
        self._basket_path = os.path.join(self.data_dir, "basket.json")
        self.basket = self._load_basket()
        self._auto_timer = None
        self._dup_cache = None                   # 缓存的重复文件复核结果（不占空闲 CPU）
        self._dup_running = False                # 后台重复文件复核线程是否在运行
        self.upd = {"state": "idle", "info": None, "done": 0, "total": 0, "path": "", "error": ""}   # 在线更新
        self._upd_stop = False
        self._rel_cache = {}                     # 手动拉取的版本列表缓存 {source: [...]}
        self.comp = {"state": "idle", "done": 0, "total": 0, "text": "", "error": ""}    # 文字识别组件的下载
        self._comp_stop = False
        self.start_page = ""                     # 启动后打开的页面（MIWEN_OPEN，演示 / 检查用）

    def _open_reader(self):
        r = DB.reader(self.db_path)
        r.has_fts = self.db.has_fts
        return r

    # ================= 基础 =================
    def emit(self, kind, **data):
        data["type"] = kind
        data["ts"] = time.time()
        self.events.append(data)

    def poll(self):
        self.last_poll = time.monotonic()
        out = []
        while self.events:
            out.append(self.events.popleft())
        return out

    def startup(self):
        """界面加载完成后调用：有索引文件夹就先增量更新一次，然后开始实时监控和定时检查。"""
        if self.settings.get("roots"):
            self.index_now()
        self._schedule_auto()
        self._auto_update_check()
        return self.state()

    def shutdown(self):
        if self.job_stop:
            self.job_stop()
        self.stop_watcher()
        if self._auto_timer:
            self._auto_timer.cancel()

    def busy(self):
        return bool(self.job and self.job.is_alive())

    def state(self):
        with self.lock:
            st = self.db.stats()
        provs = [p for p in self.settings.get("ai_providers", []) if providers.is_ready(p)]
        u = ai.usage().totals(None, "day") if ai.usage() else {"calls": 0, "tokens": 0, "cost": 0.0}
        return {
            "stats": st, "roots": self.settings.get("roots", []), "first_run": not self.settings.get("roots"),
            "busy": self.busy(), "job": self.job_kind if self.busy() else "", "progress": self.progress,
            "watching": self.watcher is not None, "watch_failed": len(self.watcher.failed) if self.watcher else 0,
            "realtime": bool(self.settings.get("realtime_watch", True)), "watch_available": W.AVAILABLE,
            "ai_ready": bool(provs), "models": {t: self.route_name(t) for t in ("analyze", "query", "rerank")},
            "basket": len(self.basket), "last_index": self.last_index, "usage_today": u,
            "platform": "mac" if IS_MAC else ("win" if IS_WIN else "other"),
            "vision": extractors.vision_available(),
            "sysocr": {"ok": sysocr.available(), "name": sysocr.name(), "why": sysocr.why_unavailable()},
            "components": components.status(),
            "has_window": self.window is not None, "sep": os.sep, "can_props": IS_WIN and self.window is not None,
            "dup_groups": len((self._dup_cache or {}).get("groups", [])),
            "autostart": autostart.is_enabled(), "autostart_supported": autostart.supported(),
            "bookmarks": list(self.settings.get("bookmarks") or []),
            "desktop": os.path.join(os.path.expanduser("~"), "Desktop"), "start": self.start_page,
        }

    def route_name(self, task):
        provs = [p for p in self.settings.get("ai_providers", []) if providers.is_ready(p)]
        uid = (self.settings.get("ai_routes") or {}).get(task)
        for p in provs:
            if p["uid"] == uid:
                return providers.label(p)
        return providers.label(provs[0]) if provs else ""

    # ================= 搜索 =================
    def _row(self, r, terms=(), reason=None):
        title = r["alias"] or r["ai_title"] or r["name"]
        st, cls = status_of(r)
        keys = r.keys()
        snip = ""
        if "snip" in keys and r["snip"]:
            snip = snippet(r, terms)
        elif terms and "content" in keys and r["content"]:
            snip = _context(r["content"], terms)
        return {
            "id": r["id"], "title": title, "name": r["name"], "renamed": title != r["name"],
            "path": r["path"], "folder": os.path.dirname(r["path"]), "kind": r["kind"],
            "ext": (r["ext"] or "").lstrip("."), "type": r["ai_type"] or "", "people": r["ai_people"] or "",
            "date": r["ai_date"] or "", "snip": snip, "size": r["size"], "size_h": fmt_size(r["size"]),
            "mtime": r["mtime"], "mtime_h": fmt_time(r["mtime"]), "status": st, "status_cls": cls,
            "reason": reason or "", "in_basket": r["id"] in self.basket,
        }

    def _query_text(self, p):
        q = (p.get("q") or "").strip()
        tc = time_clause(p.get("time") or "")
        return (q + " " + tc).strip() if tc else q

    def search(self, p):
        """p: q, kind, time, review, scope, sort, desc, limit"""
        q = self._query_text(p)
        kind = p.get("kind") or None
        limit = int(p.get("limit") or self.settings.get("display_limit", 2000))
        cancelled = None
        if p.get("live"):                        # 搜索框里的搜索：有了新的，旧的立刻停下
            self._search_seq += 1
            mine = self._search_seq

            def cancelled():
                return self._search_seq != mine
        try:
            with self.slock:
                if cancelled is not None and cancelled():
                    raise Cancelled()
                self.sdb._dupe_ids = [f["id"] for g in (self._dup_cache or {}).get("groups", []) for f in g["files"]]
                rows, terms, total, ms = self.sdb.search(
                    q, cancelled=cancelled, scope=p.get("scope") or "all", kind=kind, review_only=bool(p.get("review")),
                    sort=p.get("sort") or "auto", desc=p.get("desc"), limit=limit)
                limited = self.sdb.limited
                out = [self._row(r, terms) for r in rows]
        except Cancelled:
            return {"cancelled": True, "rows": [], "total": 0, "terms": [], "ms": 0}
        except Q.QueryError as e:
            return {"error": "搜索语法有误：%s" % e, "rows": [], "total": 0, "terms": [], "ms": 0}
        return {"rows": out, "total": total, "terms": terms, "ms": round(ms, 1), "query": q,
                "limited": limited}

    def ai_find(self, p):
        """用一句话找文件：AI 拆关键词 → 本地检索 → （可选）AI 精排。"""
        q = (p.get("q") or "").strip()
        if not q:
            return {"error": "请先描述要找的文件"}
        if not ai.any_ready(self.settings):
            return {"error": "还没有可用的 AI 模型，请先到“设置 → AI 模型”添加并填写 API Key。", "need_setup": True}
        try:
            must, anys = ai.expand_query(self.settings, q)
        except ai.AIError as e:
            return {"error": "AI 理解失败：%s" % e}
        used = ai.last_used()
        kind = p.get("kind") or None
        extra = time_clause(p.get("time") or "")
        with self.slock:
            rows, terms, total, ms = self.sdb.search(extra, kind=kind, must=must, any_terms=anys, limit=200)
            fuzzy = False
            if not rows and must:
                rows, terms, total, ms = self.sdb.search(extra, kind=kind, any_terms=must + anys, limit=200)
                fuzzy = True
            out = [self._row(r, terms) for r in rows]
        res = {"must": must, "any": anys, "fuzzy": fuzzy, "used": used, "rows": out, "total": total,
               "terms": terms, "reranked": False}
        if p.get("rerank") and out:
            cands = rows[:40]
            payload = [dict(name=r["name"], folder=os.path.basename(os.path.dirname(r["path"])),
                            title=r["ai_title"] or r["alias"], type=r["ai_type"], people=r["ai_people"],
                            date=r["ai_date"], snip=r["snip"] or "") for r in cands]
            try:
                ranked = ai.rerank(self.settings, q, payload)
            except ai.AIError as e:
                res["rerank_error"] = str(e)
                return res
            with self.lock:
                by = {r["id"]: r for r in self.db.get_many([cands[i]["id"] for i, _, _ in ranked])}
                res["rows"] = [self._row(by[cands[i]["id"]], terms, reason="%d 分 · %s" % (sc, why))
                               for i, sc, why in ranked if cands[i]["id"] in by]
            res["reranked"] = True
            res["candidates"] = len(cands)
            res["rerank_used"] = ai.last_used()
        return res

    def ai_extract(self, p):
        """搜到文件以后，再让 AI 从这些文件里提取信息 / 回答问题。p: ids（最多 20 个）、question。"""
        q = (p.get("question") or "").strip()
        if not q:
            return {"error": "请先写下要提取什么"}
        if not ai.any_ready(self.settings):
            return {"error": "还没有可用的 AI 模型，请先到“设置 → AI 模型”添加并填写 API Key。", "need_setup": True}
        ids = [int(i) for i in (p.get("ids") or [])][:EXTRACT_MAX]
        with self.lock:
            by = {r["id"]: r for r in self.db.get_many(ids)}
        rows = [by[i] for i in ids if i in by and by[i]["kind"] != "文件夹"]
        with_text = [r for r in rows if (r["content"] or "").strip()]
        if not with_text:
            return {"error": "这些文件里没有读取到文字（可能是只索引了名称的格式），AI 没法提取。"}
        try:
            d = ai.extract(self.settings, q, [{"name": r["name"], "text": r["content"]} for r in with_text])
        except ai.AIError as e:
            return {"error": "AI 提取失败：%s" % e}
        out = [{"id": with_text[i]["id"], "title": with_text[i]["alias"] or with_text[i]["ai_title"] or with_text[i]["name"],
                "name": with_text[i]["name"], "path": with_text[i]["path"], "values": vals} for i, vals in d["rows"]]
        return {"answer": d["answer"], "columns": d["columns"], "rows": out, "used": ai.last_used(),
                "files": len(with_text), "skipped": len(rows) - len(with_text), "question": q}

    def export_extract(self, p):
        """把 AI 提取结果保存成 Excel。p: path、question、answer、columns、rows"""
        path = p.get("path")
        if not path:
            return {"error": "请选择保存位置"}
        try:
            output.write_extract(p, path)
        except OSError as e:
            return {"error": "保存失败（文件是否正被 Excel 打开？）：%s" % e}
        return {"ok": True, "path": path}

    def suggest(self):
        """首页“试试这样搜”：根据索引里真实的文件生成几条示例。"""
        with self.lock:
            return suggest_queries(self.db, self.settings.get("roots", []))

    def detail(self, fid, terms=None):
        with self.lock:
            r = self.db.get(int(fid))
        if r is None:
            return {"error": "该文件已不在索引中"}
        d = self._row(r, terms or [])
        method = {"text": "直接读取文字", "ocr": "本地 OCR 识别", "mixed": "文字 + 本地 OCR",
                  "name": "只索引文件名", "error": "读取失败"}.get(r["method"], r["method"] or "")
        if r["ocr_conf"] is not None:
            method += "（置信度 %d%%）" % round(r["ocr_conf"] * 100)
        d.update({
            "method": method, "note": r["note"] or "", "alias": r["alias"] or "", "remark": r["remark"] or "",
            "review": bool(r["needs_review"]), "ai_title": r["ai_title"] or "", "summary": r["ai_summary"] or "",
            "keywords": r["ai_keywords"] or "", "fixes": r["ai_fixes"] or "", "exists": os.path.exists(r["path"]),
            "has_thumb": has_thumb(r["path"], r["kind"]),
        })
        if r["kind"] == "文件夹":
            try:
                items = sorted(os.listdir(r["path"]))
                items = [x for x in items if not x.startswith(".")]
                d["text"] = "文件夹内共 %d 项：\n" % len(items) + "\n".join(items[:300])
            except OSError as e:
                d["text"] = "无法读取文件夹：%s" % e
        else:
            d["text"] = (r["content"] or "")[:60000]
            d["empty_reason"] = {"name": "此格式只索引文件名，不读取内容", "error": "读取失败：" + (r["note"] or "")
                                 }.get(r["method"], "没有识别出文字")
        return d

    def thumb(self, fid, small=False):
        """缩略图单独取：文字先显示，不用等它。"""
        with self.lock:
            r = self.db.conn.execute("SELECT path, kind FROM files WHERE id=?", (int(fid),)).fetchone()
        return {"thumb": thumbnail(r[0], r[1], (220, 160) if small else (640, 420)) if r else ""}

    def error_list(self, reason="", limit=3000):
        """索引里所有读取失败的文件，按原因归类。"""
        with self.lock:
            rows = self.db.conn.execute("SELECT * FROM files WHERE method='error' ORDER BY mtime DESC").fetchall()
        tagged = [(fail_reason(r["note"]), r) for r in rows]
        counts = collections.Counter(t for t, _ in tagged)
        out = []
        for t, r in tagged:
            if reason and t != reason:
                continue
            if len(out) >= limit:
                break
            d = self._row(r)
            d["status"] = t
            if t == "其他原因":                  # 归不了类的才显示原话；完整的原因点开详情能看到
                d["snip"] = re.sub("^读取失败：", "", r["note"] or "")
            out.append(d)
        return {"rows": out, "total": len(rows), "reasons": counts.most_common()}

    def open(self, fid, how="open"):
        with self.lock:
            r = self.db.get(int(fid))
        if r is None:
            return {"error": "该文件已不在索引中"}
        if not os.path.exists(r["path"]):
            return {"error": "文件不存在（可能已被移动或删除，或所在 U 盘 / 网络盘未连接）"}
        if how == "props":
            if not IS_WIN or self.window is None:
                return {"error": "这里不能查看属性"}
            winui.show_properties(self.window.native, r["path"])
        elif how == "copy":
            winui.copy_files([r["path"]])
        else:
            {"open": open_path, "reveal": reveal_path, "quicklook": quick_look}[how](r["path"])
        return {"ok": True}

    def open_many(self, ids, how="copy"):
        """批量复制文件到剪贴板。"""
        if how != "copy":
            return {"error": "批量操作目前仅支持复制"}
        want = [int(x) for x in (ids or []) if str(x).isdigit()]
        with self.lock:
            rows = self.db.get_many(want, content=False)
        paths = [r["path"] for r in rows if os.path.exists(r["path"])]
        if not paths:
            return {"error": "没有可复制的文件"}
        winui.copy_files(paths)
        return {"ok": True, "count": len(paths)}

    def paths_of(self, ids):
        """批量取完整路径（多选复制路径用）。"""
        want = [int(x) for x in (ids or []) if str(x).isdigit()]
        with self.lock:
            rows = self.db.get_many(want, content=False)
        return {"paths": [r["path"] for r in rows], "names": [r["name"] for r in rows]}

    def autostart_info(self):
        return {"supported": autostart.supported(), "enabled": autostart.is_enabled()}

    def autostart_set(self, on):
        try:
            r = autostart.set_enabled(bool(on))
            self.settings["autostart"] = bool(r["enabled"])
            config.save(self.settings)
            return r
        except OSError as e:
            return {"error": "设置开机自启失败：%s" % e}

    def bookmark_save(self, name, q="", scope="all", kind="", review=False):
        name = " ".join(str(name or "").split())[:40]
        if not name:
            return {"error": "请填写书签名称"}
        bms = list(self.settings.get("bookmarks") or [])
        item = {"name": name, "q": str(q or ""), "scope": str(scope or "all"),
                "kind": str(kind or ""), "review": bool(review)}
        bms = [b for b in bms if b.get("name") != name] + [item]
        self.settings["bookmarks"] = bms[:30]
        config.save(self.settings)
        return {"ok": True, "bookmarks": self.settings["bookmarks"]}

    def bookmark_delete(self, name):
        bms = [b for b in (self.settings.get("bookmarks") or []) if b.get("name") != name]
        self.settings["bookmarks"] = bms
        config.save(self.settings)
        return {"ok": True, "bookmarks": bms}

    def set_user(self, fid, alias, remark, review=None):
        with self.lock:
            self.db.set_user(int(fid), (alias or "").strip(), (remark or "").strip(), review)
        return {"ok": True}

    def syntax_help(self):
        return Q.__doc__.strip()

    # ================= 材料篮 =================
    def _load_basket(self):
        try:
            with open(self._basket_path, encoding="utf-8") as f:
                return [int(x) for x in json.load(f)]
        except (OSError, ValueError, TypeError):
            return []

    def _save_basket(self):
        tmp = self._basket_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.basket, f)
        os.replace(tmp, self._basket_path)

    def basket_add(self, ids):
        n = 0
        with self.lock:
            rows = self.db.get_many([int(i) for i in ids], content=False)
        for r in rows:
            if r["kind"] != "文件夹" and r["id"] not in self.basket:
                self.basket.append(r["id"])
                n += 1
        self._save_basket()
        return {"added": n, "count": len(self.basket)}

    def basket_add_search(self, p):
        q = self._query_text(p)
        with self.slock:
            ids = self.sdb.all_ids(q, p.get("scope") or "all", p.get("kind") or None, bool(p.get("review")))
        return self.basket_add(ids)

    def basket_remove(self, ids):
        s = {int(i) for i in ids}
        self.basket = [i for i in self.basket if i not in s]
        self._save_basket()
        return {"count": len(self.basket)}

    def basket_clear(self):
        self.basket = []
        self._save_basket()
        return {"count": 0}

    def basket_list(self):
        with self.lock:
            rows = self.db.get_many(self.basket, content=False)
        present = {r["id"] for r in rows}
        if len(present) != len(self.basket):          # 已从索引移除的文件自动去掉
            self.basket = [i for i in self.basket if i in present]
            self._save_basket()
        out = [self._row(r) for r in rows]
        return {"rows": out, "count": len(out), "size_h": fmt_size(sum(r["size"] or 0 for r in rows)),
                "namings": output.NAMINGS, "groups": output.GROUPS,
                "default_dest": os.path.join(os.path.expanduser("~"), "Desktop",
                                             "觅文输出_%s" % time.strftime("%Y%m%d_%H%M"))}

    # ================= 输出 =================
    def export(self, p):
        """p: ids（缺省 = 材料篮）、dest、naming、group、zip"""
        if self.busy():
            return {"error": "有任务正在进行，请稍后再试"}
        ids = [int(i) for i in (p.get("ids") or self.basket)]
        with self.lock:
            rows = [r for r in self.db.get_many(ids, content=False) if r["kind"] != "文件夹"]
        if not rows:
            return {"error": "没有可复制的文件"}
        dest = os.path.normpath((p.get("dest") or "").strip())
        if not p.get("dest"):
            return {"error": "请选择输出位置"}
        src_dirs = {os.path.normcase(os.path.dirname(r["path"])) for r in rows}
        if os.path.normcase(dest) in src_dirs:
            return {"error": "输出文件夹不能和原文件所在文件夹相同"}
        if os.path.isdir(dest) and os.listdir(dest) and not p.get("confirm_nonempty"):
            return {"confirm": "该文件夹不是空的，继续往里面添加文件吗？（不会覆盖已有文件）"}
        stop = threading.Event()

        def work():
            try:
                done, failed, mpath, zpath = output.export_files(
                    rows, dest, p.get("naming") or "smart_orig", p.get("group") or "none", bool(p.get("zip")),
                    progress=lambda m, d, t: self._progress(m, d, t), stop=stop)
                self._job_done("export", "已复制 %d 个文件%s" % (done, "，失败 %d 个" % len(failed) if failed else ""),
                               done=done, failed=len(failed), manifest=mpath, zip=zpath or "", dest=dest)
            except Exception as e:
                self._job_done("export", "输出失败：%s" % e, error=True)
        self._start_job("export", work, stop.set)
        return {"ok": True, "count": len(rows)}

    def export_list(self, p):
        """只导出 Excel 清单。p: ids 或 search 条件、path"""
        path = p.get("path")
        if not path:
            return {"error": "请选择保存位置"}
        with self.slock:
            if p.get("ids") is not None:
                rows = self.sdb.get_many([int(i) for i in p["ids"]], content=False)
            else:
                rows = self.sdb.get_many(self.sdb.all_ids(self._query_text(p), p.get("scope") or "all",
                                                        p.get("kind") or None, bool(p.get("review"))), content=False)
        if not rows:
            return {"error": "没有可导出的内容"}
        try:
            output.write_list(rows, path)
        except OSError as e:
            return {"error": "保存失败（文件是否正被 Excel 打开？）：%s" % e}
        return {"ok": True, "path": path, "count": len(rows)}

    def open_any(self, path):
        """打开输出文件夹、清单等（只允许打开存在的路径）。"""
        if path and os.path.exists(path):
            open_path(path)
            return {"ok": True}
        return {"error": "路径不存在"}

    # ================= 后台任务 =================
    def _progress(self, text, done, total):
        self.progress = {"text": text, "done": done, "total": total}
        self.emit("progress", text=text, done=done, total=total, job=self.job_kind)

    def _start_job(self, kind, target, stop):
        self.job_kind = kind
        self.job_stop = stop
        self.progress = {"text": "", "done": 0, "total": 0}
        self.job_t0 = time.time()
        self.job = threading.Thread(target=target, daemon=True)
        self.job.start()

    def _job_done(self, kind, text, **extra):
        self.job_stop = None
        self.progress = {"text": "", "done": 0, "total": 0}
        self.emit("job_done", job=kind, text=text, **extra)

    def job_info(self):
        """左下角弹窗和“索引”页用的详细进度。"""
        busy = self.busy()
        out = {"busy": busy, "job": self.job_kind if busy else "", "progress": self.progress,
               "elapsed": round(time.time() - self.job_t0, 1) if busy else 0,
               "last": self.last_info, "last_time": fmt_time(self.last_index) if self.last_index else "",
               "watching": self.watcher is not None, "activity": list(self.activity)[:20]}
        ix = self.indexer
        if busy and self.job_kind == "index" and ix is not None:
            out["index"] = ix.info()
        return out

    def stop_job(self):
        if self.job_stop:
            self.job_stop()
            return {"ok": True}
        return {"ok": False}

    def index_now(self, force=False, manual=False):
        if self.busy():
            return {"error": "有任务正在进行"}
        if not self.settings.get("roots"):
            return {"error": "还没有添加要索引的文件夹"}
        holder = {}

        def work():
            try:
                db = DB(self.db_path)
            except Exception as e:
                diag.error("打开索引出错", e)
                self._job_done("index", "索引出错：%s" % friendly(e), error=True)
                return
            ix = Indexer(db, dict(self.settings), extra_skip=[self.data_dir, self.index_dir],
                         on_progress=lambda m, d, t: self._progress(m, d, t), isolate=True)
            holder["ix"] = ix
            self.indexer = ix
            try:
                st = ix.run(force=force)
                self.last_index = time.time()
                info = ix.info()
                info.update(phase="stopped" if st.get("stopped") else "done", finished=time.strftime("%Y-%m-%d %H:%M:%S"),
                            force=bool(force), current=[])
                self.last_info = info
                if st.get("stopped"):
                    text = "已停止。下次更新会从中断处继续。"
                else:
                    text = "索引已更新：新增 %d，更新 %d，移除 %d%s" % (
                        st["new"], st["updated"], st["removed"],
                        "，读取失败 %d" % st["errors"] if st["errors"] else "")
                self._job_done("index", text, stats=st, manual=bool(manual))
                # 索引完成后异步复核重复文件（独立线程，不拖住索引完成状态、不显示假“索引中”）
                if not st.get("stopped") and (force or manual or st.get("new") or st.get("updated")):
                    self._schedule_dup_check(force=bool(force or manual))
                if self.watcher is None and self.settings.get("realtime_watch", True):
                    if self.start_watcher():
                        self._schedule_auto()
            except Exception as e:
                diag.error("索引出错", e)
                self._job_done("index", "索引出错：%s" % friendly(e), error=True)
            finally:
                self.indexer = None
                db.close()
                self.trim_memory()
        self._start_job("index", work, lambda: holder.get("ix") and holder["ix"].stop())
        return {"ok": True}

    def trim_memory(self):
        """把空闲时占着的缓存还给操作系统（隐藏到后台或索引完成后调用）。"""
        import gc
        clear_thumbs()
        with self.lock:
            self.db.shrink()
            if getattr(self, "sdb", None) is not None:
                self.sdb.shrink()
        if self.wdb is not None:
            try:
                with indexer.INDEX_LOCK:
                    self.wdb.shrink()
            except Exception:
                pass
        gc.collect()
        if IS_WIN:
            try:
                import ctypes
                k = ctypes.windll.kernel32
                k.SetProcessWorkingSetSize(k.GetCurrentProcess(), ctypes.c_size_t(-1), ctypes.c_size_t(-1))
            except Exception:
                pass

    def _schedule_auto(self):
        mins = int(self.settings.get("auto_update_minutes", 0) or 0)
        if self._auto_timer:
            self._auto_timer.cancel()
            self._auto_timer = None
        if mins > 0:
            # 实时监控已正常工作时，兜底全盘扫描至少间隔 2 小时，避免每 30 分钟白扫 10 万个文件
            wait_mins = max(mins, 120) if self.watcher is not None else mins

            def tick():
                self.index_now()
                self._schedule_auto()
            self._auto_timer = threading.Timer(wait_mins * 60, tick)
            self._auto_timer.daemon = True
            self._auto_timer.start()

    # ---------- 实时监控 ----------
    def start_watcher(self):
        self.stop_watcher()
        if not self.settings.get("realtime_watch", True) or not self.settings.get("roots") or not W.AVAILABLE:
            return False
        if self.wdb is None:
            self.wdb = DB(self.db_path)

        def process(paths):
            st = Indexer(self.wdb, dict(self.settings), extra_skip=[self.data_dir, self.index_dir],
                         isolate=True).process_paths(paths)
            st["paths"] = [os.path.basename(x) for x in paths][:8]
            return st
        w = W.Watcher(self.settings["roots"], process, on_update=self._on_live)
        if w.start():
            self.watcher = w
            return True
        return False

    def stop_watcher(self):
        if self.watcher is not None:
            self.watcher.stop()
            self.watcher = None

    def _on_live(self, st):
        item = {"ts": time.time(), "time": time.strftime("%H:%M:%S"), "new": st.get("new", 0),
                "updated": st.get("updated", 0), "removed": st.get("removed", 0),
                "error": st.get("error", ""), "paths": st.get("paths", [])}
        self.activity.appendleft(item)
        self.emit("live", **item)

    def activity_list(self):
        return list(self.activity)

    # ================= AI 整理 =================
    def _ai_ids(self, what, ids=None):
        if what == "ids":
            with self.lock:
                return [r["id"] for r in self.db.get_many([int(i) for i in ids or []], content=False) if r["kind"] != "文件夹"]
        with self.lock:
            return self.db.ids_needing_ai(what == "review", parse_exts(self.settings.get("ai_skip_exts", "")))

    def ai_plan(self, what, ids=None):
        """批量整理前的提示：多少个文件、用哪个模型、预计用量、今天已用。"""
        if not ai.any_ready(self.settings):
            return {"error": "还没有可用的 AI 模型，请先到“设置 → AI 模型”添加并填写 API Key。", "need_setup": True}
        all_ids = self._ai_ids(what, ids)
        cap = int(self.settings.get("ai_batch_max", 500) or 0)
        n = min(len(all_ids), cap) if cap else len(all_ids)
        est = n * (int(self.settings.get("ai_max_chars", 3000)) + 900)
        u = ai.usage().totals(None, "day") if ai.usage() else {"calls": 0, "tokens": 0, "cost": 0.0}
        return {"count": n, "total": len(all_ids), "model": self.route_name("analyze"), "est_tokens": est,
                "max_chars": int(self.settings.get("ai_max_chars", 3000)),
                "mask": bool(self.settings.get("ai_mask_sensitive", True)),
                "fallback": bool(self.settings.get("ai_fallback", True)), "today": u}

    def ai_run(self, what, ids=None):
        if self.busy():
            return {"error": "有任务正在进行，请稍后再试"}
        if not ai.any_ready(self.settings):
            return {"error": "还没有可用的 AI 模型", "need_setup": True}
        todo = self._ai_ids(what, ids)
        cap = int(self.settings.get("ai_batch_max", 500) or 0)
        if cap:
            todo = todo[:cap]
        if not todo:
            return {"error": "没有需要整理的文件"}
        stop = threading.Event()

        def work():
            db = DB(self.db_path)
            ok = fail = 0
            err = ""
            used = set()
            try:
                for i, fid in enumerate(todo, 1):
                    if stop.is_set():
                        break
                    r = db.get(fid)
                    if not r:
                        continue
                    self._progress("AI 正在整理：" + r["name"], i, len(todo))
                    try:
                        data = ai.analyze(self.settings, r["name"], os.path.basename(os.path.dirname(r["path"])),
                                          r["content"] or "")
                        db.set_ai(fid, data)
                        used.add(ai.last_used())
                        ok += 1
                    except ai.QuotaError as e:
                        fail += 1
                        err = str(e)
                        break
                    except ai.AIError as e:
                        fail += 1
                        err = str(e)
                        if "Key" in err or "余额" in err or "连接" in err or "没有可用" in err:
                            break
                txt = "AI 整理完成：成功 %d，失败 %d" % (ok, fail)
                self._job_done("ai", txt, ok=ok, fail=fail, err=err, used="、".join(sorted(x for x in used if x)))
            finally:
                db.close()
        self._start_job("ai", work, stop.set)
        return {"ok": True, "count": len(todo)}

    def review_list(self, limit=200):
        with self.lock:
            rows, terms, total, ms = self.db.search("", review_only=True, sort="mtime", desc=True, limit=limit)
            return {"rows": [self._row(r) for r in rows], "total": total}

    # ---------- 按文件夹一次复核完 ----------
    def review_folders(self, limit=300):
        """需复核的文件按所在文件夹归在一起，多的排前面。"""
        with self.lock:
            rows = self.db.review_rows()
        by = {}
        for fid, path, alias, has in rows:
            f = by.setdefault(os.path.dirname(path), [0, 0])
            f[0] += 1
            f[1] += not has
        out = [{"path": d, "name": os.path.basename(d) or d, "count": n, "empty": e, "suggest": _folder_title(d, self.settings.get("roots", []))}
               for d, (n, e) in by.items()]
        out.sort(key=lambda x: (-x["count"], x["path"]))
        return {"total": len(rows), "empty": sum(x["empty"] for x in out), "folders": out[:limit], "more": max(0, len(out) - limit)}

    def review_folder(self, folder, offset=0, n=12):
        """一个文件夹里需复核的文件（缩略图由界面另外取，先把列表显示出来）。"""
        with self.lock:
            rows = [r for r in self.db.review_rows() if os.path.dirname(r[1]) == folder]
        offset = max(0, int(offset))
        out = []
        for fid, path, alias, has in rows[offset:offset + n]:
            kind = extractors.kind_of(os.path.splitext(path)[1].lower())
            out.append({"id": fid, "name": os.path.basename(path), "alias": alias or "", "kind": kind, "has_thumb": has_thumb(path, kind)})
        return {"rows": out, "total": len(rows)}

    def review_finish(self, p):
        """成批结束复核。p: folders（文件夹列表）或 empty=True（所有没认出字的）；name：统一名称，可以不填。
        有统一名称时写成别名“名称 001”，已经有别名的不动。原文件名不变。"""
        folders, name = set(p.get("folders") or []), " ".join(str(p.get("name") or "").split())[:80]
        with self.lock:
            rows = [r for r in self.db.review_rows()
                    if os.path.dirname(r[1]) in folders or (p.get("empty") and not r[3])]
            if not rows:
                return {"count": 0}
            new, i = [], 0
            width = max(2, len(str(len(rows))))
            for fid, path, alias, has in rows:
                if name and not alias:
                    i += 1
                    alias = name if len(rows) == 1 else "%s %0*d" % (name, width, i)
                new.append((fid, alias))
            self._review_undo = [(r[0], r[2]) for r in rows]
            self.db.review_set(new, 0)
        return {"count": len(rows), "named": i}

    def review_undo(self):
        """撤销上一次成批结束复核。"""
        with self.lock:
            rows, self._review_undo = getattr(self, "_review_undo", None) or [], None
            self.db.review_set(rows, 1)
        return {"count": len(rows)}

    # ================= 文件夹 =================
    def roots_info(self):
        out = []
        with self.lock:
            for r in self.settings.get("roots", []):
                like = r.rstrip("\\/")
                n = self.db.conn.execute(
                    "SELECT COUNT(*) n, SUM(method IN ('text','ocr','mixed')) c FROM files WHERE path LIKE ? OR path LIKE ?",
                    (like + "/%", like + "\\%")).fetchone()
                out.append({"path": r, "name": os.path.basename(like) or r, "available": os.path.isdir(r),
                            "files": n["n"] or 0, "content": n["c"] or 0})
        return {"roots": out, "watching": self.watcher is not None,
                "failed": list(self.watcher.failed) if self.watcher else []}

    def roots_set(self, roots):
        roots = [os.path.normpath(r) for r in roots if r and r.strip()]
        roots = list(dict.fromkeys(roots))
        self.settings["roots"] = roots
        config.save(self.settings)
        self.stop_watcher()                  # 索引完成后按新的文件夹重新开始监控
        if roots:
            if self.busy() and self.job_stop:
                self.job_stop()
                if self.job:
                    self.job.join(timeout=10)
            self.index_now()
        return self.roots_info()

    def roots_add(self, path):
        if not path or not os.path.isdir(path):
            return {"error": "文件夹不存在：%s" % path}
        return self.roots_set(self.settings.get("roots", []) + [path])

    def roots_remove(self, path):
        return self.roots_set([r for r in self.settings.get("roots", []) if r != path])

    # ================= 索引存储 =================
    def index_storage(self):
        with self.lock:
            info = self.db.size_info()
            n = self.db.conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        return {"dir": self.index_dir, "default": self.index_dir == self.data_dir, "files": n,
                "bytes": info["bytes"], "size_h": fmt_size(info["bytes"]), "free_h": fmt_size(info["free"]),
                "free": info["free"], "warning": self.index_warning, "busy": self.busy()}

    def index_compact(self):
        if self.busy():
            return {"error": "有任务正在进行，请稍后再试"}

        def work():
            db = None
            try:
                db = DB(self.db_path)            # 单独的连接：整理大索引要很久，期间界面和搜索照常能用
                before = db.size_info()["bytes"]
                db.compact()
                after = db.size_info()["bytes"]
                self._job_done("storage", "压缩整理完成：%s → %s" % (fmt_size(before), fmt_size(after)))
            except Exception as e:
                self._job_done("storage", "压缩整理失败：%s" % friendly(e), error=True)
            finally:
                if db is not None:
                    db.close()
        self._start_job("storage", work, None)
        return {"ok": True}

    def index_move(self, new_dir):
        """把索引搬到别的文件夹（例如空间更大的磁盘）。原始文件不受影响。"""
        new_dir = os.path.normpath(new_dir or self.data_dir)
        if self.busy():
            return {"error": "有任务正在进行，请稍后再试"}
        if not os.path.isdir(new_dir):
            return {"error": "文件夹不存在：%s" % new_dir}
        if os.path.normcase(new_dir) == os.path.normcase(self.index_dir):
            return {"error": "索引已经在这个位置"}
        dest = os.path.join(new_dir, "index.db")
        if os.path.exists(dest):
            return {"error": "这个文件夹里已经有一份索引（index.db），请换一个文件夹"}
        old_path = self.db_path
        with self.lock, self.slock:
            self.stop_watcher()
            self.sdb.close()
            if self.wdb is not None:
                self.wdb.close()
                self.wdb = None
            self.db.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.db.close()
            try:
                shutil.copy2(old_path, dest + ".part")
                os.replace(dest + ".part", dest)
            except Exception as e:
                try:
                    os.remove(dest + ".part")
                except OSError:
                    pass
                self.db = DB(old_path)
                self.sdb = self._open_reader()
                self.start_watcher()
                return {"error": "搬移失败（原索引没有改动）：%s" % e}
            self.db = DB(dest)
            self.db_path, self.index_dir, self.index_warning = dest, new_dir, ""
            self.sdb = self._open_reader()
            self.settings["index_dir"] = "" if new_dir == os.path.normpath(self.data_dir) else new_dir
            config.save(self.settings)
            for f in (old_path, old_path + "-wal", old_path + "-shm"):
                try:
                    os.remove(f)
                except OSError:
                    pass
        self.start_watcher()
        return self.index_storage()

    def pick_folder(self):
        if self.window is None:
            return {"path": None}
        import webview
        self.dialog = True
        try:
            res = self.window.create_file_dialog(webview.FileDialog.FOLDER)
        finally:
            self.dialog = False
        return {"path": (res[0] if isinstance(res, (list, tuple)) else res) if res else None}

    def pick_save(self, name):
        if self.window is None:
            return {"path": None}
        import webview
        self.dialog = True
        try:
            res = self.window.create_file_dialog(webview.FileDialog.SAVE, save_filename=name,
                                                 file_types=("Excel 表格 (*.xlsx)",))
        finally:
            self.dialog = False
        p = (res[0] if isinstance(res, (list, tuple)) else res) if res else None
        if p and not p.lower().endswith(".xlsx"):
            p += ".xlsx"
        return {"path": p}

    # ================= 全局快捷键 =================
    def hotkey_info(self):
        hk = self.background.hotkey if self.background else None
        return {"supported": hk is not None, "value": self.settings.get("hotkey", ""),
                "default": config.DEFAULTS["hotkey"], "error": hk.error if hk else ""}

    def hotkey_set(self, text):
        """换全局快捷键，马上生效；空 = 不用。被占用时保持原来的。"""
        try:
            name = winui.parse_hotkey(text)[0]
        except ValueError as e:
            return {"error": str(e)}
        hk = self.background.hotkey if self.background else None
        if hk is None:
            return {"error": "这台电脑不支持全局快捷键"}
        err = hk.set(name)
        if err:
            return {"error": err}
        self.settings["hotkey"] = name
        config.save(self.settings)
        return {"ok": True, "value": name}

    # ================= 设置 =================
    def settings_get(self):
        s = copy.deepcopy(self.settings)
        return {"settings": s, "presets": providers.PRESETS, "limit_fields": providers.LIMIT_FIELDS,
                "usage": self.usage_summary()}

    def settings_save(self, new):
        old = copy.deepcopy(self.settings)
        allowed = set(config.DEFAULTS) - {"roots", "index_dir", "update_last_check", "bg_hint_shown", "hotkey"}   # 索引位置只能用“搬移”改
        for k, v in (new or {}).items():
            if k in allowed:
                self.settings[k] = v
        config.save(self.settings)
        keys = ("exclude_dirs", "skip_hidden", "name_only_exts", "no_ocr_dirs", "index_all_names", "realtime_watch")
        changed = any(old.get(k) != self.settings.get(k) for k in keys)
        if changed:
            self.stop_watcher()
            if self.settings.get("roots"):
                self.index_now()
        if old.get("auto_update_minutes") != self.settings.get("auto_update_minutes"):
            self._schedule_auto()
        return {"ok": True, "reindex": changed}

    # ================= 在线更新 =================
    def update_info(self):
        import agent
        return dict(self.upd, current=agent.VERSION, can_install=updater.can_install(), page=updater.PAGE,
                    auto=bool(self.settings.get("auto_check_update", True)))

    def update_check(self, quiet=False):
        """到 GitHub 和 Gitee 看最新版本。quiet=True 是启动后的自动检查：只在有新版本时提醒。"""
        import agent
        try:
            info = updater.check(agent.VERSION)
        except updater.UpdateError as e:
            if not quiet:
                self.upd.update(error=str(e))
            return {"error": str(e)}
        self.upd.update(info=info, error="")
        if quiet and info["newer"]:
            self.emit("update_available", latest=info["latest"])
        return info

    def _auto_update_check(self):
        if not self.settings.get("auto_check_update", True) or os.environ.get("MIWEN_NO_UPDATE_CHECK"):
            return
        if time.time() - float(self.settings.get("update_last_check") or 0) < 20 * 3600:
            return

        def run():
            time.sleep(8)                                # 先让索引和界面跑起来
            self.update_check(quiet=True)
            self.settings["update_last_check"] = time.time()
            try:
                config.save(self.settings)
            except OSError:
                pass
        threading.Thread(target=run, daemon=True, name="miwen-update-check").start()

    def update_download(self):
        """后台下载新版本的安装包（和索引互不影响），完成后提示安装。"""
        info = self.upd.get("info")
        if not info or not info.get("newer"):
            return {"error": "请先检查更新"}
        if not info.get("asset"):
            return {"error": "这个版本没有适合这台电脑的安装包，请打开下载页看看"}
        if self.upd["state"] == "downloading":
            return {"ok": True}
        return self._start_update_download(info, info["asset"], mode="auto")

    def update_releases(self, source="auto"):
        """拉取 GitHub / Gitee 上的版本和安装包列表，供用户手动选择。"""
        import agent
        source = (source or "auto").lower()
        try:
            rels = updater.list_releases(source=source)
        except updater.UpdateError as e:
            return {"error": str(e)}
        self._rel_cache[source] = rels
        return {"releases": rels, "source": source, "current": agent.VERSION}

    def update_open_url(self, url):
        """在浏览器中打开指定的 GitHub / Gitee 地址（先校验域名白名单）。"""
        import webbrowser
        updater._check_url(str(url or ""))
        webbrowser.open(str(url))
        return {"ok": True}

    def update_download_custom(self, tag, asset_name, source="auto", mode="auto"):
        """按用户选择的来源、版本、安装包和连接方式下载。"""
        import agent
        import webbrowser
        if self.upd["state"] == "downloading":
            return {"error": "已有安装包正在下载，请稍候或先取消"}
        source = (source or "auto").lower()
        mode = (mode or "auto").lower()
        rels = self._rel_cache.get(source)
        if not rels:
            try:
                rels = updater.list_releases(source=source)
                self._rel_cache[source] = rels
            except updater.UpdateError as e:
                return {"error": str(e)}
        rel = next((r for r in rels if r["tag"] == tag), None)
        if not rel:
            return {"error": "没有找到版本 %s" % tag}
        asset = next((a for a in rel["assets"] if a["name"] == asset_name), None)
        if not asset:
            return {"error": "版本 %s 中没有找到安装包 %s" % (tag, asset_name)}
        if mode == "browser":
            urls = asset.get("urls") or []
            pick = next((u[1] for u in urls if source != "auto" and u[0].lower() == source), urls[0][1] if urls else rel["page"])
            updater._check_url(pick)
            webbrowser.open(pick)
            return {"ok": True, "browser": True, "url": pick}
        info = {
            "current": agent.VERSION,
            "latest": rel["tag"],
            "newer": updater.is_newer(rel["tag"], agent.VERSION),
            "name": rel["name"],
            "notes": rel["notes"],
            "page": rel["page"],
            "published": rel["published"],
            "asset": asset,
            "sources": rel["sources"],
            "can_install": updater.can_install(),
        }
        self.upd.update(info=info, error="")
        return self._start_update_download(info, asset, mode=mode)

    def _start_update_download(self, info, asset, mode="auto"):
        self._upd_stop = False
        self.upd.update(state="downloading", done=0, total=asset.get("size") or 0, path="", error="")

        def prog(done, total, secs):
            self.upd.update(done=done, total=total)

        def run():
            try:
                path = updater.download(asset, os.path.join(self.data_dir, "updates"), prog,
                                        stop=lambda: self._upd_stop, mode=mode)
                self.upd.update(state="ready", path=path)
                self.emit("update_ready", latest=info["latest"])
            except updater.UpdateError as e:
                self.upd.update(state="idle", error=str(e))
                self.emit("update_failed", text=str(e))
        threading.Thread(target=run, daemon=True, name="miwen-update-download").start()
        return {"ok": True}

    # ================= 文字识别组件（在线安装版） =================
    def components_info(self):
        return dict(self.comp, **components.status())

    def components_download(self):
        """后台下载缺少的文字识别组件；下好后自动补做以前没识别的图片和扫描件。"""
        if self.comp["state"] == "downloading" or components.status()["ready"]:
            return {"ok": True}
        self._comp_stop = False
        self.comp.update(state="downloading", done=0, total=0, text="正在准备…", error="")

        def run():
            try:
                components.install(lambda d, t, x: self.comp.update(done=d, total=t, text=x), lambda: self._comp_stop)
                self.comp.update(state="idle", error="")
                self.emit("components_ready")
                if self.settings.get("roots") and not self.busy():
                    self.index_now()
            except components.Cancelled:
                self.comp.update(state="idle", error="")
            except Exception as e:
                self.comp.update(state="idle", error=str(e) or type(e).__name__)
                self.emit("components_failed", text=self.comp["error"])
        threading.Thread(target=run, daemon=True, name="miwen-components").start()
        return {"ok": True}

    def components_cancel(self):
        self._comp_stop = True
        return {"ok": True}

    # ================= 第一次使用的向导 =================
    def guide_folders(self):
        """推荐添加的常用文件夹（存在的才列出）。"""
        home = os.path.expanduser("~")
        cands = [("桌面", ["Desktop", "桌面"]), ("文档", ["Documents", "文档", "My Documents"]),
                 ("下载", ["Downloads", "下载"])]
        out = []
        for label, subs in cands:
            for sub in subs:
                p = os.path.join(home, sub)
                if os.path.isdir(p) and not any(os.path.samefile(p, x["path"]) for x in out):
                    out.append({"path": p, "name": label})
                    break
        return out

    def estimate_folder(self, path, max_secs=3.0):
        """粗略估计一个文件夹建索引要多久：数一数文件（最多数 3 秒），按类型估算。"""
        if not path or not os.path.isdir(path):
            return {"error": "文件夹不存在"}
        f = indexer.Filters(self.settings)
        ix = indexer.Indexer(None, self.settings)
        t0 = time.time()
        files = ocr = text = 0
        complete = True
        for p, is_dir, st in ix._walk(path, f):
            if time.time() - t0 > max_secs:
                complete = False
                break
            if is_dir:
                continue
            files += 1
            ext = os.path.splitext(p)[1].lower()
            if ext in extractors.IMAGE_EXT or ext in extractors.PDF_EXT:
                ocr += 1
            elif f.read_content(p):
                text += 1
        light = self.settings.get("ocr_engine", "auto") != "builtin" and extractors.vision_available()
        per_ocr = 0.3 if light else 1.2           # 实测：“均衡”档每张图 / 每份扫描件的平均用时（秒）
        secs = ocr * per_ocr + text * 0.05 + files * 0.002
        return {"files": files, "ocr": ocr, "complete": complete, "secs": round(secs)}

    def _schedule_dup_check(self, force=False):
        """在独立低优先级后台线程复核重复文件，不阻塞索引结束状态。"""
        if self._dup_running:
            return
        self._dup_running = True

        def run():
            try:
                indexer.set_low_priority(True)
                res = self.find_duplicates(force=force)
                if res.get("groups"):
                    self.emit("dupes_updated", groups=len(res["groups"]), waste=res["total_waste"])
            except Exception as e:
                diag.error("自动复核重复文件出错", e)
            finally:
                self._dup_running = False
        threading.Thread(target=run, daemon=True, name="miwen-dupes").start()

    # ================= 重复文件 =================
    def _dup_ignored(self):
        with self.lock:
            raw = self.db.get_meta("dup_ignored") or "[]"
        try:
            return set(json.loads(raw))
        except Exception:
            return set()

    def _save_dup_ignored(self, items):
        with self.lock:
            self.db.set_meta("dup_ignored", json.dumps(sorted(items)))
            self.db.commit()

    def dup_status(self):
        """只返回缓存的重复文件摘要，不读盘、不占 CPU。"""
        c = self._dup_cache
        if not c:
            return {"checked": False, "groups": [], "total_waste": 0, "files": 0,
                    "ignored": len(self._dup_ignored()), "checked_at": ""}
        return c

    def find_duplicates(self, force=False):
        """找内容完全一样的文件（先按大小分组，再比较内容，并自动标出建议保留的一份）。
        force=False 时若已有缓存且无须重算则直接返回。"""
        if not force and self._dup_cache is not None:
            return self._dup_cache
        ignored = self._dup_ignored()
        with self.lock:
            rows = [(r[0], r[1], r[2], r[3]) for r in self.db.conn.execute(
                "SELECT id, path, size, mtime FROM files WHERE kind!='文件夹' AND size>=?", (dupes.MIN_SIZE,))]
        t0 = time.time()
        groups = dupes.find(rows, ignored=ignored)
        res = {
            "checked": True,
            "groups": groups,
            "total_waste": sum(g["waste"] for g in groups),
            "files": sum(g["count"] for g in groups),
            "ignored": len(ignored),
            "secs": round(time.time() - t0, 1),
            "checked_at": time.strftime("%H:%M:%S"),
        }
        self._dup_cache = res
        return res

    def dup_ignore(self, group_hash):
        """忽略一组重复文件，以后复核不再提示。"""
        h = str(group_hash or "").strip()
        if not h:
            return {"error": "缺少组标识"}
        ignored = self._dup_ignored()
        ignored.add(h)
        self._save_dup_ignored(ignored)
        if self._dup_cache:
            groups = [g for g in self._dup_cache["groups"] if g.get("hash") != h]
            self._dup_cache = dict(
                self._dup_cache,
                groups=groups,
                total_waste=sum(g["waste"] for g in groups),
                files=sum(g["count"] for g in groups),
                ignored=len(ignored),
            )
        return self.dup_status()

    def dup_clear_ignored(self):
        """恢复所有之前忽略的重复文件组。"""
        self._save_dup_ignored(set())
        return self.find_duplicates(force=True)

    def dup_trash(self, ids):
        """把用户确认要清理的多余重复文件移到系统回收站 / 废纸篓（可随时还原），并从索引移除。"""
        want = []
        seen = set()
        for x in ids or []:
            try:
                i = int(x)
            except (TypeError, ValueError):
                continue
            if i not in seen:
                seen.add(i)
                want.append(i)
        if not want:
            return {"error": "没有选中要清理的文件"}
        with self.lock:
            rows = self.db.get_many(want, content=False)
        targets = [(r["id"], r["path"], r["size"] or 0) for r in rows if r["kind"] != "文件夹"]
        if not targets:
            return {"error": "选中的文件不在索引中"}
        by_path = {os.path.normpath(p): (fid, size) for fid, p, size in targets}
        ok_paths, failed = dupes.move_to_trash([p for _, p, _ in targets])
        trashed_ids = [by_path[p][0] for p in ok_paths if p in by_path]
        freed = sum(by_path[p][1] for p in ok_paths if p in by_path)
        if trashed_ids:
            with indexer.INDEX_LOCK:
                with self.lock:
                    self.db.remove_ids(trashed_ids)
        # 更新缓存里的重复组：移除已清理的文件，只剩 1 份的组自动消失
        if self._dup_cache and trashed_ids:
            gone = set(trashed_ids)
            groups = []
            for g in self._dup_cache["groups"]:
                left = [f for f in g["files"] if f["id"] not in gone]
                if len(left) >= 2:
                    rec = g["recommended_id"] if any(f["id"] == g["recommended_id"] for f in left) else left[0]["id"]
                    groups.append(dict(g, files=left, count=len(left), waste=g["size"] * (len(left) - 1), recommended_id=rec))
            self._dup_cache = dict(
                self._dup_cache,
                groups=groups,
                total_waste=sum(g["waste"] for g in groups),
                files=sum(g["count"] for g in groups),
            )
        return {"ok": True, "trashed": len(trashed_ids), "freed": freed,
                "failed": [{"path": p, "error": e} for p, e in failed]}

    # ================= 问题报告 =================
    def export_report(self):
        """把日志、电脑情况、去掉密钥的设置打包成 zip，放到桌面（没有桌面就放下载 / 数据文件夹）。"""
        home = os.path.expanduser("~")
        dest = next((d for d in (os.path.join(home, "Desktop"), os.path.join(home, "桌面"),
                                 os.path.join(home, "Downloads")) if os.path.isdir(d)), self.data_dir)
        try:
            st = self.db.stats()
        except Exception:
            st = {}
        extra = {"索引": st, "上次索引": (self.last_info or {}).get("stats"),
                 "实时监控": self.watcher is not None}
        path = diag.export_report(dest, self.settings, extra)
        return {"ok": True, "path": path}

    def open_logs(self):
        d = os.path.join(self.data_dir, "logs")
        os.makedirs(d, exist_ok=True)
        return self.open_any(d)

    def update_open_page(self):
        """用浏览器打开觅文在 GitHub（或 Gitee）上的下载页（地址固定，不接受外部传入）。"""
        import webbrowser
        info = self.upd.get("info") or {}
        url = info.get("page") or updater.PAGE
        if not url.startswith(("https://github.com/" + updater.REPO + "/", updater.GITEE_PAGE)):
            url = updater.PAGE
        webbrowser.open(url)
        return {"ok": True}

    def update_cancel(self):
        self._upd_stop = True
        return {"ok": True}

    def update_install(self):
        """启动安装，然后退出觅文（安装完成后会自动打开新版本）。"""
        if self.upd["state"] != "ready" or not os.path.exists(self.upd["path"]):
            return {"error": "安装包还没下载好"}
        if not updater.can_install():
            return {"error": "源码运行时不能自动安装，请到下载页下载"}
        try:
            r = updater.install(self.upd["path"], self.data_dir)
        except (updater.UpdateError, OSError) as e:
            return {"error": "启动安装失败：%s" % e}
        bg = getattr(self, "background", None)
        if r.get("how") != "manual":
            def bye():
                if bg is not None:
                    bg.quit()
                else:
                    os._exit(0)
            threading.Timer(1.0, bye).start()
        return r

    def provider_new(self, pid):
        return providers.new_provider(pid)

    def provider_test(self, cfg):
        cfg = dict(cfg, enabled=True)
        if not providers.is_ready(cfg):
            return {"error": "请先填写 API Key、接口地址和模型名称"}
        try:
            ai.test_connection(self.settings, cfg)
            return {"ok": True, "text": "连接成功：%s" % providers.label(cfg)}
        except ai.AIError as e:
            return {"error": str(e)}
        except Exception as e:
            return {"error": "%s：%s" % (type(e).__name__, e)}

    # ================= 接入 AI 助手（命令行 / MCP） =================
    def agent_info(self):
        import agent
        log = []
        for r in agent.read_log(self.data_dir, 100):
            a = r.get("args") or {}
            what = a.get("query") if r.get("tool") == "search" else a.get("ref", "")
            log.append({"time": time.strftime("%m-%d %H:%M:%S", time.localtime(r.get("t", 0))),
                        "client": r.get("client", ""), "tool": {"search": "搜索", "read": "读取",
                                                                 "stats": "概况"}.get(r.get("tool"), r.get("tool")),
                        "what": what or "", "n": r.get("n"), "error": r.get("error", "")})
        return {"snippets": agent.setup_snippets(), "log": log, "skill": agent.skill_md(agent.setup_snippets()["command"])}

    def agent_save_skill(self, folder=None):
        """把 Skill 存成 miwen/SKILL.md（默认放到桌面），再由用户导入或复制到 AI 助手的 skills 文件夹。"""
        import agent
        folder = folder or os.path.join(os.path.expanduser("~"), "Desktop")
        if not os.path.isdir(folder):
            return {"error": "文件夹不存在：%s" % folder}
        d = os.path.join(folder, "miwen")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "SKILL.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write(agent.skill_md(agent.setup_snippets()["command"]))
        return {"ok": True, "path": p, "dir": d}

    def agent_clear_log(self):
        import agent
        p = os.path.join(self.data_dir, agent.LOG_NAME)
        if os.path.exists(p):
            os.remove(p)              # 只删觅文自己的查询记录
        return {"ok": True}

    def usage_summary(self):
        u = ai.usage()
        if not u:
            return {}
        d, m = u.totals(None, "day"), u.totals(None, "month")
        cfgs = {p["uid"]: p for p in self.settings.get("ai_providers", [])}
        per = []
        for r in u.by_provider("month"):
            per.append({"uid": r["provider"], "name": r["pname"], "model": r["model"], "calls": r["n"],
                        "tokens": r["tok"], "cost": round(r["cost"], 4), "exists": r["provider"] in cfgs})
        recent = [{"time": time.strftime("%m-%d %H:%M:%S", time.localtime(r["ts"])), "name": r["pname"],
                   "model": r["model"], "task": quota.TASK_NAMES.get(r["task"], r["task"]), "tin": r["tin"],
                   "tout": r["tout"], "cost": round(r["cost"], 4), "ok": bool(r["ok"]), "err": r["err"] or ""}
                  for r in u.recent(200)]
        return {"day": d, "month": m, "per": per, "recent": recent}


EXTRACT_MAX = 20
_GENERIC = {"新建", "副本", "文件", "文档", "图片", "截图", "照片", "表格", "最新", "修改", "最终", "终版", "定稿",
            "资料", "备份", "附件", "未命名", "演示", "无标题", "新建文件夹", "工作簿", "微信图片"}


def suggest_queries(db, roots):
    """从最近的文件名里挑常见的词、常见的类型、常用的文件夹，组成几条可点的搜索示例。"""
    import re
    out = []
    try:
        rows = db.conn.execute(
            "SELECT name, ext, kind, path, mtime, ai_type FROM files ORDER BY mtime DESC LIMIT 4000").fetchall()
    except Exception:
        return out
    if not rows:
        return out
    words, types, exts, dirs = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    ext_words = collections.defaultdict(collections.Counter)
    week = time.time() - 7 * 86400
    recent_week = 0
    norm_roots = [os.path.normpath(r) for r in roots]
    for name, ext, kind, path, mtime, ai_type in rows:
        if kind == "文件夹":
            continue
        if mtime and mtime > week:
            recent_week += 1
        stem = os.path.splitext(name)[0]
        for w in set(re.findall(r"[\u4e00-\u9fff]{2,6}", stem)):
            if w not in _GENERIC:
                words[w] += 1
                if ext:
                    ext_words[ext.lstrip(".")][w] += 1
        if ai_type:
            types[ai_type] += 1
        if ext and ext not in (".jpg", ".jpeg", ".png", ".heic", ".mov", ".mp4", ".zip"):
            exts[ext.lstrip(".")] += 1
        for r in norm_roots:
            if path.startswith(r + os.sep):
                first = path[len(r) + 1:].split(os.sep)[0]
                if first and first != name:
                    dirs[first] += 1
                break
    used = set()

    def add(q, d):
        if q not in used:
            used.add(q)
            out.append({"q": q, "d": d})
    for w, n in words.most_common(3):
        if n >= 2:
            add(w, "文件名或内容里有“%s”的（%d 个文件名里就有）" % (w, n))
    for t, n in types.most_common(1):
        add(t, "AI 整理过的“%s”" % t)
    if exts:
        e = exts.most_common(1)[0][0]
        w = next((w for w, n in ext_words[e].most_common(6) if w not in used and n >= 2), "")
        add(("ext:%s %s" % (e, w)).strip(), "只看 .%s 文件%s" % (e, "，并且提到“%s”" % w if w else ""))
    if dirs:
        dname = dirs.most_common(1)[0][0]
        add("path:%s" % dname if " " not in dname else 'path:"%s"' % dname, "只在“%s”文件夹里找" % dname)
    if recent_week:
        add("dm:本周", "本周改过的文件（%d 个）" % recent_week)
    return out[:6]


def _folder_title(folder, roots):
    """统一名称的建议：文件夹名；像“附件”“2024”这种看不出内容的，前面加上一级文件夹。"""
    stop = {os.path.normcase(os.path.normpath(r)) for r in roots}
    out, d = [], folder
    for _ in range(3):
        name = os.path.basename(d.rstrip("\\/"))
        if not name:
            break
        out.insert(0, name)
        if extractors._meaningful(name) and name.strip().lower() not in extractors.GENERIC_DIRS or os.path.normcase(os.path.normpath(d)) in stop:
            break
        d = os.path.dirname(d)
    return " ".join(out)


def _context(text, terms, width=40):
    for t in terms:
        k = textnorm.find(text, t) if t else None
        if k:
            return " ".join(text[max(0, k[0] - width):k[1] + width].split())
    return ""


class Bridge:
    """暴露给网页的唯一对象：只有 call() 一个方法，按名字转给 Backend（只允许白名单里的接口）。"""
    ALLOWED = {
        "state", "poll", "startup", "search", "ai_find", "detail", "thumb", "error_list", "open", "open_many", "paths_of", "set_user", "syntax_help",
        "autostart_info", "autostart_set", "bookmark_save", "bookmark_delete",
        "basket_add", "basket_add_search", "basket_remove", "basket_clear", "basket_list",
        "export", "export_list", "open_any", "stop_job", "index_now", "activity_list", "job_info",
        "ai_extract", "export_extract", "suggest",
        "update_info", "update_check", "update_download", "update_releases", "update_download_custom", "update_open_url", "update_cancel", "update_open_page", "components_info", "components_download", "components_cancel", "export_report", "open_logs", "find_duplicates", "dup_status", "dup_ignore", "dup_clear_ignored", "dup_trash", "guide_folders", "estimate_folder", "update_install",
        "ai_plan", "ai_run", "review_list", "review_folders", "review_folder", "review_finish", "review_undo", "roots_info", "roots_set", "roots_add", "roots_remove",
        "pick_folder", "pick_save", "settings_get", "settings_save", "provider_new", "provider_test",
        "usage_summary", "index_storage", "index_compact", "index_move",
        "hotkey_info", "hotkey_set", "agent_info", "agent_save_skill", "agent_clear_log",
    }

    def __init__(self, backend):
        self._b = backend

    def call(self, name, args=None):
        if name not in self.ALLOWED:
            return {"error": "未知接口：%s" % name}
        try:
            return getattr(self._b, name)(*(args or []))
        except Exception as e:  # 界面上显示错误，而不是静默失败
            diag.error("界面调用 %s 出错" % name, e)
            return {"error": "%s：%s" % (type(e).__name__, e)}
