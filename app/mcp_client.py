"""Последовательный клиент локального MCP-сервера."""
import asyncio
import json
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.config import build_mcp_argv, build_mcp_env, load_settings


@dataclass
class CallResult:
    ok: bool
    text: str
    structured: Any | None
    error: str | None
    duration_ms: int


class MCPClient:
    def __init__(self, settings=None):
        self.settings = settings or load_settings()
        self.tools = []
        self.lock = asyncio.Lock()
        self._owner = None
        self._worker = None
        self._queue = None
        self._ready = None

    async def _run(self):
        argv = build_mcp_argv(self.settings.excel_path)
        argv[0] = self.settings.mcp_python
        try:
            async with stdio_client(StdioServerParameters(command=argv[0], args=argv[1:], env=build_mcp_env())) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    self.tools = (await session.list_tools()).tools
                    self._ready.set_result(None)
                    while True:
                        name, arguments, future = await self._queue.get()
                        try:
                            result = await session.call_tool(name, arguments)
                            if not future.done():
                                future.set_result(result)
                        except Exception as exc:
                            if not future.done():
                                future.set_exception(exc)
                            break
        except asyncio.CancelledError:
            raise
        except BaseException as exc:
            if not self._ready.done():
                self._ready.set_exception(exc)

    async def start(self):
        if self._worker and not self._worker.done():
            return
        self._queue = asyncio.Queue()
        self._ready = asyncio.get_running_loop().create_future()
        self._worker = asyncio.create_task(self._run())
        await self._ready

    async def stop(self):
        if self._worker:
            self._worker.cancel()
            try:
                await self._worker
            except asyncio.CancelledError:
                pass
            self._worker = None

    @asynccontextmanager
    async def transaction(self):
        async with self.lock:
            self._owner = asyncio.current_task()
            try:
                yield
            finally:
                self._owner = None

    async def _call(self, tool, arguments):
        started = time.monotonic()
        try:
            if not self._worker or self._worker.done():
                await self.start()
            future = asyncio.get_running_loop().create_future()
            await self._queue.put((tool, arguments, future))
            res = await asyncio.wait_for(future, timeout=30)
            text = "\n".join(item.text for item in res.content if getattr(item, "type", None) == "text")
            structured = res.structured_content
            if structured is None and text:
                try:
                    structured = json.loads(text)
                except (ValueError, TypeError):
                    pass
            return CallResult(not res.is_error, text, structured, (text or "ошибка MCP") if res.is_error else None, int((time.monotonic()-started)*1000))
        except asyncio.TimeoutError:
            await self.stop()
            return CallResult(False, "", None, "таймаут MCP", int((time.monotonic()-started)*1000))
        except Exception as exc:
            await self.stop()
            return CallResult(False, "", None, str(exc) or type(exc).__name__, int((time.monotonic()-started)*1000))

    async def call(self, tool: str, arguments: dict) -> CallResult:
        if self._owner is asyncio.current_task():
            return await self._call(tool, arguments)
        async with self.lock:
            return await self._call(tool, arguments)

    async def call_text(self, tool, arguments):
        return await self.call(tool, arguments)

    def list_tool_names(self):
        return [tool.name for tool in self.tools]
