"""AI 用量记录与限额。

记录每次调用的模型、token 数、估算花费；调用前按“单个模型”和“全部模型合计”两级限额检查：
每分钟次数、每天次数、每天 / 每月 token、每天 / 每月花费。0 表示不限制。
"""
import collections
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (
    ts REAL, day TEXT, month TEXT, provider TEXT, pname TEXT, model TEXT, task TEXT,
    tin INTEGER, tout INTEGER, cost REAL, ok INTEGER, err TEXT
);
CREATE INDEX IF NOT EXISTS idx_usage_day ON usage(day);
CREATE INDEX IF NOT EXISTS idx_usage_month ON usage(month);
"""

TASK_NAMES = {"analyze": "整理文件", "query": "理解搜索", "rerank": "精排", "test": "测试连接"}


class QuotaError(Exception):
    pass


class Usage:
    _recent = collections.defaultdict(collections.deque)   # 每分钟频率：uid → 时间戳
    _lock = threading.Lock()

    def __init__(self, path):
        self.path = path
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        return c

    @staticmethod
    def cost_of(cfg, tin, tout):
        return (tin * float(cfg.get("price_in") or 0) + tout * float(cfg.get("price_out") or 0)) / 1e6

    def record(self, cfg, task, tin, tout, ok=True, err=""):
        now = time.time()
        lt = time.localtime(now)
        cost = self.cost_of(cfg, tin, tout) if ok else 0.0
        with self._conn() as c:
            c.execute("INSERT INTO usage VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (now, time.strftime("%Y-%m-%d", lt), time.strftime("%Y-%m", lt), cfg["uid"],
                       cfg.get("name", ""), cfg.get("model", ""), task, int(tin), int(tout), cost,
                       1 if ok else 0, (err or "")[:200]))

    def totals(self, uid=None, period="day"):
        lt = time.localtime()
        key, val = ("day", time.strftime("%Y-%m-%d", lt)) if period == "day" else \
            ("month", time.strftime("%Y-%m", lt))
        q = "SELECT COUNT(*) n, SUM(ok) okn, COALESCE(SUM(tin+tout),0) tok, COALESCE(SUM(cost),0) cost " \
            "FROM usage WHERE %s=?" % key
        params = [val]
        if uid:
            q += " AND provider=?"
            params.append(uid)
        with self._conn() as c:
            r = c.execute(q, params).fetchone()
        return {"calls": r["n"] or 0, "ok": r["okn"] or 0, "tokens": r["tok"] or 0, "cost": r["cost"] or 0.0}

    def recent(self, n=100):
        with self._conn() as c:
            return c.execute("SELECT * FROM usage ORDER BY ts DESC LIMIT ?", (n,)).fetchall()

    def by_provider(self, period="month"):
        lt = time.localtime()
        key, val = ("day", time.strftime("%Y-%m-%d", lt)) if period == "day" else \
            ("month", time.strftime("%Y-%m", lt))
        with self._conn() as c:
            return c.execute(
                "SELECT provider, pname, model, COUNT(*) n, COALESCE(SUM(tin+tout),0) tok, COALESCE(SUM(cost),0) cost "
                "FROM usage WHERE %s=? GROUP BY provider ORDER BY tok DESC" % key, (val,)).fetchall()

    # ---------- 限额检查 ----------
    def check(self, cfg, limits, est_tokens=0):
        """超出任何限额时抛出 QuotaError（附中文原因）。limits 是“全部模型合计”的限额。"""
        name = cfg.get("name") or cfg.get("model")
        for scope, uid, lim in (("“%s”" % name, cfg["uid"], cfg), ("全部模型合计", None, limits or {})):
            d = self.totals(uid, "day")
            m = self.totals(uid, "month")
            est_cost = self.cost_of(cfg, est_tokens, 0)
            if lim.get("daily_calls") and d["calls"] >= int(lim["daily_calls"]):
                raise QuotaError("%s今天已调用 %d 次，达到每日上限" % (scope, d["calls"]))
            if lim.get("daily_tokens") and d["tokens"] + est_tokens > int(lim["daily_tokens"]):
                raise QuotaError("%s今天已用 %d token，达到每日上限 %d" % (scope, d["tokens"], int(lim["daily_tokens"])))
            if lim.get("monthly_tokens") and m["tokens"] + est_tokens > int(lim["monthly_tokens"]):
                raise QuotaError("%s本月已用 %d token，达到每月上限 %d" % (scope, m["tokens"], int(lim["monthly_tokens"])))
            if lim.get("daily_cost") and d["cost"] + est_cost > float(lim["daily_cost"]):
                raise QuotaError("%s今天已花费约 %.2f 元，达到每日上限 %.2f 元" % (scope, d["cost"], float(lim["daily_cost"])))
            if lim.get("monthly_cost") and m["cost"] + est_cost > float(lim["monthly_cost"]):
                raise QuotaError("%s本月已花费约 %.2f 元，达到每月上限 %.2f 元" % (scope, m["cost"], float(lim["monthly_cost"])))

    def throttle(self, cfg, max_wait=65, stop=None):
        """每分钟次数限制：超过时等待；等太久则报错。"""
        rpm = int(cfg.get("rpm") or 0)
        if rpm <= 0:
            return
        dq = self._recent[cfg["uid"]]
        deadline = time.time() + max_wait
        while True:
            with self._lock:
                now = time.time()
                while dq and now - dq[0] > 60:
                    dq.popleft()
                if len(dq) < rpm:
                    dq.append(now)
                    return
                wait = 60 - (now - dq[0]) + 0.05
            if time.time() + wait > deadline or (stop is not None and stop.is_set()):
                raise QuotaError("“%s”每分钟最多 %d 次，请稍后再试" % (cfg.get("name"), rpm))
            time.sleep(min(wait, 1.0))
