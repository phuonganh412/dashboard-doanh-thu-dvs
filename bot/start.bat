@echo off
chcp 65001 >nul
title Bot dashboard Vigame
cd /d "%~dp0"
.venv\Scripts\python.exe tg_bot.py run
pause
