"""Регрессия по следам живого прогона: used range целиком, путь в промпте, подстановка path."""
import shutil
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.agent import Agent
from app.config import SEED_ROWS, SHEET_NAME, load_settings
from app.llm import LLMError
from app.main import create_app
from app.mcp_log import MCPLog
from app.prompts import build_system_prompt
from tests.fake_llm import FakeLLM


@pytest.fixture
def tmp_excel(tmp_path):
    path = tmp_path / "requests.xlsx"
    shutil.copy(load_settings().excel_path, path)
    return path


@pytest.fixture
def settings(tmp_excel):
    return replace(load_settings(), excel_path=tmp_excel, demo_mode=False)


def test_requests_returns_rows_below_a4(settings):
    """Новая заявка пишется в строку 5 — /api/requests обязан её показывать."""
    app = create_app(settings)
    with TestClient(app) as client:
        assert len(client.get("/api/requests").json()["rows"]) == 3

        async def append():
            return await app.state.mcp.call(
                "write_range",
                {"path": str(settings.excel_path), "sheet": SHEET_NAME, "at": "A5",
                 "rows": [[104, "Анна Смирнова", "Ноутбук сильно тормозит", "Новый"]]},
            )

        assert client.portal.call(append).ok
        rows = client.get("/api/requests").json()["rows"]
        assert [r["ID"] for r in rows] == [101, 102, 103, 104]
        assert rows[-1]["Клиент"] == "Анна Смирнова"


def test_system_prompt_has_excel_path(tmp_excel):
    prompt = build_system_prompt(tmp_excel)
    assert str(tmp_excel) in prompt
    assert "write_range" in prompt


@pytest.mark.asyncio
async def test_missing_path_is_filled(settings):
    """Модель может не передать path — агент подставляет путь к книге сам."""
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        llm = FakeLLM([
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "c1", "type": "function",
                "function": {"name": "read_range",
                             "arguments": '{"sheet": "Заявки", "range": "A1:D4"}'},
            }]},
            {"role": "assistant", "content": "Три заявки в файле.", "tool_calls": None},
        ])
        agent = Agent(app.state.mcp, MCPLog(), settings, llm)
        session = {"messages": [], "pending": None, "steps": 0, "messages_count": 0}
        result = await agent.chat("s1", session, "Покажи заявки")
        assert result["reply"] == "Три заявки в файле."
        assert result["tool_calls"][0]["ok"] and result["tool_calls"][0]["tool"] == "read_range"
        tool_msg = [m for m in session["messages"] if m["role"] == "tool"][0]
        assert "Иван Петров" in tool_msg["content"]
        assert str(settings.excel_path) in llm.received[0][0][0]["content"]


@pytest.mark.asyncio
async def test_llm_error_does_not_break_session(settings):
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        llm = FakeLLM([LLMError("нет связи")])
        agent = Agent(app.state.mcp, MCPLog(), settings, llm)
        session = {"messages": [], "pending": None, "steps": 0, "messages_count": 0}
        with pytest.raises(LLMError):
            await agent.chat("s1", session, "Покажи заявки")
        assert session["pending"] is None
        # в файле ничего не поменялось
        res = await app.state.mcp.call(
            "read_range", {"path": str(settings.excel_path), "sheet": SHEET_NAME, "range": "A1:D4"})
        assert res.structured["values"][1:] == SEED_ROWS
