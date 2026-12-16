"""Проверки, нужные для деплоя за demo-gate: /health мимо /api и Linux-переменные для MCP."""
import shutil
from dataclasses import replace

from fastapi.testclient import TestClient

from app.config import build_mcp_env, load_settings
from app.main import create_app


def _settings(tmp_path):
    path = tmp_path / "requests.xlsx"
    shutil.copy(load_settings().excel_path, path)
    return replace(load_settings(), excel_path=path, demo_mode=True)


def test_health_route_for_caddy(tmp_path):
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok" and body["demo_mode"] is True
        assert client.get("/api/health").json() == body


def test_app_routes_serve_interface(tmp_path):
    """За demo-gate приложение открывается на /app, лендинг занимает /."""
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        for path in ("/", "/app", "/app/"):
            response = client.get(path)
            assert response.status_code == 200
            assert "Заявки сервисного центра" in response.text
            assert response.headers["cache-control"] == "no-cache"


def test_mcp_env_passes_repo_home_and_locale(monkeypatch):
    monkeypatch.setenv("HOME", "/home/ubuntu")
    monkeypatch.setenv("LANG", "C.UTF-8")
    monkeypatch.setenv("LLM_API_KEY", "секрет-не-должен-попасть")
    env = build_mcp_env()
    assert env["HOME"] == "/home/ubuntu"
    assert env["LANG"] == "C.UTF-8"
    assert "LLM_API_KEY" not in env
