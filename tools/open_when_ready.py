"""Открывает интерфейс в браузере, когда сервер на 127.0.0.1:8000 ответит на /api/health.

Запускается из run.cmd в фоне, чтобы браузер не открывал страницу раньше uvicorn.
Если сервер не поднялся за 40 секунд, браузер всё равно открывается — в окне run.cmd
в этот момент будет видно сообщение об ошибке.
"""
import sys
import time
import urllib.request
import webbrowser

URL = "http://127.0.0.1:8000/"
HEALTH = URL + "api/health"
WAIT_SECONDS = 40


def server_ready() -> bool:
    try:
        with urllib.request.urlopen(HEALTH, timeout=1) as response:
            return response.status == 200
    except Exception:
        return False


def main() -> int:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if server_ready():
            break
        time.sleep(0.3)
    webbrowser.open(URL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
