import ast
from pathlib import Path

from app.config import (MCP_SERVER_VERSION, MCP_TOOLS_AREAS, PROJECT_ROOT, SEED_ROWS,
                        STATUSES, build_mcp_argv, build_mcp_env, load_settings)


def test_argv():
    path = PROJECT_ROOT / "data" / "requests.xlsx"
    assert build_mcp_argv(path) == [load_settings().mcp_python, "--from",
        f"excel-mcp-server=={MCP_SERVER_VERSION}", "excel-mcp-server", "stdio",
        "--allow-dir", str(path.parent.resolve()), "--tools", MCP_TOOLS_AREAS,
        "--log-level", "WARNING"]
    assert Path(build_mcp_argv(path)[6]).is_absolute()


def test_env_filters_secrets(monkeypatch):
    for name in ("LLM_API_KEY", "EXCEL_FILES_PATH", "OTHER_TOKEN", "OTHER_KEY"):
        monkeypatch.setenv(name, "secret")
    env = build_mcp_env()
    assert not any(key in env for key in ("LLM_API_KEY", "EXCEL_FILES_PATH", "OTHER_TOKEN", "OTHER_KEY"))
    assert not any(key.endswith(("_KEY", "_TOKEN")) for key in env)


def test_no_spreadsheet_imports():
    files = list((PROJECT_ROOT / "app").rglob("*.py")) + list((PROJECT_ROOT / "tests").rglob("*.py"))
    files.append(PROJECT_ROOT / "tools" / "smoke_mcp.py")
    forbidden = {"openpyxl", "pandas"}
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] not in forbidden for alias in node.names), path
            elif isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] not in forbidden, path
            elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
                if isinstance(node.func, ast.Attribute) and node.func.attr == "import_module":
                    assert str(node.args[0].value).split(".")[0] not in forbidden, path
                if isinstance(node.func, ast.Name) and node.func.id == "__import__":
                    assert str(node.args[0].value).split(".")[0] not in forbidden, path


def test_seed_rows():
    assert len(SEED_ROWS) == 3
    assert [row[0] for row in SEED_ROWS] == [101, 102, 103]
    assert all(row[3] in STATUSES for row in SEED_ROWS)
