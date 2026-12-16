"""Живой прогон сценариев задания: реальная LLM + реальный MCP, копия книги во временном каталоге."""
import dataclasses
import json
import shutil
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.config import PROJECT_ROOT, HEADERS, load_settings  # noqa: E402
from app.main import create_app  # noqa: E402


def show(title, payload):
    print("\n=== " + title)
    print("reply:", payload.get("reply"))
    pc = payload.get("pending_confirmation")
    if pc:
        print("PENDING tool:", pc["tool"], "args:", json.dumps(pc["args"], ensure_ascii=False)[:300])
        print("preview:", pc.get("preview"))
    for e in payload.get("tool_calls") or []:
        print("  log:", e["tool"], "ok=" + str(e["ok"]), "|", (e.get("result_summary") or "")[:120],
              "|", (e.get("error") or "")[:200])


def main():
    tmp = Path(tempfile.mkdtemp(prefix="m1b-live-"))
    book = tmp / "requests.xlsx"
    shutil.copy(PROJECT_ROOT / "data" / "requests.xlsx", book)
    settings = dataclasses.replace(load_settings(), excel_path=book.resolve())
    app = create_app(settings)
    with TestClient(app) as client:
        r = client.post("/api/chat", json={"message": "Добавь заявку от Анны Смирновой: ноутбук сильно тормозит"})
        d = r.json(); show("S1: добавить (до подтверждения)", d)
        if d.get("pending_confirmation"):
            pc = d["pending_confirmation"]
            d2 = client.post("/api/chat/confirm", json={"pending_id": pc["id"], "approve": True}).json()
            show("S1: подтверждено", d2)
        rows = client.get("/api/requests").json()["rows"]
        print("ФАЙЛ:", [list(x.values()) for x in rows])

        r = client.post("/api/chat", json={"message": "Измени статус заявки Анны Смирновой на «В работе»"})
        d = r.json(); show("S2: сменить статус (до подтверждения)", d)
        if d.get("pending_confirmation"):
            pc = d["pending_confirmation"]
            d2 = client.post("/api/chat/confirm", json={"pending_id": pc["id"], "approve": True}).json()
            show("S2: подтверждено", d2)
        rows = client.get("/api/requests").json()["rows"]
        print("ФАЙЛ:", [list(x.values()) for x in rows])

        d = client.post("/api/chat", json={"message": "Покажи все заявки со статусом «В работе»"}).json()
        show("S3: список в работе", d)

        d = client.post("/api/chat", json={"message": "Измени статус заявки №999 на «Готово»"}).json()
        show("E1: заявка 999", d)

        d = client.post("/api/chat", json={"message": "Добавь новую заявку от Дмитрия"}).json()
        show("E2: неполные данные", d)

        rows = client.get("/api/requests").json()["rows"]
        print("\nФАЙЛ в конце:", [list(x.values()) for x in rows])
    print("\nкаталог прогона:", tmp)


if __name__ == "__main__":
    main()
