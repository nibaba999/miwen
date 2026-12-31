"""Everything 风格的搜索语法解析。

  空格        与（AND）：张三 合同
  |           或（OR）：发票|收据        （优先级高于空格：a b|c = a 并且 (b 或 c)）
  ! 或 -      非（NOT）：!草稿   -草稿
  "…"         含空格的短语："季度 报告"
  * ?         通配符，匹配完整文件名：*.pdf   图片?.jpg   *合同*
  \ 或 /      含路径分隔符的词匹配完整路径：2025\报销
  ext:        扩展名：ext:pdf;docx   （也可用逗号）
  path:       路径包含：path:项目资料
  name:       只在文件名 / 别名 / AI 标题中找：name:合同
  content:    只在文件内容中找：content:付款方式
  kind: 或 type:  文件夹 文档 PDF 图片 表格 演示 文本 其他
  file: / folder:  只要文件 / 只要文件夹
  size:       size:>10mb  size:<100kb  size:1mb..5mb  size:empty|tiny|small|medium|large|huge
  dm:         修改日期：dm:today  dm:thisweek  dm:thismonth  dm:2025  dm:2025-09  dm:>2025-01-01
              dm:2025-01-01..2025-06-30  dm:lastyear …
  parent:     直属所在文件夹：parent:C:\教务文件   （不含更深层子文件夹）
  depth:      目录层级：depth:3   depth:<=2   depth:>=4
  empty:      空文件（0 字节）或没有内容的文件夹
  dupe:       只看当前已复核出的重复文件
  review:     只看需复核
  ai:         只看已 AI 整理
"""
import calendar
import datetime as dt
import re
import time

KIND_ALIASES = {
    "文件夹": "文件夹", "folder": "文件夹", "dir": "文件夹",
    "文档": "文档", "doc": "文档", "word": "文档",
    "pdf": "PDF",
    "图片": "图片", "图像": "图片", "image": "图片", "img": "图片", "pic": "图片",
    "表格": "表格", "excel": "表格", "xls": "表格", "sheet": "表格",
    "演示": "演示", "ppt": "演示",
    "文本": "文本", "text": "文本", "txt": "文本",
    "其他": "其他", "other": "其他",
}


class Term:
    """一个搜索条件。kind: text / wild / path / ext / pathkw / name / content / kindf /
    file / folder / size / dm / review / ai"""

    def __init__(self, kind, value=None, neg=False):
        self.kind, self.value, self.neg = kind, value, neg

    def __repr__(self):
        return "%s%s(%r)" % ("!" if self.neg else "", self.kind, self.value)


class QueryError(ValueError):
    pass


def tokenize(q):
    """按空格切分，保留引号内的空格；'|' 作为独立记号。"""
    toks, buf, inq = [], "", False
    for ch in q:
        if ch == '"':
            inq = not inq
            buf += ch
        elif not inq and ch in " \t　":
            if buf:
                toks.append(buf)
                buf = ""
        elif not inq and ch == "|":
            if buf:
                toks.append(buf)
                buf = ""
            toks.append("|")
        else:
            buf += ch
    if buf:
        toks.append(buf)
    return toks


def _unquote(s):
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1]
    return s.replace('"', "")


def _parse_size(v):
    v = v.strip().lower()
    named = {"empty": (0, 0), "tiny": (0, 10 << 10), "small": (10 << 10, 100 << 10),
             "medium": (100 << 10, 1 << 20), "large": (1 << 20, 16 << 20),
             "huge": (16 << 20, 128 << 20), "gigantic": (128 << 20, None)}
    if v in named:
        return named[v]

    def num(s):
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(b|k|kb|m|mb|g|gb)?", s.strip())
        if not m:
            raise QueryError("无法识别的大小：%s" % s)
        mult = {"b": 1, None: 1, "k": 1 << 10, "kb": 1 << 10, "m": 1 << 20, "mb": 1 << 20,
                "g": 1 << 30, "gb": 1 << 30}[m.group(2)]
        return int(float(m.group(1)) * mult)
    if ".." in v:
        a, b = v.split("..", 1)
        return (num(a) if a else None, num(b) if b else None)
    for op in (">=", "<=", ">", "<", "="):
        if v.startswith(op):
            n = num(v[len(op):])
            return {">=": (n, None), ">": (n + 1, None), "<=": (None, n), "<": (None, n - 1),
                    "=": (n, n)}[op]
    n = num(v)
    return (n, n)


def _day_start(d):
    return time.mktime(dt.datetime(d.year, d.month, d.day).timetuple())


def _date_range(s, today=None):
    """返回 [start, end) 时间戳。"""
    today = today or dt.date.today()
    s = s.strip().lower()

    def span(d0, d1):
        return _day_start(d0), _day_start(d1)
    if s in ("today", "今天"):
        return span(today, today + dt.timedelta(1))
    if s in ("yesterday", "昨天"):
        return span(today - dt.timedelta(1), today)
    if s in ("thisweek", "本周"):
        a = today - dt.timedelta(today.weekday())
        return span(a, a + dt.timedelta(7))
    if s in ("lastweek", "上周"):
        a = today - dt.timedelta(today.weekday() + 7)
        return span(a, a + dt.timedelta(7))
    if s in ("thismonth", "本月"):
        a = today.replace(day=1)
        return span(a, (a + dt.timedelta(32)).replace(day=1))
    if s in ("lastmonth", "上月"):
        b = today.replace(day=1)
        return span((b - dt.timedelta(1)).replace(day=1), b)
    if s in ("thisyear", "今年"):
        return span(dt.date(today.year, 1, 1), dt.date(today.year + 1, 1, 1))
    if s in ("lastyear", "去年"):
        return span(dt.date(today.year - 1, 1, 1), dt.date(today.year, 1, 1))
    m = re.fullmatch(r"(?:last|最近)(\d+)(days?|天|weeks?|周|months?|个?月)", s)
    if m:
        n, u = int(m.group(1)), m.group(2)
        days = n * (7 if u.startswith(("week", "周")) else 30 if u.startswith(("month", "月", "个")) else 1)
        return span(today - dt.timedelta(days - 1), today + dt.timedelta(1))
    s2 = s.replace("/", "-").replace(".", "-")
    m = re.fullmatch(r"(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", s2)
    if m:
        y = int(m.group(1))
        if m.group(3):
            d = dt.date(y, int(m.group(2)), int(m.group(3)))
            return span(d, d + dt.timedelta(1))
        if m.group(2):
            mo = int(m.group(2))
            last = calendar.monthrange(y, mo)[1]
            return span(dt.date(y, mo, 1), dt.date(y, mo, last) + dt.timedelta(1))
        return span(dt.date(y, 1, 1), dt.date(y + 1, 1, 1))
    raise QueryError("无法识别的日期：%s" % s)


def _parse_dm(v):
    v = v.strip()
    if ".." in v.replace("...", ".."):
        a, b = v.split("..", 1)
        b = b.lstrip(".")
        return (_date_range(a)[0] if a else None, _date_range(b)[1] if b else None)
    for op in (">=", "<=", ">", "<"):
        if v.startswith(op):
            a, b = _date_range(v[len(op):])
            return {">=": (a, None), ">": (b, None), "<=": (None, b), "<": (None, a)}[op]
    return _date_range(v)


def parse_term(tok):
    neg = False
    while tok[:1] in ("!", "-") and len(tok) > 1:
        neg = not neg
        tok = tok[1:]
    low = tok.lower()
    m = re.match(r"^([a-z]+):(.*)$", low)
    if m and m.group(1) in ("ext", "path", "name", "content", "kind", "type", "size", "dm",
                            "file", "folder", "review", "ai", "parent", "depth", "empty", "dupe",
                            "文件", "文件夹"):
        key = m.group(1)
        val = _unquote(tok[len(key) + 1:])
        if key == "ext":
            exts = [e.strip().lstrip(".").lower() for e in re.split(r"[;,]", val) if e.strip()]
            if not exts:
                raise QueryError("ext: 后面要写扩展名，例如 ext:pdf;docx")
            return Term("ext", ["." + e for e in exts], neg)
        if key == "path":
            return Term("pathkw", val, neg) if val else None
        if key == "parent":
            return Term("parent", val, neg) if val else None
        if key == "depth":
            dm = re.fullmatch(r"(<=|>=|<|>|=)?(\d+)", val.strip())
            if not dm:
                raise QueryError("depth: 格式示例：depth:3 或 depth:<=2")
            op, n = dm.group(1) or "=", int(dm.group(2))
            return Term("depth", (op, n), neg)
        if key == "empty":
            return Term("empty", None, neg)
        if key == "dupe":
            return Term("dupe", None, neg)
        if key in ("name", "content"):
            return Term(key, val, neg) if val else None
        if key in ("kind", "type"):
            k = KIND_ALIASES.get(val.lower(), val)
            return Term("kindf", k, neg)
        if key == "size":
            return Term("size", _parse_size(val), neg)
        if key == "dm":
            return Term("dm", _parse_dm(val), neg)
        if key in ("file", "文件"):
            return Term("file", None, neg) if not val else Term("text", val, neg)
        if key in ("folder", "文件夹"):
            return Term("folder", None, neg) if not val else Term("text", val, neg)
        if key == "review":
            return Term("review", None, neg)
        if key == "ai":
            return Term("ai", None, neg)
    val = _unquote(tok)
    if not val:
        return None
    if "*" in val or "?" in val:
        return Term("wild", val, neg)
    if "\\" in val or "/" in val:
        return Term("path", val, neg)
    return Term("text", val, neg)


def parse(q):
    """返回 [[Term, Term(或)], ...]：外层 AND，内层 OR。"""
    groups, cur, want_or = [], None, False
    for tok in tokenize(q or ""):
        if tok == "|":
            want_or = True
            continue
        t = parse_term(tok)
        if t is None:
            continue
        if want_or and groups:
            groups[-1].append(t)
        else:
            groups.append([t])
        want_or = False
    return groups


def text_terms(groups):
    """用于高亮和摘要的正向关键词。"""
    out = []
    for g in groups:
        for t in g:
            if not t.neg and t.kind in ("text", "name", "content", "pathkw", "path"):
                out.append(t.value)
    return out
