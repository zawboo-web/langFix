@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul || (echo ไม่พบ Python - ติดตั้งจาก https://www.python.org/downloads/ ^(ติ๊ก Add to PATH^) & pause & exit /b)
python -m pip install -q -r requirements.txt
start "" pythonw app.py
