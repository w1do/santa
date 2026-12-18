import json
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from functools import wraps
from typing import Any

import structlog
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import Tool as McpTool

from santa.core.app import AppContext
from santa.core.audit import record_audit_isolated
from santa.core.contracts import Actor
from santa.core.errors import AppError, error_payload
from santa.core.scopes import scope_allows

logger = structlog.get_logger("santa.mcp")

ToolHandler = Callable[..., Awaitable[Any]]
ToolDecorator = Callable[[ToolHandler], ToolHandler]
current_scopes: ContextVar[frozenset[str] | None] = ContextVar("santa_mcp_scopes", default=None)
current_token_prefix: ContextVar[str | None] = ContextVar("santa_mcp_token_prefix", default=None)


class ScopedFastMCP(FastMCP):
    async def list_tools(self) -> list[McpTool]:
        tools = await super().list_tools()
        scopes = current_scopes.get()
        return [tool for tool in tools if scope_allows(tool.name, scopes)]


def register_tool(mcp: FastMCP, ctx: AppContext) -> Callable[[str, str], ToolDecorator]:
    def factory(name: str, description: str) -> ToolDecorator:
        ctx.tool_names.append(name)

        def decorator(fn: ToolHandler) -> ToolHandler:
            @wraps(fn)
            async def wrapper(*args: Any, **kwargs: Any) -> Any:
                if not scope_allows(name, current_scopes.get()):
                    await record_call(ctx, name, "forbidden")
                    payload = error_payload("forbidden", "Недостаточно прав для инструмента MCP", None)
                    raise ToolError(json.dumps(payload, ensure_ascii=False))
                try:
                    result = await fn(*args, **kwargs)
                except AppError as exc:
                    await record_call(ctx, name, exc.code)
                    payload = error_payload(exc.code, exc.message, exc.details)
                    raise ToolError(json.dumps(payload, ensure_ascii=False)) from exc
                except ToolError:
                    await record_call(ctx, name, "error")
                    raise
                await record_call(ctx, name, "ok")
                return result

            registered: ToolHandler = mcp.tool(name=name, description=description)(wrapper)
            return registered

        return decorator

    return factory


async def record_call(ctx: AppContext, tool: str, outcome: str) -> None:
    payload: dict[str, Any] = {"outcome": outcome}
    prefix = current_token_prefix.get()
    if prefix:
        payload["key_prefix"] = prefix
    try:
        await record_audit_isolated(ctx, Actor("mcp"), f"mcp.{tool}", "mcp_tool", tool, payload)
    except Exception:
        logger.exception("Не удалось записать аудит вызова MCP", tool=tool)
