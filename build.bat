@echo off
cd /d "%~dp0"
echo === Build WenSuo.exe ===
if not exist .venv (
  py -3.11 -m venv .venv || python -m venv .venv
)
.venv\Scripts\python -m pip install -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name WenSuo --collect-all rapidocr_onnxruntime --hidden-import win32com.client --hidden-import pythoncom --hidden-import anthropic --collect-submodules watchdog --collect-all webview --collect-all clr_loader --hidden-import clr --icon assets\icon.ico --add-data "webui;webui" app.py
if errorlevel 1 (
  echo Build FAILED.
  pause
  exit /b 1
)
echo.
echo Done. Program folder: dist\WenSuo   (run dist\WenSuo\WenSuo.exe)
echo Copy the whole dist\WenSuo folder to any Windows 10/11 PC. No Python needed there (uses built-in WebView2).
pause
