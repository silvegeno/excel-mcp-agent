import asyncio
import shutil
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import HEADERS, SEED_ROWS, SHEET_NAME, load_settings
from app.guards import ALLOWED_TOOLS, range_bounds, tools_for_llm, validate_write
from app.main import create_app
from app.mcp_client import CallResult, MCPClient


@pytest.fixture
def tmp_excel(tmp_path):
    path = tmp_path / "requests.xlsx"
    shutil.copy(load_settings().excel_path, path)
    return path


@pytest.fixture
def settings(tmp_excel):
    return replace(load_settings(), excel_path=tmp_excel, demo_mode=True)


@pytest.mark.parametrize("change", [
    {"path": "elsewhere.xlsx"}, {"sheet": "другой"}, {"at": "A1"},
    {"at": "E2"}, {"at": "A1001"}, {"rows": [["  =1+1"]]},
    {"links": ["https://example.com"]}, {"unexpected": 1},
    {"at": "D2", "rows": [[1, 2]]}, {"at": "A1000", "rows": [[1], [2]]},
    {"rows": [[{"x": 1}]]},
])
def test_write_rejected(tmp_excel, change):
    args = {"path": str(tmp_excel), "sheet": SHEET_NAME, "at": "A2", "rows": [[1]]}
    args.update(change)
    assert validate_write("write_range", args, tmp_excel)


def test_guards_allowed_and_clear(tmp_excel):
    common = {"path": str(tmp_excel), "sheet": SHEET_NAME}
    assert validate_write("write_range", {**common, "at": "B3", "rows": [["x", 2, None]]}, tmp_excel) is None
    assert validate_write("clear_range", {**common, "range": "A2:D1000"}, tmp_excel) is None
    assert validate_write("clear_range", {**common, "range": "D2", "clear": "contents"}, tmp_excel) is None
    for args in ({"range": "A1:D2"}, {"range": "A2:E4"}, {"range": "A2:D4", "clear": "formats"}, {"range": "A2", "extra": 1}):
        assert validate_write("clear_range", {**common, **args}, tmp_excel)
    assert range_bounds("B2:D4") == (2, 2, 4, 4)
    with pytest.raises(ValueError):
        range_bounds("D4:A2")


@pytest.mark.asyncio
async def test_real_mcp(settings):
    mcp = MCPClient(settings)
    await mcp.start()
    try:
        await mcp.start()
        assert len(mcp.list_tool_names()) == 21
        assert {t["function"]["name"] for t in tools_for_llm(mcp.tools)} == set(ALLOWED_TOOLS)
        book = await mcp.call("describe_workbook", {"path": str(settings.excel_path)})
        assert book.ok and book.structured["sheets"][0]["name"] == SHEET_NAME
        result = await mcp.call_text("read_range", {"path": str(settings.excel_path), "sheet": SHEET_NAME, "range": "A1:D4"})
        assert result.ok and result.structured["values"] == [HEADERS, *SEED_ROWS]
        bad = await mcp.call("read_range", {"path": str(settings.excel_path), "sheet": "absent", "range": "A1"})
        assert not bad.ok and bad.error
        assert (await mcp.call("describe_workbook", {"path": str(settings.excel_path)})).ok
    finally:
        await mcp.stop()


def test_http_and_reset(settings):
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/api/requests")
        assert response.status_code == 200 and response.json()["source"] == "mcp"
        assert len(response.json()["rows"]) == 3 and client.cookies.get("sid")
        assert len(client.get("/api/log").json()["items"]) == 1
        with TestClient(create_app(settings)) as other:
            assert other.get("/api/log").json()["items"] == []
        common = {"path": str(settings.excel_path), "sheet": SHEET_NAME}
        async def corrupt():
            return await app.state.mcp.call("write_range", {**common, "at": "A4", "rows": [[103, "x", "x", "x"], [104, "x", "x", "x"]]})
        assert client.portal.call(corrupt).ok
        result = client.post("/api/reset")
        assert result.status_code == 200, result.text
        assert len(result.json()["rows"]) == 3
        async def inspect():
            return (await app.state.mcp.call("read_range", {**common, "range": "A1:D5"}), await app.state.mcp.call("describe_workbook", {"path": str(settings.excel_path)}))
        data, book = client.portal.call(inspect)
        assert data.structured["values"][:4] == [HEADERS, *SEED_ROWS]
        assert all(all(v is None for v in row) for row in data.structured["values"][4:])
        assert book.structured["sheets"][0]["used_range"] == "A1:D4"
        assert [x["tool"] for x in client.get("/api/log").json()["items"][:3]] == ["read_range", "write_range", "clear_range"]
        client.cookies.clear()
        assert client.get("/api/log").json()["items"] == []
        assert client.post("/api/chat").status_code == 501


def test_disabled_reset_and_unavailable(settings, monkeypatch):
    app = create_app(replace(settings, demo_mode=False))
    with TestClient(app) as client:
        assert client.post("/api/reset").status_code == 404
        async def failed(*args):
            return CallResult(False, "", None, "остановлен", 0)
        monkeypatch.setattr(app.state.mcp, "call", failed)
        response = client.get("/api/requests")
        assert response.status_code == 503 and response.json()["error"] == "mcp_unavailable"
