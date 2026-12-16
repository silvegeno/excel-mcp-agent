# M1a — бэкенд без агента: MCP-клиент, гуарды, журнал, HTTP

Часть этапа M1 из `docs/ТЗ.md`. Агент и LLM-цикл — следующий бриф (M1b), фронтенд — M2.
Никаких `openpyxl`/`pandas` в `app/` и `tests/` (только `tools/make_demo_xlsx.py`).

Окружение: `.venv` (Python 3.12, fastapi, uvicorn, mcp 2.3.0, httpx[socks], python-dotenv,
itsdangerous, pytest, pytest-asyncio) уже стоит. **pip не запускать, сеть не нужна.**
Запуск: `./.venv/Scripts/python.exe ...` (git-bash).

## Факты о MCP-сервере (сверено приёмкой, не перепроверяй)

`uvx --from excel-mcp-server==2.5.4 excel-mcp-server stdio --allow-dir <data> --tools workbooks,sheets,data`
→ 21 инструмент: `create_workbook, describe_workbook, set_workbook_settings, list_workbooks,
export_workbook, import_workbook, describe_sheet, create_sheet, rename_sheet, copy_sheet,
delete_sheet, insert_rows_or_columns, delete_rows_or_columns, read_range, write_range,
clear_range, copy_range, sort_range, transform_range, find_cells, replace_cells`.

Схемы аргументов (snake_case, параметр `path` — абсолютный путь к книге):

- `read_range(path, sheet, range?="A1:D20"-стиль, mode?='values', max_cells?)`
- `write_range(path, sheet, at="A2", rows=[[...], ...], links?)` — `at` это верхняя левая ячейка
- `clear_range(path, sheet, range, clear?="contents")`
- `find_cells(path, query, sheet?, exact?, case_sensitive?, mode?, max_results?)`
- `describe_workbook(path)`, `describe_sheet(path, sheet)`

`mcp` 2.3.0: `from mcp import ClientSession, StdioServerParameters`,
`from mcp.client.stdio import stdio_client`; `await session.initialize()`, `session.list_tools()`,
`session.call_tool(name, arguments)` → результат с `res.is_error`, `res.content` (список
элементов с `.text`), `res.structured_content` (или `None`). Пример разбора — в
`tools/smoke_mcp.py`, переиспользуй его логику (лучше вынести в `app/mcp_client.py`).

## 1. `app/mcp_client.py`

Класс `MCPClient` (один на приложение):

- `async def start()` / `async def stop()` — поднимает/закрывает stdio-сессию
  (`stdio_client(StdioServerParameters(command=..., args=..., env=build_mcp_env()))`,
  `ClientSession`), хранит `list[ToolMCP]` (имя, описание, inputSchema).
  Повторный `start()` при живом соединении — no-op.
- `async def call(self, tool: str, arguments: dict) -> CallResult`; `CallResult` — датакласс:
  `ok: bool`, `text: str` (человекочитаемый текст/JSON из `content`), `structured: Any|None`,
  `error: str|None`, `duration_ms: int`.
  - внутри держит `asyncio.Lock` (вызовы строго последовательны), таймаут 30 с
    (`asyncio.wait_for`) — по таймауту `ok=False, error="таймаут MCP"`;
  - `res.is_error == True` → `ok=False`, текст ошибки из `content` в `error`;
  - исключение транспорта → `ok=False, error` с текстом; соединение при этом помечается
    битым, следующий вызов перезапускает сессию (один повторный `start()`), но **сам вызов
    автоматически не повторяется** (запись могла пройти — ТЗ п.4);
  - никогда не роняет вызывающего: все ошибки возвращаются в `CallResult`.
- `async def call_text(self, tool, arguments) -> CallResult` — то же, но если сервер вернул
  JSON в `content`, `text` = исходная строка, а `structured` = разобранный объект.
- `list_tool_names() -> list[str]`.

## 2. `app/guards.py`

- `READ_TOOLS = ("describe_workbook", "describe_sheet", "read_range", "find_cells", "list_workbooks")`
- `WRITE_TOOLS = ("write_range", "clear_range")`
- `ALLOWED_TOOLS = READ_TOOLS + WRITE_TOOLS`
- `def tools_for_llm(mcp_tools) -> list[dict]` — OpenAI-формат: `{"type": "function",
  "function": {"name", "description", "parameters": inputSchema}}`; в список попадают только
  инструменты из `ALLOWED_TOOLS` (остальные 14 серверу можно даже не показывать — фильтр тут).
- `def validate_write(tool: str, args: dict, excel_path: Path) -> str | None` — возвращает
  текст ошибки или `None`, если аргументы допустимы:
  - `tool` из `WRITE_TOOLS`; `args` — dict;
  - `path` обязателен и разрешается (`Path(args["path"]).resolve()`) ровно в `excel_path.resolve()`;
  - `sheet == "Заявки"`;
  - `write_range`: `at` — ячейка вида `A1`…`D1000`, строка ≥ 2, столбец A–D; `rows` —
    непустой список списков; блок `at + rows` не выходит за столбец D и строку 1000; значения
    только `str | int | float | bool | None`; строка, начинающаяся с `=` (после `lstrip`)
    запрещена; `links` не передаются (или пустые);
  - `clear_range`: `range` вида `A2:D1000` (или одиночная ячейка) в пределах A–D, строки
    2..1000 (строка 1 запрещена); `clear` только `"contents"` (или отсутствует);
  - прочие ключи в `args` не допускаются, если не перечислены в схеме инструмента.
- `def range_bounds(range_str: str) -> tuple[int,int,int,int]` (row1, col1, row2, col2) —
  вспомогательная, нужна `preview` и сбросу.

## 3. `app/mcp_log.py`

`MCPLog` — в памяти, deque(maxlen=200). Метод `record(session_id, call: CallResult, tool,
args) -> dict` (запись: `ts` ISO-время, `session_id`, `tool`, `args`, `ok`, `duration_ms`,
`result_summary` ≤ 300 символов, `result_full` ≤ 4000, `error`) и `list(session_id, limit)`
(только своя сессия, новые сверху). `summary` можно придумать короткий и осмысленный
(например, для `read_range` — «A1:D4: 4 строки»), `result_full` — сырой текст.

## 4. `app/main.py`

`def create_app(settings=None) -> FastAPI` (фабрика, чтобы тесты подменяли настройки);
`app = create_app()` в модуле.

- `lifespan`: `MCPClient().start()` на старте, `stop()` на выходе; объекты лежат в
  `app.state.mcp`, `app.state.log`, `app.state.sessions`, `app.state.settings`.
- Сессия пользователя: подписанная cookie `sid` (`itsdangerous.URLSafeSerializer`, секрет —
  `settings.demo_gate_secret or "dev-secret"`), без неё — выдаём новую. `session_id` — то,
  что в cookie. `Sessions` — dict в памяти: `{history: [], pending: None, steps: 0,
  messages_count: 0}`.
- `GET /` → `static/index.html` (в M1 это заглушка «интерфейс будет на M2»); `/static/*` —
  `StaticFiles(directory=PROJECT_ROOT/"static")`.
- `GET /api/requests` → через MCP `read_range(path, sheet="Заявки", range="A1:D4")` →
  `{"rows": [{"ID":..,"Клиент":..,"Проблема":..,"Статус":..}, ...], "source": "mcp",
  "read_at": iso}`. Ошибка MCP → 503 `{"error":"mcp_unavailable","detail": ...}`.
- `GET /api/log?limit=50` → `{"items": [...]}` только своей сессии (limit 1..200).
- `POST /api/reset` → если `DEMO_MODE` выключен — 404; иначе под блокировкой MCP-клиента:
  `clear_range(path, sheet="Заявки", range="A2:D1000", clear="contents")`, затем
  `write_range(path, sheet="Заявки", at="A2", rows=SEED_ROWS)`, затем контрольное
  `read_range("A1:D4")` и сверка со `SEED_ROWS`; ответ `{"ok": true, "rows": ...}` или 503.
  Каждый вызов — через `mcp.call()` и в журнал сессии с тем же session_id.
- `GET /api/health` → `{"status":"ok","mcp_tools": N}`.
- `/api/chat` и `/api/chat/confirm` в M1a: заглушки `501 {"error":"not_implemented"}` (их
  делает M1b).

## 5. Тесты (`tests/test_m1a_*.py`)

Помни: сеть не нужна, MCP-сервер поднимается по-настоящему (он локальный, кэш uv).
Для тестов использовать копию `data/requests.xlsx` во временном каталоге (фикстура
`tmp_excel` через `tmp_path` + `shutil.copy`, `settings.excel_path` на неё).

- гуарды: `validate_write` — все запреты (чужой путь, другой лист, `at="A1"`, столбец E,
  строка 1001, строка с `=`, `links`, `clear="formats"`, лишний ключ) и два-три проходных варианта;
  `tools_for_llm` — только 7 разрешённых имён из 21;
- `read_range`/`describe_workbook` через реальный MCP: значения совпадают с `SEED_ROWS`;
- `/api/requests` возвращает `source == "mcp"` и 3 строки; cookie `sid` ставится;
- `/api/log` не показывает записи чужой сессии;
- `/api/reset`: подпортить файл (через MCP `write_range` — добавить 4-ю строку 104, поменять
  статус), вызвать reset, проверить чтением через MCP, что в книге ровно `SEED_ROWS` и
  used range == A1:D4 (ниже пусто); при `DEMO_MODE=0` — 404;
- ошибка MCP (например, `read_range` с несуществующим листом через `mcp.call` возвращает
  `ok=False`) не роняет процесс; `GET /api/requests` при остановленном MCP-клиенте → 503
  (проверить через `monkeypatch`/подмену `app.state.mcp`);
- в `app/` нет импортов `openpyxl`/`pandas` (AST-проверка — уже есть в M0, оставь).

HTTP-тесты — через `fastapi.testclient.TestClient(app)` с `with TestClient(app) as client:`
(так отрабатывает lifespan).

## Приёмка

```
./.venv/Scripts/python.exe -m pytest tests -q
./.venv/Scripts/python.exe tools/smoke_mcp.py
./.venv/Scripts/python.exe -c "from app.main import app; print(app.title)"
grep -rnF '????' app tests README.md
./.venv/Scripts/python.exe -m pytest tests -q -k "no_openpyxl or openpyxl"
```
(последняя строка — если такой тест называется иначе, просто упомяни в отчёте как
проверяется запрет openpyxl).

## Не делать

- Не писать агента, LLM-клиент, `/api/chat` — это M1b. Не писать фронтенд.
- Не менять `docs/ТЗ.md`, `app/config.py` (если там чего-то не хватает — напиши в отчёте,
  но константы и `build_mcp_argv/env` не ломай).
- Не запускать pip, не ходить в сеть, не коммитить, не создавать `.env`.
- Не останавливаться на промежуточном отчёте: всё доделать, прогнать приёмку, потом отчёт.

## Отчёт

Список файлов, сколько тестов и результат, вывод `smoke_mcp.py` (кратко), что осталось спорным.
