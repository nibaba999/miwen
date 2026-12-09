"""输出功能：把找到的文件“复制”到新文件夹（可按类型 / 人员 / 年份分组、用别名或 AI 标题命名），
并生成 Excel 清单。原始文件只读，绝不移动、改名或删除。"""
import os
import re
import shutil
import time
import zipfile

_BAD = re.compile(r'[\\/:*?"<>|\r\n\t]+')

GROUPS = {"none": "不分组", "kind": "按格式（图片 / PDF / 文档…）", "ai_type": "按文件类型（AI 识别）",
          "person": "按人员（AI 识别）", "year": "按年份（修改时间）", "folder": "按原所在文件夹"}
NAMINGS = {"original": "保持原文件名", "smart": "用别名 / AI 标题命名（没有则用原名）",
           "smart_orig": "别名或 AI 标题 + 原文件名"}


def safe_name(s, maxlen=100):
    s = _BAD.sub("_", (s or "").strip()).strip(" .")
    return (s[:maxlen].rstrip(" .") or "未命名")


def _target_name(row, naming):
    name = row["name"]
    stem, ext = os.path.splitext(name)
    nice = row["alias"] or row["ai_title"]
    if naming == "smart" and nice:
        return safe_name(nice) + ext
    if naming == "smart_orig" and nice:
        return safe_name(nice) + "__" + safe_name(stem, 60) + ext
    return safe_name(stem, 150) + ext


def _group_dir(row, group):
    if group == "kind":
        return row["kind"] or "其他"
    if group == "ai_type":
        return safe_name(row["ai_type"] or "未分类", 40)
    if group == "person":
        p = (row["ai_people"] or "").split("、")[0].strip()
        return safe_name(p or "未识别人员", 40)
    if group == "year":
        return time.strftime("%Y", time.localtime(row["mtime"] or 0))
    if group == "folder":
        return safe_name(os.path.basename(os.path.dirname(row["path"])) or "根目录", 60)
    return ""


def _unique(path, used):
    base, ext = os.path.splitext(path)
    cand, n = path, 2
    while cand.lower() in used or os.path.exists(cand):
        cand = "%s (%d)%s" % (base, n, ext)
        n += 1
    used.add(cand.lower())
    return cand


def export_files(rows, dest, naming="original", group="none", make_zip=False,
                 progress=None, stop=None):
    """rows：数据库行。返回 (成功数, 失败列表, 清单路径, zip 路径或 None)。"""
    progress = progress or (lambda *a: None)
    os.makedirs(dest, exist_ok=True)
    used, done, failed, manifest = set(), 0, [], []
    files = [r for r in rows if r["kind"] != "文件夹"]
    for i, r in enumerate(files, 1):
        if stop is not None and stop.is_set():
            break
        progress("正在复制：" + r["name"], i, len(files))
        sub = _group_dir(r, group)
        tdir = os.path.join(dest, sub) if sub else dest
        try:
            os.makedirs(tdir, exist_ok=True)
            target = _unique(os.path.join(tdir, _target_name(r, naming)), used)
            shutil.copy2(r["path"], target)  # 复制（保留修改时间），不动原文件
            done += 1
            manifest.append((r, os.path.relpath(target, dest), "成功"))
        except OSError as e:
            failed.append((r["path"], str(e)))
            manifest.append((r, "", "失败：%s" % e))
    mpath = write_manifest(manifest, os.path.join(dest, "文件清单_%s.xlsx" % time.strftime("%Y%m%d_%H%M%S")))
    zpath = None
    if make_zip and done:
        progress("正在压缩…", 0, 0)
        zpath = dest.rstrip("\\/") + ".zip"
        n = 2
        while os.path.exists(zpath):
            zpath = "%s (%d).zip" % (dest.rstrip("\\/"), n)
            n += 1
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _, fns in os.walk(dest):
                for fn in fns:
                    full = os.path.join(root, fn)
                    z.write(full, os.path.relpath(full, dest))
    return done, failed, mpath, zpath


LIST_COLS = [("name", "原文件名", 28), ("alias", "别名", 22), ("ai_title", "AI 标题", 30),
             ("ai_type", "类型", 14), ("ai_people", "人员", 14), ("ai_date", "日期", 12),
             ("ai_summary", "摘要", 40), ("remark", "备注", 20), ("kind", "格式", 8),
             ("size", "大小(KB)", 10), ("mtime", "修改时间", 17), ("path", "完整路径（点击打开）", 60),
             ("folder", "所在文件夹（点击打开）", 40), ("status", "识别情况", 14)]


def _status(r):
    m = r["method"]
    if m == "error":
        return "读取失败"
    if r["needs_review"]:
        return "需复核"
    if m in ("ocr", "mixed"):
        return "OCR %d%%" % round((r["ocr_conf"] or 0) * 100)
    return {"text": "已读取文字", "name": "仅文件名"}.get(m, m or "")


def _cell(r, key):
    if key == "size":
        return round(r["size"] / 1024, 1) if r["size"] is not None else None
    if key == "mtime":
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(r["mtime"])) if r["mtime"] else ""
    if key == "folder":
        return os.path.dirname(r["path"])
    if key == "status":
        return _status(r)
    return r[key]


def _link(path):
    p = os.path.abspath(path).replace("\\", "/")
    return "file:///" + p.lstrip("/")


def write_list(rows, path):
    """把搜索结果导出为 Excel 清单，路径可点击直接打开。"""
    return write_manifest([(r, None, None) for r in rows], path)


def write_manifest(items, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "文件清单"
    with_copy = any(c is not None for _, c, _ in items)
    cols = [("_no", "序号", 6)] + ([("_copy", "导出后的文件", 36), ("_res", "复制结果", 10)] if with_copy else []) + LIST_COLS
    ws.append([c[1] for c in cols])
    head_fill = PatternFill("solid", fgColor="DDE7F5")
    for i, (_, _, w) in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        ws.cell(1, i).font = Font(bold=True)
        ws.cell(1, i).fill = head_fill
    link_font = Font(color="0563C1", underline="single")
    review_fill = PatternFill("solid", fgColor="FFF4D6")
    for n, (r, copied, res) in enumerate(items, 1):
        vals = []
        for key, _, _ in cols:
            if key == "_no":
                vals.append(n)
            elif key == "_copy":
                vals.append(copied or "")
            elif key == "_res":
                vals.append(res or "")
            else:
                vals.append(_cell(r, key))
        ws.append(vals)
        row = n + 1
        for i, (key, _, _) in enumerate(cols, 1):
            c = ws.cell(row, i)
            if key == "path":
                c.hyperlink = _link(r["path"])
                c.font = link_font
            elif key == "folder":
                c.hyperlink = _link(os.path.dirname(r["path"]))
                c.font = link_font
            elif key == "_copy" and copied:
                c.hyperlink = copied.replace("\\", "/")
                c.font = link_font
            if key in ("ai_summary", "path"):
                c.alignment = Alignment(wrap_text=False)
        if r["needs_review"]:
            for i in range(1, len(cols) + 1):
                ws.cell(row, i).fill = review_fill
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(path)
    return path


def write_extract(data, path):
    """AI 提取结果 → Excel：第一张表是逐个文件提取出的字段，第二张是要求和 AI 的回答。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "提取结果"
    cols = ["序号", "文件"] + list(data.get("columns") or []) + ["完整路径"]
    ws.append(cols)
    head_fill = PatternFill("solid", fgColor="EFE7FB")
    for i, c in enumerate(cols, 1):
        ws.cell(1, i).font = Font(bold=True)
        ws.cell(1, i).fill = head_fill
        ws.column_dimensions[get_column_letter(i)].width = 6 if i == 1 else (30 if i == 2 or i == len(cols) else 20)
    link_font = Font(color="0563C1", underline="single")
    for n, r in enumerate(data.get("rows") or [], 1):
        ws.append([n, r.get("title") or r.get("name") or ""] + list(r.get("values") or []) + [r.get("path") or ""])
        cell = ws.cell(n + 1, 2)
        if r.get("path"):
            cell.hyperlink = _link(r["path"])
            cell.font = link_font
        for c in ws[n + 1]:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "C2"
    ws2 = wb.create_sheet("说明")
    ws2.column_dimensions["A"].width = 12
    ws2.column_dimensions["B"].width = 90
    for k, v in (("要求", data.get("question") or ""), ("AI 回答", data.get("answer") or ""),
                 ("模型", data.get("used") or ""), ("提醒", "内容由 AI 根据文件文字提取，可能有误，重要信息请打开原文件核对。")):
        ws2.append([k, v])
        ws2.cell(ws2.max_row, 1).font = Font(bold=True)
        ws2.cell(ws2.max_row, 2).alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(path)
    return path
