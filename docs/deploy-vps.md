# Деплой на портфолио-VPS (109.66.243.108)

Демо-стенд: `https://excel-mcp-agent.praktik-ai.ru`, доступ по токену шлюза demo-gate.
Репозиторий: https://github.com/silvegeno/excel-mcp-agent (ветка `master`).

## Что где лежит

| Что | Путь / значение |
| --- | --- |
| Каталог проекта | `/opt/my_projects/excel-mcp-agent` (ubuntu:ubuntu), код — tar-копия рабочего дерева |
| Книга-эталон | `/opt/my_projects/excel-mcp-agent/data/requests.xlsx` (лист «Заявки», A1:D4) |
| venv | `/opt/my_projects/excel-mcp-agent/.venv` (Python 3.12.3 + `uv` для `uvx`) |
| Серверный `.env` | `/opt/my_projects/excel-mcp-agent/.env`, 600; секреты — из `/opt/secrets/portfolio.env` |
| systemd | `excel-mcp-agent.service`, uvicorn на `127.0.0.1:8150`, `Restart=always` |
| Шлюз | запись `excel-mcp-agent` в `/opt/demo-gate/projects.json` (`POST ^/api/chat$` → `chats`, client 5/24 ч, owner без лимита) |
| Лендинг | `/opt/my_projects/excel-mcp-agent/landing` — `index.html`, `assets/landing/*`, `robots.txt`, `sitemap.xml`, `llms.txt`; блок `landing` в реестре |
| Caddy | `/etc/caddy/demos/excel-mcp-agent.caddy` — только через `gen_caddy.py --write` |
| Бэкап | добавлено в `FILE_TREES` в `/opt/backups/bin/portfolio_backup.py` |

## Отличия серверного `.env` от локального

```
LLM_PROXY=                                   # на VPS OpenRouter открыт напрямую
EXCEL_PATH=/opt/my_projects/excel-mcp-agent/data/requests.xlsx
MCP_PYTHON=/opt/my_projects/excel-mcp-agent/.venv/bin/uvx
DEMO_MODE=1
LLM_API_KEY=<из /opt/secrets/portfolio.env: OPENROUTER_API_KEY>
DEMO_GATE_SECRET=<из /opt/secrets/portfolio.env: EXCEL_MCP_AGENT_SECRET>
```

В `/opt/secrets/projects.conf` добавлены две строки-соответствия; значения — только
в `portfolio.env` (править там, потом `python3 /opt/secrets/render-env.py`).

## Что нужно знать про запуск

- MCP-сервер на Linux требует `HOME` и локаль в окружении дочернего процесса — они есть
  в `_ENV_ALLOWLIST` (`app/config.py`); systemd-юнит дополнительно задаёт `HOME=/home/ubuntu`,
  `LANG=C.UTF-8`, `PATH` с `.venv/bin`.
- `uvx` тянет `excel-mcp-server==2.5.4` в свой кэш при первом старте (`~/.cache/uv` у ubuntu);
  после `tools/smoke_mcp.py` сервер стартует мгновенно.
- `/health` (без `/api`) — маршрут для Caddy: он проксируется мимо шлюза. Интерфейс
  пользуется `/api/health`.
- Квота шлюза считает `POST /api/chat` (5 сообщений на ссылку тира `client`);
  `/api/chat/confirm` и чтение таблицы бесплатны, чтобы сценарий «добавить заявку» помещался в квоту.

## Лендинг на `/`, приложение на `/app`

`/` без cookie `demo_sid`/`praktik_trial` отдаёт статический лендинг из
`/opt/my_projects/excel-mcp-agent/landing` (описание проекта и форма «Запросить доступ»).
Приложение живёт на `/app` (оно же отвечает на `/`, когда cookie уже есть: так шлюз
возвращает с `?k=`). API и статика остаются на `/api/*` и `/static/*` — их проксирует
существующий handle с `forward_auth`.

- Форма лендинга шлёт `POST https://praktik-ai.ru/api/request` с `{project: "excel-mcp-agent", note}`;
  CORS уже разрешён — бот (`/opt/praktik/bot.py`) добавляет `host` каждого проекта из реестра
  в `ALLOWED_ORIGINS` при старте. Ответ — `{id, url}` с deep link в `@praktik_ai_portfolio_bot`.
- Приложение отвечает на `/app` и `/app/` (`app/main.py`, `Cache-Control: no-cache`), абсолютные
  `/static/*` и `/api/*` от адреса страницы не зависят.
- Лендинг в реестре:
  `"landing": {"type": "static", "root": "/opt/my_projects/excel-mcp-agent/landing", "pages": ["/"], "files": ["/robots.txt","/sitemap.xml","/llms.txt"], "assets": ["/assets/landing/*"]}`.
- Новый файл лендинга вне `/assets/landing/*` нужно добавить в `files`/`pages` и заново
  выполнить `sudo -n python3 /opt/demo-gate/gen_caddy.py --write` → `caddy validate` → `systemctl reload caddy`.
- Квота считается по `POST /api/chat` — форма заявки и чтение таблицы её не расходуют.

## Открытый доступ на время сдачи (2026-12-16 → 2026-12-18)

Чтобы показать работу без выдачи ссылок, в реестре у `excel-mcp-agent` выставлен
`"public": true` — `gen_caddy.py` для таких проектов (`public_block`) отдаёт лендинг на `/`
и проксирует приложение **без** `forward_auth` (квоты шлюза и токены не участвуют; на
приложение по-прежнему действует `DEMO_MODE=1` и `DEMO_MAX_MESSAGES=20` на сессию).
В лендинге на это время кнопка в шапке — «Открыть демо» → `/app`, в блоке «Доступ» плашка
`.open-note` с датой окончания.

Вернуть доступ по токенам: убрать `"public"` из записи `excel-mcp-agent` в
`/opt/demo-gate/projects.json` (бэкап перед правкой), затем
`sudo -n python3 /opt/demo-gate/gen_caddy.py --write` → `caddy validate` → `systemctl reload caddy`;
в `landing/index.html` убрать `.open-note` и вернуть в шапке кнопку «Запросить доступ» → `#access`;
проверка: анонимный `/app` → 401, `/` → 200 (лендинг).

## Эксплуатация

- Заявка с лендинга (`POST /api/request`) падала с 502, если у проекта в реестре нет тира `friend`:
  `bot.py:owner_keyboard()` звал `tier_label(project, "friend")` → `gate.tier_limits` бросает
  `SystemExit`, а `tier_label` ловил только `Exception` → поток обработчика умирал без ответа.
  Исправлено 2026-12-16 на VPS (бэкапы `bot.py.bak-20261216`, `gate.py.bak-20261216`): `load_projects`
  хранит список тиров из реестра, `owner_keyboard` рисует кнопки только по существующим тирам,
  `tier_label` ловит `SystemExit`. После правки `bot.py` — `systemctl restart praktik-bot`.
- 401-страница шлюза (`_deny` в `gate.py`) для проекта с `landing` в реестре показывает кнопку
  «Запросить доступ» на `<host>/#access` — иначе ссылка с лендинга на `/app` у анонима вела в тупик.
  После правки `gate.py` — `systemctl restart demo-gate`.

```bash
# логи и состояние
systemctl status excel-mcp-agent
journalctl -u excel-mcp-agent -n 50 --no-pager

# ссылки
python3 /opt/demo-gate/gate.py grant --project excel-mcp-agent --tier owner   # без лимита, 30 дн
python3 /opt/demo-gate/gate.py grant --project excel-mcp-agent --tier client  # 5 сообщений, 24 ч
python3 /opt/demo-gate/gate.py list --project excel-mcp-agent
python3 /opt/demo-gate/gate.py revoke <id>

# вернуть книгу к эталону (то же, что кнопка «Сбросить демо»)
cd /opt/my_projects/excel-mcp-agent && ./.venv/bin/python tools/make_demo_xlsx.py --force

# обновление кода: локально git push → на сервере
git clone --depth 1 https://github.com/silvegeno/excel-mcp-agent /tmp/ema-upd  # или tar по SSH
# затем rsync кода в /opt/my_projects/excel-mcp-agent и systemctl restart excel-mcp-agent
```

Демо-режим: `DEMO_MODE=1` включает кнопку «Сбросить демо» в шапке интерфейса и лимит
`DEMO_MAX_MESSAGES=20` на сессию (второй предохранитель после квоты шлюза).

## Приёмка лендинга и `/app` (2026-12-16)

- Анонимно: `/` → 200 (лендинг, `<title>Excel MCP Agent — …`), `/robots.txt`, `/sitemap.xml`,
  `/llms.txt`, `/assets/landing/*` → 200; `/app`, `/api/requests`, `/privacy/` → 401; `/health` → 200.
- Переполнения на 320–1180 px нет (замер в iframe), состояния формы проверены с подменой `fetch`
  (успех «Заявка принята, номер N» → кнопка «Открыть Telegram», 429, сеть → `@asen_nik`).
- С токеном `client` (`?k=` → cookie): `/app` → 200, `/static/app.js`, `/api/requests`,
  `/api/chat` → 200; после `revoke` — 401.
- CORS: `OPTIONS https://praktik-ai.ru/api/request` с Origin домена → 204 и
  `access-control-allow-origin: https://excel-mcp-agent.praktik-ai.ru`.
- Другие домены после `reload caddy`: neon-soul 200, kii-legislation 200, rss-ai 200, birzha 401 (как было).

## Приёмка по HTTPS (2026-12-16)

- DNS: `excel-mcp-agent.praktik-ai.ru` → `109.66.243.108` (A-запись added владельцем в панели hostkey).
- `curl https://excel-mcp-agent.praktik-ai.ru/health` → 200, `{"status":"ok","mcp_tools":21,"demo_mode":true}`.
- Без cookie: `/` и `/api/requests` → 401.
- По токену тира `client`: `?k=` → cookie `demo_sid` + `sid`; `POST /api/chat` «Добавь заявку от Анны
  Смирновой…» → pending, `confirm` → 4-я строка (ID 104) в книге; `/api/reset` → снова 3 строки;
  `gate.py usage` → `chats 1/5`; `revoke` → 401.
- Грабли деплоя: `gen_caddy.py --write` нужен `sudo` (файлы в `/etc/caddy/demos` принадлежат root),
  а без sudo падает `PermissionError`, который теряется, если вывод прогнан через `grep`;
  проверять `ls /etc/caddy/demos/excel-mcp-agent.caddy`.

## DNS

`praktik-ai.ru` живёт на NS `ns1.hostkey.ru` / `ns2.hostkey.ru`, wildcard-записи нет:
каждый поддомен — отдельная A-запись на `109.66.243.108`. Для демо нужна запись
`excel-mcp-agent` → `109.66.243.108`. Без неё Caddy не выпустит сертификат.

## Известные ограничения стенда

- Сессии, pending-подтверждения и журнал MCP-вызовов — в памяти процесса: `restart`
  обнуляет их, книга на диске остаётся.
- Один воркер uvicorn: состояние сессий не разделяется между процессами.
- Публичное демо пишет в книгу — любой посетитель с токеном может менять строки;
  вернуть исходное состояние — кнопка «Сбросить демо».
