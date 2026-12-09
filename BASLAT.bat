@echo off
title NexaPin Dijital Magaza Sunucusu
cd /d "%~dp0"
if not exist ".venv" (
    echo [1/3] Sanal ortam olusturuluyor...
    python -m venv .venv
    echo [2/3] Kutuphaneler yukleniyor...
    .venv\Scripts\pip.exe install -r requirements.txt
)
echo [3/3] NexaPin baslatiliyor: http://127.0.0.1:8000
start http://127.0.0.1:8000
.venv\Scripts\python.exe main.py
pause
