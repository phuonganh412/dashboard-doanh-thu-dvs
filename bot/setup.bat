@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo == Tao moi truong Python va cai thu vien ==
py -3 -m venv .venv 2>nul || python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
echo == Dang nhap Telegram ==
.venv\Scripts\python.exe tg_bot.py setup
pause
