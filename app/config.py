"""Настройки проекта и параметры локального MCP-сервера."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SHEET_NAME = "Заявки"
HEADERS = ["ID", "Клиент", "Проблема", "Статус"]
SEED_ROWS = [
    [101, "Иван Петров", "Ноутбук не включается", "Новый"],
    [102, "Мария Соколова", "Принтер не печатает", "В работе"],
    [103, "Олег Иванов", "Мерцает монитор", "Готово"],
]
STATUSES = ["Новый", "В работе", "Готово"]
MCP_SERVER_VERSION = "2.5.4"
MCP_TOOLS_AREAS = "workbooks,sheets,data"
_ENV_ALLOWLIST = (
    "PATH", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
    "COMSPEC", "PATHEXT", "LOCALAPPDATA", "APPDATA", "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE", "UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR", "UV",
    # Linux/VPS: uv и python без HOME не стартуют, локаль нужна для UTF-8 имён листов
    "HOME", "LANG", "LC_ALL", "XDG_CACHE_HOME", "XDG_DATA_HOME", "SSL_CERT_FILE",
)


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_api_key: str = field(repr=False)
    llm_model: str
    llm_proxy: str
    llm_timeout: float
    excel_path: Path
    mcp_python: str
    max_steps: int
    demo_mode: bool
    demo_max_messages: int
    demo_gate_secret: str
    llm_max_tokens: int = 700


def load_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / ".env")
    raw_path = os.getenv("EXCEL_PATH", "").strip()
    path = Path(raw_path).expanduser() if raw_path else PROJECT_ROOT / "data" / "requests.xlsx"
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return Settings(
        llm_base_url=os.getenv("LLM_BASE_URL", ""), llm_api_key=os.getenv("LLM_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", ""), llm_proxy=os.getenv("LLM_PROXY", ""),
        llm_timeout=float(os.getenv("LLM_TIMEOUT", "60")), excel_path=path.resolve(),
        mcp_python=os.getenv("MCP_PYTHON", "uvx") or "uvx",
        max_steps=int(os.getenv("MAX_STEPS", "8")),
        demo_mode=os.getenv("DEMO_MODE", "0").strip().lower() in {"1", "true", "yes", "on"},
        demo_max_messages=int(os.getenv("DEMO_MAX_MESSAGES", "20")),
        demo_gate_secret=os.getenv("DEMO_GATE_SECRET", ""),
        llm_max_tokens=int(os.getenv("LLM_MAX_TOKENS", "700")),
    )


def build_mcp_argv(excel_path: Path) -> list[str]:
    return [load_settings().mcp_python, "--from", f"excel-mcp-server=={MCP_SERVER_VERSION}",
            "excel-mcp-server", "stdio", "--allow-dir", str(Path(excel_path).resolve().parent),
            "--tools", MCP_TOOLS_AREAS, "--log-level", "WARNING"]


def build_mcp_env() -> dict[str, str]:
    return {key: os.environ[key] for key in _ENV_ALLOWLIST if key in os.environ}
