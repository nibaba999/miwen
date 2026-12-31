"""设置与数据目录。索引数据放在程序旁边的 data 文件夹（便携），不可写时放到用户目录。"""
import json
import os
import sys

from indexer import default_excludes

DEFAULTS = {
    "roots": [],                 # 要建立索引的文件夹
    "exclude_dirs": default_excludes(),
    "index_all_names": True,     # 像 Everything 一样索引所有文件和文件夹的名称
    "ocr_enabled": True,
    "max_ocr_pages": 30,         # 每个扫描版 PDF 最多识别多少页
    "ocr_mode": "smart",         # smart：文件名或所在文件夹已说明内容的图片 / 扫描件不做 OCR；all：全部识别
    "ocr_engine": "auto",        # auto：组合识别（系统自带先认 + 内置 OCR 补认没把握的行）；system：只用系统自带；builtin：只用内置 OCR
    "cpu_level": "balanced",     # 建索引占用多少 CPU：light 省力 / balanced 均衡 / fast 全速
    "smart_speed": True,         # 你在用电脑、或笔记本用电池时，自动按“省力”跑
    "read_workers": 0,           # 同时读取 / 识别的文件数，0 = 按“CPU 占用”自动
    "ocr_dpi": 200,
    "min_image_bytes": 15000,    # 小于此大小的图片（图标等）不识别
    "low_conf": 0.85,            # OCR 置信度低于此值 → 标记“需复核”
    "old_office_enabled": True,  # 是否借助 Word/WPS 读取旧版 .doc/.wps
    "max_file_mb": 200,          # 超过此大小的文件只索引文件名
    "display_limit": 2000,       # 列表最多显示多少条（总数照常统计）
    "auto_update_minutes": 30,   # 自动增量更新间隔，0 表示关闭
    "skip_hidden": True,         # 跳过隐藏文件 / 系统文件（Windows 隐藏、系统属性；Mac 隐藏标记；. 开头）
    "name_only_exts": ".log;.map;.lock;.min.js;.min.css",
    "index_dir": "",             # 索引存放位置；空 = 默认（程序数据文件夹）
                                 # 这些类型只索引文件名，不读取内容（默认只有日志等机器生成的文件）
    "ai_skip_exts": ".md;.log;.json;.xml;.html;.htm",  # 这些类型即使读了内容也不交给 AI 批量整理
    "no_ocr_dirs": [],           # 这些文件夹（或含此名称的文件夹）里的图片 / 扫描件不做 OCR
    "auto_check_update": True,   # 每天启动后到 GitHub 看一次有没有新版本（只看，不自动安装）
    "update_last_check": 0,      # 上次自动检查的时间
    "run_in_background": True,   # 关闭窗口后在后台继续运行（Windows 托盘 / Mac 程序坞），实时监控不中断
    "autostart": False,          # 开机自动启动（Windows / Mac / Linux）
    "hotkey": "Ctrl+Alt+F",      # 全局快捷键：在任何软件里按一下就叫出觅文（只在 Windows 上），空 = 不用
    "bookmarks": [],             # 用户保存的搜索书签：[{"name", "q", "scope", "kind", "review"}]
    "bg_hint_shown": False,      # 已经提示过“还在后台运行”
    "realtime_watch": True,      # 实时监控文件变化（新建、修改、删除、改名后几秒内更新索引）
    "ai_providers": [],          # AI 模型列表，见 providers.py
    "ai_routes": {"analyze": "", "query": "", "rerank": "", "extract": ""},  # 每种任务优先用哪个模型（空 = 列表第一个）
    "ai_fallback": True,         # 首选模型失败或超额时，自动换下一个
    "ai_limits": {"daily_calls": 0, "daily_tokens": 0, "monthly_tokens": 0,
                  "daily_cost": 0.0, "monthly_cost": 0.0},  # 全部模型合计的限额，0 = 不限
    "ai_batch_max": 500,         # 一次批量整理最多处理多少个文件
    "ai_max_chars": 3000,        # 每个文件最多发送给 AI 的字数
    "ai_mask_sensitive": True,   # 发送前隐藏身份证号、手机号、银行卡号等
    "agent_enabled": False,      # 允许其他程序（AI 助手）通过命令行 / MCP 只读查询索引
    "agent_mask": True,          # 返回给其他程序前隐藏身份证号、手机号、银行卡号等
    "agent_max_chars": 20000,    # 其他程序一次最多读取多少字的文件内容
}


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _adopt_old(old, new):
    """以前叫“文索”（WenSuo）：升级后第一次运行时，把旧的数据文件夹改名过来，索引和设置照常可用。"""
    if os.path.isdir(old) and not os.path.exists(new):
        try:
            os.rename(old, new)
        except OSError:
            pass


def data_dir():
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        # macOS 的 .app 包内部不能写入（会破坏签名），索引放到“应用程序支持”目录
        d = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "MiWen")
        _adopt_old(os.path.join(os.path.dirname(d), "WenSuo"), d)
        os.makedirs(d, exist_ok=True)
        return d
    d = os.path.join(app_dir(), "data")
    try:
        os.makedirs(d, exist_ok=True)
        test = os.path.join(d, ".write_test")
        with open(test, "w") as f:
            f.write("ok")
        os.remove(test)
        return d
    except OSError:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "MiWen")
        _adopt_old(os.path.join(base, "WenSuo"), d)
        os.makedirs(d, exist_ok=True)
        return d


def _path(d=None):
    return os.path.join(d or data_dir(), "settings.json")


OLD_NAME_ONLY = {".json;.xml;.html;.htm;.log;.js;.css;.py;.java;.c;.cpp;.h;.sql;.ini;.cfg;.yaml;.yml",
                 ".log;.map;.lock"}


def migrate(s):
    """旧版只有 DeepSeek 设置 → 转成模型列表里的一项。"""
    key = s.pop("deepseek_api_key", None)
    base = s.pop("deepseek_base_url", None)
    model = s.pop("deepseek_model", None)
    if key and not s.get("ai_providers"):
        import providers
        kw = {"api_key": key}
        if base:
            kw["base_url"] = base
        if model:
            kw["model"] = model
        s["ai_providers"] = [providers.new_provider("deepseek", **kw)]
    routes = dict(DEFAULTS["ai_routes"])
    routes.update(s.get("ai_routes") or {})
    s["ai_routes"] = routes
    # 旧版默认把网页、JSON、代码等设为“只索引文件名”，导致很多文件搜不到内容；没改过的用新默认值
    if s.get("name_only_exts") in OLD_NAME_ONLY:
        s["name_only_exts"] = DEFAULTS["name_only_exts"]
    lim = dict(DEFAULTS["ai_limits"])
    lim.update(s.get("ai_limits") or {})
    s["ai_limits"] = lim
    return s


def load(d=None):
    s = json.loads(json.dumps(DEFAULTS))   # 深拷贝，避免改动默认值
    try:
        with open(_path(d), encoding="utf-8") as f:
            s.update(json.load(f))
    except (OSError, ValueError):
        pass
    return migrate(s)


def save(s):
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _path())
