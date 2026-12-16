"""Создание учебной Excel-фикстуры."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from openpyxl import Workbook
from app.config import HEADERS, PROJECT_ROOT, SEED_ROWS, SHEET_NAME


def main() -> None:
    parser = argparse.ArgumentParser(description="Создать учебные заявки")
    parser.add_argument("--force", action="store_true", help="перезаписать существующий файл")
    args = parser.parse_args()
    path = PROJECT_ROOT / "data" / "requests.xlsx"
    if path.exists() and not args.force:
        print(f"Файл уже существует, изменений нет: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = SHEET_NAME
    sheet.append(HEADERS)
    for row in SEED_ROWS:
        sheet.append(row)
    workbook.save(path)
    print(f"Создан файл: {path}; строк заявок: {len(SEED_ROWS)}")


if __name__ == "__main__":
    main()
