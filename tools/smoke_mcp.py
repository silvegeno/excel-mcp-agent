"""Проверка чтения учебной книги через настоящий MCP-сервер."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from app.config import SHEET_NAME, build_mcp_argv, build_mcp_env, load_settings


def result_data(result, name):
    texts = [item.text for item in result.content if getattr(item, "type", None) == "text"]
    if result.is_error:
        raise RuntimeError(f"{name}: {'; '.join(texts) or 'ошибка MCP'}")
    if result.structured_content is not None:
        return result.structured_content
    if not texts:
        raise RuntimeError(f"{name}: сервер вернул пустой результат")
    try:
        return json.loads(texts[0])
    except json.JSONDecodeError:
        return "\n".join(texts)


async def run():
    path = load_settings().excel_path
    argv = build_mcp_argv(path)
    params = StdioServerParameters(command=argv[0], args=argv[1:], env=build_mcp_env())
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            info = await session.initialize()
            tools = (await session.list_tools()).tools
            print(f"Сервер: {info.server_info.name} {info.server_info.version}")
            print(f"Инструменты ({len(tools)}): {', '.join(tool.name for tool in tools)}")
            schemas = {tool.name: tool.input_schema for tool in tools}
            for name in ("describe_workbook", "read_range"):
                if name not in schemas:
                    raise RuntimeError(f"Инструмент {name} не найден")
            book_args = {"path": str(path)}
            properties = schemas["read_range"].get("properties", {})
            range_key = next((key for key in ("range", "cell_range") if key in properties), None)
            if not range_key:
                raise RuntimeError("Неизвестная схема аргументов read_range")
            read_args = {"path": str(path), range_key: "A1:D4" if "sheet" in properties else f"{SHEET_NAME}!A1:D4"}
            if "sheet" in properties:
                read_args["sheet"] = SHEET_NAME
            book = result_data(await session.call_tool("describe_workbook", book_args), "describe_workbook")
            rows = result_data(await session.call_tool("read_range", read_args), "read_range")
            print("Книга (листы и диапазоны):", json.dumps(book, ensure_ascii=False))
            print("Данные A1:D4:", json.dumps(rows, ensure_ascii=False))


def main():
    try:
        asyncio.run(asyncio.wait_for(run(), timeout=90))
    except Exception as exc:
        def explain(error):
            if isinstance(error, BaseExceptionGroup):
                return "; ".join(explain(child) for child in error.exceptions)
            return f"{type(error).__name__}: {error}"
        print(f"Ошибка проверки MCP: {explain(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
