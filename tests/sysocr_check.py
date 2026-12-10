"""系统自带文字识别的自检（GitHub 上的 Windows / Mac 机器每次编译都会跑，结果打印在日志里）。
生成一张中文样张，分别用“只用内置 / 只用系统 / 组合识别”认一遍，比较用时、CPU 和准确度。"""
import difflib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MIWEN_NO_UPDATE_CHECK", "1")

import extractors as E  # noqa: E402
import sysocr  # noqa: E402

LINES = ["关于做好期末考核工作的通知", "请各部门于6月30日前提交材料。", "联系人：王老师 电话 010-12345678",
         "金额：￥1,280.00 元（壹仟贰佰捌拾元整）", "MiWen local search 2025"]


def font():
    from PIL import ImageFont
    for fp in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simsun.ttc", "C:/Windows/Fonts/simhei.ttf",
               "/System/Library/Fonts/STHeiti Light.ttc", "/System/Library/Fonts/PingFang.ttc"):
        if os.path.exists(fp):
            return ImageFont.truetype(fp, 36), fp
    return None, None


def sample():
    import numpy as np
    from PIL import Image, ImageDraw
    f, fp = font()
    print("字体：", fp)
    im = Image.new("RGB", (1400, 80 + 70 * len(LINES) * 4), "white")
    d = ImageDraw.Draw(im)
    for k in range(4):
        for j, t in enumerate(LINES):
            d.text((60, 40 + (k * len(LINES) + j) * 70), t, fill="black", font=f)
    return np.array(im)[:, :, ::-1].copy()


def main():
    print("平台：", sys.platform)
    try:
        if sys.platform.startswith("win"):
            from winrt.windows.media.ocr import OcrEngine
            print("Windows 可用的识别语言：", [l.language_tag for l in OcrEngine.available_recognizer_languages])
    except Exception as e:
        print("读取识别语言出错：", repr(e))
    print("系统文字识别可用：", sysocr.available(), sysocr.name(), sysocr.why_unavailable())
    img = sample()
    truth = "".join("".join(LINES).split()) * 4
    if sysocr.available():
        t0 = time.time()
        lines = sysocr.recognize(img)
        print("系统识别原始结果（%.2f 秒）：" % (time.time() - t0))
        for b, t, c in lines[:6]:
            print("   ", t, c, [round(v) for v in b[0] + b[2]])
    E.OCR_THREADS = 1
    E.get_ocr()
    for mode in ("builtin", "system", "auto"):
        E.OCR_ENGINE = mode
        for k in E.STATS:
            E.STATS[k] = 0
        t0, c0 = time.time(), time.process_time()
        text, conf = E.ocr_array(img)
        sim = difflib.SequenceMatcher(None, "".join(text.split()), truth).ratio()
        print("%-8s 实际=%-7s 用时 %.2f 秒  CPU %.2f 秒  准确度 %.1f%%  置信度 %.2f  %s" % (
            mode, E.ocr_engine_name(), time.time() - t0, time.process_time() - c0, sim * 100, conf, dict(E.STATS)))
    E.OCR_ENGINE = "auto"


def english_pipeline():
    """没有中文识别组件时：强制用英文识别，验证 Windows 识别的整条流程（图片转换、识别、每行位置、组合识别）。"""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    lines = ["MiWen local file search", "Invoice number 2025-0630", "Total amount 1,280.00 yuan",
             "Contact the office before June 30"]
    fp = "C:/Windows/Fonts/arial.ttf"
    f = ImageFont.truetype(fp, 40) if os.path.exists(fp) else None
    im = Image.new("RGB", (1300, 80 + 75 * len(lines) * 3), "white")
    d = ImageDraw.Draw(im)
    for k in range(3):
        for j, t in enumerate(lines):
            d.text((60, 40 + (k * len(lines) + j) * 75), t, fill="black", font=f)
    img = np.array(im)[:, :, ::-1].copy()
    truth = "".join("".join(lines).split()) * 3
    sysocr.force_language("en-US")
    t0, c0 = time.time(), time.process_time()
    raw = sysocr.recognize(img)
    print("英文样张，Windows 识别（%.2f 秒，CPU %.2f 秒），%d 行：" % (time.time() - t0, time.process_time() - c0, len(raw)))
    for b, t, c in raw[:4]:
        print("   ", t, c, [round(v) for v in b[0] + b[2]])
    for mode in ("builtin", "system", "auto"):
        E.OCR_ENGINE = mode
        for k in E.STATS:
            E.STATS[k] = 0
        t0, c0 = time.time(), time.process_time()
        text, conf = E.ocr_array(img)
        sim = difflib.SequenceMatcher(None, "".join(text.split()).lower(), truth.lower()).ratio()
        print("%-8s 实际=%-7s 用时 %.2f 秒  CPU %.2f 秒  准确度 %.1f%%  %s" % (
            mode, E.ocr_engine_name(), time.time() - t0, time.process_time() - c0, sim * 100, dict(E.STATS)))
    ok = len(raw) >= len(lines) * 3 - 1
    print("Windows 识别流程：", "正常" if ok else "异常")
    return ok


if __name__ == "__main__":
    main()
    if sys.platform.startswith("win") and not sysocr.available():
        if not english_pipeline():
            sys.exit(1)
