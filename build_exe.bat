@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -q -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --onefile --noconsole --name LangFix --add-data "data;data" app.py
echo.
echo เสร็จแล้ว: dist\LangFix.exe
pause
