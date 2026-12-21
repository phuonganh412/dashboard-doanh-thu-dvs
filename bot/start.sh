#!/usr/bin/env bash
# Chạy bot liên tục (15 phút một lượt). Giữ Mac không ngủ trong lúc chạy. Dừng: Ctrl+C.
cd "$(dirname "$0")"
exec caffeinate -i .venv/bin/python tg_bot.py run



