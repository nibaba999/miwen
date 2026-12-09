"""AI 模型服务商预设。

kind = "openai"：OpenAI 兼容接口（/chat/completions），国内大多数模型和 Gemini、Ollama 都支持；
kind = "anthropic"：Claude，使用 Anthropic 官方 Python SDK。

模型名只是建议，可以在设置里改成服务商最新的型号。
"""
import uuid

PRESETS = [
    # ---------- 国内 ----------
    dict(id="deepseek", name="DeepSeek（深度求索）", kind="openai", region="国内",
         base_url="https://api.deepseek.com", models=["deepseek-chat", "deepseek-reasoner"],
         json=True, key_url="platform.deepseek.com"),
    dict(id="qwen", name="通义千问（阿里云百炼）", kind="openai", region="国内",
         base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
         models=["qwen-plus", "qwen-max", "qwen-turbo", "qwen-long"],
         json=True, key_url="bailian.console.aliyun.com"),
    dict(id="kimi", name="Kimi（月之暗面）", kind="openai", region="国内",
         base_url="https://api.moonshot.cn/v1", models=["kimi-latest", "moonshot-v1-32k", "moonshot-v1-8k"],
         json=True, key_url="platform.moonshot.cn"),
    dict(id="zhipu", name="智谱 GLM", kind="openai", region="国内",
         base_url="https://open.bigmodel.cn/api/paas/v4", models=["glm-4-plus", "glm-4-air", "glm-4-flash"],
         json=True, key_url="open.bigmodel.cn"),
    dict(id="doubao", name="豆包（火山方舟）", kind="openai", region="国内",
         base_url="https://ark.cn-beijing.volces.com/api/v3", models=["（填写方舟控制台里的模型 ID 或接入点 ID）"],
         json=True, key_url="console.volcengine.com/ark"),
    dict(id="qianfan", name="文心一言（百度千帆）", kind="openai", region="国内",
         base_url="https://qianfan.baidubce.com/v2", models=["ernie-4.0-turbo-8k", "ernie-speed-128k"],
         json=False, key_url="console.bce.baidu.com/qianfan"),
    dict(id="hunyuan", name="腾讯混元", kind="openai", region="国内",
         base_url="https://api.hunyuan.cloud.tencent.com/v1", models=["hunyuan-turbo", "hunyuan-lite"],
         json=False, key_url="console.cloud.tencent.com/hunyuan"),
    dict(id="siliconflow", name="硅基流动（多种开源模型）", kind="openai", region="国内",
         base_url="https://api.siliconflow.cn/v1",
         models=["deepseek-ai/DeepSeek-V3", "Qwen/Qwen2.5-72B-Instruct"],
         json=True, key_url="cloud.siliconflow.cn"),
    # ---------- 国外 ----------
    dict(id="openai", name="OpenAI（GPT / Codex）", kind="openai", region="国外",
         base_url="https://api.openai.com/v1", models=["gpt-5-mini", "gpt-5", "gpt-4.1-mini"],
         json=True, key_url="platform.openai.com", max_param="max_completion_tokens", no_temperature=True),
    dict(id="claude", name="Claude（Anthropic）", kind="anthropic", region="国外",
         base_url="https://api.anthropic.com", models=["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
         json=True, key_url="platform.claude.com"),
    dict(id="gemini", name="Google Gemini", kind="openai", region="国外",
         base_url="https://generativelanguage.googleapis.com/v1beta/openai",
         models=["gemini-2.5-flash", "gemini-2.5-pro"], json=True, key_url="aistudio.google.com"),
    # ---------- 本机 / 自定义 ----------
    dict(id="ollama", name="本机模型（Ollama，完全离线）", kind="openai", region="本机",
         base_url="http://localhost:11434/v1", models=["qwen2.5:7b", "qwen3:8b"], json=True,
         key_url="ollama.com（无需 Key）", no_key=True),
    dict(id="custom", name="自定义（OpenAI 兼容接口）", kind="openai", region="自定义",
         base_url="", models=[], json=False, key_url=""),
]

BY_ID = {p["id"]: p for p in PRESETS}

LIMIT_FIELDS = [
    ("rpm", "每分钟最多调用次数"),
    ("daily_calls", "每天最多调用次数"),
    ("daily_tokens", "每天最多 token 数"),
    ("monthly_tokens", "每月最多 token 数"),
    ("daily_cost", "每天最多花费（元）"),
    ("monthly_cost", "每月最多花费（元）"),
]


def preset(pid):
    return BY_ID.get(pid) or BY_ID["custom"]


def new_provider(pid, **kw):
    p = preset(pid)
    cfg = dict(uid=uuid.uuid4().hex[:8], preset=p["id"], name=p["name"], api_key="",
               base_url=p["base_url"], model=(p["models"] or [""])[0], proxy="", enabled=True,
               price_in=0.0, price_out=0.0, rpm=0, daily_calls=0, daily_tokens=0,
               monthly_tokens=0, daily_cost=0.0, monthly_cost=0.0)
    cfg.update(kw)
    return cfg


def label(cfg):
    return "%s · %s" % (cfg.get("name") or preset(cfg.get("preset"))["name"], cfg.get("model") or "")


def is_ready(cfg):
    """已启用且信息完整（有 Key，或本机模型不需要 Key）。"""
    p = preset(cfg.get("preset"))
    return bool(cfg.get("enabled") and cfg.get("base_url", p["base_url"]) and cfg.get("model")
                and (cfg.get("api_key") or p.get("no_key")))
