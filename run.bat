@echo off
cd /d "%~dp0"
if not exist .venv (
  echo [1/2] Creating Python environment...
  py -3.11 -m venv .venv || python -m venv .venv
  echo [2/2] Installing packages from Tsinghua mirror, please wait...
  .venv\Scripts\python -m pip install -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple
  .venv\Scripts\python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
)
start "" .venv\Scripts\pythonw.exe app.py
