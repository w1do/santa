import json
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

import structlog
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from santa.core.app import AppContext
from santa.core.audit import record_audit_isolated
from santa.core.contracts import Actor
from santa.core.errors import AppError, error_payload

logger = structlog.get_logger("santa.mcp")

ToolHandler = Callable[..., Awaitable[Any]]
ToolDecorator = Callable[[ToolHandler], ToolHandler]


def register_tool(mcp: FastMCP, ctx: AppContext) -> Callable[[str, str], ToolDecorator]:
    def factory(name: str, description: str) -> ToolDecorator:
        ctx.tool_names.append(name)

        def decorator(fn: ToolHandler) -> ToolHandler:
            @wraps(fn)
            async def wrapper(*args: Any, **kwargs: Any) -> Any:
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
    try:
        await record_audit_isolated(ctx, Actor("mcp"), f"mcp.{tool}", "mcp_tool", tool, {"outcome": outcome})
    except Exception:
        logger.exception("Не удалось записать аудит вызова MCP", tool=tool)
