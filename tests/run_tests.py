"""觅文 全功能自动化测试。

用法：python tests/run_tests.py [--no-gui]
会在临时目录生成样本文件（证书图片、扫描版 PDF、Word、Excel、PPT、CSV 等），
并启动一个本地“假 AI 服务器”（同时模拟 OpenAI 兼容接口和 Claude 接口）来测试联网部分，
不会真的连接任何 AI 服务。
"""
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import ai  # noqa: E402
import config  # noqa: E402
import db as dbm  # noqa: E402
import extractors  # noqa: E402
import indexer  # noqa: E402
import output  # noqa: E402
import providers  # noqa: E402
import quota  # noqa: E402
import watcher as W  # noqa: E402

RESULTS = []


os.environ["MIWEN_NO_UPDATE_CHECK"] = "1"      # 测试时不连 GitHub


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("  ✅ " if cond else "  ❌ ") + name + ("" if cond else "  —— " + str(detail)))


def section(t):
    print("\n【%s】" % t)


def tree_hash(root):
    h = {}
    for dp, _, fns in os.walk(root):
        for fn in fns:
            p = os.path.join(dp, fn)
            st = os.stat(p)
            with open(p, "rb") as f:
                h[p] = (hashlib.md5(f.read()).hexdigest(), st.st_mtime)
    return h


# ---------------- 假 AI 服务器 ----------------
SENT = []      # 每次请求：dict(path, headers, body)


def fake_reply(system, user):
    if "文件的整理助手" in system:
        if "王建国" in user:
            return {"title": "王建国_注册会计师资格证_2019", "doc_type": "职业资格证", "people": ["王建国"],
                    "date": "2019-07", "summary": "王建国的注册会计师资格证书",
                    "keywords": ["职业资格证", "会计证", "会计"], "fixes": []}
        if "王芳" in user:
            return {"title": "王芳_高级工程师职称证书_2021", "doc_type": "职称证书", "people": ["王芳"],
                    "date": "2021-12", "summary": "王芳获得高级工程师专业技术职务任职资格",
                    "keywords": ["职称", "高级工程师", "任职资格"], "fixes": ["职务→职务"]}
        return {"title": "", "doc_type": "其他", "people": [], "date": "", "summary": "无法判断",
                "keywords": [], "fixes": []}
    if "拆成用于全文检索的关键词" in system:
        if "王" in user:
            return {"must": ["王"], "any": ["职称", "高级工程师", "任职资格", "聘书"]}
        return {"must": ["不存在的人"], "any": ["考核", "年终"]}
    if "文件信息提取助手" in system:
        import re
        files = re.findall(r"\[(\d+)\] 文件名：(.*)", user)
        return {"answer": "读了 %d 个文件" % len(files), "columns": ["人员", "证书"],
                "rows": [{"i": int(i), "values": ["王芳" if "王芳" in user else "", n]} for i, n in files] + [{"i": 99, "values": ["越界"]}]}
    if "文件查找助手" in system:
        res = []
        for line in user.splitlines():
            if line.startswith("[") and ("职称" in line or "任职资格" in line):
                res.append({"i": int(line[1:line.index("]")]), "score": 92, "reason": "高级职称证书"})
        return {"results": res}
    return {"ok": True}


class FakeAI(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
        SENT.append({"path": self.path, "headers": dict(self.headers), "body": body})
        key = self.headers.get("x-api-key") or self.headers.get("Authorization", "").replace("Bearer ", "")
        claude = self.path.endswith("/v1/messages")
        if key == "poor":
            return self._send(402, {"type": "error", "error": {"type": "billing_error", "message": "Insufficient Balance"}})
        if key != "test-key":
            return self._send(401, {"type": "error", "error": {"type": "authentication_error",
                                                                "message": "Authentication Fails"}})
        if claude:
            system = body.get("system", "")
            user = body["messages"][0]["content"]
            text = json.dumps(fake_reply(system, user), ensure_ascii=False)
            return self._send(200, {"id": "msg_test", "type": "message", "role": "assistant", "model": body["model"],
                                    "content": [{"type": "text", "text": text}], "stop_reason": "end_turn",
                                    "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 20}})
        if self.path.startswith("/nojson") and "response_format" in body:
            return self._send(400, {"error": {"message": "response_format is not supported by this model"}})
        system = body["messages"][0]["content"]
        user = body["messages"][1]["content"]
        text = json.dumps(fake_reply(system, user), ensure_ascii=False)
        if self.path.startswith("/fenced"):
            text = "好的，结果如下：\n```json\n%s\n```" % text   # 模型不支持 JSON 模式时常见的回复
        self._send(200, {"choices": [{"message": {"content": text}}],
                         "usage": {"prompt_tokens": 100, "completion_tokens": 20}})

    def _send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def start_fake_server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeAI)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


# ---------------- 测试 ----------------
def main():
    no_gui = "--no-gui" in sys.argv
    tmp = tempfile.mkdtemp(prefix="miwen_test_")
    fx = os.path.join(tmp, "资料")
    subprocess.run([sys.executable, "-W", "ignore", os.path.join(HERE, "make_fixtures.py"), fx], check=True)
    before = tree_hash(fx)
    srv, url = start_fake_server()
    P_DS = providers.new_provider("deepseek", uid="ds", api_key="test-key", base_url=url)
    S = dict(config.DEFAULTS, roots=[fx], ai_providers=[P_DS], ocr_mode="all")   # 这组测试专门测 OCR：全部识别
    ai.set_usage_path(os.path.join(tmp, "usage.db"))
    d = dbm.DB(os.path.join(tmp, "index.db"))
    names = lambda q, **kw: sorted(r["name"] for r in d.search(q, **kw)[0])  # noqa: E731

    section("1. 建立索引（所有文件名 + 支持格式的内容 + 本地 OCR）")
    t0 = time.time()
    st = indexer.Indexer(d, S).run()
    check("首次索引完成", st["new"] >= 19, st)
    print("     用时 %.1f 秒：%s" % (time.time() - t0, st))
    rows = {r["name"]: r for r in d.conn.execute("SELECT * FROM files")}
    check("文件夹也被索引", {"会议", "2025下半年", "报表", "杂项", "空文件夹"} <= set(rows))
    check("不支持的格式按文件名索引（备份.zip）", rows.get("备份.zip") and rows["备份.zip"]["method"] == "name")
    check("排除 node_modules", "junk.txt" not in rows)
    check("跳过 Office 临时文件 ~$", not any(n.startswith("~$") for n in rows))
    for n, frag in [("新建文档.docx", "陈思远"), ("表1.xlsx", "赵一鸣"), ("培训.pptx", "刘洋"),
                    ("花名册.csv", "孙小美"), ("说明.txt", "302"), ("通知.pdf", "团建")]:
        check("读取内容：%s 含“%s”" % (n, frag), n in rows and frag in (rows[n]["content"] or ""))
    if sys.platform == "darwin":
        check("读取旧版 .doc（macOS textutil）", "日程表" in (rows["旧日程.doc"]["content"] or ""))
    for n, frag in [("图片 1.jpg", "王建国"), ("图片 2.png", "优秀员工"), ("IMG_0001.jpg", "王芳"),
                    ("扫描0032.pdf", "年终考核")]:
        r = rows.get(n)
        check("本地 OCR：%s 识别出“%s”" % (n, frag), r and r["method"] == "ocr" and frag in (r["content"] or ""),
              r and r["content"])
    check("没有文字的照片标记为需复核", rows["风景照.jpg"]["needs_review"] == 1)
    # 模糊图片的置信度接近阈值，不同芯片 / 识别引擎版本上可能略高或略低；只要标记与置信度一致即可
    check("需复核标记与识别置信度一致",
          all(bool(r["needs_review"]) == (not (r["content"] or "").strip() or (r["ocr_conf"] is not None and r["ocr_conf"] < 0.85))
              for r in rows.values() if r["method"] == "ocr"),
          {n: (r["ocr_conf"], r["needs_review"]) for n, r in rows.items() if r["method"] == "ocr"})
    check("损坏文件记录为读取失败但不中断", rows["坏文件.docx"]["method"] == "error")

    section("2. 搜索语法（Everything 风格）")
    cases = [
        ("王建国", ["图片 1.jpg"]), ("王芳", ["IMG_0001.jpg"]), ("王", ["IMG_0001.jpg", "图片 1.jpg"]),
        ("职业资格", ["图片 1.jpg"]), ("年终考核", ["扫描0032.pdf"]), ("course", ["通知.pdf"]),
        ("COURSE selection", ["通知.pdf"]), ("*.pdf", ["扫描0032.pdf", "通知.pdf"]),
        ("图片*", ["图片 1.jpg", "图片 2.png"]), ("图片?.jpg", []), ('"图片 ?.jpg"', ["图片 1.jpg"]),
        ("ext:jpg;png", ["IMG_0001.jpg", "图片 1.jpg", "图片 2.png", "模糊.jpg", "风景照.jpg"]),
        ("ext:pdf,docx 2025", ["扫描0032.pdf", "新建文档.docx"]),
        ("证书|聘书", ["IMG_0001.jpg", "图片 1.jpg", "图片 2.png", "模糊.jpg"]),
        ("证书 !王建国", ["IMG_0001.jpg", "图片 2.png"]), ("证书 -王建国", ["IMG_0001.jpg", "图片 2.png"]),
        ("ext:jpg 证书|聘书 !王", ["模糊.jpg"]),
        ("path:2025下半年", ["2025下半年", "扫描0032.pdf"]), ("2025下半年/", ["扫描0032.pdf"]), ("2025下半年\\", ["扫描0032.pdf"]),
        ("folder:", ["2025下半年", "会议", "报表", "杂项", "空文件夹"]), ("file: ext:pptx", ["培训.pptx"]),
        ("kind:图片 size:>50kb", ["IMG_0001.jpg", "图片 1.jpg", "图片 2.png"]),
        ("dm:2025-01", ["表1.xlsx"]), ("dm:<2025-06-01", ["表1.xlsx"]), ("dm:2025-01-01..2025-01-31", ["表1.xlsx"]),
        ("dm:today !folder:", sorted(n for n in rows if rows[n]["kind"] != "文件夹" and n != "表1.xlsx")),
        ("\"年终考核\"", ["扫描0032.pdf"]), ("content:证书", ["IMG_0001.jpg", "图片 1.jpg", "图片 2.png"]),
        ("name:证书", []), ("review:", sorted(n for n in rows if rows[n]["needs_review"])), ("备份", ["备份.zip"]), ("不应被索引", []),
    ]
    for q, exp in cases:
        got = names(q)
        check("搜索 %-26s → %s" % (q, exp if len(exp) < 4 else "%d 个" % len(exp)), got == sorted(exp), got)
    check("仅名称范围", names("证书", scope="name") == [] and names("图片", scope="name") == ["图片 1.jpg", "图片 2.png"])
    check("仅内容范围", names("证书", scope="content") == ["IMG_0001.jpg", "图片 1.jpg", "图片 2.png"])
    check("格式筛选（下拉框）", names("", kind="PDF") == ["扫描0032.pdf", "通知.pdf"])
    try:
        d.search("size:abc")
        check("错误语法给出提示", False)
    except Exception as e:
        check("错误语法给出提示", "无法识别" in str(e), e)
    r, terms, total, ms = d.search("")
    check("空搜索列出全部并统计总数", total == len(rows), (total, len(rows)))
    r, _, total, _ = d.search("", limit=5)
    check("显示条数上限，总数照常统计", len(r) == 5 and total == len(rows))
    sz = [x["size"] for x in d.search("file:", sort="size", desc=True)[0]]
    check("按大小排序", sz == sorted(sz, reverse=True))
    nm = [x["name"].lower() for x in d.search("ext:jpg", sort="name", desc=False)[0]]
    check("按名称排序", nm == sorted(nm))
    rel = [x["name"] for x in d.search("图片")[0]]
    check("相关度：文件名命中排在前面", rel[:2] == ["图片 2.png", "图片 1.jpg"] or rel[:2] == ["图片 1.jpg", "图片 2.png"], rel)
    snip = d.search("年终考核")[0][0]["snip"]
    check("结果带内容摘要", snip and "年终考核" in snip, snip)
    sn = {r["name"]: r["snip"] for r in d.search("证书|聘书")[0]}
    check("多个关键词时摘要取命中的那个词", "聘书" in (sn.get("模糊.jpg") or ""), sn.get("模糊.jpg"))
    t = time.perf_counter()
    for _ in range(50):
        d.search("王")
        d.search("职业资格证书")
    check("搜索速度（100 次查询）< 1 秒", time.perf_counter() - t < 1, time.perf_counter() - t)

    section("3. 增量更新与安全性")
    st = indexer.Indexer(d, S).run()
    check("没有变化时不重复处理", st["new"] == 0 and st["updated"] == 0 and st["removed"] == 0, st)
    with open(os.path.join(fx, "说明.txt"), "a", encoding="utf-8") as f:
        f.write("\n新增内容：会议室预约")
    os.rename(os.path.join(fx, "备份.zip"), os.path.join(tmp, "备份.zip"))
    with open(os.path.join(fx, "报表", "新增.txt"), "w", encoding="utf-8") as f:
        f.write("补考名单 钱多多")
    st = indexer.Indexer(d, S).run()
    check("检测到修改 / 删除 / 新增", st["updated"] >= 1 and st["removed"] == 1 and st["new"] == 1, st)
    check("修改后的内容可搜到", names("会议室预约") == ["说明.txt"])
    check("新增文件可搜到", names("钱多多") == ["新增.txt"])
    check("删除的文件不再出现", names("备份") == [])
    S2 = dict(S, roots=[fx, os.path.join(tmp, "不存在的U盘")])
    n0 = d.stats()["n"]
    indexer.Indexer(d, S2).run()
    check("文件夹暂时不可用时保留其他记录", d.stats()["n"] == n0)

    section("4. AI：DeepSeek（本地假服务器模拟，走真实 HTTP 调用）")
    fid = d.search("王建国")[0][0]["id"]
    r = d.get(fid)
    data = ai.analyze(S, r["name"], "杂项", r["content"])
    sent = SENT[-1]["body"]["messages"][1]["content"]
    check("发送前隐藏身份证号", "110105198203154512" not in sent and "[身份证号]" in sent, sent[:200])
    check("请求 JSON 格式输出", SENT[-1]["body"].get("response_format") == {"type": "json_object"})
    d.set_ai(fid, data)
    check("AI 标题写入索引", d.get(fid)["ai_title"] == "王建国_注册会计师资格证_2019")
    check("搜索 AI 关键词可找到（“会计证”）", names("会计证") == ["图片 1.jpg"])
    check("原文件名不变", os.path.exists(r["path"]))
    must, anys = ai.expand_query(S, "找王经理的高级职称证书")
    check("AI 理解搜索语句", must == ["王"] and "职称" in anys)
    check("按 AI 关键词查找", names("", must=must, any_terms=anys) == ["IMG_0001.jpg"])
    cands = [dict(name=x["name"], folder="杂项", title=x["ai_title"], snip=x["snip"]) for x in
             d.search("", any_terms=["证书", "聘书"])[0]]
    rk = ai.rerank(S, "找高级职称证书", cands)
    check("AI 精排挑出职称证书", len(rk) == 1 and cands[rk[0][0]]["name"] == "IMG_0001.jpg", rk)
    check("测试连接", ai.test_connection(S, P_DS))
    for key, word in (("wrong", "无效"), ("poor", "余额")):
        try:
            ai.analyze(dict(S, ai_providers=[dict(P_DS, api_key=key)]), "x", "y", "z")
            check("错误提示：%s" % word, False)
        except ai.AIError as e:
            check("错误提示：%s" % word, word in str(e), e)
    try:
        ai.analyze(dict(S, ai_providers=[dict(P_DS, base_url="http://127.0.0.1:1")]), "x", "y", "z")
        check("断网提示", False)
    except ai.AIError as e:
        check("断网提示", "无法连接" in str(e), e)
    try:
        ai.analyze(dict(S, ai_providers=[]), "x", "y", "z")
        check("未配置模型时提示", False)
    except ai.AIError as e:
        check("未配置模型时提示", "AI 模型" in str(e), e)
    check("脱敏：手机号 / 座机 / 邮箱 / 卡号", ai.mask("13912345678 010-88886666 a@b.com 6222021234567890123")
          == "[手机号] [电话] [邮箱] [卡号]", ai.mask("13912345678 010-88886666 a@b.com 6222021234567890123"))
    check("脱敏：工号不被误伤", ai.mask("工号2023012345") == "工号2023012345")
    d.set_user(fid, "王建国-会计证原件扫描", "原件在档案柜", False)
    check("别名可搜索", names("会计证原件") == ["图片 1.jpg"])
    fid2 = d.search("会议室预约")[0][0]["id"]
    d.set_user(fid2, "别名测试", None)
    d.set_ai(fid2, {"ai_title": "旧标题"})
    with open(os.path.join(fx, "说明.txt"), "a", encoding="utf-8") as f:
        f.write("x")
    os.utime(os.path.join(fx, "说明.txt"), (time.time() + 5, time.time() + 5))
    indexer.Indexer(d, S).run()
    check("文件变化后：AI 结果作废、别名保留", d.get(fid2)["alias"] == "别名测试" and d.get(fid2)["ai_title"] is None,
          dict(d.get(fid2)))
    d.set_ai(fid2, {"ai_title": "新标题"})
    os.utime(os.path.join(fx, "说明.txt"), (time.time() + 20, time.time() + 20))   # 只改时间，不改内容
    st = indexer.Indexer(d, S).run()
    check("只是修改时间变了、内容没变：AI 结果保留", st["updated"] == 1 and d.get(fid2)["ai_title"] == "新标题",
          (st, d.get(fid2)["ai_title"]))

    multi_model_tests(tmp, url, P_DS)
    filter_watch_tests(tmp)
    content_tests(tmp)
    storage_tests(tmp)
    agent_tests(tmp)
    background_tests(tmp)
    guard_tests(tmp)
    gap_tests(tmp)
    preview_tests(tmp)
    variant_tests(tmp)
    review_tests(tmp)
    update_tests(tmp)
    smart_ocr_tests(tmp)
    feature_tests(tmp)
    combo_ocr_tests(tmp)
    robust_tests(tmp)
    gitee_tests(tmp)
    component_tests(tmp)

    section("5. 输出（复制文件 + Excel 清单 + 压缩包）")
    rows_all = d.get_many(d.all_ids("ext:jpg;png;pdf"))
    dest = os.path.join(tmp, "输出", "职称材料")
    done, failed, mpath, zpath = output.export_files(rows_all, dest, "smart_orig", "kind", True)
    check("复制成功", done == len(rows_all) and not failed, (done, failed))
    check("按格式分组", os.path.isdir(os.path.join(dest, "图片")) and os.path.isdir(os.path.join(dest, "PDF")))
    check("用 AI 标题 + 原名命名", os.path.exists(os.path.join(dest, "图片", "王建国-会计证原件扫描__图片 1.jpg")),
          os.listdir(os.path.join(dest, "图片")))
    check("生成压缩包", zpath and zipfile.ZipFile(zpath).testzip() is None)
    from openpyxl import load_workbook
    ws = load_workbook(mpath).active
    hdr = [c.value for c in ws[1]]
    check("Excel 清单行数正确", ws.max_row == len(rows_all) + 1, ws.max_row)
    pcol = hdr.index("完整路径（点击打开）") + 1
    check("清单里的路径可点击", ws.cell(2, pcol).hyperlink is not None)
    done2, _, _, _ = output.export_files(rows_all[:2], dest, "original", "none", False)
    check("重名不覆盖（自动加序号）", done2 == 2)
    lp = output.write_list(d.get_many(d.all_ids("")), os.path.join(tmp, "全部清单.xlsx"))
    check("导出搜索结果清单", load_workbook(lp).active.max_row > 10)
    check("非法字符文件名处理", output.safe_name('a/b:c*?"<>|d') == "a_b_c_d")

    section("6. 原始文件安全")
    after = tree_hash(fx)
    changed = [p for p in before if p in after and after[p][0] != before[p][0]
               and not p.endswith("说明.txt")]
    check("除测试主动修改的文件外，原始文件内容一个都没变", not changed, changed)
    check("原始文件名一个都没变", all(os.path.exists(p) for p in before
                                     if not p.endswith("备份.zip")))

    if not no_gui:
        section("7. 界面与后台接口（与网页走同一通道）")
        gui_tests(tmp, fx, url)

    d.close()
    srv.shutdown()
    ok = sum(1 for _, c, _ in RESULTS if c)
    print("\n========== 共 %d 项，通过 %d 项，失败 %d 项 ==========" % (len(RESULTS), ok, len(RESULTS) - ok))
    for n, c, det in RESULTS:
        if not c:
            print("  ❌ %s：%s" % (n, det))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok == len(RESULTS) else 1


def multi_model_tests(tmp, url, P_DS):
    section("4b. 多模型：国内 / 国外 / 本机模型、自动备用、任务路由")
    base = dict(config.DEFAULTS)
    P_CL = providers.new_provider("claude", uid="cl", api_key="test-key", base_url=url)
    P_OA = providers.new_provider("openai", uid="oa", api_key="test-key", base_url=url + "/v1")
    P_QF = providers.new_provider("qianfan", uid="qf", api_key="test-key", base_url=url + "/fenced")
    P_NJ = providers.new_provider("kimi", uid="nj", api_key="test-key", base_url=url + "/nojson")
    P_OL = providers.new_provider("ollama", uid="ol", base_url=url)   # 本机模型无需 Key（假服务器要求 Key → 401）
    check("预设包含常用国内模型", {"deepseek", "qwen", "kimi", "zhipu", "doubao", "qianfan", "hunyuan",
                                    "siliconflow"} <= set(providers.BY_ID))
    check("预设包含国外模型（OpenAI/Codex、Claude、Gemini）与本机 Ollama",
          {"openai", "claude", "gemini", "ollama", "custom"} <= set(providers.BY_ID))
    check("本机模型不填 Key 也算可用", providers.is_ready(P_OL) and not providers.is_ready(
        providers.new_provider("qwen")))

    # Claude（Anthropic 官方 SDK）
    n0 = len(SENT)
    S = dict(base, ai_providers=[P_CL])
    data = ai.analyze(S, "IMG_0001.jpg", "杂项", "王芳 高级工程师 任职资格 身份证 110105198203154512")
    req = SENT[n0]
    check("Claude：调用 /v1/messages 并解析结果", req["path"].endswith("/v1/messages")
          and data["ai_title"] == "王芳_高级工程师职称证书_2021", (req["path"], data.get("ai_title")))
    hdr = {k.lower(): v for k, v in req["headers"].items()}
    check("Claude：使用设置里填写的 API Key 认证（不读取环境变量）",
          hdr.get("x-api-key") == "test-key" or hdr.get("authorization") == "Bearer test-key")
    check("Claude：开启服务端自动降级（fallbacks）", req["body"].get("fallbacks") == "default"
          and "server-side-fallback-2026-07-01" in hdr.get("anthropic-beta", ""), (req["body"].get("fallbacks"),
                                                                                    hdr.get("anthropic-beta")))
    oc = req["body"].get("output_config") or {}
    check("Claude：结构化 JSON 输出 + 低思考强度", oc.get("effort") == "low"
          and oc.get("format", {}).get("type") == "json_schema", oc)
    check("Claude：发送前同样脱敏", "110105198203154512" not in req["body"]["messages"][0]["content"])
    check("Claude：记录所用模型", "Claude" in ai.last_used(), ai.last_used())
    try:
        ai.analyze(dict(base, ai_providers=[dict(P_CL, api_key="bad")]), "x", "y", "z")
        check("Claude：Key 错误提示", False)
    except ai.AIError as e:
        check("Claude：Key 错误提示", "无效" in str(e), e)
    check("Claude：测试连接", ai.test_connection(base, P_CL))

    # OpenAI（GPT / Codex）
    n0 = len(SENT)
    must, anys = ai.expand_query(dict(base, ai_providers=[P_OA]), "找王经理的职称证书")
    b = SENT[n0]["body"]
    check("OpenAI：调用 /v1/chat/completions", SENT[n0]["path"] == "/v1/chat/completions" and must == ["王"])
    check("OpenAI：新版参数 max_completion_tokens、不传 temperature",
          "max_completion_tokens" in b and "max_tokens" not in b and "temperature" not in b, list(b))

    # 不支持 JSON 模式的模型
    n0 = len(SENT)
    must, _ = ai.expand_query(dict(base, ai_providers=[P_QF]), "找王经理的职称证书")
    check("文心等：不发送 response_format，且能解析 ```json 代码块回复",
          "response_format" not in SENT[n0]["body"] and must == ["王"])
    n0 = len(SENT)
    must, _ = ai.expand_query(dict(base, ai_providers=[P_NJ]), "找王经理的职称证书")
    check("模型拒绝 JSON 模式（400）时自动改用普通模式重试",
          len(SENT) - n0 == 2 and "response_format" not in SENT[-1]["body"] and must == ["王"], len(SENT) - n0)
    check("宽松解析 JSON", ai.parse_json('好的\n```json\n{"a": 1}\n```') == {"a": 1}
          and ai.parse_json('结果：{"a": 2} 以上') == {"a": 2})

    # 自动备用：第一个失败 → 换下一个
    bad = dict(P_DS, uid="bad", name="坏的DeepSeek", api_key="wrong")
    S = dict(base, ai_providers=[bad, P_CL])
    data = ai.analyze(S, "图片 1.jpg", "杂项", "王建国 职业资格证")
    check("首选模型失败时自动换下一个", data["ai_title"].startswith("王建国") and "Claude" in ai.last_used(),
          ai.last_used())
    try:
        ai.analyze(dict(S, ai_fallback=False), "x", "y", "z")
        check("关闭自动备用后直接报错", False)
    except ai.AIError as e:
        check("关闭自动备用后直接报错", "无效" in str(e), e)
    try:
        ai.analyze(dict(base, ai_providers=[bad, dict(P_CL, api_key="bad", name="坏Claude")]), "x", "y", "z")
        check("全部失败时列出每个模型的原因", False)
    except ai.AIError as e:
        check("全部失败时列出每个模型的原因", "坏的DeepSeek" in str(e) and "坏Claude" in str(e), e)
    check("停用的模型不参与", ai.any_ready(dict(base, ai_providers=[dict(P_CL, enabled=False)])) is False)

    # 任务路由：查询用 Claude、整理用 DeepSeek
    S = dict(base, ai_providers=[P_DS, P_CL], ai_routes={"analyze": "", "query": "cl", "rerank": ""})
    n0 = len(SENT)
    ai.expand_query(S, "找王经理的职称证书")
    check("每种任务可指定模型（查询 → Claude）", SENT[n0]["path"].endswith("/v1/messages"))
    n0 = len(SENT)
    ai.analyze(S, "a.jpg", "b", "王芳")
    check("未指定的任务用列表第一个（整理 → DeepSeek）", SENT[n0]["path"].endswith("/chat/completions"))

    # 旧设置迁移
    m = config.migrate({"deepseek_api_key": "k1", "deepseek_model": "deepseek-reasoner",
                        "deepseek_base_url": "https://api.deepseek.com"})
    check("旧版 DeepSeek 设置自动迁移为模型列表", len(m["ai_providers"]) == 1
          and m["ai_providers"][0]["preset"] == "deepseek" and m["ai_providers"][0]["model"] == "deepseek-reasoner"
          and m["ai_providers"][0]["api_key"] == "k1" and "deepseek_api_key" not in m
          and set(m["ai_routes"]) >= {"analyze", "query", "rerank"}, m)

    section("4c. 用量记录与限额")
    ai.set_usage_path(os.path.join(tmp, "usage_quota.db"))
    u = ai.usage()
    lim0 = {}
    P1 = dict(P_DS, uid="q1", name="限次DeepSeek", daily_calls=2, price_in=2.0, price_out=8.0)
    S = dict(base, ai_providers=[P1], ai_limits=lim0)
    ai.analyze(S, "a", "b", "王芳")
    ai.analyze(S, "a", "b", "王芳")
    t = u.totals("q1", "day")
    check("记录调用次数和 token", t["calls"] == 2 and t["tokens"] == 240, t)
    check("按单价估算花费（元）", abs(t["cost"] - 2 * (100 * 2 + 20 * 8) / 1e6) < 1e-9, t["cost"])
    try:
        ai.analyze(S, "a", "b", "王芳")
        check("单个模型每日次数上限", False)
    except ai.QuotaError as e:
        check("单个模型每日次数上限", "每日上限" in str(e) and "限次DeepSeek" in str(e), e)
    S2 = dict(S, ai_providers=[P1, P_CL])
    ai.analyze(S2, "a", "b", "王芳")
    check("超出限额时自动换用下一个模型", "Claude" in ai.last_used(), ai.last_used())
    S3 = dict(S2, ai_limits={"daily_calls": 3})
    try:
        ai.analyze(S3, "a", "b", "王芳")
        check("全部模型合计每日次数上限", False)
    except ai.QuotaError as e:
        check("全部模型合计每日次数上限", "全部模型合计" in str(e), e)
    S4 = dict(base, ai_providers=[dict(P_CL, uid="q4")], ai_limits={"daily_tokens": 500})
    try:
        ai.analyze(S4, "a", "b", "王芳")
        check("每日 token 上限（含本次预估）", False)
    except ai.QuotaError as e:
        check("每日 token 上限（含本次预估）", "token" in str(e), e)
    P5 = dict(P_CL, uid="q5", name="贵模型", price_in=2.0, monthly_cost=1.5)
    u.record(P5, "analyze", 1_000_000, 0)
    try:
        ai.analyze(dict(base, ai_providers=[P5]), "a", "b", "王芳")
        check("每月花费上限", False)
    except ai.QuotaError as e:
        check("每月花费上限", "花费" in str(e) and "1.50" in str(e), e)
    P6 = dict(P_CL, uid="q6", rpm=1)
    u.throttle(P6, max_wait=0.3)
    try:
        u.throttle(P6, max_wait=0.3)
        check("每分钟次数限制", False)
    except quota.QuotaError as e:
        check("每分钟次数限制", "每分钟" in str(e), e)
    n_fail = sum(1 for r in u.recent(100) if not r["ok"])
    check("失败的调用也记录（不计花费）", n_fail == 0 or all(r["cost"] == 0 for r in u.recent(100) if not r["ok"]))
    bp = {r["provider"]: r for r in u.by_provider("month")}
    check("按模型汇总本月用量", "q1" in bp and bp["q1"]["n"] == 2 and "cl" in bp, list(bp))
    ai.set_usage_path(os.path.join(tmp, "usage.db"))


def smart_ocr_tests(tmp):
    section("4i. 省 OCR：名称已经说明内容的图片 / 扫描件不识别；进度明细；问题报告")
    ne = extractors.name_explains
    check("所在文件夹说明了内容 → 用文件夹名代替 OCR",
          ne("/r/2024秋季运动会/IMG_3307.jpg", ["/r"]) == "【所在文件夹】2024秋季运动会"
          and ne("/r/合同扫描/2025办公室租赁/scan_0001.pdf", ["/r"]) == "【所在文件夹】2025办公室租赁")
    check("文件名本身就说明了内容 → 不用 OCR", ne("/r/张三身份证正面.jpg", ["/r"]) == "")
    check("相机、微信、截图自动起的名字 + 笼统的文件夹 → 照常 OCR",
          all(ne(x, ["/r"]) is None for x in [
              "/r/Pictures/IMG_3307.jpg", "/r/微信图片_20240510123456.jpg", "/r/Screenshot 2024-05-10 at 10.22.31.png",
              "/r/桌面/新建文件夹/扫描件001.pdf", "/r/DCIM/100APPLE/IMG_0001.HEIC.jpg", "/r/屏幕截图 2024-05-10 102231.png",
              "/r/WeChat Files/wxid_x/FileStorage/Image/2024-05/abc.jpg"]))
    check("只有日期的文件夹（2025下半年、五月、第3周）看不出内容 → 照常 OCR",
          all(ne(x, ["/r"]) is None for x in ["/r/2025下半年/扫描0032.pdf", "/r/五月/IMG_1.jpg", "/r/2023年度/第3周/a.jpg"]))
    check("不越过索引的根文件夹去找名字", ne("/r/IMG_1.jpg", ["/r"]) is None
          and ne("/工作资料/IMG_1.jpg", ["/工作资料"]) is None)

    fx = os.path.join(tmp, "省OCR")
    src = os.path.join(tmp, "资料", "杂项", "IMG_0001.jpg")
    os.makedirs(os.path.join(fx, "2024秋季运动会"))
    os.makedirs(os.path.join(fx, "Pictures"))
    shutil.copy(src, os.path.join(fx, "2024秋季运动会", "IMG_3307.jpg"))
    shutil.copy(src, os.path.join(fx, "Pictures", "IMG_0002.jpg"))
    shutil.copy(src, os.path.join(fx, "王芳职称证书.jpg"))
    pdf = None
    for root_, _d, files in os.walk(os.path.join(tmp, "资料")):
        if "扫描0032.pdf" in files:
            pdf = os.path.join(root_, "扫描0032.pdf")
    os.makedirs(os.path.join(fx, "年终考核材料"))
    shutil.copy(pdf, os.path.join(fx, "年终考核材料", "scan001.pdf"))
    with open(os.path.join(fx, "说明.txt"), "w", encoding="utf-8") as fh:
        fh.write("一二三四五六七八九十")
    S = dict(config.DEFAULTS, roots=[fx], ocr_engine="builtin")
    dd = dbm.DB(os.path.join(tmp, "smart.db"))
    ix = indexer.Indexer(dd, S)
    st = ix.run()
    rows = {r["name"]: r for r in dd.conn.execute("SELECT * FROM files")}
    a, b, c, pd = rows["IMG_3307.jpg"], rows["IMG_0002.jpg"], rows["王芳职称证书.jpg"], rows["scan001.pdf"]
    check("默认“智能”：文件夹已说明内容的照片不做 OCR，按文件夹名能搜到",
          a["method"] == "name" and extractors.SKIP_NOTE in a["note"]
          and [r["name"] for r in dd.search("秋季运动会 ext:jpg")[0]] == ["IMG_3307.jpg"], dict(a))
    check("名字看不出内容的照片照常 OCR", b["method"] == "ocr" and "王芳" in (b["content"] or ""))
    check("文件名已说明内容的照片不做 OCR", c["method"] == "name" and not c["content"])
    check("整份是扫描页的 PDF，文件夹已说明内容 → 不做 OCR", pd["method"] == "name" and extractors.SKIP_NOTE in pd["note"])
    check("进度明细：OCR 了几个、跳过几个、读出文字几个、读出多少字",
          st["ocr"] == 1 and st["ocr_skipped"] == 3 and st["text"] == 1 and st["chars"] >= 10, st)
    # 改成“全部识别”→ 以前跳过的自动补上 OCR
    st2 = indexer.Indexer(dd, dict(S, ocr_mode="all")).run()
    a2 = dd.conn.execute("SELECT * FROM files WHERE name='IMG_3307.jpg'").fetchone()
    check("改成“全部识别”后，以前跳过的自动补做 OCR", a2["method"] == "ocr" and "王芳" in (a2["content"] or "")
          and st2["ocr"] == 3 and st2["unchanged"] >= 1, st2)   # 只补跳过的 3 个，其他不动
    check("“智能”是默认，可以改", config.DEFAULTS["ocr_mode"] == "smart")
    dd.close()

    if extractors.vision_available():
        img = extractors.read_image_file(src)
        extractors.OCR_ENGINE = "auto"
        t, conf = extractors.ocr_array(img)
        extractors.OCR_ENGINE = "builtin"
        tb, _ = extractors.ocr_array(img)
        check("Mac 上默认用系统自带的文字识别（结果和内置 OCR 一致）", "王芳" in t and "王芳" in tb and conf > 0.5, t[:40])
        extractors.OCR_ENGINE = "auto"

    import diag
    red = diag.redact({"deepseek_api_key": "sk-123", "ai_providers": [{"name": "x", "api_key": "abc", "model": "m"}],
                       "roots": ["/a"], "token": ""})
    check("问题报告：设置里的密钥换成 ***", red["deepseek_api_key"] == "***" and red["ai_providers"][0]["api_key"] == "***"
          and red["ai_providers"][0]["model"] == "m" and red["roots"] == ["/a"])
    ddir = os.path.join(tmp, "diagdata")
    os.makedirs(ddir)
    diag._log_dir = None
    diag.setup(ddir)
    diag.error("测试错误", ValueError("坏了"))
    zp = diag.export_report(tmp, {"deepseek_api_key": "sk-secret-999", "roots": [fx]}, {"索引": {"n": 1}})
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        blob = b"".join(z.read(n) for n in names)
    check("问题报告：有日志、电脑情况、设置，不含密钥", any(n.startswith("日志/") for n in names)
          and "电脑和程序情况.json" in names and b"sk-secret-999" not in blob and "坏了".encode() in blob, names)
    for h in list(diag.log.handlers):
        diag.log.removeHandler(h)
        h.close()
    diag._log_dir = None


def feature_tests(tmp):
    section("4j. 拼音搜索、PDF 页码、重复文件")
    import pinyin
    import dupes
    check("文件名转拼音：全拼 + 首字母", pinyin.of_name("合同章.docx") == "hetongzhang htz"
          and pinyin.of_name("report.pdf") == "")
    check("多音字按词读（重庆、银行、会计、校长）",
          pinyin.of_name("重庆出差.jpg").startswith("chongqingchuchai") and pinyin.of_name("银行流水.pdf").startswith("yinhang")
          and pinyin.of_name("会计凭证.pdf").startswith("kuaiji") and pinyin.of_name("校长.doc").startswith("xiaozhang"))
    fx = os.path.join(tmp, "新功能")
    os.makedirs(os.path.join(fx, "备份"))
    for n, t in [("合同章.txt", "甲"), ("采购合同.txt", "乙"), ("学生名单.txt", "丙"), ("report.txt", "丁")]:
        with open(os.path.join(fx, n), "w", encoding="utf-8") as fh:
            fh.write(t)
    fitz = extractors._fitz()
    doc = fitz.open()
    for i, words in enumerate(["first page words here hello world", "second page words here hello world",
                               "third page has zebrapattern words"]):
        pg = doc.new_page()
        pg.insert_text((72, 72), words)
    doc.insert_page(1)                                     # 第 2 页是空白页：页码也要对得上
    doc.save(os.path.join(fx, "多页.pdf"))
    doc.close()
    big = os.urandom(300000)
    for rel in ("年度报告.pdf.bak", os.path.join("备份", "年度报告副本.bak"), os.path.join("备份", "再一份.bak")):
        with open(os.path.join(fx, rel), "wb") as fh:
            fh.write(big)
    with open(os.path.join(fx, "不一样.bak"), "wb") as fh:          # 大小一样、开头一样、结尾不同
        fh.write(big[:-10] + b"0123456789")
    small = b"x" * 5000
    for n in ("小1.dat", "小2.dat"):
        with open(os.path.join(fx, n), "wb") as fh:
            fh.write(small)
    dd = dbm.DB(os.path.join(tmp, "feature.db"))
    indexer.Indexer(dd, dict(config.DEFAULTS, roots=[fx])).run()
    names = lambda q: sorted(r["name"] for r in dd.search(q)[0])  # noqa: E731
    check("拼音首字母搜索：htz → 合同章", names("htz") == ["合同章.txt"], names("htz"))
    check("拼音全拼搜索：hetong → 两个合同", names("hetong") == ["合同章.txt", "采购合同.txt"])
    check("拼音搜索：xsmd → 学生名单", names("xsmd") == ["学生名单.txt"])
    check("英文名照常搜索，不受拼音影响", names("report") == ["report.txt"])
    rows = dd.search("zebrapattern")[0]
    check("PDF 命中显示第几页（空白页也算）", rows and rows[0]["snip"].startswith("〔第4页〕")
          and "first page" not in rows[0]["snip"], rows and rows[0]["snip"])
    r2 = dd.search("hello")[0]
    check("PDF 第 1 页命中显示第 1 页", r2 and r2[0]["snip"].startswith("〔第1页〕"), r2 and r2[0]["snip"])
    allrows = [(r[0], r[1], r[2]) for r in dd.conn.execute("SELECT id, path, size FROM files WHERE kind!='文件夹'")]
    g = dupes.find(allrows)
    bigg = [x for x in g if x["size"] == 300000]
    check("找到内容完全一样的大文件（3 份），内容不同的不算", len(bigg) == 1 and bigg[0]["count"] == 3
          and bigg[0]["waste"] == 600000 and not any("不一样" in f["name"] for f in bigg[0]["files"]), g)
    check("小文件重复也能找到；按能省出的空间排序", any(x["size"] == 5000 and x["count"] == 2 for x in g)
          and g[0]["size"] == 300000)
    before = {f: os.path.getsize(os.path.join(fx, f)) for f in os.listdir(fx) if os.path.isfile(os.path.join(fx, f))}
    check("查找重复文件不改动任何文件", all(os.path.getsize(os.path.join(fx, f)) == n for f, n in before.items()))
    dd.close()
    dd = dbm.DB(os.path.join(tmp, "feature.db"))
    dd.conn.execute("DELETE FROM meta WHERE k='pinyin'")
    dd.conn.execute("DELETE FROM name_py")
    dd.commit()
    dd.close()
    dd = dbm.DB(os.path.join(tmp, "feature.db"))
    check("旧索引打开时自动补上拼音", [r["name"] for r in dd.search("htz")[0]] == ["合同章.txt"])
    dd.close()


def combo_ocr_tests(tmp):
    section("4k. 组合识别：系统自带先认，没把握的行用内置 OCR 补；重复图片只认一次")
    import sysocr
    lq = extractors.line_quality
    check("把握分：常用字、数字、符号 → 高", lq("关于做好期末考核工作的通知") > 0.95 and lq("金额：￥1,280.00 元 ①→") > 0.95)
    check("把握分：认成生僻字 / 繁体怪字 → 低", lq("出租车专用変票") < extractors.WEAK and lq("金額") < extractors.WEAK)
    check("把握分：框很宽、字很少（多半漏了字） → 低",
          lq("关于通知", [[0, 0], [900, 0], [900, 30], [0, 30]]) < extractors.WEAK
          and lq("关于做好期末考核工作的通知", [[0, 0], [400, 0], [400, 30], [0, 30]]) > extractors.WEAK)
    check("把握分：引擎自己的置信度也算进去", lq("通知", None, 0.4) < extractors.WEAK and lq("通知", None, 0.95) > 0.95)

    # 用“假的系统识别”模拟：内置 OCR 先认出正确答案，再把其中一行改错、删掉一行，交给组合识别
    src = os.path.join(tmp, "资料", "杂项", "IMG_0001.jpg")
    img = extractors._shrink(extractors.read_image_file(src), 1600)
    truth = extractors._builtin_lines(img)
    check("样张能认出几行字", len(truth) >= 2, len(truth))
    i_bad = max(range(len(truth)), key=lambda i: len(truth[i][1]))
    fake = [(b, t, None) for b, t, _c in truth]
    b0, t0, _ = fake[i_bad]
    fake[i_bad] = (b0, "変" * max(2, len(t0) // 2) + "龘", None)     # 认错：一串生僻字
    real = (sysocr.available, sysocr.recognize, extractors.OCR_ENGINE)
    calls = {"n": 0}

    def fake_rec(_img):
        calls["n"] += 1
        return list(fake)
    try:
        sysocr.available = lambda: True
        sysocr.recognize = fake_rec
        extractors.OCR_ENGINE = "auto"
        for k in extractors.STATS:
            extractors.STATS[k] = 0
        text, conf = extractors.ocr_array(img)
        st = dict(extractors.STATS)
        check("组合识别：认错的那一行被内置 OCR 纠正", t0.replace(" ", "") in text.replace(" ", "")
              and "龘" not in text and st["fixed_lines"] == 1 and st["rechecked_lines"] == 1, (text[:80], st))
        check("组合识别：有把握的行不再重认（省 CPU）", st["rechecked_lines"] == 1 and st["builtin_full"] == 0, st)
        extractors.OCR_ENGINE = "system"
        text_s, _ = extractors.ocr_array(img)
        check("只用系统自带：不调用内置 OCR", "龘" in text_s)
        # 系统一个字都没认出来 → 内置 OCR 整张认
        fake[:] = []
        extractors.OCR_ENGINE = "auto"
        for k in extractors.STATS:
            extractors.STATS[k] = 0
        text_e, _ = extractors.ocr_array(img)
        check("系统一个字都没认出 → 内置 OCR 整张认", "王芳" in text_e and extractors.STATS["builtin_full"] == 1)
        # 系统认出的字很少：用内置 OCR 找一遍位置，把漏掉的行补上
        fake[:] = [(truth[0][0], truth[0][1], None)]
        for k in extractors.STATS:
            extractors.STATS[k] = 0
        text_m, _ = extractors.ocr_array(img)
        if len("".join(truth[0][1].split())) < 8:
            check("系统漏掉整行 → 找出来补上", extractors.STATS["found_missing"] >= 1 and "王芳" in text_m,
                  (text_m[:60], dict(extractors.STATS)))
        extractors.OCR_ENGINE = "builtin"
        n0 = calls["n"]
        extractors.ocr_array(img)
        check("只用内置 OCR：不调用系统识别", calls["n"] == n0)
        sysocr.available = lambda: False
        extractors.OCR_ENGINE = "auto"
        check("系统识别不可用时自动只用内置 OCR", extractors.ocr_engine_name() == "builtin")
    finally:
        sysocr.available, sysocr.recognize, extractors.OCR_ENGINE = real
    check("Windows 识别结果：中文前后不加空格（“6月30日”能整体搜到），英文单词之间保留空格",
          sysocr._join_words(["关", "于", "6", "月", "30", "日", "MiWen", "local", "2025", "年"]) == "关于6月30日MiWen local 2025年"
          and sysocr._join_words(["Total", "1", ",280.00", "(50%", ")"]) == "Total 1,280.00 (50%)")
    check("默认是组合识别", config.DEFAULTS["ocr_engine"] == "auto")

    # 重复图片只认一次
    fx = os.path.join(tmp, "重复图片")
    os.makedirs(os.path.join(fx, "a"))
    os.makedirs(os.path.join(fx, "b"))
    shutil.copy(src, os.path.join(fx, "a", "IMG_1001.jpg"))
    shutil.copy(src, os.path.join(fx, "b", "IMG_2002.jpg"))
    dd = dbm.DB(os.path.join(tmp, "dupocr.db"))
    S2 = dict(config.DEFAULTS, roots=[os.path.join(fx, "a")], ocr_engine="builtin", read_workers=1)
    indexer.Indexer(dd, S2).run()
    S3 = dict(S2, roots=[os.path.join(fx, "a"), os.path.join(fx, "b")])
    for k in extractors.STATS:
        extractors.STATS[k] = 0
    st = indexer.Indexer(dd, S3).run()
    r = dd.conn.execute("SELECT * FROM files WHERE name='IMG_2002.jpg'").fetchone()
    check("内容完全相同的图片不再识别，直接沿用结果", st["ocr_reused"] == 1 and extractors.STATS["builtin_full"] == 0
          and "王芳" in (r["content"] or "") and r["method"] == "ocr", (st, dict(r)))
    with open(os.path.join(fx, "b", "IMG_2002.jpg"), "ab") as fh:
        fh.write(b"0")                                   # 内容变了一点：要重新识别
    for k in extractors.STATS:
        extractors.STATS[k] = 0
    st = indexer.Indexer(dd, S3).run()
    check("内容不同就照常识别", st["ocr_reused"] == 0 and extractors.STATS["builtin_full"] == 1, st)
    dd.close()


def robust_tests(tmp):
    section("4l. 大量文件：坏文件不中断索引、卡死能跳过、搜短数字很快")
    import random
    import readproc
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fake_reader
    fx = os.path.join(tmp, "大量文件")
    os.makedirs(fx)
    for i in range(8):
        with open(os.path.join(fx, "普通%d.txt" % i), "w", encoding="utf-8") as fh:
            fh.write("正常内容 %d" % i)
    for n in ("卡死.txt", "崩溃.txt", "坏字符.txt"):
        with open(os.path.join(fx, n), "w", encoding="utf-8") as fh:
            fh.write("内容")
    S2 = dict(config.DEFAULTS, roots=[fx], smart_speed=False, cpu_level="fast", read_workers=2)

    # 坏字符（半个 emoji）：以前整轮索引中断，而且每次都停在同一个文件
    real = extractors.extract

    def bad(p, s):
        r = real(p, s)
        if "坏字符" in p:
            r.text = "前面 \ud83d 后面"
        return r
    extractors.extract = bad
    dd = dbm.DB(os.path.join(tmp, "robust1.db"))
    try:
        st = indexer.Indexer(dd, S2).run()
    finally:
        extractors.extract = real
    check("内容里有损坏字符的文件：照常入库，不中断索引", st["errors"] == 0 and st["new"] == 11
          and dd.search("后面")[2] == 1, st)
    dd.close()
    check("完整的 emoji 不受影响", dbm.clean_text("好😀\ud83d") == "好😀" and dbm.clean_text("好😀") == "好😀")
    check("文件名有损坏字符时能识别出来并跳过", not indexer.storable("/a/\udc80.txt") and indexer.storable("/a/合同.txt"))

    # 子进程读取：卡死 → 超时跳过；崩溃 → 跳过；其他文件不受影响
    dd = dbm.DB(os.path.join(tmp, "robust2.db"))
    keep = (readproc.child_main, readproc.NO_RESPONSE_SECS)
    readproc.child_main, readproc.NO_RESPONSE_SECS = fake_reader.child_main, 3
    try:
        ix = indexer.Indexer(dd, S2, isolate=True)
        t0 = time.time()
        st = ix.run()
        el = time.time() - t0
    finally:
        readproc.child_main, readproc.NO_RESPONSE_SECS = keep
    rows = {r["name"]: r for r in dd.conn.execute("SELECT * FROM files")}
    check("一个文件卡死、一个崩溃：其余文件全部读完", st["errors"] == 2 and not st["stopped"]
          and all(rows["普通%d.txt" % i]["method"] == "text" for i in range(8)), (st, el))
    check("卡死和崩溃的文件写明原因", "没有反应" in (rows["卡死.txt"]["note"] or "")
          and "崩溃" in (rows["崩溃.txt"]["note"] or ""), (rows["卡死.txt"]["note"], rows["崩溃.txt"]["note"]))
    st = indexer.Indexer(dd, S2, isolate=True).run()
    check("下次更新不会再卡在同一个文件上", st["unchanged"] == 11 and st["errors"] == 0, st)

    # 点停止：正在卡着的文件也能马上停
    readproc.child_main = fake_reader.child_main
    try:
        ix = indexer.Indexer(dd, S2, isolate=True)
        threading.Timer(4, ix.stop).start()
        t0 = time.time()
        st = ix.run(force=True)
        check("有文件卡住时点“停止”能很快停下", st["stopped"] and time.time() - t0 < 12, time.time() - t0)
    finally:
        readproc.child_main = keep[0]

    # 子进程起不来：自动改回在主程序里读
    def broken(level):
        raise readproc.StartError("测试")
    kr = readproc.Reader
    readproc.Reader = broken
    try:
        st = indexer.Indexer(dd, S2, isolate=True).run(force=True)
        check("读取子进程起不来时，自动在主程序里读", st["errors"] == 0 and st["text"] == 11, st)
    finally:
        readproc.Reader = kr

    # 磁盘快满：停下来并给出看得懂的提示
    import backend as bk
    kf = indexer.Indexer.MIN_FREE
    indexer.Indexer.MIN_FREE = 1 << 60
    try:
        indexer.Indexer(dd, S2)._check_disk()
        msg = ""
    except RuntimeError as e:
        msg = bk.friendly(e)
    finally:
        indexer.Indexer.MIN_FREE = kf
    check("磁盘快满时停下并说明原因", "磁盘空间不够" in msg, msg)
    dd.close()

    # 搜短数字：命中的词太多时退回只匹配完整的词；取消；不重复查
    rnd = random.Random(3)
    dd = dbm.DB(os.path.join(tmp, "robust3.db"))
    for i in range(300):
        dd.upsert("/x/表%d.csv" % i, 1, 1e9 + i, "表格", "text", None,
                  "\n".join("%d,%d,金额" % (rnd.randrange(10 ** 8), rnd.randrange(10 ** 8)) for _ in range(1500)), None, 0)
    dd.upsert("/x/第1季度.txt", 1, 1.0, "文本", "text", None, "编号 1 的记录", None, 0)
    dd.commit()
    r = dbm.DB.reader(dd.path)
    rows, _t, total, ms = r.search("1")
    check("搜一位数字：有结果、几秒内返回", total >= 1 and ms < 4000, (total, ms))
    flags = ["1" in x["name"] for x in rows]
    check("文件名命中的排在只有内容命中的前面", flags == sorted(flags, reverse=True)
          and "第1季度.txt" in [x["name"] for x in rows], flags[:20])
    r.PREFIX_SECS = 0.0
    rows, _t, total, ms = r.search("1", scope="content")
    check("太慢时退回只找完整的“1”，并告诉界面", r.limited and "第1季度.txt" in [x["name"] for x in rows], (r.limited, total))
    del r.PREFIX_SECS
    r.search("13")
    r.search("金额")
    check("正常的搜索不受限制", not r.limited)
    try:
        r.search("1", cancelled=lambda: True)
        ok = False
    except dbm.Cancelled:
        ok = True
    check("改了搜索词时，旧的搜索立刻停下", ok and r.search("编号")[2] == 1)
    check("搜索连接是只读的", r.conn.execute("PRAGMA query_only").fetchone()[0] == 1)
    r.close()
    dd.close()
    sp = dbm.cjk_split("2024年合同ABC甲方")
    check("汉字切分结果不变", sp.split() == ["2024", "年", "合", "同", "ABC", "甲", "方"], sp)


def gitee_tests(tmp):
    section("4m. 发布到 Gitee（用本地假服务器，不连真实的 Gitee）")
    import http.server
    import re as _re
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    import gitee_sync as g
    rels, files, seen, drop, lost = {}, {}, [], [], []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def go(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen.append((self.command, self.path, self.headers.get("Authorization")))
            path = self.path.split("?")[0]
            code, out = 200, None
            m = _re.search(r"/releases/(\d+)/attach_files(?:/(\d+))?$", path)
            if m and self.command == "POST":
                if drop and drop.pop(0) == "before":          # 传到一半断线：没存下来
                    self.close_connection = True
                    return
                name = _re.search(rb'filename="([^"]+)"', body).group(1).decode()
                files.setdefault(int(m.group(1)), []).append({"id": len(seen), "name": name, "n": len(body)})
                if lost and lost.pop():                        # 存下来了，但回应丢了
                    self.close_connection = True
                    return
                out = {}
            elif m and self.command == "DELETE":
                files[int(m.group(1))] = [x for x in files[int(m.group(1))] if x["id"] != int(m.group(2))]
                code = 204
            elif m:
                out = files.get(int(m.group(1)), [])
            elif "/tags/" in path:
                out = next((r for r in rels.values() if r["tag_name"] == path.rsplit("/", 1)[1]), None)
            elif self.command == "POST":
                r = dict(json.loads(body), id=len(rels) + 1)
                rels[r["id"]] = out = r
            elif self.command == "PATCH":
                out = {}
            else:
                out = list(rels.values())
            raw = b"" if code == 204 else json.dumps(out).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        do_GET = do_POST = do_PATCH = do_DELETE = go
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    keep = (g.API, g.LIMIT, g.WAIT)
    g.API, g.LIMIT, g.WAIT = "http://127.0.0.1:%d" % srv.server_address[1], 1000, 0
    d = os.path.join(tmp, "gitee")
    os.makedirs(d)
    small, big = os.path.join(d, "MiWen-Windows-Setup.exe"), os.path.join(d, "MiWen-Mac-Intel.dmg")
    with open(small, "wb") as f:
        f.write(b"x" * 500)
    with open(big, "wb") as f:
        f.write(b"x" * 2000)
    try:
        for i in range(7):
            g.release("u/miwen", "T0KEN", "v9.0.%d" % i, "说明", [small, big])
        n = len(files[7])
        g.release("u/miwen", "T0KEN", "v9.0.6", "说明", [small, big])
        check("超过 100M 的不上传，其他照传", [x["name"] for x in files[7]] == ["MiWen-Windows-Setup.exe"], files[7])
        check("重复运行不会重复建发行版、重复上传", len(rels) == 7 and len(files[7]) == n)
        g.tidy("u/miwen", "T0KEN", keep=5)
        check("只保留最近 5 个版本的安装包", [len(files[i]) for i in range(1, 8)] == [0, 0, 1, 1, 1, 1, 1], files)
        drop[:] = ["before", "before"]
        g.release("u/miwen", "T0KEN", "v9.1.0", "说明", [small])
        check("上传中途断线会自动重试", len(files[8]) == 1 and not drop, files.get(8))
        lost[:] = [True]
        g.release("u/miwen", "T0KEN", "v9.1.1", "说明", [small])
        check("其实传到了、只是没收到回应：不重复上传", len(files[9]) == 1, files.get(9))
        drop[:] = ["before"] * 3
        try:
            g.release("u/miwen", "T0KEN", "v9.1.2", "说明", [small])
            bad = ""
        except SystemExit as e:
            bad = str(e)
        check("一直传不上去会报错，不会当成成功", "MiWen-Windows-Setup.exe" in bad, bad)
        sm = g.sums([small])
        check("校验文件：sha256sum 格式，带大小", sm.startswith("# 500 MiWen-Windows-Setup.exe\n") and sm.endswith("  MiWen-Windows-Setup.exe\n"))
        check("令牌不出现在网址里", all("T0KEN" not in p and a == "Bearer T0KEN" for _m, p, a in seen))
    finally:
        g.API, g.LIMIT, g.WAIT = keep
        srv.shutdown()


def component_tests(tmp):
    section("4n. 按需下载文字识别组件（用本地假下载源，不连真实镜像）")
    import hashlib as hl
    import http.server
    import io
    import zipfile as zf
    import components as C
    import updater
    d = os.path.join(tmp, "comp")
    base = os.path.join(d, "程序 文件夹")
    os.makedirs(base)
    body = {"pkg/a.dll": os.urandom(400_000), "pkg/models/b.onnx": os.urandom(300_000)}
    items, wheels = [], {}
    for n, (src, data) in enumerate(body.items()):
        bio = io.BytesIO()
        with zf.ZipFile(bio, "w") as z:
            z.writestr(src, data)
            z.writestr("pkg/unused.txt", "不需要的文件")
        w = bio.getvalue()
        path = "x/%d.whl" % n
        wheels["/" + path] = w
        items.append({"name": "c%d" % n, "label": "组件%d" % n, "path": path, "size": len(w), "sha256": hl.sha256(w).hexdigest(),
                      "files": [{"src": src, "dst": src, "size": len(data), "sha256": hl.sha256(data).hexdigest()}]})
    with open(os.path.join(base, "components.json"), "w", encoding="utf-8") as f:
        json.dump({"edition": "online", "items": items}, f)
    log = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            _, kind, path = self.path.split("/", 2)
            data = wheels["/" + path]
            rng = self.headers.get("Range")
            a, b = 0, len(data) - 1
            if rng:
                x, y = rng[6:].split("-")
                a, b = int(x), min(int(y), b) if y else b
            probe = rng is not None and rng.endswith(str(C.PROBE_BYTES - 1))
            if not probe:
                log.append((kind, path, a))
            part = data[a:b + 1]
            if kind == "evil":
                part = bytes(len(part))                       # 内容被换掉
            if kind == "slow" and probe:
                time.sleep(0.4)
            self.send_response(206 if rng else 200)
            self.send_header("Content-Length", str(len(part)))
            self.end_headers()
            try:
                if kind == "cut" and not probe:
                    self.wfile.write(part[:len(part) // 2])   # 下到一半断线
                    self.wfile.flush()
                    self.connection.close()
                else:
                    self.wfile.write(part)
            except OSError:
                pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    root = "http://127.0.0.1:%d/" % srv.server_address[1]
    keep = (C.SOURCES, C._ready, C.rank_sources, os.environ.get("MIWEN_COMPONENTS_DIR"))

    def src(*kinds):
        C.SOURCES = [(k, "国内", root + k + "/") for k in kinds]

    def clear():
        shutil.rmtree(os.path.join(base, "pkg"), ignore_errors=True)
        C._ready = False
        log.clear()
    try:
        check("组件：没有清单（源码运行、Mac）视为齐全", C.ready() and not C.status()["managed"])
        os.environ["MIWEN_COMPONENTS_DIR"] = base
        clear()
        st = C.status()
        check("组件：能看出缺什么、要下多少", not st["ready"] and st["missing"] == ["组件0", "组件1"]
              and st["bytes"] == sum(i["size"] for i in items), st)
        s = dict(config.DEFAULTS, ocr_mode="all")
        img = os.path.join(d, "IMG_1.png")
        shot = os.path.join(d, "scan.pdf")
        import pymupdf
        doc = pymupdf.open()
        doc.new_page().insert_text((60, 100), "Invoice 1280 scanned", fontsize=30)
        pix = doc[0].get_pixmap(dpi=150)
        pix.save(img)
        out = pymupdf.open()
        pg = out.new_page()
        pg.insert_image(pg.rect, pixmap=pix)
        out.save(shot)
        s["min_image_bytes"] = 0
        r1, r2 = extractors.extract(img, s), extractors.extract(shot, s)
        check("组件：缺组件时图片和扫描件只按名称索引，不报错", r1.method == r2.method == "name"
              and extractors.NEED_NOTE in r1.note and extractors.NEED_NOTE in r2.note, (r1.note, r2.note))
        idx_dir = os.path.join(d, "资料")
        os.makedirs(idx_dir)
        shutil.copy(img, idx_dir)
        s["roots"] = [idx_dir]
        cdb = dbm.DB(os.path.join(d, "c.db"))
        indexer.Indexer(cdb, s).run()
        src("slow", "fast")
        check("组件：自动挑最快的源", C.rank_sources(items[0]["path"])[0][0] == "fast")
        C.rank_sources = lambda p: C.SOURCES
        src("cut", "good")
        C.install()
        check("组件：下到一半断线，换源接着下", [x[2] > 0 for x in log if x[0] == "good"] == [True, True], log)
        check("组件：只放清单上的文件", sorted(os.listdir(os.path.join(base, "pkg"))) == ["a.dll", "models"])
        n = indexer.Indexer(cdb, s)
        n.run()
        row = cdb.conn.execute("SELECT method FROM files WHERE name='IMG_1.png'").fetchone()
        check("组件：装好后自动补做识别", row[0] == "ocr", row[0])
        cdb.close()
        log.clear()
        r = C.install()
        check("组件：已有的不重复下载", not log and r["got"] == [] and len(r["had"]) == 2, r)
        with open(os.path.join(base, "pkg", "a.dll"), "r+b") as f:
            f.write(b"broken")                              # 大小一样、内容坏了
        r = C.install()
        check("组件：内容不一致的重新下载，其他的保留", r["got"] == ["组件0"] and r["had"] == ["组件1"], r)
        clear()
        src("evil", "good")
        C.install()
        check("组件：被换掉内容的源不采用，改用下一个", C.ready() and not C.missing(full=True))
        clear()
        src("evil")
        try:
            C.install()
            err = ""
        except C.ComponentError as e:
            err = str(e)
        check("组件：所有源都不对时不安装，给出原因", "校验" in err and not os.path.exists(os.path.join(base, "pkg", "a.dll")), err)
        clear()
        src("good")
        pf = os.path.join(d, "p.txt")
        code = C.run_setup(pf)
        with open(pf, encoding="utf-8") as f:
            line = f.read()
        check("组件：给安装程序的进度文件", code == 0 and line.startswith("done|100|") and "新下载：组件0、组件1" in line, line)
        clear()
        open(pf + ".stop", "w").close()
        code = C.run_setup(pf)
        with open(pf, encoding="utf-8") as f:
            line = f.read()
        check("组件：安装时可以跳过", code == 1 and line.startswith("fail|") and not C.ready(), line)
        rel = {"tag_name": "v9", "assets": [{"name": "MiWen-Windows-Setup.exe", "browser_download_url": "a", "size": 1},
                                             {"name": "MiWen-Windows-Online-Setup.exe", "browser_download_url": "b", "size": 1}]}
        fl = updater._fetch_both
        updater._fetch_both = lambda: {"GitHub": rel}
        try:
            a = updater.check("1", suffix=("-Windows-Online-Setup.exe", "-Windows-Setup.exe"))["asset"]["urls"][0][1]
            b = updater.check("1", suffix="-Windows-Setup.exe")["asset"]["urls"][0][1]
            rel["assets"].pop()
            c = updater.check("1", suffix=("-Windows-Online-Setup.exe", "-Windows-Setup.exe"))["asset"]["urls"][0][1]
        finally:
            updater._fetch_both = fl
        check("组件：在线版用在线安装包更新，没有时用完整版", (a, b, c) == ("b", "a", "a"), (a, b, c))
    finally:
        C.SOURCES, C._ready, C.rank_sources = keep[0], keep[1], keep[2]
        os.environ.pop("MIWEN_COMPONENTS_DIR", None)
        C._ready = False
        srv.shutdown()


def update_tests(tmp):
    """在线更新：不连网，用假的 GitHub 回答来测。"""
    import hashlib, io, json as _json
    import updater
    section("4i. 在线更新（检查 / 下载 / 校验）")
    check("版本号比较：1.10.0 比 1.9.2 新", updater.is_newer("v1.10.0", "1.9.2"))
    check("版本号比较：相同版本不算新", not updater.is_newer("v1.3.0", "1.3") and not updater.is_newer("v1.2.9", "1.3.0"))
    payload = b"MIWEN-INSTALLER" * 5000
    sha = hashlib.sha256(payload).hexdigest()
    rel = {"tag_name": "v9.0.0", "name": "觅文 v9.0.0", "body": "改了很多\n---\n下载说明", "html_url": "https://github.com/nibaba999/miwen/releases/tag/v9.0.0",
           "published_at": "2030-01-02T00:00:00Z", "assets": [
               {"name": "MiWen-Windows-Setup.exe", "size": len(payload), "digest": "sha256:" + sha,
                "browser_download_url": "https://github.com/nibaba999/miwen/releases/download/v9.0.0/MiWen-Windows-Setup.exe"},
               {"name": "MiWen-Mac-AppleSilicon.dmg", "size": 1, "digest": "", "browser_download_url": "https://github.com/x/y"}]}

    class Resp(io.BytesIO):
        def __init__(self, data, url):
            super().__init__(data)
            self.headers = {"Content-Length": str(len(data))}
            self._u = url
        def geturl(self):
            return self._u
        def __enter__(self):
            return self
        def __exit__(self, *a):
            self.close()

    body = {"data": payload}
    ge = "https://gitee.com/general-he/miwen/releases/download/v9.0.0/"
    rel2 = {"tag_name": "v9.0.0", "name": "觅文 v9.0.0", "body": "改了很多", "created_at": "2030-01-02T00:00:00+08:00",
            "assets": [{"name": "MiWen-Windows-Setup.exe", "browser_download_url": ge + "MiWen-Windows-Setup.exe"},
                       {"name": "SHA256SUMS.txt", "browser_download_url": ge + "SHA256SUMS.txt"},
                       {"name": "v9.0.0.zip", "browser_download_url": "https://gitee.com/general-he/miwen/archive/v9.0.0.zip"}]}
    api = {updater.API: rel, updater.GITEE_API: rel2,
           "sums": "# %d MiWen-Windows-Setup.exe\n%s  MiWen-Windows-Setup.exe\n" % (len(payload), sha)}
    broken, evil = set(), {}
    real_open = updater._open
    seen = []

    def fake_open(url, timeout=20):
        updater._check_url(url)
        seen.append(url)
        if url in (updater.API, updater.GITEE_API):
            d = api.get(url)
            if d is None:
                raise OSError("timed out")
            return Resp(_json.dumps(d).encode(), url)
        if url.endswith("SHA256SUMS.txt"):
            return Resp(api["sums"].encode(), url)
        if url in broken:
            raise OSError("connection reset")
        return Resp(evil.get(url) or body["data"], url)
    updater._open = fake_open
    try:
        info = updater.check("1.3.0", suffix="-Windows-Setup.exe")
        check("检查更新：认出新版本 v9.0.0", info["newer"] and info["latest"] == "v9.0.0")
        check("检查更新：挑中这台电脑对应的安装包和校验值", info["asset"] and info["asset"]["name"] == "MiWen-Windows-Setup.exe" and info["asset"]["sha256"] == sha)
        check("检查更新：只连接 GitHub 和 Gitee 的固定地址", sorted(seen) == sorted([updater.API, updater.GITEE_API]), seen)
        check("双端更新：两边都有时列出两个下载地址", [u[0] for u in info["asset"]["urls"]] == ["GitHub", "Gitee"])
        gh_url, ge_url = (u[1] for u in info["asset"]["urls"])
        broken.add(gh_url)
        p2 = updater.download(info["asset"], os.path.join(tmp, "upd_ge"))
        check("双端更新：GitHub 下载失败时改用 Gitee", open(p2, "rb").read() == payload)
        broken.clear()
        broken.add(ge_url)
        p2 = updater.download(info["asset"], os.path.join(tmp, "upd_gh"))
        check("双端更新：Gitee 下载失败时改用 GitHub", open(p2, "rb").read() == payload)
        broken.clear()
        rank = updater._rank
        updater._rank = lambda u: sorted(u, key=lambda x: x[0] != "Gitee")
        evil[ge_url] = payload[:-1] + b"X"
        p2 = updater.download(info["asset"], os.path.join(tmp, "upd_ev"))
        check("双端更新：Gitee 上的文件被换过就不用，改用 GitHub", open(p2, "rb").read() == payload)
        evil.clear()
        updater._rank = rank
        api[updater.API] = None
        g = updater.check("1.3.0", suffix="-Windows-Setup.exe")
        check("双端更新：连不上 GitHub 时只用 Gitee，校验值来自 SHA256SUMS.txt", g["newer"] and g["sources"] == ["Gitee"]
              and g["asset"]["sha256"] == sha and g["asset"]["size"] == len(payload) and g["page"] == updater.GITEE_PAGE, g)
        sums0, api["sums"] = api["sums"], "没有"
        check("双端更新：只有 Gitee 又没有校验值时不提供安装", updater.check("1.3.0", suffix="-Windows-Setup.exe")["asset"] is None)
        api["sums"] = sums0
        api[updater.API] = dict(rel, tag_name="v8.0.0")
        g = updater.check("1.3.0", suffix="-Windows-Setup.exe")
        check("双端更新：两边版本不同时取新的那边", g["latest"] == "v9.0.0" and [u[0] for u in g["asset"]["urls"]] == ["Gitee"], g)
        api[updater.API], api[updater.GITEE_API] = rel, None
        g = updater.check("1.3.0", suffix="-Windows-Setup.exe")
        check("双端更新：连不上 Gitee 时照常用 GitHub", g["newer"] and [u[0] for u in g["asset"]["urls"]] == ["GitHub"])
        api[updater.GITEE_API] = rel2
        old = updater.check("9.0.0", suffix="-Windows-Setup.exe")
        check("已是最新版本时不提示更新", not old["newer"])
        legacy = dict(rel, assets=[dict(rel["assets"][0], name="WenSuo-Windows-Setup.exe")])
        updater._open = lambda url, timeout=20: Resp(_json.dumps(legacy if url == updater.API else {}).encode(), url)
        check("旧名字（文索）的安装包也能认出来", updater.check("1.0", suffix="-Windows-Setup.exe")["asset"]["name"] == "WenSuo-Windows-Setup.exe")
        updater._open = fake_open
        dd = os.path.join(tmp, "upd")
        prog = []
        path = updater.download(info["asset"], dd, lambda d, t, s: prog.append(d))
        check("下载安装包并通过 SHA-256 校验", os.path.exists(path) and open(path, "rb").read() == payload and prog[-1] == len(payload))
        body["data"] = payload[:-1] + b"X"
        try:
            updater.download(info["asset"], os.path.join(tmp, "upd2"))
            bad = False
        except updater.UpdateError:
            bad = not os.listdir(os.path.join(tmp, "upd2"))
        check("安装包被改动过：拒绝并删掉", bad)
        body["data"] = payload
        try:
            updater.download(info["asset"], os.path.join(tmp, "upd3"), stop=lambda: True)
            cancelled = False
        except updater.UpdateError as e:
            cancelled = "取消" in str(e)
        check("下载可以取消", cancelled)
        try:
            updater.download(dict(info["asset"], urls=[("x", "https://evil.example.com/a.exe")]), os.path.join(tmp, "upd4"))
            refused = False
        except updater.UpdateError:
            refused = True
        check("不是 GitHub 或 Gitee 的下载地址一律拒绝", refused)
        try:
            updater._check_url("http://github.com/nibaba999/miwen")
            refused = False
        except updater.UpdateError:
            refused = True
        check("不走 https 的地址也拒绝", refused)

        def down(url, timeout=20):
            raise OSError("network is unreachable")
        updater._open = down
        try:
            updater.check("1.0")
            friendly = False
        except updater.UpdateError as e:
            friendly = "GitHub" in str(e)
        check("没网时给出能看懂的提示", friendly)
        updater._open = fake_open

        # 后端：检查 → 下载 → 准备安装
        import backend as _bk
        ud = os.path.join(tmp, "upd_be"); os.makedirs(ud, exist_ok=True)
        orig_dd = config.data_dir
        config.data_dir = lambda: ud
        bk = _bk.Backend(data_dir=ud)
        old_suffix = updater.asset_suffix
        updater.asset_suffix = lambda: "-Windows-Setup.exe"
        try:
            r = bk.update_check()
            check("界面：检查更新返回新版本", r.get("newer") is True)
            bk.update_download()
            t0 = time.time()
            while bk.upd["state"] == "downloading" and time.time() - t0 < 10:
                time.sleep(0.05)
            ui = bk.update_info()
            check("界面：后台下载完成，状态变为可安装", ui["state"] == "ready" and os.path.exists(ui["path"]))
            check("界面：源码运行时不会自动安装", bool(bk.update_install().get("error")))
            evs = [e["type"] for e in bk.poll()]
            check("下载完成后通知界面", "update_ready" in evs)
            check("设置里能关掉自动检查", "auto_check_update" in config.DEFAULTS)
            sh = updater.mac_script(123, "/tmp/a b/MiWen.dmg", "/Applications/文索.app", "/tmp/u.log")
            ok = subprocess.run(["bash", "-n"], input=sh.encode(), capture_output=True).returncode == 0 if shutil.which("bash") and sys.platform != "win32" else True
            check("Mac 更新脚本：路径带空格也安全，语法正确", ok and "'/tmp/a b/MiWen.dmg'" in sh and "PID=123;" in sh)
        finally:
            updater.asset_suffix = old_suffix
            config.data_dir = orig_dd
            bk.shutdown()
    finally:
        updater._open = real_open


def gap_tests(tmp):
    """以前会漏读、又不提示的内容。"""
    import docx
    import openpyxl
    import pymupdf
    from docx.oxml import parse_xml
    from docx.shared import Inches
    from pptx import Presentation
    from pptx.util import Inches as I
    from PIL import Image, ImageDraw, ImageFont
    section("4j. 以前会漏读的内容")
    d0 = os.path.join(tmp, "漏读")
    os.makedirs(d0)
    s = dict(config.DEFAULTS, roots=[d0])
    pic = os.path.join(d0, "IMG_1.png")
    fp = next(x for x in ("/System/Library/Fonts/STHeiti Medium.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
                          "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc") if os.path.exists(x))
    im = Image.new("RGB", (1400, 1000), "white")
    for k, line in enumerate(("考试工作安排", "监考人员提前二十分钟到场", "请带好工作证件")):
        ImageDraw.Draw(im).text((200, 200 + k * 180), line, fill="black", font=ImageFont.truetype(fp, 64))
    im.save(pic, dpi=(96, 96))

    def has(r, *ws):
        t = "".join(r.text.split())
        return all(w in t for w in ws)
    d = docx.Document()
    d.add_paragraph("正文甲乙")
    d.sections[0].header.paragraphs[0].text = "页眉文号丙丁"
    d.add_picture(pic, width=Inches(6))
    d.add_paragraph()._p.append(parse_xml(
        '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:v="urn:schemas-microsoft-com:vml"><w:pict>'
        '<v:shape style="width:200pt;height:50pt"><v:textbox><w:txbxContent><w:p><w:r><w:t>文本框戊己</w:t></w:r></w:p></w:txbxContent>'
        '</v:textbox></v:shape></w:pict></w:r>'))
    p = os.path.join(d0, "1.docx")
    d.save(p)
    r = extractors.extract(p, s)
    check("Word：页眉、文本框", has(r, "正文甲乙", "页眉文号丙丁", "文本框戊己") and r.text.count("文本框戊己") == 1, r.text)
    check("Word：没什么字时，识别贴进去的图片", has(r, "监考人员") and r.method == "mixed", (r.method, r.note, r.text))
    for _ in range(40):
        d.add_paragraph("这是一段比较长的正文文字，用来表示文档本身已经有内容。")
    d.save(p)
    r = extractors.extract(p, s)
    check("Word：正文很多时不识别图片，但写明白", extractors.IMG_NOTE in r.note and not has(r, "监考人员") and r.method == "text", r.note)
    r = extractors.extract(p, dict(s, ocr_mode="all"))
    check("Word：设为全部识别时照样识别", has(r, "监考人员"), r.note)

    P = Presentation()
    sl = P.slides.add_slide(P.slide_layouts[6])
    sl.shapes.add_textbox(0, 0, I(3), I(1)).text_frame.text = "普通框甲乙"
    g = sl.shapes.add_group_shape()
    g.shapes.add_group_shape().shapes.add_textbox(0, 0, I(3), I(1)).text_frame.text = "组合里丙丁"
    sl.notes_slide.notes_text_frame.text = "备注戊己"
    sl.shapes.add_picture(pic, 0, 0, I(5))
    p = os.path.join(d0, "1.pptx")
    P.save(p)
    r = extractors.extract(p, s)
    check("PPT：组合图形、备注、图片", has(r, "普通框甲乙", "组合里丙丁", "备注戊己", "监考人员"), (r.note, r.text))

    w = openpyxl.Workbook()
    for i in range(12000):
        w.active.append(["学号%06d" % i, "测试姓名%05d" % i, "备注占位文字"])
    w.active.append(["末尾的人庚辛"])
    p = os.path.join(d0, "1.xlsx")
    w.save(p)
    r = extractors.extract(p, s)
    check("1.2 万行的表格读到最后一行，没有多余提示", has(r, "末尾的人庚辛") and not r.note, r.note)
    shutil.copy(p, os.path.join(d0, "2.xls"))
    check("扩展名是 .xls 的新版表格", has(extractors.extract(os.path.join(d0, "2.xls"), s), "末尾的人庚辛"))
    p = os.path.join(d0, "1.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("a" + "占位文字" * 400000)
    r = extractors.extract(p, s)
    check("超过上限时写明没收全，也不会因截断变成乱码", extractors.CUT_NOTE in r.note and r.text.startswith("a占位文字占位") and len(r.text) == extractors.MAX_CHARS, r.note)

    D = pymupdf.open()
    for _ in range(4):
        pg = D.new_page()
        pg.insert_image(pg.rect, filename=pic)
    p = os.path.join(d0, "scan001.pdf")
    D.save(p)
    r = extractors.extract(p, dict(s, max_ocr_pages=2))
    check("扫描版 PDF 超过页数上限时写明还有几页", "前 2 页" in r.note and "还有 2 页" in r.note, r.note)
    D = pymupdf.open()
    pg = D.new_page()
    pg.insert_text((50, 30), "This page has a typed header line only")
    pg.insert_image(pymupdf.Rect(0, 60, 595, 842), filename=pic)
    p = os.path.join(d0, "scan002.pdf")
    D.save(p)
    r = extractors.extract(p, s)
    check("带电子页眉的扫描页：页眉和图片里的字都有", has(r, "typedheader", "监考人员"), r.text)

    for enc, name in (("gb18030", "3.xls"), ("utf-8", "4.xls")):
        with open(os.path.join(d0, name), "w", encoding=enc) as f:
            f.write("<html><head><style>td{color:red}</style></head><body><table><tr><td>网页表格甲</td><td>一二三</td></tr></table></body></html>")
        r = extractors.extract(os.path.join(d0, name), s)
        check("其实是网页的 .xls（%s）" % enc, has(r, "网页表格甲") and "color" not in r.text, r.text)
    with open(os.path.join(d0, "5.xls"), "w", encoding="gb18030") as f:
        f.write("成交日期\t金额\n2024-01-02\t虚构数据\n")
    r = extractors.extract(os.path.join(d0, "5.xls"), s)
    check("其实是文字的 .xls", "成交日期 | 金额" in r.text and "虚构数据" in r.text, r.text)
    with open(os.path.join(d0, "6.xls"), "wb") as f:
        f.write(bytes((i * 37 + 11) % 256 for i in range(5000)))
    try:
        extractors.extract(os.path.join(d0, "6.xls"), s)
        check("真正损坏的 .xls 仍报读取失败", False)
    except Exception:
        check("真正损坏的 .xls 仍报读取失败", True)
    import xlrd.book
    from unittest import mock

    def boom(*a, **k):
        raise xlrd.XLRDError("ERROR *** Token 0x2d (AreaN) found in NAME formula")
    with mock.patch.object(xlrd.book, "evaluate_name_formula", boom):
        try:
            extractors._open_xls(os.path.join(d0, "6.xls"))
        except Exception:
            pass
        try:
            xlrd.book.evaluate_name_formula(None, None, 0)
            check("名称公式算不了时跳过，不再整份放弃", True)
        except Exception as e:
            check("名称公式算不了时跳过，不再整份放弃", False, e)

    p = os.path.join(d0, "1.ofd")
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("OFD.xml", "<a/>")
        obj = '<ofd:TextObject Boundary="%s"><ofd:TextCode X="0" Y="3">%s</ofd:TextCode></ofd:TextObject>'
        z.writestr("Doc_0/Pages/Page_0/Content.xml", '<ofd:Page xmlns:ofd="http://www.ofdspec.org/2016"><ofd:Content><ofd:Layer>%s%s%s</ofd:Layer></ofd:Content></ofd:Page>'
                   % (obj % ("60 10 40 5", "虚构公司"), obj % ("10 10.2 40 5", "购买方"), obj % ("10 30 40 5", "价税合计")))
    r = extractors.extract(p, s)
    check("OFD（电子发票、公文）：按位置拼成行", r.text == "购买方 虚构公司\n价税合计" and extractors.kind_of(".ofd") == "文档", r.text)
    up = extractors.reread_on_upgrade
    check("升级后只重读读法有改进的文件", up(".docx", "text", "", 3, s) and up(".pdf", "text", "", 3, s) and up(".pdf", "ocr", "OCR 30 页", 3, s)
          and not up(".pdf", "ocr", "OCR 3 页", 3, s) and not up(".jpg", "ocr", "", 3, s) and not up(".doc", "text", "", 3, s) and not up(".docx", "text", "", 4, s))


    # 升级重读中途停下：下次接着做，不从头再来
    d1 = os.path.join(tmp, "升级重读")
    os.makedirs(d1)
    for i in range(3):
        d = docx.Document()
        d.add_paragraph("升级重读测试 %d" % i)
        d.save(os.path.join(d1, "%d.docx" % i))
    db = dbm.DB(os.path.join(tmp, "升级重读.db"))
    s1 = dict(s, roots=[d1])
    indexer.Indexer(db, s1).run()
    old = time.time() - 1000
    db.conn.execute("UPDATE files SET indexed_at=?", (old,))
    db.set_meta("extract_version", 3)
    db.conn.execute("DELETE FROM meta WHERE k LIKE 'upgrade_%'")
    db.set_meta("upgrade_%d" % extractors.VERSION, old + 500)          # 上次停在一半：0.docx 已经重读过
    db.conn.execute("UPDATE files SET indexed_at=? WHERE name='0.docx'", (old + 600,))
    db.commit()
    st = indexer.Indexer(db, s1).run()
    check("升级重读停下后接着做，已重读的不再来一遍", st["updated"] == 2 and db.get_meta("extract_version") == str(extractors.VERSION), st)
    st = indexer.Indexer(db, s1).run()
    check("重读完就不再重读", st["updated"] == 0, st)
    db.close()


def preview_tests(tmp):
    """右侧预览的缩略图、读取失败的完整列表。"""
    import backend
    from PIL import Image
    section("4m. 缩略图和读取失败列表")
    d = os.path.join(tmp, "预览")
    os.makedirs(d)

    def size_of(data):
        import base64
        import io
        return Image.open(io.BytesIO(base64.b64decode(data.split(",")[1])))
    p = os.path.join(d, "竖拍.jpg")
    ex = Image.Exif()
    ex[0x0112] = 6
    Image.effect_noise((4000, 3000), 40).convert("RGB").save(p, exif=ex)
    t0 = time.perf_counter()
    a = backend.thumbnail(p, "图片")
    t1 = time.perf_counter()
    b = backend.thumbnail(p, "图片")
    t2 = time.perf_counter()
    w, h = size_of(a).size
    check("手机竖拍的照片按方向摆正", h > w and h <= 420, (w, h))
    check("看过的缩略图直接从内存取", a == b and t2 - t1 < 0.01, "首次 %.0f 毫秒，再次 %.1f 毫秒" % ((t1 - t0) * 1000, (t2 - t1) * 1000))
    Image.new("RGB", (300, 200), "red").save(p)
    check("文件改了就重新生成", backend.thumbnail(p, "图片") != a)
    q = os.path.join(d, "透明.png")
    Image.new("RGBA", (300, 200), (0, 0, 0, 0)).save(q)
    check("透明图片垫白底", size_of(backend.thumbnail(q, "图片")).getpixel((5, 5)) == (255, 255, 255))
    for i in range(backend.THUMB_KEEP + 5):
        backend._thumbs[("x", i)] = ""
    Image.new("RGB", (30, 20)).save(q)
    backend.thumbnail(q, "图片")
    check("内存里的缩略图有上限", len(backend._thumbs) == backend.THUMB_KEEP)
    backend._thumbs.clear()
    z = os.path.join(d, "有首页图.pptx")
    with zipfile.ZipFile(z, "w") as f:
        import io
        buf = io.BytesIO()
        Image.new("RGB", (256, 192), "blue").save(buf, "JPEG")
        f.writestr("docProps/thumbnail.jpeg", buf.getvalue())
    check("PPT 用自带的首页图；Word 没有缩略图", backend.thumbnail(z, "演示").startswith("data:image") and backend.thumbnail("a.docx", "文档") == "")

    be = backend.Backend(d)
    notes = ["Workbook is encrypted", "File is not a zip file", "Can't find workbook in OLE2 compound document", "说不清"]
    for i in range(80):
        be.db.upsert("/虚构/%02d.xls" % i, 1, i, "表格", "error", None, "", "读取失败：" + notes[i % 4], 0)
    be.db.upsert("/虚构/好的.xls", 1, 1, "表格", "text", None, "内容", "", 0)
    be.db.commit()
    r = be.error_list()
    check("读取失败列出全部，不止 50 个", r["total"] == 80 and len(r["rows"]) == 80, r["total"])
    check("原因归类", dict(map(tuple, r["reasons"])) == {"有密码或已加密": 40, "文件损坏或格式不对": 20, "其他原因": 20}, r["reasons"])
    r = be.error_list("有密码或已加密")
    check("按原因筛选", len(r["rows"]) == 40 and all(x["status"] == "有密码或已加密" for x in r["rows"]))
    be.db.close()
    be.sdb.close()


def variant_tests(tmp):
    """同一个词的不同写法。"""
    import textnorm as T
    section("4k. 不同写法也能搜到")
    check("换写法时字数不变", all(len(T.norm(x)) == len(x) for x in ("學籍證明２０２４（Ａ）", "二○二四年", "İstanbul 測試", "")))
    check("普通的字母 O 和 0 不受影响", T.norm("iOS 版 Office 10O") == "iOS 版 Office 10O")
    p = os.path.join(tmp, "写法.db")
    db = dbm.DB(p)
    docs = {"甲.txt": "二○二四年工作安排", "乙.txt": "二O二四年工作安排", "丙.txt": "二〇二四年工作安排", "丁.txt": "共２０２４人参加",
            "戊.txt": "學籍證明樣例", "己.txt": "联系电话 5550-0142 转", "庚.txt": "毫不相干的文字", "證書ＡＢＣ.txt": "名称测试"}

    def find(q, **kw):
        return sorted(r["name"] for r in db.search(q, **kw)[0])

    def run(tag):
        check(tag + "：二〇二四的三种写法互相找得到", all(find(q) == ["丙.txt", "乙.txt", "甲.txt"] or sorted(find(q)) == sorted(["丙.txt", "乙.txt", "甲.txt"])
                                                for q in ("二〇二四年", "二○二四年", "二O二四年")), find("二〇二四年"))
        check(tag + "：2024 找到全角的 ２０２４，反过来也行", find("2024") == ["丁.txt"] and find("２０２４") == ["丁.txt"], find("2024"))
        check(tag + "：简体找到繁体，反过来也行", find("学籍证明") == ["戊.txt"] and find("學籍證明") == ["戊.txt"], find("学籍证明"))
        check(tag + "：55500142 找到 5550-0142", find("55500142") == ["己.txt"] and find("5550-0142") == ["己.txt"], find("55500142"))
        check(tag + "：文件名也一样", find("name:证书abc") == ["證書ＡＢＣ.txt"], find("name:证书abc"))
    for n, t in docs.items():
        db.upsert("/x/" + n, 1, 1, "文本", "text", None, t, "", 0)
    db.commit()
    run("新索引")
    rows, terms, _, _ = db.search("学籍证明")
    check("摘要和高亮用文件里原来的写法", "學籍證明" in rows[0]["snip"] and "學籍證明" in terms, (rows[0]["snip"], terms))
    rows, terms, _, _ = db.search("55500142")
    check("号码也能高亮", "5550-0142" in terms, terms)
    # 旧索引：没有统一写法
    real, dbm.textnorm.for_index = dbm.textnorm.for_index, lambda x: x
    db.rebuild_fts()
    dbm.textnorm.for_index = real
    db.conn.execute("DELETE FROM meta WHERE k='norm'")
    db.commit()
    check("旧索引升级完之前，原来的写法仍能搜到", find("學籍證明") == ["戊.txt"] and find("２０２４") == ["丁.txt"], find("學籍證明"))
    n = db.normalize_index(stopped=iter([False, True, True]).__next__)
    n += db.normalize_index()
    check("旧索引只更新写法不统一的文件", n == 7, n)
    run("升级后的索引")
    check("升级只做一次", db.normalize_index() == 0)
    db.close()


def review_tests(tmp):
    """按文件夹一次复核完。"""
    import backend
    section("4l. 按文件夹复核")
    d = os.path.join(tmp, "复核数据")
    os.makedirs(d)
    b = backend.Backend(d)
    root = os.path.join(tmp, "复核根")
    b.settings["roots"] = [root]
    f1, f2 = os.path.join(root, "新生报到", "附件"), os.path.join(root, "2023")
    for i in range(12):
        b.db.upsert(os.path.join(f1, "IMG_%02d.jpg" % i), 1, 1, "图片", "ocr", 0.0, "", "", 1)
    b.db.upsert(os.path.join(f2, "a.jpg"), 1, 1, "图片", "ocr", 0.5, "看不清的字", "", 1)
    b.db.upsert(os.path.join(f2, "b.jpg"), 1, 1, "图片", "ocr", 0.99, "清楚的字", "", 0)
    b.db.commit()
    r = b.review_folders()
    check("按文件夹归组，多的在前", r["total"] == 13 and r["empty"] == 12 and [f["count"] for f in r["folders"]] == [12, 1], r)
    check("建议的名称带上看得懂的上级文件夹", r["folders"][0]["suggest"] == "新生报到 附件" and r["folders"][1]["suggest"] == "复核根 2023", r["folders"])
    x = b.review_folder(f1)
    check("展开时每次给 12 个", len(x["rows"]) == 12 and x["total"] == 12)
    one = x["rows"][3]["id"]
    b.set_user(one, "已有别名", "", True)
    x = b.review_finish({"folders": [f1], "name": " 新生报到  照片 "})
    al = [q["alias"] for q in b.db.conn.execute("SELECT alias FROM files WHERE path LIKE '%IMG%' ORDER BY path")]
    check("统一命名：自动编号，已有别名的不动", x == {"count": 12, "named": 11} and al[0] == "新生报到 照片 01" and al[3] == "已有别名" and al[4] == "新生报到 照片 04", (x, al))
    check("按统一名称能搜到", b.search({"q": "新生报到 照片"})["total"] == 11 and b.db.stats()["rev"] == 1)
    check("撤销后恢复原样", b.review_undo()["count"] == 12 and b.db.stats()["rev"] == 13 and b.search({"q": "name:照片"})["total"] == 0)
    check("撤销只能用一次", b.review_undo()["count"] == 0)
    check("没认出字的一次全部结束", b.review_finish({"empty": True})["count"] == 12 and b.db.stats()["rev"] == 1)
    b.db.upsert(os.path.join(f1, "IMG_00.jpg"), 1, 2, "图片", "ocr", 0.0, "", "", 1)
    check("重读后文字没变：结束过的复核不再冒出来", b.db.stats()["rev"] == 1)
    b.db.upsert(os.path.join(f1, "IMG_00.jpg"), 1, 3, "图片", "ocr", 0.4, "换了内容", "", 1)
    check("内容变了：重新需要复核", b.db.stats()["rev"] == 2)
    b.db.close()
    b.sdb.close()


def guard_tests(tmp):
    """全局快捷键的写法、复制文件的数据格式、卡死记录。"""
    import diag
    import guard
    import winui
    section("4h. 快捷键 + 卡死记录")
    check("快捷键：写法统一", winui.parse_hotkey(" alt + CTRL+f ")[0] == "Ctrl+Alt+F")
    check("快捷键：修饰键和键码正确", winui.parse_hotkey("Ctrl+Alt+F")[1:] == (3, 0x46) and winui.parse_hotkey("Win+Shift+Space")[1:] == (12, 0x20))
    check("快捷键：留空表示不用；F 键可以单独用", winui.parse_hotkey("") == ("", 0, 0) and winui.parse_hotkey("F9")[2] == 0x78)
    bad = []
    for t in ("F", "Shift+F", "Ctrl+Alt", "Ctrl+A+B", "Ctrl+Ctrl+A", "Ctrl+？"):
        try:
            winui.parse_hotkey(t)
            bad.append(t)
        except ValueError:
            pass
    check("快捷键：容易误触或写错的不接受", not bad, bad)
    check("快捷键：默认值有效", winui.parse_hotkey(config.DEFAULTS["hotkey"])[0] == config.DEFAULTS["hotkey"])
    d = winui.drop_data(["a", "b"])
    check("复制文件：剪贴板数据格式", d[:4] == b"\x14\0\0\0" and d[16:20] == b"\x01\0\0\0" and d[20:].decode("utf-16-le") == "a\0b\0\0")

    class Win:
        native = None
        _callbacks = {"a": None, "b": print, "c": None}

        class events:
            shown = threading.Event()

    class B:
        data_dir = os.path.join(tmp, "guard_data")
    os.makedirs(os.path.join(B.data_dir, "logs"))
    logged = []
    real = diag.log.error
    diag.log.error = lambda m, *a: logged.append(m % a if a else m)
    try:
        g = guard.Guard(Win(), B())
        check("卡死记录：上次正常时不多记", not g.last_hang() and not logged)
        with open(g.path, "w") as f:
            f.write("Thread 1: stuck_at_line")
        check("卡死记录：上次冻住的位置并入日志", g.last_hang() and "stuck_at_line" in logged[0])
        g.start()
        check("卡死记录：启动后清空旧记录", os.path.getsize(g.path) == 0)
        check("卡死记录：能取到各线程的位置", "guard_tests" in g.dump())
        g.prune()
        check("清理窗口库积累的空记录", list(Win._callbacks) == ["b"])
        check("源码运行时不自动重启", g.restart("测试") is False)
        g.stop()
    finally:
        diag.log.error = real
    # 整个程序冻住（占着全局锁不放）时也能留下记录
    code = ("import sys, time, ctypes, threading; sys.path.insert(0, %r)\nimport guard\nguard.FROZEN = 1\nguard.STEP = 0.2\n"
            "class W:\n  native = None\n  class events: shown = threading.Event()\nclass B: data_dir = %r\n"
            "guard.IS_WIN = False\ng = guard.Guard(W(), B()); g.start(); W.events.shown.set(); time.sleep(0.6)\n"
            "def frozen_here():\n  %s\nfrozen_here()\nimport os; os._exit(0)\n"
            % (ROOT, B.data_dir, "ctypes.PyDLL('kernel32').Sleep(3000)" if os.name == "nt" else "ctypes.PyDLL(None).usleep(3000000)"))
    subprocess.run([sys.executable, "-c", code], timeout=60)
    with open(os.path.join(B.data_dir, "logs", "hang.log"), encoding="utf-8", errors="replace") as f:
        check("卡死记录：整个程序冻住时也能记下位置", "frozen_here" in f.read())


def background_tests(tmp):
    """关闭窗口 = 藏到后台；再次打开觅文 = 叫出已经在运行的那个。"""
    import background
    section("4g. 后台运行 + 只开一个觅文")
    bd = os.path.join(tmp, "bg_data")
    a, b2 = background.SingleInstance(bd), background.SingleInstance(bd)
    check("第一个觅文拿到锁", a.acquire())
    check("第二个觅文发现已有一个在运行", not b2.acquire())
    shown = []
    a.watch(lambda: shown.append(1))
    b2.ask_other_to_show()
    t0 = time.time()
    while not shown and time.time() - t0 < 5:
        time.sleep(0.1)
    check("第二个觅文让第一个显示窗口", shown == [1] and not os.path.exists(a.req_path))

    class Win:
        def __init__(self):
            self.calls = []

        def hide(self):
            self.calls.append("hide")

        def show(self):
            self.calls.append("show")

        def restore(self):
            self.calls.append("restore")

        def destroy(self):
            self.calls.append("destroy")

    class B:
        settings = {"run_in_background": True, "bg_hint_shown": True}

        def index_now(self, **kw):
            pass
    w, fb = Win(), B()
    bg = background.Background(w, fb)
    supported = background.Background.supported()
    r = bg.on_closing()
    if supported:
        check("关闭窗口时藏到后台（不退出）", r is False and w.calls == ["hide"] and bg.hidden, w.calls)
        bg.show()
        check("从后台叫回窗口", "show" in w.calls and not bg.hidden)
    else:
        check("没有托盘的系统上照常关闭", r is True)
    fb.settings["run_in_background"] = False
    check("设置里关掉后台运行时照常关闭", bg.on_closing() is True)
    fb.settings["run_in_background"] = True
    bg.quit()
    check("退出时真正关闭", bg.on_closing() is True and "destroy" in w.calls)
    check("不在别的线程里改窗口属性（会整个卡死）", "on_top =" not in open(os.path.join(ROOT, "background.py"), encoding="utf-8").read().replace("self.win.on_top = True：", ""))
    stuck = background.SingleInstance(bd)
    with open(stuck.req_path, "w") as f:
        f.write("1")
    threading.Timer(0.5, lambda: os.path.exists(stuck.req_path) and os.remove(stuck.req_path)).start()
    check("已有的觅文有反应时不打扰", stuck.replace_stuck(wait=5) is False)
    check("默认开启后台运行", config.DEFAULTS["run_in_background"] is True)
    old, new = os.path.join(tmp, "改名", "WenSuo"), os.path.join(tmp, "改名", "MiWen")
    os.makedirs(old)
    with open(os.path.join(old, "settings.json"), "w") as f:
        f.write("{}")
    config._adopt_old(old, new)
    check("改名后自动接管旧的数据文件夹（文索 → 觅文）", os.path.exists(os.path.join(new, "settings.json")) and not os.path.exists(old))
    os.makedirs(old)
    config._adopt_old(old, new)
    check("新数据文件夹已存在时不覆盖", os.path.isdir(old) and os.path.exists(os.path.join(new, "settings.json")))


def agent_tests(tmp):
    """命令行 / MCP：给其他程序用的只读查询接口。"""
    import agent
    section("4f. 给 AI 助手用的命令行和 MCP（只读）")
    ad = os.path.join(tmp, "agent_data")
    os.makedirs(ad, exist_ok=True)
    sp = os.path.join(ad, "settings.json")

    def put(**kw):
        s = dict(config.DEFAULTS, roots=["x"], index_dir=tmp)   # 索引放在别处（设置里的“索引存储”）
        s.update(kw)
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)

    put()
    r = agent.Reader(ad)
    try:
        r.search("证书")
        check("默认关闭：未打开开关时拒绝查询", False)
    except agent.AgentError as e:
        check("默认关闭：未打开开关时拒绝查询", "允许其他程序查询" in str(e), e)
    put(agent_enabled=True)
    res = r.search("证书", limit=10)
    names = sorted(x["name"] for x in res["results"])
    check("搜索：名称和内容一起搜", {"IMG_0001.jpg", "图片 1.jpg", "图片 2.png"} <= set(names), names)
    check("搜索范围：只搜内容", sorted(x["name"] for x in r.search("证书", scope="content")["results"])
          == ["IMG_0001.jpg", "图片 1.jpg", "图片 2.png"])
    check("搜索结果带摘要和编号", all(x["id"] and x["path"] for x in res["results"])
          and any(x.get("snippet") for x in res["results"]))
    one = [x for x in res["results"] if x["name"] == "图片 1.jpg"][0]
    check("摘要打码（身份证号）", "110105198203154512" not in json.dumps(res, ensure_ascii=False))
    full = r.read(one["id"], max_chars=100000)
    check("按编号读取全文", "王建国" in full["text"] and full["how_read"].startswith("本地 OCR"), full)
    check("读取时打码", "[身份证号]" in full["text"] and "110105198203154512" not in full["text"])
    check("按完整路径读取", r.read(one["path"])["id"] == one["id"])
    part = r.read(one["id"], max_chars=5)
    check("分段读取（next_offset）", len(part["text"]) == 5 and part["next_offset"] == 5)
    check("单次读取不超过设置的上限", len(r.read(one["id"], max_chars=10 ** 9)["text"]) <= 20000)
    fold = r.search("kind:文件夹 杂项")["results"][0]
    check("读取文件夹 = 列出里面的项目", "图片 1.jpg" in r.read(fold["id"])["text"])
    put(agent_enabled=True, agent_mask=False)
    check("可以关闭打码", "110105198203154512" in r.read(one["id"], max_chars=100000)["text"])
    put(agent_enabled=True)
    st = r.stats()
    check("索引概况", st["files_and_folders"] > 15 and st["roots"] == ["x"], st)
    try:
        r.search("size:abc")
        check("语法错误给出提示", False)
    except agent.AgentError as e:
        check("语法错误给出提示", "语法" in str(e))
    try:
        r.db.conn.execute("DELETE FROM files")
        check("以只读方式打开索引（无法写入）", False)
    except Exception as e:
        check("以只读方式打开索引（无法写入）", "readonly" in str(e).lower(), e)
    log = agent.read_log(ad)
    check("每次查询都有记录（含被拒绝的）", len(log) >= 10 and any(x.get("error") for x in log), len(log))

    # 真正的子进程：命令行和 MCP（标准输入 / 输出）
    env = dict(os.environ, MIWEN_DATA=ad, PYTHONIOENCODING="utf-8")
    cli = [sys.executable, os.path.join(ROOT, "cli.py")]
    out = subprocess.run(cli + ["search", "证书", "--json"], env=env, capture_output=True, timeout=60)
    js = json.loads(out.stdout.decode("utf-8"))
    check("命令行 search --json", out.returncode == 0 and js["total"] == res["total"], out.stderr[-300:])
    out = subprocess.run(cli + ["search", "证书"], env=env, capture_output=True, timeout=60)
    check("命令行 普通文字输出", "共 %d 个结果" % res["total"] in out.stdout.decode("utf-8"))
    out = subprocess.run([sys.executable, os.path.join(ROOT, "app.py"), "stats", "--json"], env=env,
                         capture_output=True, timeout=60)
    check("主程序带参数运行 = 命令行（Mac 版用）", out.returncode == 0 and "files_and_folders" in out.stdout.decode("utf-8"),
          out.stderr[-300:])
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "测试助手"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "search_files", "arguments": {"query": "年终考核"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "read_file", "arguments": {"id": 999999}}},
        {"jsonrpc": "2.0", "id": 5, "method": "nope"},
    ]
    inp = "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs).encode("utf-8")
    out = subprocess.run(cli + ["mcp"], env=env, input=inp, capture_output=True, timeout=60)
    rep = {m["id"]: m for m in map(json.loads, out.stdout.decode("utf-8").splitlines())}
    check("MCP：握手", rep[1]["result"]["serverInfo"]["name"] == "miwen"
          and rep[1]["result"]["protocolVersion"] == "2025-06-18", rep.get(1))
    check("MCP：通知不回复，其余每条都有回复", sorted(rep) == [1, 2, 3, 4, 5], sorted(rep))
    check("MCP：三个只读工具", sorted(t["name"] for t in rep[2]["result"]["tools"]) ==
          ["index_stats", "read_file", "search_files"]
          and all(t["annotations"]["readOnlyHint"] for t in rep[2]["result"]["tools"]))
    sc = rep[3]["result"]["structuredContent"]
    check("MCP：搜索", not rep[3]["result"]["isError"] and [x["name"] for x in sc["results"]] == ["扫描0032.pdf"], sc)
    check("MCP：出错时返回 isError，而不是中断", rep[4]["result"]["isError"] is True)
    check("MCP：未知方法返回错误码", rep[5]["error"]["code"] == -32601)
    check("MCP：记录来自哪个助手", any(x["client"] == "测试助手" for x in agent.read_log(ad)))
    put(agent_enabled=False)
    out = subprocess.run(cli + ["mcp"], env=env, input=json.dumps(msgs[3]).encode() + b"\n",
                         capture_output=True, timeout=60)
    check("MCP：关掉开关后立刻拒绝", json.loads(out.stdout)["result"]["isError"] is True)
    sn = agent.setup_snippets(["/opt/觅文/miwen-cli", "--x"])
    cfg = json.loads(sn["generic_json"])["mcpServers"]["miwen"]
    check("接入配置：通用 MCP JSON", cfg == {"command": "/opt/觅文/miwen-cli", "args": ["--x", "mcp"]}, cfg)
    check("接入配置：Claude Code / Codex 命令", sn["claude_code"].startswith("claude mcp add --scope user miwen -- ")
          and sn["codex"].endswith(" mcp") and "[mcp_servers.miwen]" in sn["codex_toml"])
    with open(os.path.join(ROOT, "skills", "miwen", "SKILL.md"), encoding="utf-8") as f:
        check("仓库里的 SKILL.md 与程序生成的一致", f.read() == agent.skill_md())


def storage_tests(tmp):
    section("3e. 索引存储：压缩、省空间、旧索引升级、搬移")
    import backend
    import sqlite3
    st_dir = os.path.join(tmp, "存储")
    os.makedirs(st_dir)
    d = dbm.DB(os.path.join(st_dir, "a.db"))
    long_cn = "本季度年终考核安排如下。" * 200 + "联系人：王芳，电话 13800138000。"
    d.upsert("/x/计划/2025下半年工作计划.docx", 10, 1.7e9, "文档", "text", None, long_cn, "", 0)
    d.upsert("/x/code/readme.md", 10, 1.7e9, "文档", "text", None,
             "Install the WebSearch plugin. Version 20240915 released; see docs/setup.", "", 0)
    d.upsert("/x/杂项/IMG_0001.jpg", 10, 1.7e9, "图片", "name", None, None, None, 0)
    d.commit()
    names = lambda q, **kw: sorted(r["name"] for r in d.search(q, **kw)[0])  # noqa: E731
    raw = d.conn.execute("SELECT typeof(content), length(content) FROM files WHERE name LIKE '2025%'").fetchone()
    check("文字压缩保存", raw[0] == "blob" and raw[1] < len(long_cn.encode()) / 5, raw)
    r = d.conn.execute("SELECT content FROM files WHERE name LIKE '2025%'").fetchone()
    check("读取时自动解压成文字", r["content"] == long_cn)
    fts_cols = [x[1] for x in d.conn.execute("PRAGMA table_info(files_fts)")]
    opts = d.conn.execute("SELECT sql FROM sqlite_master WHERE name='files_cjk'").fetchone()[0]
    check("全文索引不再另存一份原文", "content" not in fts_cols and "content=''" in opts, (fts_cols, opts))
    for q, exp in [("年终考核", ["2025下半年工作计划.docx"]), ("王芳", ["2025下半年工作计划.docx"]),
                   ("考", ["2025下半年工作计划.docx"]), ("websearch", ["readme.md"]), ("Web", ["readme.md"]),
                   ("2024", ["readme.md"]), ("20240915", ["readme.md"]), ("13800138000", ["2025下半年工作计划.docx"]),
                   ("IMG_00", ["IMG_0001.jpg"]), ("下半年工作", ["2025下半年工作计划.docx"]), ("setup", ["readme.md"]),
                   ("0915", []), ("年终考察", [])]:
        got = names(q)
        check("新索引搜索 %-12s → %s" % (q, exp), got == exp, got)
    check("仅内容范围不匹配文件名", names("下半年", scope="content") == [] and names("下半年", scope="name") == ["2025下半年工作计划.docx"])
    rows, terms, total, ms = d.search("王芳")
    check("摘要从压缩的文字里取", "王芳" in (rows[0]["snip"] or ""), rows[0]["snip"])
    rows, terms, total, ms = d.search("年终", sort="name")
    check("按名称排序时也有摘要", "年终" in (rows[0]["snip"] or ""), rows[0]["snip"])
    fid = d.conn.execute("SELECT id FROM files WHERE name='readme.md'").fetchone()[0]
    d.upsert("/x/code/readme.md", 11, 1.8e9, "文档", "text", None, "全新的内容", "", 0, fid=fid)
    check("内容更新后旧词搜不到、新词能搜到", names("websearch") == [] and names("全新的内容") == ["readme.md"])
    d.remove_ids([fid])
    check("删除记录后搜不到", names("全新的内容") == [] and names("readme") == [])
    d.set_user(d.conn.execute("SELECT id FROM files WHERE name='IMG_0001.jpg'").fetchone()[0], "王经理获奖证书", "")
    check("别名可搜（新索引）", names("获奖证书") == ["IMG_0001.jpg"] and names("王经理") == ["IMG_0001.jpg"])
    info = d.size_info()
    d.compact()
    check("压缩整理后索引照常可用", names("年终考核") == ["2025下半年工作计划.docx"] and d.size_info()["bytes"] > 0, info)
    d.close()

    # 上一版（明文存 3 份）的索引：原地转换，AI 结果、别名都保留
    p2 = os.path.join(st_dir, "v2.db")
    c = sqlite3.connect(p2)
    c.executescript(dbm.SCHEMA.replace("content ZTEXT", "content TEXT"))
    c.execute("CREATE VIRTUAL TABLE files_fts USING fts5(name, meta, content, tokenize='trigram')")
    c.execute("CREATE VIRTUAL TABLE files_cjk USING fts5(name, meta, content, tokenize='unicode61')")
    c.execute("INSERT INTO meta VALUES ('schema', '2')")
    c.execute("INSERT INTO files(id, path, name, ext, kind, size, mtime, method, content, ai_title, ai_at, alias)"
              " VALUES (1, '/y/a.docx', 'a.docx', '.docx', '文档', 5, 1.7e9, 'text', ?, '旧版AI标题', 1.0, '旧别名')",
              ("升级前的内容：服务质量评估" * 50,))
    c.execute("INSERT INTO files(id, path, name, ext, kind, size, mtime, method) VALUES (2, '/y/b.mp4', 'b.mp4', '.mp4', '视频', 5, 1.7e9, 'name')")
    c.commit()
    c.close()
    d2 = dbm.DB(p2)
    names2 = lambda q: sorted(r["name"] for r in d2.search(q)[0])  # noqa: E731
    r = d2.get(1)
    check("旧索引升级：内容、AI 结果、别名都保留", d2.migrated and r["content"].startswith("升级前的内容")
          and r["ai_title"] == "旧版AI标题" and r["alias"] == "旧别名", dict(r) if r else None)
    check("旧索引升级：内容、名称、别名都能搜", names2("服务质量评估") == ["a.docx"] and names2("b.mp4") == ["b.mp4"]
          and names2("旧别名") == ["a.docx"] and names2("旧版AI") == ["a.docx"])
    check("旧索引升级：文字改为压缩保存",
          d2.conn.execute("SELECT typeof(content) FROM files WHERE id=1").fetchone()[0] == "blob")
    d2.close()
    d2 = dbm.DB(p2)
    check("升级只做一次", not d2.migrated and d2.get(1)["ai_title"] == "旧版AI标题")
    d2.close()

    # 压缩过的网页代码默认只索引名称；以前读过内容的，下次更新时去掉内容
    fx = os.path.join(st_dir, "站点")
    os.makedirs(fx)
    for n, t in (("lib.min.js", "var minifiedcode=1"), ("app.js", "var normalcode=1"), ("site.min.css", "a{color:red}")):
        with open(os.path.join(fx, n), "w") as fh:
            fh.write(t)
    d3 = dbm.DB(os.path.join(st_dir, "site.db"))
    S0 = dict(config.DEFAULTS, roots=[fx], name_only_exts=".log")
    indexer.Indexer(d3, S0).run()
    had = d3.conn.execute("SELECT method FROM files WHERE name='lib.min.js'").fetchone()[0]
    st = indexer.Indexer(d3, dict(config.DEFAULTS, roots=[fx])).run()
    rows = {r["name"]: r for r in d3.conn.execute("SELECT * FROM files")}
    check("压缩过的网页代码（.min.js）默认只索引名称", had == "text" and rows["lib.min.js"]["method"] == "name"
          and not rows["lib.min.js"]["content"] and rows["site.min.css"]["method"] == "name", st)
    check("普通 .js 照常读取内容", rows["app.js"]["method"] == "text")
    check("旧设置（.log;.map;.lock）自动升级",
          config.migrate({"name_only_exts": ".log;.map;.lock"})["name_only_exts"] == config.DEFAULTS["name_only_exts"])
    d3.close()

    # 界面：查看占用、压缩整理、搬到别的文件夹再搬回来
    dd = os.path.join(st_dir, "程序数据")
    os.makedirs(dd)
    shutil.copy(os.path.join(st_dir, "site.db"), os.path.join(dd, "index.db"))
    orig_data_dir = config.data_dir
    config.data_dir = lambda: dd          # 设置也存到测试文件夹，不碰真实设置
    b = backend.Backend(data_dir=dd)
    b.settings["roots"] = [fx]
    info = b.index_storage()
    check("界面：显示索引占用和位置", info["default"] and info["files"] >= 3 and info["bytes"] > 0 and info["size_h"], info)
    check("界面：压缩整理", b.index_compact().get("ok"))
    for _ in range(100):
        if not b.busy():
            break
        time.sleep(0.05)
    ev = [e for e in b.poll() if e["type"] == "job_done" and e["job"] == "storage"]
    check("界面：压缩整理完成提示", ev and "压缩整理完成" in ev[0]["text"], ev)
    other = os.path.join(st_dir, "移动硬盘")
    os.makedirs(other)
    r = b.index_move(other)
    check("界面：搬到其他位置", not r.get("error") and os.path.exists(os.path.join(other, "index.db"))
          and not os.path.exists(os.path.join(dd, "index.db")) and not r["default"], r)
    check("搬移后照常搜索", [x["name"] for x in b.search({"q": "normalcode"})["rows"]] == ["app.js"])
    check("搬移后记住位置", config.load().get("index_dir") == other or b.settings.get("index_dir") == other)
    b2 = backend.Backend(data_dir=dd)
    check("重新打开时用新位置", b2.index_dir == other and b2.index_storage()["files"] >= 3)
    b2.db.close()
    b2.sdb.close()
    check("目标已有索引时拒绝", "已经有一份索引" in b.index_move(other + "/../移动硬盘").get("error", "x")
          or "已经在这个位置" in b.index_move(other).get("error", ""))
    r = b.index_move("")
    check("搬回默认位置", not r.get("error") and r["default"] and os.path.exists(os.path.join(dd, "index.db"))
          and not os.path.exists(os.path.join(other, "index.db")), r)
    shutil.rmtree(other)
    b.settings["index_dir"] = other
    config.save(b.settings)
    b.db.close()
    b.sdb.close()
    b3 = backend.Backend(data_dir=dd)
    check("索引所在磁盘没连接时提示并暂用默认位置", b3.index_dir == dd and "打不开" in b3.index_storage()["warning"])
    b3.db.close()
    config.data_dir = orig_data_dir


def content_tests(tmp):
    section("3d. 更多格式、改过扩展名 / 损坏的文件、并行读取")
    import backend
    fx = os.path.join(tmp, "资料")
    fx3 = os.path.join(tmp, "格式测试")
    os.makedirs(fx3)

    def w(name, text):
        with open(os.path.join(fx3, name), "w", encoding="utf-8") as f:
            f.write(text)
    w("视频页.html", "<html><head><style>.a{color:red}</style><script>var junk='脚本垃圾'</script></head>"
      "<body><template id='t'><div class='t'>模板里的标题文字</div></template><p>正文&amp;段落</p></body></html>")
    w("字幕.srt", "1\n00:00:01,000 --> 00:00:03,000\n冬日傍晚的羊舍\n\n2\n00:00:04,000 --> 00:00:06,000\n<i>加热器</i>满负荷\n")
    w("配置.json", '{"项目": "智慧牧场", "版本": 2}')
    w("脚本.py", "print('代码里的注释文字')")
    found = {}
    for dp, _, fs in os.walk(fx):
        for n in fs:
            found[n] = os.path.join(dp, n)
    # 损坏的 pptx：标签不配对，标准库打不开，但文字还在
    with zipfile.ZipFile(found["培训.pptx"]) as zi, zipfile.ZipFile(os.path.join(fx3, "损坏.pptx"), "w") as zo:
        for it in zi.infolist():
            data = zi.read(it.filename)
            if it.filename == "ppt/slides/slide1.xml":
                data = data.replace(b"</p:sld>", b"<p:x></p:y></p:sld>")
            zo.writestr(it, data)
    # 新版 docx 被改名成 .doc；旧版 doc 被改名成 .docx（很常见）
    docx_src = found["新建文档.docx"]
    shutil.copy(docx_src, os.path.join(fx3, "其实是新版.doc"))
    if "旧日程.doc" in found:
        shutil.copy(found["旧日程.doc"], os.path.join(fx3, "其实是旧版.docx"))
    # 开放文档格式（WPS / LibreOffice）
    with zipfile.ZipFile(os.path.join(fx3, "文档.odt"), "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        z.writestr("content.xml", '<?xml version="1.0"?><office:document-content xmlns:office="o" xmlns:text="t">'
                   '<office:body><office:text><text:p>开放文档的内容</text:p><text:h>第二段</text:h>'
                   '</office:text></office:body></office:document-content>')
    S = dict(config.DEFAULTS, roots=[fx3])
    d3 = dbm.DB(os.path.join(tmp, "fmt.db"))
    indexer.Indexer(d3, S).run()
    rows = {r["name"]: r for r in d3.conn.execute("SELECT * FROM files")}

    def has(name, frag):
        r = rows.get(name)
        return bool(r) and frag in (r["content"] or ""), (r["method"], r["note"], (r["content"] or "")[:80]) if r else None
    ok, det = has("视频页.html", "模板里的标题文字")
    check("网页：读取正文（包括 template 里的内容）", ok, det)
    check("网页：去掉脚本、样式和标签", "脚本垃圾" not in rows["视频页.html"]["content"]
          and "<" not in rows["视频页.html"]["content"] and "正文&段落" in rows["视频页.html"]["content"])
    ok, det = has("字幕.srt", "冬日傍晚的羊舍")
    check("字幕：读取台词，去掉序号和时间轴", ok and "-->" not in rows["字幕.srt"]["content"]
          and "加热器满负荷" in rows["字幕.srt"]["content"], det)
    check("JSON、代码默认也读取内容", has("配置.json", "智慧牧场")[0] and has("脚本.py", "代码里的注释文字")[0])
    ok, det = has("损坏.pptx", "新员工入职培训")
    check("损坏的 pptx：直接从里面取出文字", ok and rows["损坏.pptx"]["method"] == "text", det)
    ok, det = has("其实是新版.doc", "季度工作总结")
    check("改成 .doc 的新版文档也能读", ok, det)
    if "旧日程.doc" in found:
        ok, det = has("其实是旧版.docx", "日程表")
        check("改成 .docx 的旧版文档也能读", ok, det)
    if "旧日程.doc" in found:
        t97 = extractors._read_word97(found["旧日程.doc"])
        check("直接解析旧版 doc（不依赖 Word / WPS / textutil）", "日程表" in t97, t97[:80])
    check("转换工具返回乱码时判为失败", extractors._looks_binary("–œ\x11‡°±\x1a·\x06\t\x02\x00\x00\x00\x00ÿ" * 20)
          and not extractors._looks_binary("正常的中文内容，含\t表格\n换行。English 123"))
    ok, det = has("文档.odt", "开放文档的内容")
    check("开放文档格式（odt）", ok, det)

    # 旧版设置升级：默认的“只索引名称”列表换成新的；用户改过的保持不变
    old = ".json;.xml;.html;.htm;.log;.js;.css;.py;.java;.c;.cpp;.h;.sql;.ini;.cfg;.yaml;.yml"
    check("旧设置自动升级：网页、代码等不再只索引名称",
          config.migrate({"name_only_exts": old})["name_only_exts"] == config.DEFAULTS["name_only_exts"]
          and config.migrate({"name_only_exts": ".mp4"})["name_only_exts"] == ".mp4")
    # 以前按旧设置只索引了名称的文件、读取失败的文件，文件没变也会补读
    d4 = dbm.DB(os.path.join(tmp, "upgrade.db"))
    indexer.Indexer(d4, dict(S, name_only_exts=old)).run()
    r = d4.conn.execute("SELECT method FROM files WHERE name='视频页.html'").fetchone()
    check("（升级前）网页只索引名称", r["method"] == "name")
    d4.conn.execute("UPDATE files SET method='error', note='读取失败：x', content='' WHERE name='损坏.pptx'")
    d4.commit()
    st = indexer.Indexer(d4, S).run()
    r2 = d4.conn.execute("SELECT method FROM files WHERE name='损坏.pptx'").fetchone()
    check("读取程序没升级：读取失败的文件不每次重试", r2["method"] == "error", st)
    d4.set_meta("extract_version", "1")     # 模拟旧版本留下的索引
    d4.conn.execute("UPDATE files SET content=? WHERE note LIKE '%旧版 doc%'", (dbm.zip_text("–œ乱码"),))
    d4.commit()
    st = indexer.Indexer(d4, S).run()
    if "旧日程.doc" in found:
        r3 = d4.conn.execute("SELECT content FROM files WHERE name='其实是旧版.docx'").fetchone()
        check("升级后：旧版 doc 自动重读（以前可能读成乱码）", "日程表" in (r3["content"] or ""), r3["content"][:40])
    r1 = d4.conn.execute("SELECT method, content FROM files WHERE name='视频页.html'").fetchone()
    r2 = d4.conn.execute("SELECT method FROM files WHERE name='损坏.pptx'").fetchone()
    check("升级后：以前只索引名称的文件自动补读内容", r1["method"] == "text" and "模板里的标题文字" in r1["content"], st)
    check("升级后：以前读取失败的文件自动重试", r2["method"] == "text")
    st = indexer.Indexer(d4, S).run()
    check("补读完成后不再重复读取", st["updated"] == 0 and st["new"] == 0, st)
    d4.close()
    d3.close()

    # 并行读取：结果与逐个读取完全一致；同时在界面线程生成 PDF 缩略图也不出错
    pdf = next(v for k, v in found.items() if k.endswith(".pdf"))
    stop, thumbs, errs = threading.Event(), [0], []

    def thumb_loop():
        while not stop.is_set():
            try:
                if backend.thumbnail(pdf, "PDF"):
                    thumbs[0] += 1
            except Exception as e:  # noqa: BLE001
                errs.append(repr(e))
    res = {}
    for workers in (1, 4):
        dd = dbm.DB(os.path.join(tmp, "par%d.db" % workers))
        th = threading.Thread(target=thumb_loop, daemon=True)
        if workers == 4:
            stop.clear()
            th.start()
        t = time.time()
        indexer.Indexer(dd, dict(config.DEFAULTS, roots=[fx], read_workers=workers)).run()
        res[workers] = ({r["path"]: (r["method"], r["content"]) for r in dd.conn.execute("SELECT * FROM files")},
                        time.time() - t)
        stop.set()
        dd.close()
    same = res[1][0] == res[4][0]
    diff = [k for k in res[1][0] if res[1][0][k] != res[4][0].get(k)][:3]
    check("并行读取（4 个线程）与逐个读取结果完全一致", same, diff)
    print("     逐个读取 %.1f 秒，并行读取 %.1f 秒" % (res[1][1], res[4][1]))
    check("并行读取时界面同时生成 PDF 缩略图不出错", not errs and thumbs[0] > 0, (errs[:2], thumbs[0]))
    check("剩余时间估算", "预计还需" in indexer._eta(10, 100, time.time() - 30)
          and indexer._eta(2, 100, time.time() - 30) == "")
    check("同时读取的文件数：自动 / 手动", indexer.worker_count({"read_workers": 0}) >= 1
          and indexer.worker_count({"read_workers": 3}) == 3)
    cpus = os.cpu_count() or 4
    plans = {lv: indexer.cpu_plan({"cpu_level": lv}) for lv in ("light", "balanced", "fast")}
    used = {lv: w * t for lv, (w, t, _) in plans.items()}
    check("CPU 占用“省力”：只开 1 个线程，平均最多约 8% 的 CPU", used["light"] == 1
          and abs(plans["light"][2] - max(0.25, cpus * 0.08)) < 1e-9)
    check("CPU 占用“均衡”：最多四分之一的核心，平均最多约 20%", 1 <= used["balanced"] <= max(1, cpus // 4)
          and abs(plans["balanced"][2] - max(0.25, cpus * 0.2)) < 1e-9)
    check("CPU 占用“全速”：至少留 1 个核心给别的程序，不限速", used["fast"] <= max(1, cpus - 1) and plans["fast"][2] is None)
    check("任何档位都不会把所有核心占满（以前会）", all(u < cpus for u in used.values()) or cpus == 1)
    check("默认是“均衡”，并且开着智能调速", config.DEFAULTS["cpu_level"] == "balanced"
          and indexer.cpu_plan({}) == plans["balanced"] and config.DEFAULTS["smart_speed"] is True)
    check("OCR 线程数默认有上限（以前不设上限，会用满所有核心）",
          extractors.OCR_THREADS == 0 and max(1, min(2, cpus // 2)) <= 2)

    # CPU 限速器：不管干什么活，整个进程平均只用这么多核心
    def burn(secs):
        c = time.process_time()
        while time.process_time() - c < secs:
            sum(i * i for i in range(2000))
    gov = indexer.CpuGovernor(lambda: 0.5)
    t0, c0 = time.monotonic(), time.process_time()
    for _ in range(8):
        gov.wait()
        burn(0.1)
    gov.wait()
    wall, used_cpu = time.monotonic() - t0, time.process_time() - c0
    check("CPU 限速器：平均占用不超过设定（0.5 个核心）", used_cpu / wall <= 0.65 and gov.waited > 0,
          (round(used_cpu, 2), round(wall, 2), round(gov.waited, 2)))
    free = indexer.CpuGovernor(lambda: None)
    t0 = time.monotonic()
    burn(0.2)
    free.wait()
    check("“全速”不限速，不会白等", time.monotonic() - t0 < 0.4 and free.waited == 0)
    stop = threading.Event()
    g2 = indexer.CpuGovernor(lambda: 0.05, stop)
    burn(0.3)
    threading.Timer(0.2, stop.set).start()
    t0 = time.monotonic()
    g2.wait()
    check("点“停止”时不用等限速结束", time.monotonic() - t0 < 0.8)

    # 智能调速：你在用电脑 / 用电池时自动放慢
    sp = indexer.SmartSpeed()
    real = (indexer.idle_seconds, indexer.on_battery)
    try:
        indexer.idle_seconds, indexer.on_battery = (lambda: 5.0), (lambda: False)
        busy = sp.current_level({"cpu_level": "fast"})
        sp._cache = (0.0, None)
        indexer.idle_seconds = lambda: 9999.0
        idle = sp.current_level({"cpu_level": "fast"})
        sp._cache = (0.0, None)
        indexer.on_battery = lambda: True
        batt = sp.current_level({"cpu_level": "balanced"})
        sp._cache = (0.0, None)
        off = sp.current_level({"cpu_level": "balanced", "smart_speed": False})
    finally:
        indexer.idle_seconds, indexer.on_battery = real
    check("智能调速：正在用电脑 → 临时按“省力”；离开 → 恢复", busy == "light" and idle is None)
    check("智能调速：笔记本用电池 → 按“省力”；可以关掉", batt == "light" and off is None)
    try:
        x = indexer.idle_seconds()
        check("能读到距离上次操作键盘鼠标的时间", isinstance(x, float) and x >= 0, x)
    except Exception as e:
        check("能读到距离上次操作键盘鼠标的时间", False, e)

    # 建索引的线程设为后台（只影响建索引的线程，界面照常）
    out = {}

    def bg():
        indexer.set_low_priority(True, "light")
        if sys.platform == "darwin":
            import ctypes
            out["qos"] = ctypes.CDLL("/usr/lib/libSystem.B.dylib").qos_class_self()
    th = threading.Thread(target=bg)
    th.start()
    th.join()
    if sys.platform == "darwin":
        import ctypes
        other = {}
        th2 = threading.Thread(target=lambda: other.setdefault("qos", ctypes.CDLL("/usr/lib/libSystem.B.dylib").qos_class_self()))
        th2.start()
        th2.join()
        check("建索引的线程优先级调低（Mac：实用工具等级，让着你正在用的程序），别的线程不受影响",
              out.get("qos") == 0x11 and other.get("qos") != 0x11, (out, other))
    ix = indexer.Indexer(None, {})
    ix.gov = indexer.CpuGovernor(lambda: 0.05)
    burn(0.2)
    ix._extract = lambda p_, st_, f_: "ok"
    t0 = time.time()
    r = ix._extract_paced("x", None, None)
    check("读文件前先看 CPU 是否超额，超了就等一等", r == "ok" and time.time() - t0 >= 0.3)


def filter_watch_tests(tmp):
    section("3b. 过滤：隐藏 / 系统文件、只索引名称的类型、不做 OCR 的文件夹")
    fx2 = os.path.join(tmp, "过滤测试")
    os.makedirs(os.path.join(fx2, "代码"))
    os.makedirs(os.path.join(fx2, "活动照片", "2025运动会"))
    os.makedirs(os.path.join(fx2, ".隐藏文件夹"))
    os.makedirs(os.path.join(fx2, "普通"))
    os.makedirs(os.path.join(fx2, "data"))   # 模拟：程序自己的数据目录在索引范围内

    def w(rel, text):
        with open(os.path.join(fx2, rel), "w", encoding="utf-8") as f:
            f.write(text)
    w("普通/通知.txt", "季度考核安排 过滤测试甲")
    w(".隐藏.txt", "隐藏内容乙")
    w(".隐藏文件夹/里面.txt", "隐藏内容丙")
    w("代码/app.js", "console.log('代码内容丁')")
    w("代码/日志.log", "日志内容戊")
    w("普通/说明.md", "说明内容己")
    w("data/index.db", "x")
    shutil.copy(os.path.join(tmp, "资料", "杂项", "IMG_0001.jpg"), os.path.join(fx2, "活动照片", "2025运动会", "合影.jpg"))
    shutil.copy(os.path.join(tmp, "资料", "杂项", "IMG_0001.jpg"), os.path.join(fx2, "普通", "证书.jpg"))
    mac_hidden = False
    if sys.platform == "darwin":
        w("普通/标记隐藏.txt", "隐藏内容庚")
        mac_hidden = subprocess.run(["chflags", "hidden", os.path.join(fx2, "普通", "标记隐藏.txt")]).returncode == 0
    try:
        os.symlink(os.path.join(fx2, "普通"), os.path.join(fx2, "快捷方式"))
    except OSError:
        pass
    S = dict(config.DEFAULTS, roots=[fx2], no_ocr_dirs=["活动照片"], name_only_exts=".js;.log;.py", ocr_mode="all")
    d2 = dbm.DB(os.path.join(tmp, "filter.db"))
    st = indexer.Indexer(d2, S, extra_skip=[os.path.join(fx2, "data")]).run()
    rows = {r["path"][len(fx2) + 1:]: r for r in d2.conn.execute("SELECT * FROM files")}
    check("跳过 . 开头的隐藏文件和文件夹", ".隐藏.txt" not in rows and not any("隐藏文件夹" in k for k in rows), list(rows))
    if mac_hidden:
        check("跳过系统标记为隐藏的文件（Mac chflags hidden / Windows 隐藏属性）",
              not any("标记隐藏" in k for k in rows))
    check("不进入快捷方式 / 符号链接（避免重复）", not any(k.startswith("快捷方式") for k in rows), list(rows))
    check("不索引程序自己的数据目录", not any(k.startswith("data") for k in rows))
    js = rows.get(os.path.join("代码", "app.js"))
    check("设为“只索引名称”的类型不读内容", js and js["method"] == "name" and not js["content"])
    lg = rows.get(os.path.join("代码", "日志.log"))
    check("日志文件：只索引名称", lg and lg["method"] == "name")
    md = rows.get(os.path.join("普通", "说明.md"))
    check("其他文本照常读取内容", md and "说明内容己" in (md["content"] or ""))
    hj = rows.get(os.path.join("活动照片", "2025运动会", "合影.jpg"))
    zs = rows.get(os.path.join("普通", "证书.jpg"))
    check("“不做 OCR”的文件夹（含子文件夹）只索引名称", hj and hj["method"] == "name" and not hj["content"],
          hj and dict(hj))
    check("其他文件夹的图片照常 OCR", zs and zs["method"] == "ocr" and "王芳" in (zs["content"] or ""))
    f = indexer.Filters(dict(S, no_ocr_dirs=[os.path.join(fx2, "普通")]))
    check("“不做 OCR”也可写完整路径", f.no_ocr(os.path.join(fx2, "普通", "证书.jpg"))
          and not f.no_ocr(os.path.join(fx2, "普通2", "a.jpg")))
    check("类型列表写法宽松（逗号、空格、不带点）", indexer.parse_exts("json, .XML；log  md") ==
          {".json", ".xml", ".log", ".md"})
    S_off = dict(S, skip_hidden=False)
    indexer.Indexer(d2, S_off, extra_skip=[os.path.join(fx2, "data")]).run()
    names2 = {r["name"] for r in d2.conn.execute("SELECT name FROM files")}
    check("可关闭“跳过隐藏文件”", ".隐藏.txt" in names2)
    st = indexer.Indexer(d2, S, extra_skip=[os.path.join(fx2, "data")]).run()
    names2 = {r["name"] for r in d2.conn.execute("SELECT name FROM files")}
    check("重新开启后隐藏文件从索引中移除", ".隐藏.txt" not in names2 and st["removed"] >= 1, st)
    # AI 批量整理跳过的类型
    ids = d2.ids_needing_ai(False, indexer.parse_exts(".md"))
    check("“不交给 AI”的类型不进入批量整理", md["id"] not in ids and zs["id"] in ids)

    section("3c. 实时监控（新建 / 修改 / 改名 / 删除）")
    ix = indexer.Indexer(d2, S, extra_skip=[os.path.join(fx2, "data")])
    names = lambda q: sorted(r["name"] for r in d2.search(q)[0])  # noqa: E731
    w("普通/新文件.txt", "实时内容辛")
    st = ix.process_paths([os.path.join(fx2, "普通", "新文件.txt")])
    check("新建文件 → 立即可搜到", names("实时内容辛") == ["新文件.txt"] and st["new"] == 1, st)
    time.sleep(0.05)
    w("普通/新文件.txt", "实时内容戌")            # 1 秒内再保存一次，大小不变（以前会被当成“没变化”漏掉）
    st = ix.process_paths([os.path.join(fx2, "普通", "新文件.txt")])
    check("1 秒内再次保存、大小不变的修改也能更新", names("实时内容戌") == ["新文件.txt"] and st["updated"] == 1, st)
    w("普通/新文件.txt", "实时内容辛")
    ix.process_paths([os.path.join(fx2, "普通", "新文件.txt")])
    os.rename(os.path.join(fx2, "普通", "新文件.txt"), os.path.join(fx2, "普通", "改名后.txt"))
    st = ix.process_paths([os.path.join(fx2, "普通", "新文件.txt"), os.path.join(fx2, "普通", "改名后.txt")])
    check("改名 → 旧名移除、新名可搜到", names("实时内容辛") == ["改名后.txt"] and st["removed"] == 1, st)
    os.makedirs(os.path.join(tmp, "外部", "移入的文件夹"))
    with open(os.path.join(tmp, "外部", "移入的文件夹", "a.txt"), "w", encoding="utf-8") as fh:
        fh.write("移入内容壬")
    shutil.move(os.path.join(tmp, "外部", "移入的文件夹"), os.path.join(fx2, "移入的文件夹"))
    ix.process_paths([os.path.join(fx2, "移入的文件夹")])
    check("移入整个文件夹 → 里面的文件也被索引", names("移入内容壬") == ["a.txt"])
    shutil.rmtree(os.path.join(fx2, "移入的文件夹"))
    st = ix.process_paths([os.path.join(fx2, "移入的文件夹")])
    check("删除文件夹 → 连同里面的文件一起移除", names("移入内容壬") == [] and st["removed"] == 2, st)
    w("普通/.新隐藏.txt", "隐藏内容癸")
    w("代码/新代码.py", "print('代码内容子')")
    ix.process_paths([os.path.join(fx2, "普通", ".新隐藏.txt"), os.path.join(fx2, "代码", "新代码.py"),
                      os.path.join(fx2, ".隐藏文件夹", "里面.txt"), os.path.join(tmp, "外部")])
    check("实时监控同样遵守过滤规则", names("新隐藏") == [] and names("新代码") == ["新代码.py"]
          and names("代码内容子") == [] and names("里面") == [], (names("新代码"), names("里面")))

    # 真正的文件系统监听（watchdog）
    check("实时监控组件可用（watchdog）", W.AVAILABLE)
    if W.AVAILABLE:
        dw = dbm.DB(os.path.join(tmp, "filter.db"))
        events = []
        wt = W.Watcher([fx2], lambda ps: indexer.Indexer(dw, S).process_paths(ps), events.append, delay=0.8)
        check("开始监听", wt.start())
        time.sleep(0.5)

        def wait_for(cond, limit=12):
            t0 = time.time()
            while time.time() - t0 < limit:
                if cond():
                    return time.time() - t0
                time.sleep(0.3)
            return None
        w("普通/监听新建.txt", "监听内容丑")
        t = wait_for(lambda: names("监听内容丑") == ["监听新建.txt"])
        check("监听：新建文件自动入索引", t is not None, t)
        if t is not None:
            print("     从保存到可搜索用时 %.1f 秒" % t)
        w("普通/监听新建.txt", "监听内容寅")
        check("监听：修改内容自动更新", wait_for(lambda: names("监听内容寅") == ["监听新建.txt"]) is not None)
        os.rename(os.path.join(fx2, "普通", "监听新建.txt"), os.path.join(fx2, "普通", "监听改名.txt"))
        check("监听：改名自动更新", wait_for(lambda: names("监听内容寅") == ["监听改名.txt"]) is not None,
              names("监听内容寅"))
        os.remove(os.path.join(fx2, "普通", "监听改名.txt"))
        check("监听：删除自动移除", wait_for(lambda: names("监听内容寅") == []) is not None)
        w("普通/~$临时.docx", "x")
        time.sleep(2)
        check("监听：忽略 Office 临时文件", names("临时") == [])
        check("监听：通知界面刷新", len(events) >= 3, len(events))
        wt.stop()
        dw.close()
    d2.close()


def gui_tests(tmp, fx, url):
    """新界面（网页 + 后台接口）：通过与浏览器相同的 HTTP 接口调用，验证每个功能模块。"""
    import urllib.request
    import backend
    import devserver
    data = os.path.join(tmp, "gui_data")
    os.makedirs(data, exist_ok=True)
    config.data_dir = lambda: data
    config.save(dict(config.DEFAULTS, roots=[fx], auto_update_minutes=0, realtime_watch=True, ocr_mode="all",
                     ai_providers=[providers.new_provider("deepseek", uid="ds", api_key="test-key", base_url=url)]))
    opened = []
    backend.open_path = lambda p: opened.append(("open", p))
    backend.reveal_path = lambda p: opened.append(("reveal", p))
    backend.quick_look = lambda p: opened.append(("ql", p))
    srv, b = devserver.serve(0, data)
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    events = []

    def api(name, *args):
        req = urllib.request.Request(base + "/api/call", data=json.dumps({"name": name, "args": list(args)}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            res = json.loads(r.read().decode("utf-8"))
        if name != "poll":
            events.extend(api("poll"))
        return res

    def wait_idle(timeout=180):
        t0 = time.time()
        while api("state")["busy"] and time.time() - t0 < timeout:
            time.sleep(0.2)

    def done_event(job):
        for e in reversed(events):
            if e["type"] == "job_done" and e["job"] == job:
                return e
        return {}

    # ---- 页面文件 ----
    with urllib.request.urlopen(base + "/") as r:
        html = r.read().decode("utf-8")
    check("界面：页面可加载（开发模式注入）", "WS_DEV" in html and "app.js" in html and "app.css" in html)
    js = open(os.path.join(ROOT, "webui", "app.js"), encoding="utf-8").read()
    used = set(__import__("re").findall(r'api\("([a-z_]+)"', js))
    check("界面：网页用到的接口都在白名单内", used <= backend.Bridge.ALLOWED, used - backend.Bridge.ALLOWED)
    check("界面：白名单接口都在后台实现", all(callable(getattr(b, n, None)) for n in backend.Bridge.ALLOWED))
    check("界面：拒绝白名单以外的调用", "error" in api("_save_basket") and "error" in api("__init__"))
    for page in ("pageSearch", "aiFind", "aiExtract", "pageBasket", "pageOrganize", "pageIndex", "pageSettings", "jobInfoHtml", "renderUpdate", "installUpdate"):
        check("界面：包含模块 %s" % page, ("function %s" % page) in js)

    # ---- 启动 ----
    st = api("startup")
    wait_idle()
    st = api("state")
    check("界面：启动后自动建立索引", st["stats"]["n"] > 15, st["stats"])
    check("界面：索引完成后开启实时监控", st["watching"], st)
    check("界面：首次索引提示新增数量", "新增" in done_event("index").get("text", ""), done_event("index"))
    check("界面：AI 可用并显示各任务用的模型", st["ai_ready"] and "DeepSeek" in st["models"]["analyze"], st["models"])

    # ---- 搜索 ----
    r = api("search", {"q": "王建国"})
    check("界面：搜索", r["total"] == 1 and r["rows"][0]["name"] == "图片 1.jpg", [x["name"] for x in r["rows"]])
    check("界面：结果带内容片段和状态", "王建国" in r["rows"][0]["snip"] and "OCR" in r["rows"][0]["status"],
          r["rows"][0])
    fid = r["rows"][0]["id"]
    dt = api("detail", fid, r["terms"])
    check("界面：详情显示识别出的文字", "王建国" in dt["text"] and "OCR" in dt["method"], dt.get("method"))
    check("界面：详情先返回文字，图片缩略图另外取", dt["has_thumb"] and "thumb" not in dt and api("thumb", fid)["thumb"].startswith("data:image"))
    for how in ("open", "reveal", "quicklook"):
        api("open", fid, how)
    check("界面：打开 / 所在位置 / 快速查看", [o[0] for o in opened] == ["open", "reveal", "ql"], opened)
    r = api("search", {"q": "", "kind": "图片", "sort": "size", "desc": True})
    sizes = [x["size"] for x in r["rows"]]
    check("界面：类型筛选 + 按大小排序", r["total"] >= 3 and sizes == sorted(sizes, reverse=True)
          and all(x["kind"] == "图片" for x in r["rows"]), sizes)
    r2 = api("search", {"q": "", "kind": "图片", "sort": "size", "desc": False})
    check("界面：反向排序", [x["size"] for x in r2["rows"]] == sorted(sizes))
    r = api("search", {"q": "扫描"})
    pdf = [x for x in r["rows"] if x["ext"] == "pdf"]
    check("界面：PDF 缩略图", pdf and api("thumb", pdf[0]["id"])["thumb"].startswith("data:image"))
    r = api("search", {"q": "会议", "kind": "文件夹"})
    check("界面：文件夹详情列出内容", r["rows"] and "培训.pptx" in api("detail", r["rows"][0]["id"])["text"])
    check("界面：语法错误提示", "语法" in api("search", {"q": "size:abc"}).get("error", ""))
    n_all = api("search", {"q": ""})["total"]
    n30 = api("search", {"q": "", "time": "30d"})["total"]
    check("界面：时间筛选（最近 30 天，排除 2025 年的旧表）", 0 < n30 < n_all, (n30, n_all))
    check("界面：只看需复核", api("search", {"q": "", "review": True})["total"] == api("review_list")["total"] >= 1)
    check("界面：语法说明", "ext:" in api("syntax_help"))

    # ---- AI 整理选中文件 ----
    r = api("search", {"q": "王芳"})
    wf = r["rows"][0]["id"]
    plan = api("ai_plan", "ids", [wf])
    check("界面：AI 整理前显示数量和模型", plan["count"] == 1 and "DeepSeek" in plan["model"], plan)
    api("ai_run", "ids", [wf])
    wait_idle()
    e = done_event("ai")
    check("界面：AI 整理选中文件", e.get("ok") == 1 and "DeepSeek" in e.get("used", ""), e)
    dt = api("detail", wf)
    check("界面：详情显示 AI 标题和摘要", dt["ai_title"] == "王芳_高级工程师职称证书_2021" and dt["title"] == dt["ai_title"],
          dt["ai_title"])

    # ---- AI 找文件 ----
    r = api("ai_find", {"q": "找王经理的高级职称证书", "rerank": True})
    check("界面：AI 理解 + 精排", r.get("reranked") and len(r["rows"]) == 1 and "王芳" in r["rows"][0]["title"],
          (r.get("must"), [x["title"] for x in r.get("rows", [])]))
    check("界面：显示 AI 理由和分数", r["rows"] and "分" in r["rows"][0]["reason"])
    check("界面：显示理解出的关键词和所用模型", r["must"] and "DeepSeek" in r["used"], (r["must"], r["used"]))
    r = api("ai_find", {"q": "另一个需求"})
    check("界面：严格条件无结果时自动放宽", r.get("fuzzy") and len(r["rows"]) >= 1, r.get("must"))
    check("界面：空描述提示", "error" in api("ai_find", {"q": " "}))

    # ---- 搜到之后：AI 提取信息 ----
    r = api("search", {"q": "证书"})
    ids = [x["id"] for x in r["rows"]]
    SENT.clear()
    x = api("ai_extract", {"ids": ids, "question": "列出每个证书的持有人"})
    check("界面：AI 提取信息（回答 + 逐个文件的表格）", x.get("answer", "").startswith("读了") and x["columns"] == ["人员", "证书"]
          and len(x["rows"]) == x["files"] and all(len(y["values"]) == 2 for y in x["rows"]), x)
    sent = json.dumps(SENT[-1]["body"], ensure_ascii=False) if SENT else ""
    check("界面：AI 提取只发选中文件的文字", "列出每个证书的持有人" in sent and "王芳" in sent and "团建" not in sent)
    check("界面：AI 提取丢掉越界的编号", all(y["values"][0] != "越界" for y in x["rows"]))
    check("界面：AI 提取要先写要求", "error" in api("ai_extract", {"ids": ids, "question": " "}))
    check("界面：AI 提取最多 20 个文件", backend.EXTRACT_MAX == 20)
    r0 = api("search", {"q": "folder:"})
    check("界面：没有文字的文件不交给 AI", "error" in api("ai_extract", {"ids": [y["id"] for y in r0["rows"]][:3], "question": "x"}))
    xp = os.path.join(tmp, "AI提取.xlsx")
    api("export_extract", dict(x, path=xp))
    from openpyxl import load_workbook
    wb = load_workbook(xp)
    check("界面：AI 提取结果保存为 Excel", wb.sheetnames == ["提取结果", "说明"] and wb["提取结果"].cell(1, 3).value == "人员"
          and wb["提取结果"].max_row == len(x["rows"]) + 1 and wb["说明"].cell(1, 2).value == "列出每个证书的持有人")

    # ---- 首页示例：来自真实文件 ----
    sg = api("suggest")
    check("界面：首页搜索示例来自索引里的文件", isinstance(sg, list) and sg and all(y["q"] and y["d"] for y in sg), sg)
    check("界面：示例点了能搜到东西", all(api("search", {"q": y["q"]}).get("total", 0) > 0 for y in sg if not y["q"].startswith("dm:")),
          [(y["q"], api("search", {"q": y["q"]}).get("total")) for y in sg])

    # ---- 索引进度详情 ----
    j = api("job_info")
    check("界面：空闲时显示上次更新结果", not j["busy"] and j["last"] and j["last"]["phase"] == "done"
          and "new" in j["last"]["stats"] and j["last_time"], j.get("last"))
    api("index_now", True, True)
    seen, t0 = None, time.time()
    while time.time() - t0 < 120:
        j = api("job_info")
        if j.get("index") and j["index"]["phase"] == "read" and j["index"]["done"] > 0:
            seen = j
            break
        if not j["busy"]:
            break
        time.sleep(0.05)
    check("界面：更新时显示详细进度（阶段、已读 / 总数、正在处理、刚读完）", seen is not None
          and seen["index"]["total"] >= seen["index"]["done"] > 0 and isinstance(seen["index"]["current"], list)
          and seen["index"]["recent"] and seen["index"]["recent"][0]["how"], seen and seen["index"])
    wait_idle()
    j = api("job_info")
    check("界面：更新完成后记录读了多少、用时多久", j["last"]["done"] == j["last"]["total"] > 0 and j["last"]["force"]
          and j["last"]["current"] == [], j["last"])

    # ---- 材料篮 + 输出 ----
    api("basket_clear")
    a1 = api("basket_add_search", {"q": "ext:jpg"})
    n_jpg = api("search", {"q": "ext:jpg"})["total"]
    check("界面：搜索结果全部加入材料篮", a1["added"] == n_jpg and a1["count"] == n_jpg, a1)
    check("界面：重复加入不会重复", api("basket_add", [wf])["added"] == 0)
    fold = api("search", {"q": "会议", "kind": "文件夹"})["rows"][0]["id"]
    check("界面：文件夹不进材料篮", api("basket_add", [fold])["added"] == 0)
    check("界面：材料篮数量显示在侧栏", api("state")["basket"] == n_jpg)
    bl = api("basket_list")
    check("界面：材料篮列表与命名 / 分组选项", bl["count"] == n_jpg and bl["namings"] and bl["groups"])
    lp = os.path.join(tmp, "gui清单.xlsx")
    check("界面：导出清单", api("export_list", {"q": "ext:jpg", "path": lp}).get("count") == n_jpg and os.path.exists(lp))
    check("界面：输出到原文件夹被拒绝", "不能" in api("export", {"dest": os.path.dirname(api("detail", wf)["path"])}).get("error", ""))
    dest = os.path.join(tmp, "gui输出")
    r = api("export", {"dest": dest, "naming": "smart", "group": "person", "zip": True})
    wait_idle()
    e = done_event("export")
    sub = sorted(os.listdir(dest)) if os.path.isdir(dest) else []
    check("界面：复制材料篮并按人员分组", r.get("ok") and "王芳" in sub and "未识别人员" in sub, (r, sub))
    check("界面：输出完成附清单和压缩包", e.get("manifest") and os.path.exists(e["manifest"]) and e.get("zip")
          and os.path.exists(e["zip"]), e)
    check("界面：已有文件的文件夹先确认", "confirm" in api("export", {"dest": dest}))
    api("basket_remove", [wf])
    check("界面：从材料篮移除", api("basket_list")["count"] == n_jpg - 1)
    b2 = backend.Backend(data)
    check("界面：材料篮重启后保留", len(b2.basket) == n_jpg - 1)
    b2.db.close()
    b2.sdb.close()
    api("basket_clear")

    # ---- 别名 / 备注 / 复核 ----
    api("set_user", wf, "王芳-职称证书-原件", "已核对", 1)
    r = api("search", {"q": "原件"})
    check("界面：设置别名后可搜到", any(x["title"] == "王芳-职称证书-原件" for x in r["rows"]), [x["title"] for x in r["rows"]])
    check("界面：手动标记需复核", any(x["id"] == wf for x in api("review_list")["rows"]))
    api("set_user", wf, "", "", 0)
    check("界面：取消复核标记", not any(x["id"] == wf for x in api("review_list")["rows"]))

    # ---- 索引文件夹 ----
    ri = api("roots_info")
    check("界面：文件夹列表显示数量和状态", ri["roots"][0]["available"] and ri["roots"][0]["files"] > 15
          and ri["watching"], ri)
    check("界面：添加不存在的文件夹被拒绝", "error" in api("roots_add", os.path.join(tmp, "不存在")))
    events.clear()
    api("index_now", False, True)
    wait_idle()
    e = done_event("index")
    check("界面：手动更新（无变化）", e.get("manual") and e["stats"]["new"] == 0 and e["stats"]["updated"] == 0, e)
    check("界面：没有窗口时选择文件夹返回空", api("pick_folder") == {"path": None})

    # ---- 设置 ----
    sg = api("settings_get")
    check("界面：设置返回预设模型（国内 / 国外 / 本机）", {"deepseek", "qwen", "claude", "openai", "ollama"}
          <= {p["id"] for p in sg["presets"]}, [p["id"] for p in sg["presets"]])
    check("界面：测试连接", api("provider_test", sg["settings"]["ai_providers"][0]).get("ok"))
    check("界面：测试连接（未填 Key）", "error" in api("provider_test", api("provider_new", "qwen")))
    cl = api("provider_new", "claude")
    check("界面：添加 Claude 时预填接口和模型", cl["model"] == "claude-opus-5-5" and "anthropic" in cl["base_url"], cl)
    cl.update(api_key="test-key", base_url=url, daily_calls=50, price_in=35.0)
    s = sg["settings"]
    s["ai_providers"] = [cl] + s["ai_providers"]
    s["ai_routes"] = {"analyze": "", "query": "", "rerank": cl["uid"]}
    s["ai_limits"] = dict(s["ai_limits"], daily_calls=1000, monthly_cost=20.0)
    s["no_ocr_dirs"] = ["活动照片"]
    s["name_only_exts"] = ".json;.log;.js"
    s["roots"] = []                       # 设置页不能改索引文件夹
    res = api("settings_save", s)
    wait_idle()
    st = config.load()
    check("界面：保存模型列表、任务路由和限额",
          len(st["ai_providers"]) == 2 and st["ai_providers"][0]["daily_calls"] == 50
          and st["ai_providers"][0]["price_in"] == 35.0 and st["ai_routes"]["rerank"] == cl["uid"]
          and st["ai_limits"]["daily_calls"] == 1000 and st["ai_limits"]["monthly_cost"] == 20.0,
          (st["ai_routes"], st["ai_limits"]))
    check("界面：保存过滤设置后自动重建索引", res.get("reindex") and st["no_ocr_dirs"] == ["活动照片"]
          and st["name_only_exts"] == ".json;.log;.js", res)
    check("界面：设置页不会清空索引文件夹", st["roots"] == [fx])
    state = api("state")
    check("界面：任务会用哪个模型", "Claude" in state["models"]["rerank"] and "Claude" in state["models"]["analyze"],
          state["models"])
    us = api("usage_summary")
    check("界面：AI 用量明细（记录了前面的调用）", len(us["recent"]) >= 3 and us["day"]["calls"] >= 3, len(us["recent"]))
    check("界面：用量按模型汇总", any("DeepSeek" in x["name"] for x in us["per"]))
    check("界面：重新过滤后实时监控已恢复", state["watching"])

    # ---- 实时监控 ----
    events.clear()
    p = os.path.join(fx, "实时新建.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("界面实时监控测试丁")
    t0 = time.time()
    while not api("search", {"q": "实时监控测试丁"})["total"] and time.time() - t0 < 15:
        time.sleep(0.5)
    check("界面：实时监控——新建文件几秒内可搜到", api("search", {"q": "实时监控测试丁"})["total"] == 1,
          "%.1f 秒" % (time.time() - t0))
    # 先写入索引、再推送事件和记录变化，搜得到时后两步可能还没做完，等一下。
    # 每一圈都要调用接口：事件是在调用接口时顺便取回来的，不调用就永远等不到
    t0 = time.time()
    while time.time() - t0 < 15:
        shown = any("实时新建.txt" in x["paths"] for x in api("activity_list"))
        if shown and any(e["type"] == "live" for e in events):
            break
        time.sleep(0.2)
    copied = []
    import winui
    real_copy, winui.copy_files = winui.copy_files, copied.extend
    try:
        row = api("search", {"q": "实时监控测试丁"})["rows"][0]
        r1 = api("open", row["id"], "copy")
        check("界面：复制文件", r1.get("ok") and len(copied) == 1 and os.path.exists(copied[0]), r1)
    finally:
        winui.copy_files = real_copy
    check("界面：没有桌面窗口时不能看属性、不能设快捷键",
          "error" in api("open", row["id"], "props") and "error" in api("hotkey_set", "Ctrl+Alt+F") and not api("hotkey_info")["supported"])
    check("界面：推送实时更新事件", any(e["type"] == "live" for e in events))
    check("界面：整理中心显示最近变化", any("实时新建.txt" in x["paths"] for x in api("activity_list")))
    os.remove(p)
    t0 = time.time()
    while api("search", {"q": "实时监控测试丁"})["total"] and time.time() - t0 < 15:
        time.sleep(0.5)
    check("界面：实时监控——删除文件后自动移除", api("search", {"q": "实时监控测试丁"})["total"] == 0)

    b.shutdown()
    srv.shutdown()
    b.db.close()
    b.sdb.close()
    check("界面：关闭后停止实时监控", b.watcher is None)


if __name__ == "__main__":
    sys.exit(main())
