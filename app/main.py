"""HTTP API этапа M1a."""
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, URLSafeSerializer

from app.config import HEADERS, PROJECT_ROOT, SEED_ROWS, SHEET_NAME, load_settings
from app.mcp_client import MCPClient
from app.mcp_log import MCPLog


def create_app(settings=None):
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app):
        app.state.mcp = MCPClient(settings)
        app.state.log = MCPLog()
        app.state.sessions = {}
        app.state.settings = settings
        await app.state.mcp.start()
        try:
            yield
        finally:
            await app.state.mcp.stop()

    app = FastAPI(title="Excel MCP Agent", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=PROJECT_ROOT / "static"), name="static")
    signer = URLSafeSerializer(settings.demo_gate_secret or "dev-secret")

    @app.middleware("http")
    async def session_middleware(request: Request, call_next):
        cookie = request.cookies.get("sid")
        try:
            sid = signer.loads(cookie) if cookie else None
            if not isinstance(sid, str) or not sid:
                sid = None
        except BadSignature:
            sid = None
        if not sid:
            sid = secrets.token_urlsafe(32)
            cookie = signer.dumps(sid)
            new = True
        else:
            new = False
        request.state.session_id = sid
        request.app.state.sessions.setdefault(sid, {"history": [], "pending": None, "steps": 0, "messages_count": 0})
        response = await call_next(request)
        if new:
            response.set_cookie("sid", cookie, httponly=True, samesite="lax")
        return response

    async def invoke(request, name, args):
        result = await request.app.state.mcp.call(name, args)
        request.app.state.log.record(request.state.session_id, result, name, args)
        return result

    def error(detail):
        return JSONResponse(status_code=503, content={"error": "mcp_unavailable", "detail": detail})

    def values(result):
        data = result.structured
        if isinstance(data, dict):
            data = data.get("values", data.get("rows"))
        if not isinstance(data, list) or not data or data[0] != HEADERS:
            raise ValueError("Некорректный ответ MCP")
        return data

    def mapped(data):
        return [dict(zip(HEADERS, row)) for row in data[1:] if any(v is not None for v in row)]

    def read_args():
        return {"path": str(settings.excel_path), "sheet": SHEET_NAME, "range": "A1:D4"}

    @app.get("/")
    async def index():
        return FileResponse(PROJECT_ROOT / "static" / "index.html")

    @app.get("/api/requests")
    async def requests(request: Request):
        result = await invoke(request, "read_range", read_args())
        if not result.ok:
            return error(result.error)
        try:
            rows = mapped(values(result))
        except (ValueError, TypeError) as exc:
            return error(str(exc))
        return {"rows": rows, "source": "mcp", "read_at": datetime.now(timezone.utc).isoformat()}

    @app.get("/api/log")
    async def log(request: Request, limit: int = Query(50, ge=1, le=200)):
        return {"items": request.app.state.log.list(request.state.session_id, limit)}

    @app.post("/api/reset")
    async def reset(request: Request):
        if not settings.demo_mode:
            return JSONResponse(status_code=404, content={"error": "not_found"})
        common = {"path": str(settings.excel_path), "sheet": SHEET_NAME}
        async with request.app.state.mcp.transaction():
            for session in request.app.state.sessions.values():
                session["pending"] = None
            for name, args in [("clear_range", {**common, "range": "A2:D1000", "clear": "contents"}), ("write_range", {**common, "at": "A2", "rows": SEED_ROWS}), ("read_range", read_args())]:
                result = await invoke(request, name, args)
                if not result.ok:
                    return error(result.error)
            try:
                data = values(result)
                if data[1:] != SEED_ROWS:
                    raise ValueError("Данные после сброса не совпадают с эталоном")
            except (ValueError, TypeError) as exc:
                return error(str(exc))
        return {"ok": True, "rows": mapped(data)}

    @app.get("/api/health")
    async def health(request: Request):
        return {"status": "ok", "mcp_tools": len(request.app.state.mcp.list_tool_names())}

    @app.post("/api/chat")
    @app.post("/api/chat/confirm")
    async def chat_stub():
        return JSONResponse(status_code=501, content={"error": "not_implemented"})

    return app


app = create_app()
