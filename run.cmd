@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] .venv not found. Run: py -3.12 -m venv .venv ^&^& .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)
if not exist ".env" (
  echo [ERROR] .env not found. Copy .env.example to .env and set LLM_API_KEY.
  pause
  exit /b 1
)
if not exist "data\requests.xlsx" (
  echo [INFO] data\requests.xlsx not found, creating demo workbook...
  ".venv\Scripts\python.exe" tools\make_demo_xlsx.py
)

".venv\Scripts\python.exe" tools\port_check.py
if not errorlevel 1 goto start

echo [INFO] Port 8000 is already in use: the server is probably running.
echo [INFO] Opening http://127.0.0.1:8000/ in the browser. Close the other run.cmd window to restart.
start "" http://127.0.0.1:8000/
pause
exit /b 0

:start
echo [INFO] Starting server at http://127.0.0.1:8000/  (Ctrl+C to stop)
echo [INFO] The browser will open when the server is ready.
start "" /b ".venv\Scripts\python.exe" tools\open_when_ready.py
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
