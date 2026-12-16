# excel-mcp-agent

Учебный проект (курс УИИ «Разработка AI-агентов на Codex», занятие 9, ДЗ Pro):
AI-агент, который читает и меняет `requests.xlsx` (заявки сервисного центра) через
MCP-сервер `excel-mcp-server` (haris-musa/excel-mcp-server, v2.5.4, stdio, openpyxl).

## Статус

- 2026-12-16: M0–M3 готовы и приняты (каркас, бэкенд, агент, интерфейс, документация).
  39 тестов + 1 живой (RUN_LLM_TESTS=1); живой прогон 5 сценариев — `tools/live_scenarios.py`
  (вывод в `docs/live-прогон.txt`), скриншоты — `docs/screens/`.
- 2026-12-16: M4 — демо на портфолио-VPS: `https://excel-mcp-agent.praktik-ai.ru` за шлюзом
  demo-gate (client 5 сообщений/24 ч, owner без лимита); сервер `/opt/my_projects/excel-mcp-agent`,
  systemd-юнит `excel-mcp-agent` на 127.0.0.1:8150, реестр шлюза, бэкап; приёмка по HTTPS пройдена.
  Детали и команды — `docs/deploy-vps.md`. Репозиторий: https://github.com/silvegeno/excel-mcp-agent.

## Стек

- Python 3.12 + `.venv`; FastAPI + uvicorn, `mcp` SDK 2.3 (stdio), httpx[socks] (LLM через
  OpenAI-совместимый Chat Completions), python-dotenv, itsdangerous, pytest/pytest-asyncio.
- Фронт: статика без сборки (`static/index.html`, `app.js`, `styles.css`), светлая тема.
- MCP: `uvx --from excel-mcp-server==2.5.4 excel-mcp-server stdio --allow-dir data --tools
  workbooks,sheets,data` (в этой конфигурации 21 инструмент, модели отдаются 7).

## Ключевые решения

- Все операции с таблицей — только через MCP; `openpyxl`/`pandas` в `app/`, `static/`, `tests/`
  запрещены (AST-тест), исключение — `tools/make_demo_xlsx.py` (фикстура).
- Запись только после подтверждения человеком: бэкенд перехватывает `write_range`/`clear_range`,
  строит предпросмотр «было → стало», держит pending 5 минут; при confirm перечитывает
  ячейки и сверяет со снимком (`base_values`), при расхождении запись отменяется.
- Модели отдаются только 7 разрешённых инструментов (`app/guards.py`), аргументы записи
  валидируются: путь == EXCEL_PATH, лист «Заявки», диапазон A–D, строка 1 запрещена, формулы
  запрещены.
- LLM ходит через `LLM_PROXY` (локально `socks5h://127.0.0.1:10808`): прямой TLS до
  openrouter.ai с домашней сети рвётся (exit 35). Ключ — только в `.env`, в repr Settings скрыт.
- В промпте: путь к книге, запрет markdown, «вызывай write_range сразу, подтверждение
  показывает интерфейс».
- `pytest.ini`: `basetemp` внутри проекта (`.pytest-tmp/`) — системный TEMP на машине
  недоступен для Windows-python.
- `run.cmd` — только ASCII (латиница) и CRLF: cmd.exe читает .cmd в OEM-кодировке, кириллица
  и LF внутри скобочных блоков ломают разбор (`'ное' is not recognized ...`).

## Запуск

```
./.venv/Scripts/python.exe tools/make_demo_xlsx.py --force   # книга-эталон
./.venv/Scripts/python.exe tools/smoke_mcp.py                 # проверка MCP
./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000
```
или двойной клик по `run.cmd`. Тесты: `./.venv/Scripts/python.exe -m pytest -q`;
живой LLM-тест: `RUN_LLM_TESTS=1 ... -q -k live`; сценарии: `tools/live_scenarios.py`.

## Документы

- `docs/ТЗ.md` — техническое задание и этапы; `docs/ДЗ-исходное.md` — текст задания.
- `docs/review-codex.md` — рецензия Codex на ТЗ; `docs/mN.md` + `docs/prompt-mN.txt` — брифы этапов.
- `docs/описание-проекта.md` — текст для сдачи; `docs/live-прогон.txt`, `docs/screens/` — доказательства.
- `README.md` — установка, настройки, сценарии, структура.
