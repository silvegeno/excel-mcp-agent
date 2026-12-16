# excel-mcp-agent

Учебный проект (курс УИИ «Разработка AI-агентов на Codex», занятие 9, ДЗ Pro):
AI-агент, который читает и меняет `requests.xlsx` (заявки сервисного центра) через
MCP-сервер `excel-mcp-server` (haris-musa/excel-mcp-server, v2.5.4, stdio, openpyxl).

## Статус

- 2026-12-16: написано ТЗ (`docs/ТЗ.md`), отправлено Codex на рецензию. Код не начат.

## Стек (план)

- Python 3.12 + venv, FastAPI + uvicorn, `mcp` SDK (stdio), httpx (LLM через OpenAI-совместимый API).
- Фронт: статика без сборки (index.html + app.js + styles.css), светлая тема, русский язык.
- MCP: `uvx --from excel-mcp-server==2.5.4 excel-mcp-server stdio --allow-dir data --tools workbooks,sheets,data`.

## Ключевые решения

- Все операции с таблицей — только через MCP (openpyxl/pandas в коде приложения запрещены).
- Запись в файл только после подтверждения человеком: бэкенд перехватывает изменяющий
  инструмент, отдаёт `pending_confirmation`, ждёт `/api/chat/confirm`.
- Журнал MCP-вызовов (имя инструмента, аргументы, результат) — обязателен по заданию, в памяти.
- Локальная разработка на Windows (git-bash), деплой — на портфолио-VPS (109.66.243.108),
  слаг `excel-mcp-agent` → excel-mcp-agent.praktik-ai.ru.

## Запуск

Заполняется по мере появления кода (M0–M4 в `docs/ТЗ.md`, п.12).

## Документы

- `docs/ТЗ.md` — техническое задание и этапы.
- `docs/ДЗ-исходное.md` — текст домашнего задания.
- `docs/review-codex.md` — рецензия Codex на ТЗ.
- `docs/mN.md` + `docs/prompt-mN.txt` — брифы этапов для Codex.
