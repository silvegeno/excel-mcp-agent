# Excel MCP Agent

Учебный проект курса УИИ «Разработка AI-агентов на Codex», занятие 9.

По заданию агент будет читать и изменять заявки сервисного центра в Excel через MCP-сервер. Изменения будут требовать подтверждения человека.

## Требования

Windows или Linux, Python 3.12 и установленный `uvx` (из пакета uv).

## Установка

```shell
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

В Linux используйте `python3.12 -m venv .venv` и `.venv/bin/python`.

## Подготовка данных

```shell
.venv/Scripts/python.exe tools/make_demo_xlsx.py
```

Для восстановления исходных данных добавьте `--force`. Закройте файл в Excel перед записью.

## Проверка MCP

```shell
.venv/Scripts/python.exe tools/smoke_mcp.py
```

Скрипт выводит сведения о сервере, 21 инструмент, лист «Заявки», используемый диапазон и три строки заявок.

## Запуск приложения

(появится на M1–M2)

## Интерфейс

(появится на M1–M2)

## Тесты

(появится на M1–M2)
