"""编译 Windows 版时用：生成组件清单 components.json，并为“在线安装版”去掉这些大文件。

python tools/make_components.py manifest dist/MiWen/_internal   # 完整版：只写清单，文件留着
python tools/make_components.py strip    dist/MiWen/_internal   # 在线版：按清单去掉大文件

清单里的每个文件都和 PyPI 上的 wheel 逐个比对过：安装包里的文件和下载得到的文件完全一样，才会列进去。
"""
import hashlib
import importlib.metadata as md
import json
import os
import sys
import urllib.request
import zipfile

from packaging.tags import sys_tags
from packaging.utils import parse_wheel_filename

PACKAGES = [("opencv-python", "图像处理（OpenCV）"), ("onnxruntime", "识别引擎（ONNX Runtime）"),
            ("rapidocr-onnxruntime", "中文识别模型（RapidOCR）")]
MUST = ["cv2/cv2.pyd", "onnxruntime/capi/onnxruntime.dll", "rapidocr_onnxruntime/models/ch_PP-OCRv4_rec_infer.onnx"]
MIN_SIZE = 300_000
PREFIX = "https://files.pythonhosted.org/packages/"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "MiWen-Build"}), timeout=180) as r:
        return r.read()


def make(base):
    items = []
    order = {t: i for i, t in enumerate(sys_tags())}
    for name, label in PACKAGES:
        ver = md.version(name)
        files = json.loads(get("https://pypi.org/pypi/%s/%s/json" % (name, ver)))["urls"]
        best = None
        for u in files:
            if u["packagetype"] != "bdist_wheel":
                continue
            rank = min((order[t] for t in parse_wheel_filename(u["filename"])[3] if t in order), default=None)
            if rank is not None and (best is None or rank < best[0]):
                best = (rank, u)
        u = best[1]
        data = get(u["url"])
        sha = hashlib.sha256(data).hexdigest()
        assert sha == u["digests"]["sha256"] and u["url"].startswith(PREFIX), u["url"]
        tmp = "component.whl"
        with open(tmp, "wb") as f:
            f.write(data)
        out = []
        with zipfile.ZipFile(tmp) as z:
            for i in z.infolist():
                p = os.path.join(base, *i.filename.split("/"))
                if i.file_size < MIN_SIZE or not os.path.isfile(p) or \
                        not i.filename.lower().endswith((".pyd", ".dll", ".onnx")):
                    continue
                b = z.read(i)
                with open(p, "rb") as f:
                    same = f.read() == b
                if not same:
                    print("和 PyPI 上的不一样，留在安装包里：", i.filename)
                    continue
                out.append({"src": i.filename, "dst": i.filename, "size": len(b), "sha256": hashlib.sha256(b).hexdigest()})
        os.remove(tmp)
        items.append({"name": name, "version": ver, "label": label, "path": u["url"][len(PREFIX):],
                      "size": len(data), "sha256": sha, "files": out})
        print("%s %s：下载 %.1f MB，包含 %s" % (name, ver, len(data) / 1e6, [f["dst"] for f in out]))
    have = {f["dst"] for c in items for f in c["files"]}
    assert all(m in have for m in MUST), "清单不完整：%s" % sorted(have)
    write(base, {"edition": "full", "items": items})


def write(base, m):
    with open(os.path.join(base, "components.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)


def strip(base):
    with open(os.path.join(base, "components.json"), encoding="utf-8") as f:
        m = json.load(f)
    n = 0
    for c in m["items"]:
        for f in c["files"]:
            os.remove(os.path.join(base, *f["dst"].split("/")))
            n += f["size"]
    write(base, dict(m, edition="online"))
    print("在线版去掉了 %.0f MB" % (n / 1e6))


if __name__ == "__main__":
    {"manifest": make, "strip": strip}[sys.argv[1]](sys.argv[2])
