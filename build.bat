@echo off
cd /d "%~dp0"
echo === Build MiWen.exe ===
if not exist .venv (
  py -3.11 -m venv .venv || python -m venv .venv
)
.venv\Scripts\python -m pip install -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name MiWen --collect-all rapidocr_onnxruntime --collect-all winrt --hidden-import win32com.client --hidden-import pythoncom --hidden-import anthropic --collect-submodules watchdog --collect-all webview --collect-all clr_loader --hidden-import clr --icon assets\icon.ico --add-data "webui;webui" --add-data "pinyin_table.txt;." --add-data "assets\icon.png;assets" --hidden-import pystray._win32 app.py
if errorlevel 1 (
  echo Build FAILED.
  pause
  exit /b 1
)
echo === Build miwen-cli.exe (command line / MCP for AI assistants) ===
.venv\Scripts\pyinstaller --noconfirm --console --name miwen-cli --contents-directory _cli --exclude-module cv2 --exclude-module numpy --exclude-module fitz --exclude-module pymupdf --exclude-module docx --exclude-module pptx --exclude-module openpyxl --exclude-module xlrd --exclude-module olefile --exclude-module win32com --exclude-module pythoncom --exclude-module PIL --exclude-module rapidocr_onnxruntime --exclude-module onnxruntime --exclude-module webview --exclude-module anthropic --exclude-module watchdog --exclude-module tkinter --distpath build\cli-dist cli.py
if errorlevel 1 (
  echo CLI build FAILED.
  pause
  exit /b 1
)
xcopy /E /I /Y build\cli-dist\miwen-cli dist\MiWen >nul
echo.
echo Done. Program folder: dist\MiWen   (run dist\MiWen\MiWen.exe)
echo Copy the whole dist\MiWen folder to any Windows 10/11 PC. No Python needed there (uses built-in WebView2).
pause
