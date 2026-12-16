@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Виртуальное окружение не найдено. Сначала: py -3.12 -m venv .venv и pip install -r requirements.txt
  pause
  exit /b 1
)
if not exist ".env" (
  echo Нет файла .env. Скопируйте .env.example в .env и впишите LLM_API_KEY.
  pause
  exit /b 1
)
if not exist "data\requests.xlsx" ".venv\Scripts\python.exe" tools\make_demo_xlsx.py
start "" http://127.0.0.1:8000/
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
