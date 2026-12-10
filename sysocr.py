"""系统自带的文字识别：Mac 用 Vision，Windows 10 / 11 用 Windows.Media.Ocr。
都不需要另外下载模型，比内置 OCR 轻得多。拿不到时 available() 返回 False，觅文自动只用内置 OCR。

recognize(img) 返回按行的结果：[(四个角坐标, 文字, 置信度或 None), ...]
（Windows 的识别不给置信度，返回 None，由调用方按文字本身判断有没有把握。）
"""
import sys
import threading

_tls = threading.local()
_state = {"checked": False, "ok": False, "name": "", "why": ""}
_lock = threading.Lock()


def _check():
    with _lock:
        if _state["checked"]:
            return
        _state["checked"] = True
        try:
            if sys.platform == "darwin":
                import Vision  # noqa: F401
                _state.update(ok=True, name="vision")
            elif sys.platform.startswith("win"):
                lang = _win_language()
                if lang:
                    _state.update(ok=True, name="windows", lang=lang)
                else:
                    _state.update(why="这台电脑的 Windows 没有安装中文（简体）的文字识别组件")
            else:
                _state.update(why="这个系统没有自带的文字识别")
        except Exception as e:  # 缺少组件、系统版本太旧等
            _state.update(ok=False, why="系统文字识别不可用：%s" % (str(e)[:120] or type(e).__name__))


def force_language(tag):
    """只给自检用：没有中文识别组件的机器上，用别的语言（例如 en-US）验证整条识别流程能走通。"""
    _check()
    _state.update(checked=True, ok=True, name="windows", lang=tag, why="")
    _tls.__dict__.pop("win", None)


def available():
    _check()
    return _state["ok"]


def name():
    """vision / windows / ""。"""
    _check()
    return _state["name"]


def why_unavailable():
    _check()
    return _state["why"]


def recognize(img):
    """img：BGR 的 numpy 数组。"""
    _check()
    if _state["name"] == "vision":
        return _vision(img)
    if _state["name"] == "windows":
        return _windows(img)
    raise RuntimeError(_state["why"] or "系统文字识别不可用")


# ---------------- Mac：Vision ----------------
def _vision(img):
    import cv2
    import Vision
    from Foundation import NSData
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("图片编码失败")
    b = buf.tobytes()
    h, w = img.shape[:2]
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(NSData.dataWithBytes_length_(b, len(b)), None)
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLanguages_(["zh-Hans", "zh-Hant", "en-US"])
    req.setRecognitionLevel_(0)              # 准确模式
    req.setUsesLanguageCorrection_(True)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        raise RuntimeError(str(err))
    out = []
    for r in req.results() or []:
        cands = r.topCandidates_(1)
        if not cands:
            continue
        c = cands[0]
        bb = r.boundingBox()                  # 0～1 的比例，原点在左下角
        x0, x1 = bb.origin.x * w, (bb.origin.x + bb.size.width) * w
        yt, yb = (1 - bb.origin.y - bb.size.height) * h, (1 - bb.origin.y) * h
        # Vision 的置信度很粗（常见 0.3 / 0.5 / 1.0），0.5 也多半是对的：换算到和内置 OCR 相近的范围
        conf = 0.6 + 0.4 * float(c.confidence())
        out.append(([[x0, yt], [x1, yt], [x1, yb], [x0, yb]], str(c.string()), conf))
    return out


# ---------------- Windows：Windows.Media.Ocr ----------------
def _win_language():
    """系统里装了哪种中文（简体）识别；没有返回 None。"""
    from winrt.windows.media.ocr import OcrEngine
    tags = [l.language_tag for l in OcrEngine.available_recognizer_languages]
    for t in tags:
        if t.lower().startswith(("zh-hans", "zh-cn")):
            return t
    return None


def _win_engine():
    eng = getattr(_tls, "win", None)
    if eng is None:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
        eng = OcrEngine.try_create_from_language(Language(_state["lang"]))
        if eng is None:
            raise RuntimeError("无法创建 Windows 文字识别引擎")
        _tls.win = eng
    return eng


def _win_bitmap(img):
    """BGR 数组 → SoftwareBitmap（BGRA8）。"""
    import cv2
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter
    bgra = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    h, w = bgra.shape[:2]
    writer = DataWriter()
    writer.write_bytes(bgra.tobytes())
    buf = writer.detach_buffer()
    return SoftwareBitmap.create_copy_from_buffer(buf, BitmapPixelFormat.BGRA8, w, h, BitmapAlphaMode.PREMULTIPLIED)


def _is_cjk(ch):
    return "　" <= ch <= "鿿" or "＀" <= ch <= "￯"


def _join_words(words):
    """Windows 识别中文时每个字之间都加了空格：中文之间去掉空格，英文单词之间保留。"""
    out = ""
    for wd in words:
        if out and not (_is_cjk(out[-1]) or _is_cjk(wd[:1]) or wd[:1] in ",.;:!?%)]}" or out[-1] in "([{$¥￥"):
            out += " "
        out += wd
    return out


def _windows(img):
    import asyncio
    eng = _win_engine()
    bmp = _win_bitmap(img)

    async def run():
        return await eng.recognize_async(bmp)
    res = asyncio.run(run())
    out = []
    for line in res.lines:
        words = list(line.words)
        if not words:
            continue
        rects = [wd.bounding_rect for wd in words]
        x0 = min(r.x for r in rects)
        y0 = min(r.y for r in rects)
        x1 = max(r.x + r.width for r in rects)
        y1 = max(r.y + r.height for r in rects)
        text = _join_words([wd.text for wd in words])
        out.append(([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], text, None))
    return out
