"""从各类文件中读取文字。只读，不修改任何原始文件。"""
import os
import re
import sys
import threading

TEXT_EXT = {".txt", ".csv", ".tsv", ".md", ".markdown", ".rst", ".tex", ".log", ".json", ".xml",
            ".yaml", ".yml", ".ini", ".cfg", ".conf", ".toml", ".properties", ".sql",
            # 代码
            ".py", ".js", ".ts", ".jsx", ".tsx", ".vue", ".java", ".kt", ".swift", ".c", ".cc", ".cpp",
            ".h", ".hpp", ".cs", ".go", ".rs", ".rb", ".php", ".css", ".scss", ".sh", ".bat", ".ps1", ".m", ".r"}
HTML_EXT = {".html", ".htm", ".xhtml", ".shtml"}
SUB_EXT = {".srt", ".vtt", ".ass", ".ssa", ".lrc"}          # 字幕、歌词
ODF_EXT = {".odt", ".ods", ".odp"}                          # WPS / LibreOffice 的开放文档格式
DOCX_EXT = {".docx", ".docm", ".dotx"}
OLD_OFFICE_EXT = {".doc", ".wps", ".rtf"}
XLSX_EXT = {".xlsx", ".xlsm", ".xltx"}
XLS_EXT = {".xls", ".et"}
PPTX_EXT = {".pptx", ".pptm", ".ppsx", ".potx"}
PDF_EXT = {".pdf"}
OFD_EXT = {".ofd"}                                          # 国产版式文件：电子发票、公文常用
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}

ALL_EXT = (TEXT_EXT | HTML_EXT | SUB_EXT | ODF_EXT | DOCX_EXT | OLD_OFFICE_EXT | XLSX_EXT | XLS_EXT
           | PPTX_EXT | PDF_EXT | OFD_EXT | IMAGE_EXT)

MAX_CHARS = 1_000_000  # 单个文件最多保留的文字数，防止索引过大；超出时在说明里写明
CUT_NOTE = "内容太长，只收录了前 %d 万字" % (MAX_CHARS // 10000)


def kind_of(ext):
    if ext in IMAGE_EXT | {".gif", ".heic", ".svg", ".ico"}:
        return "图片"
    if ext in PDF_EXT:
        return "PDF"
    if ext in XLSX_EXT | XLS_EXT | {".csv", ".tsv", ".numbers", ".ods"}:
        return "表格"
    if ext in PPTX_EXT | {".ppt", ".pps", ".key", ".odp", ".dps"}:
        return "演示"
    if ext in DOCX_EXT | OLD_OFFICE_EXT | OFD_EXT | {".pages", ".odt"}:
        return "文档"
    if ext in TEXT_EXT | HTML_EXT | SUB_EXT:
        return "文本"
    return "其他"


class Result:
    def __init__(self, text="", method="text", conf=None, note=""):
        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS]
            note = (note + "；" if note else "") + CUT_NOTE
        self.text = text
        self.method = method      # text / ocr / mixed / name
        self.conf = conf          # OCR 平均置信度 0~1，未用 OCR 时为 None
        self.note = note


# 读取程序的版本：升级后支持了新格式或修好了读取问题时加 1，
# 已有索引里“读取失败”的文件、REREAD_ON_UPGRADE 里的类型会在下次更新时自动重读一次。
VERSION = 4


def reread_on_upgrade(ext, method, note, old_version, settings):
    """读取程序升级后，这个（没有变化的）文件要不要重读一次。只挑读法确实改进了的，不重做已有的 OCR。"""
    note = note or ""
    if old_version < 3 and (ext in (".doc", ".wps") or "旧版 doc" in note):
        return True                             # 版本 3：旧版 doc 改为直接解析（以前 macOS 上可能读成乱码）
    if old_version < 4:                         # 版本 4：补上页眉、文本框、备注、图片里的字等
        if ext in DOCX_EXT | PPTX_EXT:
            return True
        if ext in PDF_EXT:                      # 有文字的 PDF 很快；扫描件只重读当时超过页数上限的
            return method == "text" or ("OCR %d 页" % int(settings.get("max_ocr_pages", 30))) in note
    return False


# ---------------- OCR ----------------
# 建索引时多个线程同时读取文件：每个线程各用一个 OCR 引擎（引擎内部不是线程安全的），
# 并按线程数分配 CPU 核心，避免互相抢占。
_tls = threading.local()
OCR_THREADS = 0          # 每个引擎用的 CPU 线程数；0 = 自动（最多 2 个，不占满整台电脑）
OCR_HOOK = None          # 建索引时设为 CPU 限速器：每次 OCR 前先看看 CPU 是否超额
OCR_ENGINE = "auto"      # auto：组合识别（系统自带 + 内置补认）；system：只用系统自带；builtin：只用内置 OCR

# PDF 库（PyMuPDF）不是线程安全的：打开、取文字、渲染页面都要排队；OCR 本身可以并行
FITZ_LOCK = threading.RLock()
# 旧版 doc（Windows 调用 Word / WPS）同时开多个会很慢且不稳定：排队
_OLD_OFFICE_LOCK = threading.Lock()


def get_ocr():
    eng = getattr(_tls, "ocr", None)
    n = OCR_THREADS if OCR_THREADS > 0 else max(1, min(2, (os.cpu_count() or 2) // 2))
    if eng is None or getattr(_tls, "ocr_threads", None) != n:
        from rapidocr_onnxruntime import RapidOCR
        try:
            import cv2
            cv2.setNumThreads(n)      # 图片缩放等处理也别占满 CPU
        except Exception:
            pass
        # inter_op 也限制为 1：否则 ONNX Runtime 会按 CPU 核心数再开一批线程
        try:
            eng = RapidOCR(intra_op_num_threads=n, inter_op_num_threads=1)
        except TypeError:
            eng = RapidOCR(intra_op_num_threads=n)
        _tls.ocr, _tls.ocr_threads = eng, n
    return eng


def _shrink(img, max_side):
    """把很大的照片缩小，加快识别。img 为 numpy 数组。"""
    import cv2
    h, w = img.shape[:2]
    m = max(h, w)
    if m <= max_side:
        return img
    s = max_side / m
    return cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)


import components  # noqa: E402
import sysocr  # noqa: E402

# OCR_ENGINE：auto = 组合识别（系统自带的先认，没把握的行再用内置 OCR 补，推荐）；
#             system = 只用系统自带；builtin = 只用内置 OCR
WEAK = 0.85              # 一行的“把握分”低于这个，就让内置 OCR 再认一遍
STATS = {"system_lines": 0, "fixed_lines": 0, "rechecked_lines": 0, "builtin_full": 0, "found_missing": 0}
_stats_lock = threading.Lock()


def _count(k, n=1):
    with _stats_lock:
        STATS[k] += n


def vision_available():
    """系统自带的文字识别能不能用（Mac：Vision；Windows：Windows.Media.Ocr 中文）。"""
    return sysocr.available()


def ocr_engine_name():
    """实际使用的识别方式：combo / system / builtin。"""
    if OCR_ENGINE == "builtin" or not sysocr.available():
        return "builtin"
    return "system" if OCR_ENGINE == "system" else "combo"


_COMMON = None


def _common_chars():
    """常用汉字（GB2312 一级字库，3755 个）和中文标点。"""
    global _COMMON
    if _COMMON is None:
        cs = set()
        for hi in range(0xB0, 0xD8):
            for lo in range(0xA1, 0xFF):
                try:
                    cs.add(bytes([hi, lo]).decode("gb2312"))
                except UnicodeDecodeError:
                    pass
        cs.update("，。、：；？！“”‘’（）《》【】—…·％￥〔〕「」『』〈〉～")
        # 常见符号：① ② …、箭头、¥ × ÷ ± ° ℃ 等
        cs.update(chr(c) for c in list(range(0x2460, 0x24FF)) + list(range(0x2190, 0x21FF)) + list(range(0x00A0, 0x0100))
                  + list(range(0x2100, 0x2150)) + list(range(0x2160, 0x2180)) + list(range(0x3220, 0x3250)))
        _COMMON = cs
    return _COMMON


def line_quality(text, box=None, conf=None):
    """一行识别结果的“把握分”（0～1）：
    - 常用字、英文、数字、标点占多少（认错的字往往是生僻字或怪符号）；
    - 引擎给的置信度（Windows 不给，就只看文字本身）；
    - 这一行有多宽、认出了几个字（框很宽、字很少，多半漏了字）。"""
    t = "".join((text or "").split())
    if not t:
        return 0.0
    common = _common_chars()
    good = sum(1 for c in t if (c.isascii() and c.isprintable()) or c in common)
    q = (good / len(t)) ** 2                  # 平方：一行里只要有一个怪字，分数就明显下降
    if conf is not None:
        q *= min(1.0, float(conf) / 0.8)
    if box is not None:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        cjk = sum(1 for c in t if "\u4e00" <= c <= "\u9fff")
        if h > 4 and cjk >= len(t) * 0.6 and w > h * 3 and len(t) < w / (h * 1.15) * 0.5:
            q *= 0.7
    return q


def _bounds(box):
    xs = [p[0] for p in box]
    ys = [p[1] for p in box]
    return min(xs), min(ys), max(xs), max(ys)


def _builtin_lines(img):
    """内置 OCR 整张认（不做方向判断：办公文件基本都是正的，省一点 CPU）。"""
    res, _ = get_ocr()(img, use_cls=False)
    return [(box, text, float(score)) for box, text, score in (res or [])]


def _rec_boxes(img, boxes):
    """只把这几行裁出来交给内置 OCR 认，不用整张重认（一行约 0.03～0.1 秒，整张要几秒）。"""
    H, W = img.shape[:2]
    crops, keep = [], []
    for i, box in enumerate(boxes):
        x0, y0, x1, y1 = (int(round(v)) for v in _bounds(box))
        h = max(1, y1 - y0)
        py, px = max(2, int(h * 0.15)), max(2, int(h * 0.3))
        c = img[max(0, y0 - py):min(H, y1 + py), max(0, x0 - px):min(W, x1 + px)]
        if c.size and c.shape[0] >= 4 and c.shape[1] >= 4:
            crops.append(c)
            keep.append(i)
    out = [("", 0.0)] * len(boxes)
    if not crops:
        return out
    eng = get_ocr()
    try:
        rec, _ = eng.text_rec(crops)
        res = [(r[0], float(r[1])) for r in rec]
    except Exception:
        res = []
        for c in crops:
            r, _ = eng(c, use_det=False, use_cls=False)
            res.append((r[0][0], float(r[0][1])) if r else ("", 0.0))
    for i, r in zip(keep, res):
        out[i] = r
    return out


def _covered(box, boxes):
    """box 的中心是否落在已有的某一行里。"""
    x0, y0, x1, y1 = _bounds(box)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for b in boxes:
        a0, b0, a1, b1 = _bounds(b)
        pad = (b1 - b0) * 0.3
        if a0 - pad <= cx <= a1 + pad and b0 - pad <= cy <= b1 + pad:
            return True
    return False


def _combo(img, sys_lines):
    """组合识别：系统自带的结果为主，没把握的行用内置 OCR 补认，取更好的那个；
    看起来漏了字时，再用内置 OCR 找一遍文字位置，把漏掉的行补上。"""
    out = []
    weak = []
    for i, (b, t, c) in enumerate(sys_lines):
        q = line_quality(t, b, c)
        out.append((b, t, c if c is not None else q))
        if q < WEAK:
            weak.append(i)
    _count("system_lines", len(sys_lines))
    if weak:
        _count("rechecked_lines", len(weak))
        for i, (t2, s2) in zip(weak, _rec_boxes(img, [sys_lines[i][0] for i in weak])):
            b, t, c = sys_lines[i]
            if line_quality(t2, b, s2) > line_quality(t, b, c):
                out[i] = (b, t2, s2)
                _count("fixed_lines")
    # 认出的字很少、或者没把握的行很多：可能有整行漏掉了 → 内置 OCR 找一遍文字位置（只找位置，很快）
    total = sum(len(t) for _, t, _ in out)
    if total < 8 or len(weak) > len(out) * 0.3:
        boxes = get_ocr()(img, use_cls=False, use_rec=False)[0] or []
        missing = [bx for bx in boxes if not _covered(bx, [o[0] for o in out])]
        if missing:
            for bx, (t2, s2) in zip(missing, _rec_boxes(img, missing)):
                if t2.strip() and s2 >= 0.5:
                    out.append((bx, t2, s2))
                    _count("found_missing")
    return out


def ocr_array(img, max_side=1600):
    """返回 (文字, 平均置信度)。"""
    if OCR_HOOK is not None:
        OCR_HOOK()
    img = _shrink(img, max_side)
    how = ocr_engine_name()
    result = None
    if how != "builtin":
        try:
            sys_lines = sysocr.recognize(img)
        except Exception:
            sys_lines = None                  # 系统识别出错：改用内置 OCR
        if sys_lines:
            result = sys_lines if how == "system" else _combo(img, sys_lines)
            if how == "system":
                result = [(b, t, c if c is not None else line_quality(t, b)) for b, t, c in result]
        elif sys_lines is not None and how == "system":
            result = []
    if result is None:
        # 只用内置；或者系统一个字都没认出来（很模糊、很小的字它不敏感）：内置 OCR 整张认。
        # 没有字的照片，内置 OCR 只做“找文字位置”这一步，很快。
        result = _builtin_lines(img)
        _count("builtin_full")
    if not result:
        return "", 0.0
    # 按行排序：先按纵坐标分组，再按横坐标
    items = []
    for box, text, score in result:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        items.append((sum(ys) / 4, min(xs), max(ys) - min(ys), text, float(score)))
    items.sort(key=lambda t: (t[0], t[1]))
    lines, cur, cur_y, cur_h = [], [], None, 0
    for y, x, h, text, score in items:
        if cur_y is not None and abs(y - cur_y) > max(cur_h, h) * 0.6:
            lines.append(cur)
            cur = []
        if not cur:
            cur_y, cur_h = y, h
        cur.append((x, text))
    if cur:
        lines.append(cur)
    out = "\n".join(" ".join(t for _, t in sorted(line)) for line in lines)
    total = sum(len(t[3]) for t in items) or 1
    conf = sum(t[4] * len(t[3]) for t in items) / total  # 按字数加权
    return out, conf


# ---------- 名称已经说明了内容的图片 / 扫描件：不做 OCR ----------
SKIP_NOTE = "名称已说明内容，未做 OCR"
NEED_NOTE = "文字识别组件还没下载，未做 OCR"     # 组件下载好以后，这些文件会自动补做
# 相机、手机、截图、聊天软件自动起的名字：看不出内容
_AUTO_NAME_RE = re.compile(
    r"(heic|heif|jpe?g|png|img|dsc|dscn|dcim|pxl|mvimg|photo|image|picture|pic|screenshot|screen shot|scan|scanned|snapshot|"
    r"wechat|weixin|mmexport|wx_camera|qq|tim|camera|capture|clip|untitled|copy|new|"
    r"微信图片|微信截图|屏幕截图|截屏|截图|扫描件|扫描|照片|图片|图像|相片|未命名|未标题|新建|副本|拷贝|"
    r"扫描全能王|CamScanner|全能扫描王|编辑|修改|最终|final|edit|v\d+)", re.I)
_TIME_RE = re.compile(r"(上半年|下半年|上学期|下学期|学期|季度|[春夏秋冬]季|星期[一二三四五六日天]|周[一二三四五六日]|"
                      r"第?[一二三四五六七八九十\d]+(?:季度|周|月份|月|日|号|期)|今天|昨天|前天|本周|上周|本月|上月|"
                      r"年度|年份|年|月份|月|日)")
# 太笼统的文件夹名：看不出里面是什么
GENERIC_DIRS = {
    "desktop", "桌面", "downloads", "下载", "download", "pictures", "图片", "photos", "照片", "相册", "相片",
    "dcim", "camera", "camera roll", "100apple", "images", "image", "img", "pics", "pic", "screenshots", "截图",
    "屏幕截图", "documents", "文档", "我的文档", "my documents", "我的图片", "新建文件夹", "new folder",
    "未命名文件夹", "untitled folder", "temp", "tmp", "临时", "其他", "其它", "杂项", "misc", "others", "备份",
    "backup", "wechat files", "file", "files", "filestorage", "image", "msgattach", "attachments", "附件",
    "接收文件", "received files", "qq", "tencent files", "微信", "wechat", "扫描", "扫描件", "scans", "scan",
    "onedrive", "icloud drive", "dropbox", "users", "home", "资料", "文件", "数据", "data", "新建", "工作",
}


def _meaningful(text):
    """去掉日期、编号、相机前缀等以后，还剩下像样的文字（2 个以上汉字，或 4 个以上字母）。"""
    t = _AUTO_NAME_RE.sub(" ", text)
    t = _TIME_RE.sub(" ", t)                  # “2025下半年”“五月”“第3周”只是时间，看不出内容
    t = re.sub(r"[\d_\-—.,，。()（）\[\]【】{}#@&+=~·\s]+", " ", t)
    cjk = re.findall(r"[\u4e00-\u9fff]", t)
    latin = re.findall(r"[A-Za-z]{3,}", t)
    return len(cjk) >= 2 or sum(len(w) for w in latin) >= 4


def name_explains(path, roots=()):
    """文件名或所在文件夹已经能说明这是什么 → 返回说明（用来代替 OCR 的文字）；看不出来返回 None。
    例如“2024 秋季运动会/IMG_3307.jpg”→ 所在文件夹“2024 秋季运动会”；“张三身份证正面.jpg”→ 文件名本身。"""
    stem = os.path.splitext(os.path.basename(path))[0]
    if _meaningful(stem):
        return ""                              # 文件名已经能搜到，不用另外记
    stop = {os.path.normcase(os.path.normpath(r)) for r in roots}
    d = os.path.dirname(path)
    for _ in range(2):                         # 往上看两层：所在文件夹、上一级文件夹
        if not d or os.path.normcase(os.path.normpath(d)) in stop:
            break
        name = os.path.basename(d.rstrip("\\/"))
        if not name:
            break
        if name.strip().lower() not in GENERIC_DIRS and _meaningful(name):
            return "【所在文件夹】" + name
        d = os.path.dirname(d)
    return None


def _skip_ocr(path, settings):
    """按“OCR 策略”判断这个文件要不要跳过 OCR。返回 None = 要识别；字符串 = 跳过（作为可搜索的说明文字）。"""
    if settings.get("ocr_mode", "smart") != "smart":
        return None
    return name_explains(path, settings.get("roots", ()))


def read_image_file(path):
    """cv2.imread 不支持中文路径，所以先读字节再解码。"""
    import numpy as np
    import cv2
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        # 部分 tif / webp 等用 Pillow 兜底
        from PIL import Image
        with Image.open(path) as im:
            img = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)
    return img


# ---------------- 各类格式 ----------------
def _read_text(path):
    limit = MAX_CHARS * 4 + 4                   # 一个字最多 4 个字节：读这么多一定够
    with open(path, "rb") as f:
        raw = f.read(limit)
    return _decode(raw, cut=len(raw) == limit)


def _decode(raw, cut=False):
    """cut=True：后面还有没读的，末尾可能正好切在一个字中间，不能因此当成别的编码。"""
    import codecs
    for enc in ("utf-8-sig", "gb18030", "utf-16"):
        try:
            return codecs.getincrementaldecoder(enc)().decode(raw, final=not cut)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def _read_html(path):
    """网页：去掉标签、脚本和样式，只留正文文字。"""
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.out, self.skip = [], 0

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style", "noscript"):
                self.skip += 1
            elif tag in ("br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "title"):
                self.out.append("\n")

        def handle_endtag(self, tag):
            if tag in ("script", "style", "noscript") and self.skip:
                self.skip -= 1

        def handle_data(self, data):
            if not self.skip:
                self.out.append(data)
    p = P()
    p.feed(_read_text(path))
    p.close()
    lines = (" ".join(x.split()) for x in "".join(p.out).splitlines())
    return "\n".join(x for x in lines if x)


def _read_subtitle(path):
    """字幕 / 歌词：去掉序号、时间轴和样式代码，只留台词。"""
    import re
    out = []
    for line in _read_text(path).splitlines():
        t = line.strip()
        if not t or t.isdigit() or "-->" in t or t.upper().startswith(("WEBVTT", "NOTE")):
            continue
        if t.startswith("Dialogue:"):                       # .ass / .ssa
            t = t.split(",", 9)[-1]
        elif t.startswith("[") and ("Script Info" in t or "Styles" in t or "Events" in t):
            continue
        elif ":" in t.split(" ")[0] and t.split(":")[0] in ("Style", "Format", "ScriptType", "PlayResX", "PlayResY",
                                                              "Title", "WrapStyle", "Collisions"):
            continue
        t = re.sub(r"\{[^}]*\}|<[^>]+>|^\[[0-9:.]+\]", "", t).replace("\\N", " ").strip()   # 样式、标签、歌词时间
        if t:
            out.append(t)
    return "\n".join(out)


def _zip_xml_text(path, members):
    """直接从 Office 压缩包的 XML 里取文字（文件稍有损坏、标准库读不了时兜底）。"""
    import re
    import zipfile
    from html import unescape
    out = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for pat in members:
            pick = sorted((n for n in names if re.fullmatch(pat, n)),
                          key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)])
            for n in pick:
                xml = z.read(n).decode("utf-8", "ignore")
                xml = re.sub(r"<w:instrText[^>]*>.*?</w:instrText>", "", xml, flags=re.S)   # Word 域代码
                xml = re.sub(r"</(?:w:p|a:p|si)>", "\n", xml)                               # 段落 / 单元格
                xml = re.sub(r"<w:tab[^>]*/>|</w:tc>", " ", xml)
                out.append(unescape(re.sub(r"<[^>]+>", "", xml)))
    text = "\n".join(out)
    return "\n".join(" ".join(x.split()) for x in text.splitlines() if x.strip())


def _read_odf(path):
    import re
    from html import unescape
    import zipfile
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8", "ignore")
    xml = re.sub(r"</(?:text:p|text:h|table:table-row)>", "\n", xml)
    xml = re.sub(r"<text:(?:tab|s)[^>]*/>", " ", xml)
    xml = re.sub(r"<text:line-break/>", "\n", xml)
    text = unescape(re.sub(r"<[^>]+>", "", xml))
    return "\n".join(" ".join(x.split()) for x in text.splitlines() if x.strip())


def _sniff(path):
    """看文件头判断真实格式：'zip'（新版 Office）、'ole'（旧版 doc/xls/ppt）、'pdf' 或 ''。
    很多文件被改过扩展名，例如把旧版 .doc 直接改名成 .docx。"""
    with open(path, "rb") as f:
        head = f.read(8)
    if head.startswith(b"PK\x03\x04"):
        return "zip"
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "ole"
    if head.startswith(b"%PDF"):
        return "pdf"
    return ""


# ---------- Office 里容易漏掉的文字，以及贴进去的图片 ----------
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
IMG_NOTE = "张图片里的字没有识别"
MAX_DOC_IMAGES = 30          # 一个文档里最多识别多少张图片


def _xml_paras(root, ns=_W):
    """一段 XML 里每个段落自己的文字。文本框会同时存新旧两份，只取一份。"""
    out = []
    for p in root.iter(ns + "p"):
        if any(a.tag == _FALLBACK for a in p.iterancestors()):
            continue
        buf = []
        for e in p.iter(ns + "t", ns + "tab", ns + "br"):
            own = next(a for a in e.iterancestors() if a.tag == ns + "p")
            if own is p:                        # 嵌在这一段里的文本框，它的段落会单独数到
                buf.append(e.text or "" if e.tag == ns + "t" else " ")
        t = "".join(buf).strip()
        if t:
            out.append(t)
    return out


def _part_xml(part):
    from lxml import etree
    return etree.fromstring(part.blob, etree.XMLParser(resolve_entities=False, huge_tree=True))


def _diagram_text(part):
    """SmartArt 图示里的字。"""
    out = []
    for rel in part.rels.values():
        if not rel.is_external and rel.reltype.endswith("/diagramData"):
            out += _xml_paras(_part_xml(rel.target_part), _A)
    return out


def _part_images(part, settings, seen):
    """贴在这一部分里的图片（去掉图标之类的小图和重复的）。"""
    out = []
    small = int(settings.get("min_image_bytes", 15_000))
    for rel in part.rels.values():
        if rel.is_external or not rel.reltype.endswith("/image"):
            continue
        p = rel.target_part
        if str(p.partname) in seen or not re.search(r"\.(png|jpe?g|bmp|tiff?|webp)$", str(p.partname), re.I):
            continue
        seen.add(str(p.partname))
        if len(p.blob) >= small:
            out.append(p.blob)
    return out


def _with_images(text, images, path, settings):
    """文档里贴的图片：文档本身没什么字（多半是扫描件贴进去的）或设置为“全部识别”时做 OCR；其余的注明没有识别。"""
    n = len(images)
    if not n or not settings.get("ocr_enabled", True):
        return Result(text)
    mode_all = settings.get("ocr_mode", "smart") != "smart"
    if not mode_all and (len("".join(text.split())) >= 300 or _skip_ocr(path, settings) is not None):
        return Result(text, note="文档里有 %d %s" % (n, IMG_NOTE))
    if not components.ready():
        return Result(text, note="文档里的 %d 张图片：%s" % (n, NEED_NOTE))
    import numpy as np
    import cv2
    got, confs = [], []
    for i, blob in enumerate(images[:MAX_DOC_IMAGES], 1):
        img = cv2.imdecode(np.frombuffer(blob, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            continue
        t, c = ocr_array(img)
        if t.strip():
            got.append("【图片 %d·识别】\n%s" % (i, t))
            confs.append(c)
    note = "识别了文档里的 %d 张图片" % min(n, MAX_DOC_IMAGES)
    if n > MAX_DOC_IMAGES:
        note += "，另有 %d %s" % (n - MAX_DOC_IMAGES, IMG_NOTE)
    if not got:
        return Result(text, note=note)
    return Result("\n".join(([text] if text.strip() else []) + got), "mixed" if text.strip() else "ocr",
                  sum(confs) / len(confs), note)


def _read_docx(path, settings=None):
    import docx
    with open(path, "rb") as f:                 # 直接给路径时，个别扩展名会被拒绝
        d = docx.Document(f)
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            cells = []
            for c in row.cells:
                s = c.text.strip()
                if s and (not cells or cells[-1] != s):  # 合并单元格会重复
                    cells.append(s)
            if cells:
                parts.append(" | ".join(cells))
    body = d.element.body
    # 正文以外、容易漏掉的：内容控件、文本框、图示、页眉页脚、脚注
    have = set(parts)
    extra = []
    for tag in ("sdt", "txbxContent"):
        for el in body.iter(_W + tag):
            if not any(a.tag == _FALLBACK for a in el.iterancestors()):
                extra += _xml_paras(el)
    extra += _diagram_text(d.part)
    images = _part_images(d.part, settings or {}, set())
    for rel in d.part.rels.values():
        if not rel.is_external and rel.reltype.rsplit("/", 1)[-1] in ("header", "footer", "footnotes", "endnotes"):
            extra += _xml_paras(_part_xml(rel.target_part))
    for t in extra:
        if t not in have:
            have.add(t)
            parts.append(t)
    return _with_images("\n".join(parts), images, path, settings or {"ocr_enabled": False})


def _read_xlsx(path):
    f = open(path, "rb")                        # 给文件而不是路径：扩展名是 .xls、.et 的新版表格也能读
    try:
        return _read_xlsx_file(f)
    finally:
        f.close()


def _read_xlsx_file(f):
    import openpyxl
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    parts, n = [], 0
    try:
        for ws in wb.worksheets:
            parts.append("【工作表】" + ws.title)
            for row in ws.iter_rows(values_only=True):
                vals = [str(v) for v in row if v is not None and str(v).strip()]
                if vals:
                    line = " | ".join(vals)
                    parts.append(line)
                    n += len(line)
                    if n > MAX_CHARS:
                        return "\n".join(parts)
    finally:
        wb.close()
    return "\n".join(parts)


def _open_xls(path):
    import xlrd
    import xlrd.book
    real = xlrd.book.evaluate_name_formula
    if not getattr(real, "miwen", False):
        # “名称管理器”里有它算不了的公式时，xlrd 会整份放弃。我们只要单元格里的字，用不到这些名称，跳过即可
        def safe(*a, **k):
            try:
                real(*a, **k)
            except Exception:
                pass
        safe.miwen = True
        xlrd.book.evaluate_name_formula = safe
    quiet = open(os.devnull, "w")
    try:
        try:
            return xlrd.open_workbook(path, on_demand=True, logfile=quiet)
        except UnicodeDecodeError:              # 没写明编码的老文件：按中文编码再试
            return xlrd.open_workbook(path, on_demand=True, logfile=quiet, encoding_override="gb18030")
    finally:
        quiet.close()


def _read_fake_xls(path):
    """很多系统导出的“.xls”其实是网页或纯文字，只是用了 .xls 的扩展名。不是这种情况时返回 None。"""
    text = _read_text(path)
    head = text[:4000].lstrip("\ufeff \t\r\n").lower()
    if not head or "\0" in text[:4000] or _looks_binary(text):
        return None
    if head.startswith("<") or "<table" in head:
        return _read_html(path)
    return "\n".join(" | ".join(c.strip() for c in line.split("\t") if c.strip()) for line in text.splitlines() if line.strip())


def _read_xls(path):
    wb = _open_xls(path)
    parts, n = [], 0
    for sh in wb.sheets():
        parts.append("【工作表】" + sh.name)
        for r in range(sh.nrows):
            vals = [str(v) for v in sh.row_values(r) if str(v).strip()]
            if vals:
                line = " | ".join(vals)
                parts.append(line)
                n += len(line)
                if n > MAX_CHARS:
                    return "\n".join(parts)
    return "\n".join(parts)


def _read_pptx(path, settings=None):
    from pptx import Presentation
    with open(path, "rb") as f:
        prs = Presentation(f)
    parts, images, seen, words = [], [], set(), 0

    def walk(shapes):
        for shape in shapes:
            if hasattr(shape, "shapes"):        # 组合图形：里面还有图形
                walk(shape.shapes)
                continue
            if shape.has_text_frame and shape.text_frame.text.strip():
                parts.append(shape.text_frame.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
    for i, slide in enumerate(prs.slides, 1):
        parts.append("【第%d页】" % i)
        k = len(parts)
        walk(slide.shapes)
        parts += _diagram_text(slide.part)
        if slide.has_notes_slide:
            tf = slide.notes_slide.notes_text_frame
            if tf is not None and tf.text.strip():
                parts.append("【备注】" + tf.text)
        words += sum(len(x) for x in parts[k:])
        images += _part_images(slide.part, settings or {}, seen)
    res = _with_images("\n".join(parts) if words else "", images, path, settings or {"ocr_enabled": False})
    if not words and not res.text:              # 一个字都没有：仍保留页数标记
        res.text = "\n".join(parts)
    return res


def _read_ofd(path):
    """OFD（电子发票、公文）：压缩包里的 XML，按位置把文字拼成行。"""
    import zipfile
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=False, huge_tree=True)
    pages = []
    images = 0
    with zipfile.ZipFile(path) as z:
        def order(n):
            return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)]
        names = sorted((n for n in z.namelist() if re.search(r"/(Pages|Tpls)/.*\.xml$", n, re.I)), key=order)
        for name in names:
            items = []
            for el in etree.fromstring(z.read(name), parser).iter():
                tag = el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""
                if tag == "ImageObject":
                    images += 1
                if tag != "TextObject":
                    continue
                t = "".join(c.text or "" for c in el.iter() if isinstance(c.tag, str) and c.tag.endswith("TextCode"))
                try:
                    x, y, _w, h = (float(v) for v in el.get("Boundary", "").split())
                except ValueError:
                    x, y, h = 0, len(items), 1
                if t.strip():
                    items.append((y, x, h, t.strip()))
            items.sort()
            lines, cur, top = [], [], None
            for y, x, h, t in items:
                if top is not None and y - top > max(1.0, h * 0.5):
                    lines.append(cur)
                    cur = []
                if not cur:
                    top = y
                cur.append((x, t))
            if cur:
                lines.append(cur)
            if lines:
                pages.append("\n".join(" ".join(t for _, t in sorted(line)) for line in lines))
    if not pages and images:
        return Result("", "text", note="这份 OFD 里是图片，图片里的字没有识别")
    return Result("\n".join(pages))


def _page_is_scan(page, n_text):
    """有一点文字（例如电子页眉、页码），但整页其实是一张图：仍要做 OCR。"""
    if n_text >= 150:
        return False
    try:
        whole = abs(page.rect.width * page.rect.height) or 1
        return any((b[2] - b[0]) * (b[3] - b[1]) > whole * 0.4
                   for b in (i["bbox"] for i in page.get_image_info()))
    except Exception:
        return False


def _read_old_office(path):
    # 先直接解析 Word 97-2003 格式（不依赖 Word / WPS / textutil，快，各系统一样）
    if _sniff(path) == "ole":
        try:
            text = _read_word97(path)
            if text.strip():
                return text
        except Exception:
            pass
    if sys.platform == "win32":
        with _OLD_OFFICE_LOCK:
            text = _read_old_office_impl(path)
    else:
        text = _read_old_office_impl(path)
    if _looks_binary(text):
        raise RuntimeError("无法识别这份文档的格式（可能已加密或损坏）")
    return text


def _looks_binary(text):
    """转换工具读不懂时会把文件原始字节当文字返回：大量控制字符、私用区字符 → 视为失败。"""
    sample = text[:4000]
    if not sample.strip():
        return False
    bad = sum(1 for ch in sample if (ord(ch) < 32 and ch not in "\t\n\r") or 0xE000 <= ord(ch) <= 0xF8FF
              or ch in "\ufffd")
    return bad > len(sample) * 0.05


_FIELD_RE = re.compile("\x13[^\x13\x14\x15]*\x14([^\x13\x14\x15]*)\x15|\x13[^\x13\x14\x15]*\x15")


def _read_word97(path):
    """解析 Word 97-2003 二进制文档（.doc，以及兼容这种格式的 WPS 文档）的正文文字。
    按“片段表”（piece table）取出每一段文字：压缩片段是单字节编码，其余是 UTF-16。"""
    import struct
    import olefile
    with olefile.OleFileIO(path) as ole:
        if not ole.exists("WordDocument"):
            raise RuntimeError("不是 Word 文档")
        wd = ole.openstream("WordDocument").read()
        ident, = struct.unpack_from("<H", wd, 0)
        flags, = struct.unpack_from("<H", wd, 0x0A)
        if ident != 0xA5EC:
            raise RuntimeError("不是 Word 97-2003 格式")
        if flags & 0x0100:
            raise RuntimeError("文档已加密")
        table_name = "1Table" if flags & 0x0200 else "0Table"
        if not ole.exists(table_name):
            raise RuntimeError("缺少文字表")
        table = ole.openstream(table_name).read()
    pos = 32
    csw, = struct.unpack_from("<H", wd, pos)
    pos += 2 + csw * 2
    cslw, = struct.unpack_from("<H", wd, pos)
    pos += 2 + cslw * 4
    pos += 2                                     # cbRgFcLcb
    fc_clx, lcb_clx = struct.unpack_from("<II", wd, pos + 33 * 8)
    clx = table[fc_clx:fc_clx + lcb_clx]
    i = 0
    while i < len(clx) and clx[i] == 0x01:       # 跳过格式信息（Prc）
        cb, = struct.unpack_from("<H", clx, i + 1)
        i += 3 + cb
    if i >= len(clx) or clx[i] != 0x02:
        raise RuntimeError("找不到文字片段表")
    lcb, = struct.unpack_from("<I", clx, i + 1)
    plc = clx[i + 5:i + 5 + lcb]
    n = (lcb - 4) // 12
    cps = struct.unpack_from("<%dI" % (n + 1), plc, 0)
    parts = []
    for k in range(n):
        fc, = struct.unpack_from("<I", plc, 4 * (n + 1) + k * 8 + 2)
        count = cps[k + 1] - cps[k]
        if count <= 0:
            continue
        if fc & 0x40000000:
            off = (fc & 0x3FFFFFFF) // 2
            parts.append(wd[off:off + count].decode("cp1252", "replace"))
        else:
            parts.append(wd[fc:fc + count * 2].decode("utf-16-le", "replace"))
    text = "".join(parts)
    for _ in range(3):                           # 域代码：保留显示结果，去掉指令（可能嵌套）
        text = _FIELD_RE.sub(lambda m: m.group(1) or "", text)
    text = text.replace("\r", "\n").replace("\x07", "\t").replace("\x0b", "\n").replace("\x0c", "\n")
    text = re.sub("[\x00-\x08\x0e-\x1f\x13-\x15]", "", text)
    return re.sub("\n{3,}", "\n\n", text)


def _read_old_office_impl(path):
    """旧版 .doc/.wps/.rtf。
    Windows：借助本机已安装的 Word 或 WPS（只读打开）；
    macOS：用系统自带的 textutil 转换（支持 .doc / .rtf，不支持 .wps）。"""
    if sys.platform == "darwin":
        import subprocess
        if path.lower().endswith(".wps"):
            raise RuntimeError("macOS 下无法读取 .wps，只索引文件名")
        r = subprocess.run(["textutil", "-convert", "txt", "-stdout", path],
                           capture_output=True, timeout=60)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode("utf-8", "ignore")[:150] or "textutil 转换失败")
        return r.stdout.decode("utf-8", "ignore")
    if sys.platform != "win32":
        raise RuntimeError("此系统不支持读取旧版 doc/wps")
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    app = None
    try:
        for prog in ("Word.Application", "KWPS.Application", "WPS.Application"):
            try:
                app = win32com.client.DispatchEx(prog)
                break
            except Exception:
                continue
        if app is None:
            raise RuntimeError("未找到 Word 或 WPS，无法读取旧版 doc 文件")
        app.Visible = False
        app.DisplayAlerts = 0
        doc = app.Documents.Open(os.path.abspath(path), ReadOnly=True, PasswordDocument="miwen",   # 有密码的直接报错，不弹看不见的密码框卡住
                                 ConfirmConversions=False, AddToRecentFiles=False, Visible=False)
        try:
            return doc.Content.Text
        finally:
            doc.Close(SaveChanges=0)
    finally:
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()


def _fitz():
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    return fitz


PAGE_SEP = "\u2029"     # PDF 每页之间放一个看不见的分页符：搜索结果据此显示“第 N 页”


def _render(page, dpi):
    """把 PDF 的一页渲染成 BGR 图片（PDF 库不是线程安全的，要排队）。"""
    import numpy as np
    with FITZ_LOCK:
        pix = page.get_pixmap(dpi=dpi)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        if pix.n == 4:
            img = img[:, :, :3]
        return img[:, :, ::-1].copy()  # RGB → BGR（复制后与 PDF 库无关，可以并行识别）


def _read_pdf(path, settings):
    fitz = _fitz()
    import numpy as np
    max_ocr_pages = int(settings.get("max_ocr_pages", 30))
    dpi = int(settings.get("ocr_dpi", 200))
    with FITZ_LOCK:
        doc = fitz.open(path)
        n_pages = doc.page_count
    parts, confs, ocr_pages, text_pages = [], [], 0, 0
    skip_label = _skip_ocr(path, settings)
    skipped = need = over = 0
    can_ocr = components.ready()
    try:
        for i in range(n_pages):
            if OCR_HOOK is not None and i % 20 == 19:
                OCR_HOOK()                        # 页数很多时中途报个到，也让限速生效
            with FITZ_LOCK:
                page = doc[i]
                t = page.get_text("text").strip()
                scan = len(t) < 20 or _page_is_scan(page, len(t))
            if i:
                parts.append(PAGE_SEP)            # 每页前面一个分页符（空白页也算一页，页码才对得上）
            if not scan:
                parts.append(t)
                text_pages += 1
                continue
            # 没有文字层的页面（扫描件）→ 本地 OCR
            if not settings.get("ocr_enabled", True) or ocr_pages >= max_ocr_pages or skip_label is not None:
                if t:
                    parts.append(t)
                if skip_label is not None:
                    skipped += 1
                elif settings.get("ocr_enabled", True):
                    over += 1
                continue
            if not can_ocr:
                if t:
                    parts.append(t)
                need += 1
                continue
            low = min(dpi, 150)
            o, c = ocr_array(_render(page, low), max_side=2200)
            # 低清晰度认得没把握（字多但置信度低）→ 用设置的清晰度重认一次，取更好的
            if dpi > low and o and c < float(settings.get("low_conf", 0.85)):
                o2, c2 = ocr_array(_render(page, dpi), max_side=2200)
                if c2 > c:
                    o, c = o2, c2
            ocr_pages += 1
            if t and "".join(t.split()) not in "".join(o.split()):
                parts.append(t)                  # 页眉等原有的文字也留着
            if o:
                parts.append("【第%d页·识别】\n%s" % (i + 1, o))
                confs.append(c)
    finally:
        with FITZ_LOCK:
            doc.close()
    text = "\n".join(parts)
    if not text.replace(PAGE_SEP, "").strip():
        text = ""
    if need:
        return Result(text, "text" if text_pages else "name", note="%d 页扫描页：%s" % (need, NEED_NOTE))
    if ocr_pages == 0:
        if skipped and not text_pages:          # 整份都是扫描页，名称已经说明了内容
            return Result(((skip_label + "\n") if skip_label else "") + text, "name", note=SKIP_NOTE)
        if skipped:
            return Result(text, "text", note="%d 页扫描页未做 OCR（名称已说明内容）" % skipped)
        return Result(text, "text")
    conf = sum(confs) / len(confs) if confs else 0.0
    method = "mixed" if text_pages else "ocr"
    note = "OCR %d 页" % ocr_pages
    if over:
        note = "只识别了前 %d 页扫描页，后面还有 %d 页没有识别（可在“设置 → 常规”里调高页数）" % (ocr_pages, over)
    return Result(text, method, conf, note)


def _office(path, ext, settings):
    """新版 Office：先看真实格式（改过扩展名的旧版文件转去旧版读取），标准库读不了时直接从 XML 取文字。"""
    real = _sniff(path)
    if real == "ole":
        if ext in XLSX_EXT:
            return Result(_read_xls(path), note="实际是旧版 xls 格式")
        if ext in DOCX_EXT and settings.get("old_office_enabled", True):
            return Result(_read_old_office(path), note="实际是旧版 doc 格式")
        raise RuntimeError("文件实际是旧版 Office 格式（扩展名被改过），无法读取")
    if real == "pdf":
        return _read_pdf(path, settings)
    readers = {"docx": (_read_docx, [r"word/document\.xml", r"word/(?:header|footer|footnotes)\d*\.xml"]),
               "xlsx": (_read_xlsx, [r"xl/sharedStrings\.xml"]),
               "pptx": (_read_pptx, [r"ppt/slides/slide\d+\.xml", r"ppt/notesSlides/notesSlide\d+\.xml"])}
    key = "docx" if ext in DOCX_EXT else "xlsx" if ext in XLSX_EXT else "pptx"
    fn, members = readers[key]
    try:
        return Result(fn(path)) if key == "xlsx" else fn(path, settings)
    except Exception as e:
        if real != "zip":
            raise
        text = _zip_xml_text(path, members)
        if not text.strip():
            raise RuntimeError(str(e)[:150] or type(e).__name__)
        return Result(text, note="文件结构有小问题，已直接读取其中文字")


def extract(path, settings):
    ext = os.path.splitext(path)[1].lower()
    if ext in TEXT_EXT:
        return Result(_read_text(path))
    if ext in HTML_EXT:
        return Result(_read_html(path))
    if ext in SUB_EXT:
        return Result(_read_subtitle(path))
    if ext in ODF_EXT:
        return Result(_read_odf(path))
    if ext in DOCX_EXT | XLSX_EXT | PPTX_EXT:
        return _office(path, ext, settings)
    if ext in XLS_EXT:
        if _sniff(path) == "zip":
            return Result(_read_xlsx(path), note="实际是新版 xlsx 格式")
        try:
            return Result(_read_xls(path))
        except Exception:
            text = _read_fake_xls(path) if _sniff(path) == "" else None
            if text is None:
                raise
            return Result(text, note="实际是网页或文字文件，扩展名写成了 " + ext)
    if ext in OLD_OFFICE_EXT:
        if ext == ".doc" and _sniff(path) == "zip":
            return _read_docx(path, settings)
        if not settings.get("old_office_enabled", True):
            return Result("", "name", note="未启用旧版 doc 读取")
        return Result(_read_old_office(path))
    if ext in PDF_EXT:
        return _read_pdf(path, settings)
    if ext in OFD_EXT:
        return _read_ofd(path)
    if ext in IMAGE_EXT:
        if not settings.get("ocr_enabled", True):
            return Result("", "name", note="未启用 OCR")
        label = _skip_ocr(path, settings)
        if label is not None:
            return Result(label, "name", note=SKIP_NOTE)
        if os.path.getsize(path) < int(settings.get("min_image_bytes", 15_000)):
            return Result("", "name", note="图片太小，未识别")
        if not components.ready():
            return Result("", "name", note=NEED_NOTE)
        img = read_image_file(path)
        text, conf = ocr_array(img)
        return Result(text, "ocr", conf)
    return Result("", "name", note="只索引文件名")
