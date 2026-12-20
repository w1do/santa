import asyncio
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field

from santa.backup.service import BackupService
from santa.core.app import AppContext
from santa.core.errors import AppError
from santa.core.mcp import ScopedFastMCP, current_scopes, register_tool
from santa.core.module import ModuleSpec
from santa.core.scopes import scope_allows


def require_confirmation(confirm: bool, action: str) -> None:
    if not confirm:
        raise AppError(
            "confirmation_required",
            "Нужно подтверждение: передайте confirm=true",
            400,
            {"action": action},
        )


def build_mcp_server(ctx: AppContext, specs: list[ModuleSpec]) -> FastMCP:
    settings = ctx.settings
    transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=bool(settings.mcp_allowed_hosts),
        allowed_hosts=list(settings.mcp_allowed_hosts),
        allowed_origins=list(settings.cors_origins),
    )
    mcp: FastMCP = ScopedFastMCP(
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
        scopes = current_scopes.get()
        return {
            "project": "santa",
            "version": "0.1.0",
            "tools": [name for name in ctx.tool_names if scope_allows(name, scopes)],
            "modules": list(settings.enabled_modules),
            "services": {
                "payments": "cms",
                "cms": "configured" if settings.cms_api else "not_configured",
                "database": "postgresql",
                "background": {
                    "enabled": settings.background_enabled,
                    "interval_seconds": settings.background_interval_seconds,
                },
                "rate_limits": {
                    "auth_per_minute": settings.rate_limit_auth_per_minute,
                    "donations_per_hour": settings.rate_limit_donations_per_hour,
                    "public_per_minute": settings.rate_limit_public_per_minute,
                    "mcp_per_minute": settings.rate_limit_mcp_per_minute,
                },
            },
        }

    @tool("backup_create", "Создаёт зашифрованную резервную копию PostgreSQL и отвечает её манифестом.")
    async def backup_create() -> dict[str, Any]:
        service = BackupService(settings)
        manifest = await asyncio.to_thread(service.create)
        return manifest.model_dump(mode="json")

    @tool("backup_list", "Показывает резервные копии из локального тома и S3, новые первыми.")
    async def backup_list() -> dict[str, Any]:
        service = BackupService(settings)
        manifests = await asyncio.to_thread(service.list_backups)
        return {"backups": [manifest.model_dump(mode="json") for manifest in manifests]}

    @tool(
        "backup_restore",
        "Восстанавливает копию во временную или указанную БД с проверкой манифеста и SHA-256. Нужен confirm=true.",
    )
    async def backup_restore(
        name: Annotated[str | None, Field(description="Имя копии; пусто — последняя", max_length=128)] = None,
        target_database: Annotated[
            str | None,
            Field(description="Целевая база; пусто — временная база, рабочая не затирается", max_length=63),
        ] = None,
        confirm: Annotated[bool, Field(description="true — подтвердить восстановление")] = False,
    ) -> dict[str, Any]:
        require_confirmation(confirm, "backup_restore")
        service = BackupService(settings)
        return await asyncio.to_thread(service.restore, name, target_database, confirm)

    return mcp
