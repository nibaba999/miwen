"""拼音搜索：把文件名转成拼音全拼和首字母，例如“合同章.docx”→“hetongzhang htz”。
这样输入 hetong、htz 也能找到。拼音表见 pinyin_table.txt（每个字取最常用的读音）。"""
import os
import re
import sys

_TABLE = None
_WORDS = {}
_CJK = re.compile(r"[一-鿿]")
_QUERY = re.compile(r"^[a-z0-9]{2,}$", re.I)


def _table():
    global _TABLE
    if _TABLE is None:
        t = {}
        base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
        try:
            with open(os.path.join(base, "pinyin_table.txt"), encoding="utf-8") as f:
                for line in f:
                    if line.startswith("="):                 # 多音字词：=重庆 chong qing
                        word, pys = line[1:].rstrip("\n").split(" ", 1)
                        _WORDS[word] = pys.split()
                        continue
                    if line.startswith("#") or " " not in line:
                        continue
                    py, chars = line.rstrip("\n").split(" ", 1)
                    for ch in chars:
                        t[ch] = py
        except OSError:
            pass
        _TABLE = t
    return _TABLE


def of_name(name):
    """文件名 → "全拼 首字母"（去掉扩展名，只留字母和数字）；名字里没有汉字时返回空字符串。"""
    stem = os.path.splitext(name)[0] if "." in name[1:] else name
    if not _CJK.search(stem):
        return ""
    t = _table()
    full, initials = [], []
    i = 0
    while i < len(stem):
        w = _WORDS.get(stem[i:i + 2])
        if w:                                    # 多音字词按词读（重庆 = chongqing，不是 zhongqing）
            full.extend(w)
            initials.extend(x[0] for x in w)
            i += 2
            continue
        ch = stem[i]
        p = t.get(ch)
        if p:
            full.append(p)
            initials.append(p[0])
        elif ch.isascii() and ch.isalnum():
            full.append(ch.lower())
            initials.append(ch.lower())
        i += 1
    return "%s %s" % ("".join(full), "".join(initials))


def looks_like_pinyin(term):
    """搜索词像不像拼音（只有字母和数字、至少 2 个字符、至少有一个字母）。"""
    return bool(_QUERY.match(term)) and any(c.isalpha() for c in term)
