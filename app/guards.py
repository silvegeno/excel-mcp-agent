"""Ограничения доступных инструментов и аргументов записи."""
import re
from pathlib import Path

from app.config import SHEET_NAME

READ_TOOLS = ("describe_workbook", "describe_sheet", "read_range", "find_cells", "list_workbooks")
WRITE_TOOLS = ("write_range", "clear_range")
ALLOWED_TOOLS = READ_TOOLS + WRITE_TOOLS
_CELL = re.compile(r"([A-D])([1-9][0-9]*)\Z")


def range_bounds(range_str: str) -> tuple[int, int, int, int]:
    if not isinstance(range_str, str):
        raise ValueError("Некорректный диапазон")
    parts = range_str.split(":")
    if len(parts) not in (1, 2):
        raise ValueError("Некорректный диапазон")
    cells = [_CELL.fullmatch(part) for part in parts]
    if not all(cells):
        raise ValueError("Некорректная ячейка")
    first, last = cells[0], cells[-1]
    r1, c1 = int(first[2]), ord(first[1]) - 64
    r2, c2 = int(last[2]), ord(last[1]) - 64
    if r1 > r2 or c1 > c2 or r2 > 1000:
        raise ValueError("Диапазон вне допустимых границ")
    return r1, c1, r2, c2


def tools_for_llm(mcp_tools) -> list[dict]:
    return [{"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema}} for t in mcp_tools if t.name in ALLOWED_TOOLS]


def validate_write(tool: str, args: dict, excel_path: Path) -> str | None:
    if tool not in WRITE_TOOLS or not isinstance(args, dict):
        return "Недопустимый инструмент или аргументы"
    permitted = {"path", "sheet", "at", "rows", "links"} if tool == "write_range" else {"path", "sheet", "range", "clear"}
    if set(args) - permitted:
        return "Неизвестные аргументы"
    try:
        if not isinstance(args.get("path"), str) or Path(args["path"]).resolve() != excel_path.resolve():
            return "Недопустимый путь"
    except (ValueError, OSError):
        return "Недопустимый путь"
    if args.get("sheet") != SHEET_NAME:
        return "Недопустимый лист"
    try:
        if tool == "clear_range":
            r1, _, _, _ = range_bounds(args.get("range"))
            if r1 < 2 or args.get("clear", "contents") != "contents":
                return "Недопустимая очистка"
        else:
            at = args.get("at")
            if not isinstance(at, str) or not _CELL.fullmatch(at):
                return "Недопустимая ячейка"
            r1, c1, _, _ = range_bounds(at)
            rows = args.get("rows")
            if r1 < 2 or not isinstance(rows, list) or not rows or args.get("links") not in (None, [], {}):
                return "Недопустимые данные"
            if r1 + len(rows) - 1 > 1000:
                return "Выход за границы"
            for row in rows:
                if not isinstance(row, list) or not row or c1 + len(row) - 1 > 4:
                    return "Недопустимая строка"
                if any(not isinstance(v, (str, int, float, bool, type(None))) or isinstance(v, str) and v.lstrip().startswith("=") for v in row):
                    return "Недопустимое значение"
    except (ValueError, TypeError):
        return "Недопустимый диапазон"
    return None
