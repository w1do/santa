from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from santa.core.app import AppContext
from santa.core.mcp import register_tool
from santa.core.module import ModuleSpec


def build_mcp_server(ctx: AppContext, specs: list[ModuleSpec]) -> FastMCP:
    settings = ctx.settings
    transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=bool(settings.mcp_allowed_hosts),
        allowed_hosts=list(settings.mcp_allowed_hosts),
    )
    mcp = FastMCP(
        "santa",
        instructions=(
            "Управление Secret Santa 2027: участники, донаты, жеребьёвка, атмосфера, лента, "
            "лидерборд, призы, админка и аудит."
        ),
        stateless_http=True,
        transport_security=transport_security,
        streamable_http_path="/mcp",
    )
    for spec in specs:
        if spec.register_tools is not None:
            spec.register_tools(mcp, ctx)

    tool = register_tool(mcp, ctx)

    @tool("capabilities", "Показывает проект, доступные инструменты, включённые модули и состояние сервисов.")
    async def capabilities() -> dict[str, Any]:
        return {
            "project": "santa",
            "version": "0.1.0",
            "tools": list(ctx.tool_names),
            "modules": list(settings.enabled_modules),
            "services": {
                "payments": "mock",
                "database": "postgresql",
                "background": {
                    "enabled": settings.background_enabled,
                    "interval_seconds": settings.background_interval_seconds,
                },
                "rate_limits": {
                    "auth_per_minute": settings.rate_limit_auth_per_minute,
                    "donations_per_hour": settings.rate_limit_donations_per_hour,
                },
            },
        }

    return mcp
