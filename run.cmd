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

echo [INFO] Starting server at http://127.0.0.1:8000/  (Ctrl+C to stop)
start "" http://127.0.0.1:8000/
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
