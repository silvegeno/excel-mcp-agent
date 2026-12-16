"""Проверяет, свободен ли порт 8000. Код возврата 0 — свободен, 1 — занят."""
import socket
import sys


def port_busy(host: str = "127.0.0.1", port: int = 8000) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


if __name__ == "__main__":
    sys.exit(1 if port_busy() else 0)
