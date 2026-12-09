"""调用 AI 模型（国内：DeepSeek、通义千问、Kimi、智谱、豆包、文心、混元、硅基流动；
国外：OpenAI、Claude、Gemini；本机：Ollama；以及任何 OpenAI 兼容接口）。

只发送文字，不发送原始文件或图片。三种任务：
1. analyze()：把本地识别出的文字（先脱敏）交给模型，修正识别错误、判断类型 / 人员 / 日期、生成标题；
2. expand_query()：把大白话搜索语句拆成关键词和同义词（只发送这句话）；
3. rerank()：从候选文件里挑出最相关的（发送文件名 + 一小段已脱敏内容）。

每个任务可以指定用哪个模型；失败或超出限额时，可自动换下一个模型。每次调用都会记录用量并检查限额。
"""
import json
import re
import threading
import time
import urllib.error
import urllib.request

import providers
import quota

_usage = None
_local = threading.local()


def set_usage_path(path):
    global _usage
    _usage = quota.Usage(path)


def usage():
    return _usage


def last_used():
    """最近一次成功调用所用的模型（当前线程）。"""
    return getattr(_local, "last", "")


# ---------- 脱敏 ----------
_PATTERNS = [
    (re.compile(r"(?<![0-9A-Za-z])\d{6}(?:19|20)\d{2}(?:0[1-9]|1[0-2])\d{2}\d{3}[\dXx](?![0-9A-Za-z])"),
     "[身份证号]"),
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "[手机号]"),
    (re.compile(r"(?<!\d)\d{16,19}(?!\d)"), "[卡号]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[邮箱]"),
    (re.compile(r"(?<!\d)0\d{2,3}-?\d{7,8}(?!\d)"), "[电话]"),
]


def mask(text):
    for pat, rep in _PATTERNS:
        text = pat.sub(rep, text)
    return text


class AIError(Exception):
    pass


class QuotaError(AIError):
    pass


def parse_json(text):
    """尽量从模型回复中取出 JSON（兼容 ```json 代码块、前后多余文字）。"""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except ValueError:
        pass
    a, b = t.find("{"), t.rfind("}")
    if a >= 0 and b > a:
        try:
            return json.loads(t[a:b + 1])
        except ValueError:
            pass
    raise AIError("模型返回的内容不是有效的 JSON")


# ---------- OpenAI 兼容接口 ----------
def _call_openai(cfg, system, user, max_tokens):
    p = providers.preset(cfg.get("preset"))
    url = (cfg.get("base_url") or p["base_url"]).rstrip("/") + "/chat/completions"
    body = {"model": cfg["model"],
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    body[p.get("max_param", "max_tokens")] = max_tokens
    if not p.get("no_temperature"):
        body["temperature"] = 0.1
    use_json = p.get("json", False)
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = "Bearer " + cfg["api_key"].strip()
    handlers = []
    if cfg.get("proxy"):
        handlers.append(urllib.request.ProxyHandler({"http": cfg["proxy"], "https": cfg["proxy"]}))
    opener = urllib.request.build_opener(*handlers)
    attempt = 0
    while True:
        attempt += 1
        b = dict(body)
        if use_json:
            b["response_format"] = {"type": "json_object"}
        req = urllib.request.Request(url, data=json.dumps(b).encode("utf-8"), method="POST", headers=headers)
        try:
            with opener.open(req, timeout=90) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:300]
            if e.code == 400 and use_json and ("response_format" in detail or "json" in detail.lower()):
                use_json = False          # 该模型不支持 JSON 模式 → 改用提示词约束
                continue
            if e.code in (429, 500, 502, 503, 504) and attempt <= 2:
                time.sleep(2 * attempt)   # 限流或服务繁忙：稍等重试
                continue
            if e.code == 401:
                raise AIError("API Key 无效（401）")
            if e.code == 402:
                raise AIError("账户余额不足（402）")
            if e.code == 403:
                raise AIError("没有权限使用该模型（403）")
            if e.code == 404:
                raise AIError("接口地址或模型名称不对（404）")
            if e.code == 429:
                raise AIError("请求太频繁或额度用完（429）")
            raise AIError("服务返回错误 %s：%s" % (e.code, detail))
        except urllib.error.URLError as e:
            raise AIError("无法连接：%s" % e.reason)
        except (TimeoutError, OSError) as e:
            raise AIError("连接超时或网络错误：%s" % e)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise AIError("返回内容无法解析")
    u = data.get("usage") or {}
    tin = int(u.get("prompt_tokens") or 0)
    tout = int(u.get("completion_tokens") or 0)
    if not tin and not tout:   # 有的服务不返回用量 → 按字数估算
        tin, tout = len(system) + len(user), len(content or "")
    return content, tin, tout


# ---------- Claude（Anthropic 官方 SDK） ----------
_FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1")


def _call_anthropic(cfg, system, user, max_tokens, schema):
    import anthropic
    kw = dict(api_key=cfg["api_key"].strip(), timeout=120.0, max_retries=2)
    if cfg.get("base_url"):
        kw["base_url"] = cfg["base_url"].rstrip("/")
    if cfg.get("proxy"):
        kw["http_client"] = anthropic.DefaultHttpxClient(proxy=cfg["proxy"])
    client = anthropic.Anthropic(**kw)
    model = cfg["model"]
    output_config = {"effort": "low"}  # 简单的整理 / 抽取任务，低思考强度即可
    if schema:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    args = dict(model=model, max_tokens=16000, system=system,
                messages=[{"role": "user", "content": user}], output_config=output_config)
    try:
        if model in _FALLBACK_MODELS:
            # 安全分类器拒答时，由服务端自动换用合适的模型重试
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                               fallbacks="default", **args)
        else:
            resp = client.messages.create(**args)
    except anthropic.AuthenticationError:
        raise AIError("API Key 无效（401）")
    except anthropic.PermissionDeniedError:
        raise AIError("没有权限使用该模型（403）")
    except anthropic.NotFoundError:
        raise AIError("模型名称不对（404）")
    except anthropic.RateLimitError:
        raise AIError("请求太频繁或额度用完（429）")
    except anthropic.APIStatusError as e:
        if e.status_code == 402:
            raise AIError("账户余额不足（402）")
        raise AIError("服务返回错误 %s：%s" % (e.status_code, str(e)[:200]))
    except anthropic.APIConnectionError as e:
        raise AIError("无法连接：%s" % e)
    if resp.stop_reason == "refusal":
        raise AIError("模型拒绝处理此内容")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    return text, int(resp.usage.input_tokens or 0), int(resp.usage.output_tokens or 0)


# ---------- 统一调度 ----------
def _chain(settings, task, only=None):
    provs = [p for p in settings.get("ai_providers", []) if providers.is_ready(p)]
    if only is not None:
        return [only]
    if not provs:
        raise AIError("还没有可用的 AI 模型，请在“设置 → AI 模型”中添加并填写 API Key")
    route = (settings.get("ai_routes") or {}).get(task) or ""
    first = [p for p in provs if p["uid"] == route]
    rest = [p for p in provs if p["uid"] != route]
    chain = first + rest
    if not settings.get("ai_fallback", True):
        chain = chain[:1]
    return chain


def call(settings, task, system, user, schema=None, max_tokens=800, only=None):
    errors = []
    limits = settings.get("ai_limits") or {}
    est = len(system) + len(user) + max_tokens // 2
    for cfg in _chain(settings, task, only):
        name = providers.label(cfg)
        try:
            if _usage is not None:
                _usage.check(cfg, limits, est)
                _usage.throttle(cfg)
        except quota.QuotaError as e:
            errors.append("%s：%s" % (name, e))
            continue
        try:
            if providers.preset(cfg.get("preset"))["kind"] == "anthropic":
                text, tin, tout = _call_anthropic(cfg, system, user, max_tokens, schema)
            else:
                text, tin, tout = _call_openai(cfg, system, user, max_tokens)
            data = parse_json(text)
        except AIError as e:
            if _usage is not None:
                _usage.record(cfg, task, 0, 0, ok=False, err=str(e))
            errors.append("%s：%s" % (name, e))
            continue
        if _usage is not None:
            _usage.record(cfg, task, tin, tout)
        _local.last = name
        return data
    if errors and all("上限" in e or "每分钟" in e for e in errors):
        raise QuotaError("已达到用量上限 —— " + "；".join(errors))
    raise AIError("；".join(errors) or "没有可用的模型")


# ---------- 任务 ----------
ANALYZE_SYSTEM = """你是个人和办公文件的整理助手。用户会给你一个文件的原文件名、所在文件夹和从文件中提取（可能是 OCR 识别）的文字。OCR 文字可能有错别字、缺字、顺序错乱。
请只根据给出的内容判断，不要编造。只输出 JSON，字段如下：
{
 "title": "给这个文件起的简短中文标题，格式尽量为『人员_文件类型_年份或主题』，例如『张某某_劳动合同_2023』『某公司_增值税发票_2024-03』；无法判断人员或单位时省略",
 "doc_type": "文件类型，如：合同协议、发票收据、证书证件、身份证件、简历、报告总结、会议纪要、通知公告、方案计划、表格数据、名单通讯录、论文资料、说明书、照片截图、其他",
 "people": ["涉及的主要人员或单位名称，最多5个"],
 "date": "文件日期，格式 YYYY 或 YYYY-MM 或 YYYY-MM-DD，未知则空字符串",
 "summary": "一两句话概括内容，不超过60字",
 "keywords": ["5到10个便于检索的关键词，包含同义说法"],
 "fixes": ["你认为的 OCR 识别错误及更正，格式『错→对』，最多10条，没有则空数组"]
}
注意：文字中的 [身份证号]、[手机号] 等是已被隐藏的信息，不要尝试还原。"""

_STR = {"type": "string"}
_STRS = {"type": "array", "items": {"type": "string"}}
ANALYZE_SCHEMA = {"type": "object", "additionalProperties": False,
                  "properties": {"title": _STR, "doc_type": _STR, "people": _STRS, "date": _STR,
                                 "summary": _STR, "keywords": _STRS, "fixes": _STRS},
                  "required": ["title", "doc_type", "people", "date", "summary", "keywords", "fixes"]}


def analyze(settings, name, folder, text):
    n = int(settings.get("ai_max_chars", 3000))
    body = text[:n]
    if settings.get("ai_mask_sensitive", True):
        body = mask(body)
    user = "原文件名：%s\n所在文件夹：%s\n提取的文字：\n%s" % (name, folder, body or "（无文字）")
    d = call(settings, "analyze", ANALYZE_SYSTEM, user, ANALYZE_SCHEMA)

    def s(v):
        if isinstance(v, list):
            return "、".join(str(x) for x in v if str(x).strip())
        return str(v or "").strip()
    return {
        "ai_title": s(d.get("title"))[:80], "ai_type": s(d.get("doc_type"))[:30],
        "ai_people": s(d.get("people"))[:100], "ai_date": s(d.get("date"))[:20],
        "ai_summary": s(d.get("summary"))[:200], "ai_keywords": s(d.get("keywords"))[:200],
        "ai_fixes": s(d.get("fixes"))[:300],
    }


QUERY_SYSTEM = """你是文件搜索助手。用户用大白话描述想找的文件，你把它拆成用于全文检索的关键词。只输出 JSON：
{
 "must": ["必须出现的词，通常是人名、专有名词；如人名只写姓名本身，『王经理』『王总』写成『王』；最多3个"],
 "any": ["描述文件类型或主题的词及其常见同义说法，只要出现一个就算相关，5到12个，每个2到8个字"]
}
例：『找一下张三去年签的租房合同』→ {"must":["张三"],"any":["租房","租赁","房屋","合同","协议","租金"]}"""
QUERY_SCHEMA = {"type": "object", "additionalProperties": False,
                "properties": {"must": _STRS, "any": _STRS}, "required": ["must", "any"]}


def expand_query(settings, q):
    d = call(settings, "query", QUERY_SYSTEM, q, QUERY_SCHEMA, max_tokens=300)
    must = [str(x).strip() for x in d.get("must", []) if str(x).strip()][:3]
    anys = [str(x).strip() for x in d.get("any", []) if str(x).strip()][:12]
    return must, anys


RERANK_SYSTEM = """你是文件查找助手。用户用一句话描述要找的文件，下面给出若干候选文件（编号、文件名、所在文件夹、已知的标题/类型/人员/日期、内容片段）。
请判断每个候选与需求的相关程度，只根据给出的信息判断，不要编造。只输出 JSON：
{"results":[{"i":候选编号,"score":0到100的相关度,"reason":"不超过20字的理由"}]}
只返回 score ≥ 30 的候选，按 score 从高到低排列。"""
RERANK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["results"],
                 "properties": {"results": {"type": "array", "items": {
                     "type": "object", "additionalProperties": False, "required": ["i", "score", "reason"],
                     "properties": {"i": {"type": "integer"}, "score": {"type": "number"}, "reason": _STR}}}}}


def rerank(settings, question, candidates):
    """candidates: [dict(name, folder, title, type, people, date, snip)]，返回 [(下标, 分数, 理由)]。"""
    lines = []
    for i, c in enumerate(candidates, 1):
        info = " / ".join(x for x in (c.get("title"), c.get("type"), c.get("people"), c.get("date")) if x)
        snip = (c.get("snip") or "")[:120]
        if settings.get("ai_mask_sensitive", True):
            snip = mask(snip)
        lines.append("[%d] 文件名：%s｜文件夹：%s｜%s｜片段：%s" % (
            i, c.get("name", ""), c.get("folder", ""), info or "无标题信息", snip.replace("\n", " ")))
    user = "需求：%s\n\n候选文件：\n%s" % (question, "\n".join(lines))
    d = call(settings, "rerank", RERANK_SYSTEM, user, RERANK_SCHEMA, max_tokens=1500)
    out = []
    for r in d.get("results", []):
        try:
            i = int(r.get("i")) - 1
            sc = float(r.get("score", 0))
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(candidates) and sc >= 30:
            out.append((i, sc, str(r.get("reason", ""))[:40]))
    out.sort(key=lambda t: -t[1])
    return out


def test_connection(settings, cfg):
    d = call(settings, "test", '你是接口测试程序。只输出 JSON：{"ok": true}', "ping",
             {"type": "object", "additionalProperties": False, "properties": {"ok": {"type": "boolean"}},
              "required": ["ok"]}, max_tokens=50, only=cfg)
    return bool(d.get("ok"))


def any_ready(settings):
    return any(providers.is_ready(p) for p in settings.get("ai_providers", []))


# ---------- 从搜到的文件里提取信息 ----------
EXTRACT_SYSTEM = """你是文件信息提取助手。用户先用关键词搜到了一些文件，现在想从这些文件里提取信息或得到答案。
下面会给出用户的要求，以及若干文件（编号、文件名、文件里的文字；文字可能来自 OCR，可能有错别字，敏感号码可能已被隐藏为 *）。
只根据给出的文字回答，找不到的就留空，绝不编造。只输出 JSON：
{
 "answer": "用几句话直接回答用户的要求或总结结果（不超过200字）；如果文件里找不到，就说明找不到",
 "columns": ["要提取的字段名，按用户要求定，2到6个，例如『甲方』『金额』『到期日』"],
 "rows": [{"i": 文件编号, "values": ["与 columns 一一对应的值，找不到写空字符串"]}]
}
rows 只包含与要求相关的文件，按文件编号顺序。"""
EXTRACT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer", "columns", "rows"],
                  "properties": {"answer": _STR, "columns": _STRS, "rows": {"type": "array", "items": {
                      "type": "object", "additionalProperties": False, "required": ["i", "values"],
                      "properties": {"i": {"type": "integer"}, "values": _STRS}}}}}


def extract(settings, question, files, budget=24000):
    """files: [dict(name, text)]。返回 dict(answer, columns, rows=[(下标, [值…])])。"""
    n = max(1, len(files))
    per = max(300, min(int(settings.get("ai_max_chars", 3000) or 3000), budget // n))
    parts = []
    for i, f in enumerate(files, 1):
        text = (f.get("text") or "").strip()[:per]
        if settings.get("ai_mask_sensitive", True):
            text = mask(text)
        parts.append("[%d] 文件名：%s\n%s" % (i, f.get("name", ""), text or "（没有读取到文字）"))
    user = "用户的要求：%s\n\n文件：\n\n%s" % (question, "\n\n".join(parts))
    d = call(settings, "extract", EXTRACT_SYSTEM, user, EXTRACT_SCHEMA, max_tokens=3000)
    cols = [str(c).strip() for c in d.get("columns", []) if str(c).strip()][:8]
    rows = []
    for r in d.get("rows", []):
        try:
            i = int(r.get("i")) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(files):
            vals = [str(v) for v in (r.get("values") or [])][:len(cols)]
            rows.append((i, vals + [""] * (len(cols) - len(vals))))
    return {"answer": str(d.get("answer", "")).strip(), "columns": cols, "rows": rows}
