"""Журнал вызовов MCP в памяти процесса."""
from collections import deque
from copy import deepcopy
from datetime import datetime, timezone


class MCPLog:
    def __init__(self):
        self._items = deque(maxlen=200)

    def record(self, session_id, call, tool, args):
        summary = call.text or call.error or ("Успешно" if call.ok else "Ошибка MCP")
        item = {"ts": datetime.now(timezone.utc).isoformat(), "session_id": session_id,
                "tool": tool, "args": deepcopy(args), "ok": call.ok,
                "duration_ms": call.duration_ms, "result_summary": summary[:300],
                "result_full": call.text[:4000], "error": call.error}
        self._items.append(item)
        return item

    def list(self, session_id, limit=50):
        return [deepcopy(item) for item in reversed(self._items) if item["session_id"] == session_id][:limit]
