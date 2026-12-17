import importlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import cast

from fastapi import APIRouter
from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.events import EventBus


@dataclass
class ModuleSpec:
    name: str
    router: APIRouter | None = None
    register_tools: Callable[[FastMCP, AppContext], None] | None = None
    register_events: Callable[[EventBus, AppContext], None] | None = None
    task: Callable[[AppContext], Awaitable[None]] | None = None
    startup: Callable[[AppContext], Awaitable[None]] | None = None


ModuleBuilder = Callable[[AppContext], ModuleSpec]


def load_modules(ctx: AppContext) -> list[ModuleSpec]:
    specs: list[ModuleSpec] = []
    for name in ctx.settings.enabled_modules:
        module = importlib.import_module(f"santa.modules.{name}.module")
        builder = cast(ModuleBuilder, module.build)
        spec = builder(ctx)
        if spec.register_events is not None:
            spec.register_events(ctx.bus, ctx)
        if spec.task is not None:
            ctx.tasks.append(spec.task)
        if spec.startup is not None:
            ctx.startup_hooks.append(spec.startup)
        specs.append(spec)
    return specs
