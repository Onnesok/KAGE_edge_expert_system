"""A single persistent MCP server connection.

The MCP Python SDK exposes async context managers for the transport and the
session; they must be entered and used from the *same* task. So each connection
owns one long-lived asyncio task that holds the session open and services call
requests from an internal queue.
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    try:
        from mcp.client.streamable_http import streamablehttp_client
    except Exception:  # older SDKs
        streamablehttp_client = None  # type: ignore
    _MCP = True
except Exception:  # pragma: no cover
    _MCP = False


class MCPConnection:
    def __init__(self, spec: dict[str, Any]) -> None:
        self.spec = spec
        self.name = spec.get("name", "mcp")
        self.transport = (spec.get("transport") or "stdio").lower()
        self.tools: list[dict[str, Any]] = []
        self.healthy = False
        self.error = ""
        self._task: Optional[asyncio.Task] = None
        self._requests: asyncio.Queue = asyncio.Queue()
        self._ready = asyncio.Event()
        self._closing = asyncio.Event()

    async def start(self) -> None:
        if not _MCP:
            self.error = "mcp package not installed"
            return
        self._task = asyncio.create_task(self._run(), name=f"mcp:{self.name}")
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=30)
        except asyncio.TimeoutError:
            self.error = self.error or "MCP server did not become ready in time"

    async def _open_transport(self):
        if self.transport in ("http", "streamable-http", "streamable_http"):
            if streamablehttp_client is None:
                raise RuntimeError("streamable-http transport unavailable in this mcp SDK")
            url = self.spec.get("url")
            if not url:
                raise RuntimeError("http transport requires 'url'")
            headers = dict(self.spec.get("headers") or {})
            # Auto-inject Smithery bearer when talking to their hosts and no auth set.
            host = (url or "").lower()
            if "smithery" in host or host.endswith(".run.tools") or "run.tools" in host:
                if "authorization" not in {k.lower() for k in headers}:
                    try:
                        from core import config as _cfg

                        key = (_cfg.smithery_api_key() or "").strip()
                        if key:
                            headers["Authorization"] = f"Bearer {key}"
                    except Exception:
                        pass
            if headers:
                try:
                    return streamablehttp_client(url, headers=headers)
                except TypeError:
                    # Older SDKs may not accept headers=
                    return streamablehttp_client(url)
            return streamablehttp_client(url)
        # stdio
        command = self.spec.get("command")
        if not command:
            raise RuntimeError("stdio transport requires 'command'")
        params = StdioServerParameters(
            command=command,
            args=self.spec.get("args", []) or [],
            env=self.spec.get("env") or None,
        )
        return stdio_client(params)

    async def _run(self) -> None:
        try:
            async with await self._open_transport() as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    listed = await session.list_tools()
                    self.tools = [
                        {
                            "name": t.name,
                            "description": t.description or "",
                            "input_schema": getattr(t, "inputSchema", None)
                            or {"type": "object", "properties": {}},
                        }
                        for t in listed.tools
                    ]
                    self.healthy = True
                    self._ready.set()

                    while not self._closing.is_set():
                        try:
                            item = await asyncio.wait_for(self._requests.get(), timeout=1.0)
                        except asyncio.TimeoutError:
                            continue
                        if item is None:
                            break
                        tool_name, args, fut = item
                        try:
                            result = await session.call_tool(tool_name, args or {})
                            fut.set_result(_stringify_result(result))
                        except Exception as exc:
                            if not fut.done():
                                fut.set_exception(exc)
        except Exception as exc:
            self.error = _format_exc(exc)
            self.healthy = False
            self._ready.set()  # unblock start()

    async def call(self, tool_name: str, args: dict[str, Any], *, timeout: float = 60) -> str:
        if not self.healthy:
            raise RuntimeError(f"MCP server '{self.name}' not healthy: {self.error}")
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        await self._requests.put((tool_name, args, fut))
        return await asyncio.wait_for(fut, timeout=timeout)

    async def stop(self) -> None:
        self._closing.set()
        try:
            await self._requests.put(None)
        except Exception:
            pass
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except Exception:
                self._task.cancel()


def _stringify_result(result: Any) -> str:
    content = getattr(result, "content", None)
    if content is None:
        return str(result)
    parts: list[str] = []
    for block in content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
        else:
            parts.append(str(getattr(block, "data", block)))
    return "\n".join(parts) if parts else "(empty result)"


def _format_exc(exc: BaseException) -> str:
    """Flatten ExceptionGroup / TaskGroup errors into a readable message."""
    parts: list[str] = []
    stack: list[BaseException] = [exc]
    seen: set[int] = set()
    while stack:
        cur = stack.pop()
        if id(cur) in seen:
            continue
        seen.add(id(cur))
        subs = getattr(cur, "exceptions", None)
        if subs:
            stack.extend(list(subs))
            continue
        msg = str(cur).strip() or type(cur).__name__
        if msg and msg not in parts:
            parts.append(msg)
    return " | ".join(parts) if parts else str(exc)
