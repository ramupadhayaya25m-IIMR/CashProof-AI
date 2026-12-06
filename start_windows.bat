@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt
if errorlevel 1 (
  pause
  exit /b 1
)
echo Once the server starts, open http://127.0.0.1:8000 in Chrome or Edge.
python server.py
pause
