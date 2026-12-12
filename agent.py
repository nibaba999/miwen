"""给其他程序（AI 助手等）用的只读查询接口：命令行 + MCP。

  miwen search 关键词 [--scope all|name|content] [--kind 文档] [--limit 20] [--json]
  miwen read <编号或完整路径> [--offset 0] [--max-chars 8000] [--json]
  miwen stats [--json]
  miwen mcp                     以 MCP 服务方式运行（标准输入 / 输出，JSON-RPC）

安全：
  - 只读：以只读方式打开索引数据库，不改索引，更不碰原始文件。
  - 默认关闭：要在觅文“设置 → AI 助手”里打开“允许其他程序查询”才能用；关掉后立刻生效。
  - 可选打码：返回前隐藏身份证号、手机号、银行卡号等（默认打开）。
  - 留记录：每次查询都记在数据文件夹的 agent_log.jsonl 里，设置页可以查看。
"""
import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
import time
import urllib.request

import config
import query as Q
from db import DB, SCHEMA_VERSION, _snip, snippet, unzip_text

VERSION = "1.7.1"
COMMANDS = ("search", "read", "stats", "mcp", "syntax")
LOG_NAME = "agent_log.jsonl"
LOG_MAX = 1 << 20          # 记录文件超过 1MB 时只保留后一半
KINDS = ["文件夹", "文档", "PDF", "图片", "表格", "演示", "文本", "其他"]
SCOPES = ["all", "name", "content"]
SORTS = ["relevance", "mtime", "name", "size", "path"]


class AgentError(Exception):
    pass


def _mask(text):
    import ai
    return ai.mask(text)


class Reader:
    """只读打开索引。每次调用都重新读设置：在觅文里关掉开关，下一次查询就会被拒绝。"""

    def __init__(self, data_dir=None, client="命令行"):
        self.data_dir = data_dir or config.data_dir()
        self.client = client
        self.db = None
        self.db_path = None

    # ---------- 准备 ----------
    def _settings(self):
        s = config.load(self.data_dir)
        if not s.get("agent_enabled"):
            raise AgentError("觅文还没有允许其他程序查询。请打开觅文 → 设置 → AI 助手，"
                             "打开“允许其他程序查询”并保存。")
        return s

    def _open(self, s):
        want = s.get("index_dir") or ""
        d = want if want and os.path.isdir(want) else self.data_dir
        path = os.path.join(d, "index.db")
        if self.db is not None and self.db_path == path:
            return self.db
        if not os.path.isfile(path):
            raise AgentError("还没有建立索引。请先打开觅文，添加要搜索的文件夹。")
        uri = "file:" + urllib.request.pathname2url(os.path.abspath(path)) + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=30, check_same_thread=False,
                               detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.create_function("unz", 1, unzip_text, deterministic=True)
        conn.create_function("snip", 5, _snip, deterministic=True)
        try:
            r = conn.execute("SELECT v FROM meta WHERE k='schema'").fetchone()
            names = {x[0] for x in conn.execute("SELECT name FROM sqlite_master")}
        except sqlite3.DatabaseError as e:
            conn.close()
            raise AgentError("无法读取索引：%s" % e)
        if not r or r[0] != SCHEMA_VERSION:
            conn.close()
            raise AgentError("索引是旧版本的。请先打开一次觅文，它会自动转换。")
        db = DB.__new__(DB)           # 不走 DB.__init__（那里会建表、改设置），只借用它的查询方法
        db.path, db.conn, db.migrated = path, conn, False
        db.has_fts = "files_cjk" in names and "files_fts" in names
        if self.db is not None:
            self.db.conn.close()
        self.db, self.db_path = db, path
        return db

    def _log(self, tool, args, n=None, error=None):
        rec = {"t": round(time.time(), 3), "client": self.client, "tool": tool, "args": args}
        if n is not None:
            rec["n"] = n
        if error:
            rec["error"] = error
        p = os.path.join(self.data_dir, LOG_NAME)
        try:
            if os.path.exists(p) and os.path.getsize(p) > LOG_MAX:
                with open(p, "rb") as f:
                    f.seek(-LOG_MAX // 2, 2)
                    tail = f.read().split(b"\n", 1)[-1]
                with open(p, "wb") as f:
                    f.write(tail)
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _run(self, tool, args, fn):
        try:
            s = self._settings()
            out = fn(s, self._open(s))
        except Q.QueryError as e:
            self._log(tool, args, error=str(e))
            raise AgentError("搜索语法有误：%s" % e)
        except AgentError as e:
            self._log(tool, args, error=str(e))
            raise
        n = len(out.get("results", [])) if "results" in out else None
        self._log(tool, args, n)
        return out

    # ---------- 查询 ----------
    def search(self, query, scope="all", kind=None, limit=20, sort="auto"):
        query = (query or "").strip()
        scope = scope if scope in SCOPES else "all"
        limit = max(1, min(int(limit or 20), 200))
        kind = kind if kind in KINDS else None
        sort = sort if sort in SORTS else "auto"
        args = {"query": query, "scope": scope, "kind": kind, "limit": limit}

        def fn(s, db):
            rows, terms, total, ms = db.search(query, scope=scope, kind=kind, sort=sort, limit=limit)
            m = _mask if s.get("agent_mask", True) else (lambda x: x)
            res = []
            for r in rows:
                item = {
                    "id": r["id"], "name": r["name"], "path": r["path"], "kind": r["kind"],
                    "ext": (r["ext"] or "").lstrip("."), "size": r["size"],
                    "modified": dt.datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d %H:%M")
                    if r["mtime"] else "",
                }
                if r["alias"] or r["ai_title"]:
                    item["title"] = r["alias"] or r["ai_title"]
                for k, col in (("doc_type", "ai_type"), ("people", "ai_people"), ("date", "ai_date")):
                    if r[col]:
                        item[k] = r[col]
                sn = snippet(r, terms) if terms else ""
                if sn:
                    item["snippet"] = m(sn)
                if r["method"] in ("ocr", "mixed"):
                    item["ocr"] = True
                if r["needs_review"]:
                    item["needs_review"] = True
                res.append(item)
            return {"query": query, "total": total, "shown": len(res), "ms": round(ms, 1), "results": res}
        return self._run("search", args, fn)

    def read(self, ref, offset=0, max_chars=8000):
        ref = str(ref or "").strip()
        offset = max(0, int(offset or 0))
        args = {"ref": ref, "offset": offset, "max_chars": max_chars}

        def fn(s, db):
            cap = int(s.get("agent_max_chars") or 20000)
            n = max(1, min(int(max_chars or 8000), cap))
            if ref.isdigit():
                r = db.get(int(ref))
            else:
                r = db.conn.execute("SELECT * FROM files WHERE path=?", (ref,)).fetchone()
            if r is None:
                raise AgentError("索引里没有这个文件：%s（编号来自 search 的结果，或者用完整路径）" % ref)
            m = _mask if s.get("agent_mask", True) else (lambda x: x)
            if r["kind"] == "文件夹":
                kids = db.conn.execute(
                    "SELECT name, kind FROM files WHERE path LIKE ? ESCAPE '\\' AND path NOT LIKE ? ESCAPE '\\'"
                    " ORDER BY kind='文件夹' DESC, name LIMIT 1000",
                    (_like_prefix(r["path"]) + "%", _like_prefix(r["path"]) + "%" + _seps(r["path"]) + "%")
                ).fetchall()
                text = "\n".join(("[文件夹] " if k["kind"] == "文件夹" else "") + k["name"] for k in kids)
            else:
                text = unzip_text(r["content"]) or ""
            method = {"text": "直接读取文字", "ocr": "本地 OCR 识别", "mixed": "文字 + 本地 OCR",
                      "name": "只索引了文件名，没有读取内容", "error": "读取失败"}.get(r["method"], r["method"] or "")
            if r["kind"] == "文件夹":
                method = "文件夹里的项目（只列直接包含的）"
            out = {
                "id": r["id"], "name": r["name"], "path": r["path"], "kind": r["kind"], "size": r["size"],
                "modified": dt.datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d %H:%M") if r["mtime"] else "",
                "how_read": method, "total_chars": len(text), "offset": offset,
                "text": m(text[offset:offset + n]),
            }
            if offset + n < len(text):
                out["next_offset"] = offset + n
            if r["ocr_conf"] is not None:
                out["ocr_confidence"] = round(r["ocr_conf"], 2)
            if r["needs_review"]:
                out["needs_review"] = True
            for k, col in (("title", "ai_title"), ("doc_type", "ai_type"), ("people", "ai_people"),
                           ("date", "ai_date"), ("summary", "ai_summary"), ("keywords", "ai_keywords"),
                           ("alias", "alias"), ("remark", "remark"), ("note", "note")):
                if r[col]:
                    out[k] = m(r[col])
            out["exists"] = os.path.exists(r["path"])
            return out
        return self._run("read", args, fn)

    def stats(self):
        def fn(s, db):
            st = db.stats()
            t = db.conn.execute("SELECT MAX(indexed_at) FROM files").fetchone()[0]
            last = dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M") if t else ""
            return {"files_and_folders": st["n"], "folders": st["dirs"], "with_text": st["content"],
                    "ocr": st["ocr"], "ai_organized": st["ai"], "needs_review": st["rev"],
                    "read_errors": st["err"], "roots": s.get("roots", []),
                    "last_updated": last, "index": self.db_path}
        return self._run("stats", {}, fn)


def _seps(path):
    return "\\" if "\\" in path and "/" not in path else "/"


def _like_prefix(path):
    p = path.rstrip("/\\") + _seps(path)
    return p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def read_log(data_dir, limit=200):
    p = os.path.join(data_dir, LOG_NAME)
    out = []
    try:
        with open(p, encoding="utf-8") as f:
            lines = f.readlines()[-limit:]
    except OSError:
        return out
    for ln in reversed(lines):
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


# ======================= MCP（标准输入 / 输出） =======================
SYNTAX_SHORT = ("空格=并且，|=或者，!=排除，\"…\"=短语；ext:pdf;docx 扩展名；path:文件夹名；"
                "name: 只搜名称；content: 只搜内容；dm:2025 / dm:thismonth / dm:2025-01-01..2025-06-30 修改日期；"
                "size:>10mb；*.pdf 通配符。")

TOOLS = [
    {
        "name": "search_files",
        "title": "搜索本机文件",
        "description": ("在用户电脑上已建立索引的文件里搜索：文件名、文件夹名，以及文件里的文字"
                        "（Word、Excel、PPT、PDF、文本，图片和扫描件经本地 OCR 识别出的文字）。"
                        "返回每个文件的编号、路径、修改时间和命中处的一段摘要。"
                        "用 read_file 加编号读取全文。语法：" + SYNTAX_SHORT),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索语句，例如：采购合同 dm:2025 ext:pdf"},
                "scope": {"type": "string", "enum": SCOPES, "default": "all",
                          "description": "all=名称和内容一起搜；name=只搜文件名；content=只搜文件里的文字"},
                "kind": {"type": "string", "enum": KINDS, "description": "只要某一类"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20},
                "sort": {"type": "string", "enum": SORTS, "description": "默认：有关键词按相关度，否则按修改时间"},
            },
            "required": ["query"],
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "read_file",
        "title": "读取文件文字",
        "description": ("读取索引里某个文件的文字内容（文件夹则列出里面的项目），以及 AI 整理结果、用户备注。"
                        "内容较长时分段返回：用返回的 next_offset 继续读。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "search_files 返回的编号"},
                "path": {"type": "string", "description": "或者给出完整路径"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "max_chars": {"type": "integer", "minimum": 1, "default": 8000},
            },
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "index_stats",
        "title": "索引概况",
        "description": "索引里有多少文件、哪些文件夹建了索引、上次更新时间。",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
]

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = ("觅文是用户电脑上的本地文件搜索工具（只读）。用户要找本机文件、问“某份材料在哪”、"
                "或需要引用本机文档内容时：先 search_files，再按编号 read_file。"
                "搜不到时换同义词、去掉限制条件，或改用 scope=name / content。")


def _call_tool(reader, name, a):
    if name == "search_files":
        return reader.search(a.get("query", ""), a.get("scope") or "all", a.get("kind"),
                             a.get("limit") or 20, a.get("sort") or "auto")
    if name == "read_file":
        ref = a.get("id") if a.get("id") is not None else a.get("path")
        if ref in (None, ""):
            raise AgentError("请给出 id（search_files 返回的编号）或 path")
        return reader.read(ref, a.get("offset") or 0, a.get("max_chars") or 8000)
    if name == "index_stats":
        return reader.stats()
    raise KeyError(name)


def handle(reader, msg):
    """处理一条 JSON-RPC 消息，返回要回复的消息（通知返回 None）。"""
    mid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}

    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def err(code, text):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": text}}

    if mid is None:                      # 通知（initialized、cancelled 等）不用回复
        return None
    if method == "initialize":
        want = params.get("protocolVersion")
        ci = params.get("clientInfo") or {}
        if ci.get("name"):
            reader.client = str(ci.get("name"))[:60]
        return ok({"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                   "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": "miwen", "title": "觅文", "version": VERSION},
                   "instructions": INSTRUCTIONS})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        try:
            data = _call_tool(reader, name, params.get("arguments") or {})
        except KeyError:
            return err(-32602, "没有这个工具：%s" % name)
        except (AgentError, ValueError, TypeError) as e:
            return ok({"content": [{"type": "text", "text": str(e)}], "isError": True})
        return ok({"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=1)}],
                   "structuredContent": data, "isError": False})
    if method in ("resources/list", "prompts/list"):
        return ok({method.split("/")[0]: []})
    return err(-32601, "不支持：%s" % method)


def serve_mcp(reader, inp=None, out=None):
    inp = inp or sys.stdin.buffer
    out = out or sys.stdout.buffer
    for raw in inp:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw.decode("utf-8"))
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "无法解析的 JSON"}}
        else:
            batch = msg if isinstance(msg, list) else [msg]
            replies = [r for r in (handle(reader, m) for m in batch if isinstance(m, dict)) if r]
            if not replies:
                continue
            reply = replies if isinstance(msg, list) else replies[0]
        out.write(json.dumps(reply, ensure_ascii=False).encode("utf-8") + b"\n")
        out.flush()


# ======================= 接入说明（设置页、Skill） =======================
def cli_command():
    """其他程序调用觅文命令行时用的命令（列表：程序 + 固定参数）。"""
    if getattr(sys, "frozen", False):
        if sys.platform == "win32":
            return [os.path.join(config.app_dir(), "miwen-cli.exe")]
        return [sys.executable]                    # Mac：.app 里的主程序带参数运行时就是命令行
    return [sys.executable, os.path.join(config.app_dir(), "cli.py")]


def _shell_join(parts):
    if sys.platform == "win32":
        return " ".join('"%s"' % p if (" " in p or not p) else p for p in parts)
    import shlex
    return " ".join(shlex.quote(p) for p in parts)


def _toml_str(v):
    return "'%s'" % v if "'" not in v else json.dumps(v, ensure_ascii=False)


def setup_snippets(cmd=None):
    cmd = cmd or cli_command()
    exe, pre = cmd[0], cmd[1:]
    mcp_args = pre + ["mcp"]
    generic = json.dumps({"mcpServers": {"miwen": {"command": exe, "args": mcp_args}}},
                         ensure_ascii=False, indent=2)
    toml = "[mcp_servers.miwen]\ncommand = %s\nargs = [%s]\n" % (
        _toml_str(exe), ", ".join(_toml_str(a) for a in mcp_args))
    return {
        "command": _shell_join(cmd),
        "try": _shell_join(cmd + ["search", "合同", "--limit", "5"]),
        "claude_code": "claude mcp add --scope user miwen -- " + _shell_join(cmd + ["mcp"]),
        "codex": "codex mcp add miwen -- " + _shell_join(cmd + ["mcp"]),
        "codex_toml": toml,
        "generic_json": generic,
    }


def skill_md(command="miwen"):
    return SKILL_TEMPLATE.replace("{CMD}", command)


SKILL_TEMPLATE = """---
name: miwen
description: 用“觅文”搜索用户电脑上的本地文件（文件名和文件里的文字，含图片、扫描件 OCR 出的字），并读取文件内容。用户要找本机的文件、问某份材料/合同/通知/表格在哪、或需要引用本机文档内容时使用。
---

# 觅文：搜索本机文件

觅文已经给用户电脑上的文件建好了索引。通过它的命令行可以**只读**地搜索和读取，不会改动任何文件。

命令：`{CMD}`（下面写作 `miwen`）

## 常用

```
miwen search 采购合同 --json                 # 名称和内容一起搜
miwen search "合同 dm:2025 ext:pdf" --json   # 加条件
miwen search 报销 --scope name --json        # 只搜文件名
miwen search 付款方式 --scope content --json # 只搜文件里的文字
miwen read 123 --json                        # 读取编号 123 的文件文字（编号来自 search）
miwen read 123 --offset 8000 --json          # 内容长时继续往后读
miwen stats --json                           # 索引概况
miwen syntax                                 # 完整搜索语法
```

search 结果里有 `id`、`path`、`modified`、`snippet`（命中处前后的文字），AI 整理过的文件还有 `title`、`doc_type`、`people`、`date`。

## 搜索语法（和 Everything 类似）

- 空格 = 并且，`|` = 或者，`!` 或 `-` = 排除，`"…"` = 短语
- `ext:pdf;docx` 扩展名，`path:项目资料` 路径包含，`*.xlsx` 通配符
- `name:` 只搜名称，`content:` 只搜内容
- `kind:文档|PDF|图片|表格|演示|文本|文件夹`
- `dm:today` `dm:thismonth` `dm:2025` `dm:2025-01-01..2025-06-30` 修改日期；`size:>10mb`

## 怎么用好

1. 先用用户话里最有区分度的 1～3 个词搜；搜不到就换同义词、去掉条件，或改成 `--scope name` / `--scope content`。
2. 结果多时加 `ext:`、`dm:`、`path:` 缩小范围。
3. 需要内容时再 `read`；长文档按 `next_offset` 分段读，只读需要的部分。
4. 回答时给出文件名和完整路径，方便用户打开。
5. 如果返回“还没有允许其他程序查询”，请用户打开觅文 → 设置 → AI 助手，打开开关后再试。
6. 身份证号、手机号等可能被替换成 `[身份证号]` 这样的标记，这是用户开启了打码保护，不要试图绕过。
"""


# ======================= 命令行 =======================
def _print_search(r):
    print("共 %d 个结果，显示 %d 个（%s ms）" % (r["total"], r["shown"], r["ms"]))
    for x in r["results"]:
        print("\n[%d] %s" % (x["id"], x.get("title") or x["name"]))
        print("    %s  ·  %s  ·  %s" % (x["path"], x["kind"], x["modified"]))
        if x.get("snippet"):
            print("    …%s…" % x["snippet"][:160])


def _print_read(r):
    print("[%d] %s\n%s\n修改时间：%s  ·  %s  ·  共 %d 字\n" % (
        r["id"], r["name"], r["path"], r["modified"], r["how_read"], r["total_chars"]))
    for k, lb in (("title", "AI 标题"), ("summary", "AI 摘要"), ("alias", "别名"), ("remark", "备注")):
        if r.get(k):
            print("%s：%s" % (lb, r[k]))
    print(r["text"])
    if r.get("next_offset"):
        print("\n……（还有更多，加 --offset %d 继续读）" % r["next_offset"])


def _print_stats(r):
    print("索引：%(files_and_folders)d 个文件和文件夹（其中文件夹 %(folders)d 个）" % r)
    print("有文字内容：%(with_text)d 个，其中 OCR 识别 %(ocr)d 个；需复核 %(needs_review)d 个" % r)
    print("建立索引的文件夹：" + ("；".join(r["roots"]) or "（无）"))


def build_parser():
    p = argparse.ArgumentParser(prog="miwen", description="觅文命令行（只读查询本机文件索引）")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="搜索文件")
    s.add_argument("query", nargs="+", help="搜索语句，支持觅文的搜索语法")
    s.add_argument("--scope", choices=SCOPES, default="all", help="all=名称和内容；name=只搜文件名；content=只搜内容")
    s.add_argument("--kind", choices=KINDS)
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--sort", choices=SORTS, default="auto")
    s.add_argument("--json", action="store_true", help="输出 JSON（给程序用）")
    r = sub.add_parser("read", help="读取某个文件的文字")
    r.add_argument("ref", help="search 结果里的编号，或完整路径")
    r.add_argument("--offset", type=int, default=0)
    r.add_argument("--max-chars", type=int, default=8000)
    r.add_argument("--json", action="store_true")
    t = sub.add_parser("stats", help="索引概况")
    t.add_argument("--json", action="store_true")
    sub.add_parser("syntax", help="搜索语法说明")
    sub.add_parser("mcp", help="以 MCP 服务方式运行（给 AI 助手用）")
    return p


def _utf8_pipes():
    for st in (sys.stdout, sys.stderr):
        try:
            if st is not None and not st.isatty():
                st.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass


def main(argv=None, data_dir=None):
    _utf8_pipes()
    a = build_parser().parse_args(argv)
    data_dir = data_dir or os.environ.get("MIWEN_DATA") or os.environ.get("WENSUO_DATA") or None
    if a.cmd == "mcp":
        serve_mcp(Reader(data_dir, client="MCP"))
        return 0
    if a.cmd == "syntax":
        print(Q.__doc__.strip())
        return 0
    reader = Reader(data_dir)
    try:
        if a.cmd == "search":
            res, show = reader.search(" ".join(a.query), a.scope, a.kind, a.limit, a.sort), _print_search
        elif a.cmd == "read":
            res, show = reader.read(a.ref, a.offset, a.max_chars), _print_read
        else:
            res, show = reader.stats(), _print_stats
    except AgentError as e:
        if getattr(a, "json", False):
            print(json.dumps({"error": str(e)}, ensure_ascii=False))
        else:
            print("觅文：" + str(e), file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        show(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
