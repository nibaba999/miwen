"""问题日志和“导出问题报告”。

日志只记程序自己的情况（启动、出错、每次索引的结果），不记文件内容和搜索内容。
问题报告是一个 zip：日志 + 电脑和程序的基本情况 + 去掉了密钥的设置。用户自己决定发给谁。
"""
import json
import logging
import logging.handlers
import os
import platform
import sys
import time
import traceback
import zipfile

log = logging.getLogger("miwen")
_log_dir = None

SECRET_WORDS = ("key", "token", "secret", "password", "passwd", "cookie", "auth")


def setup(data_dir):
    """日志写到 数据文件夹/logs/miwen.log，最多 3 个、每个 1MB，自动轮换。"""
    global _log_dir
    if _log_dir:
        return
    _log_dir = os.path.join(data_dir, "logs")
    try:
        os.makedirs(_log_dir, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(os.path.join(_log_dir, "miwen.log"), maxBytes=1 << 20,
                                                 backupCount=2, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.propagate = False
    except OSError:
        _log_dir = None
        return
    import agent
    log.info("启动 觅文 %s | %s | Python %s | %d 核", agent.VERSION, platform.platform(),
             platform.python_version(), os.cpu_count() or 0)


def error(what, exc=None):
    """记一条错误（带出错位置），不影响程序继续运行。"""
    if exc is not None:
        log.error("%s：%s\n%s", what, exc, "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-3000:])
    else:
        log.error(what)


def redact(obj):
    """去掉设置里的密钥、口令之类（换成 ***），其他照抄。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if any(w in str(k).lower() for w in SECRET_WORDS) and v:
                out[k] = "***"
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


def system_info(extra=None):
    import agent
    info = {
        "觅文版本": agent.VERSION,
        "系统": platform.platform(),
        "处理器": platform.processor() or platform.machine(),
        "CPU 核心数": os.cpu_count(),
        "Python": platform.python_version(),
        "打包版": bool(getattr(sys, "frozen", False)),
        "时间": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        import extractors
        import sysocr
        info["文字识别"] = {"combo": "组合识别", "system": "只用系统自带", "builtin": "只用内置 OCR"}[extractors.ocr_engine_name()]
        info["系统文字识别"] = sysocr.name() or ("不可用：" + sysocr.why_unavailable())
        info["识别统计"] = dict(extractors.STATS)
    except Exception:
        pass
    info.update(extra or {})
    return info


def export_report(dest_dir, settings, extra=None):
    """生成问题报告 zip，返回路径。"""
    name = "觅文问题报告-%s.zip" % time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(dest_dir, name)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("电脑和程序情况.json", json.dumps(system_info(extra), ensure_ascii=False, indent=2))
        z.writestr("设置（已去掉密钥）.json", json.dumps(redact(settings), ensure_ascii=False, indent=2))
        if _log_dir and os.path.isdir(_log_dir):
            for fn in sorted(os.listdir(_log_dir)):
                if fn.startswith("miwen.log"):
                    z.write(os.path.join(_log_dir, fn), "日志/" + fn)
        z.writestr("说明.txt", "这是觅文的问题报告，用来帮忙排查问题。\n"
                              "里面有：程序日志、电脑基本情况、设置（API Key 等密钥已替换成 ***）。\n"
                              "日志和设置里可能有你索引的文件夹路径和出错的文件名，但没有文件内容和搜索记录。\n")
    log.info("导出问题报告：%s", path)
    return path
