#!/bin/bash
# 在 Mac 上打包 觅文.app（需要 Python 3.11）
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3.11}
if [ ! -d .venv ]; then
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv/bin/python -m pip install -r requirements.txt pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv/bin/pyinstaller --noconfirm --clean --windowed --name 觅文 \
  --osx-bundle-identifier com.miwen.indexer \
  --collect-all rapidocr_onnxruntime --hidden-import anthropic --collect-submodules watchdog \
  --collect-all webview --icon assets/icon.icns --add-data "webui:webui" --add-data "pinyin_table.txt:." --hidden-import Vision --hidden-import Quartz --add-data "assets/icon.png:assets" app.py
echo
echo "完成：dist/觅文.app （可拖到“应用程序”文件夹）"
