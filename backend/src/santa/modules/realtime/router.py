import json
import time
from collections import deque
from typing import cast

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.requests import Request

from santa.api.deps import client_key
from santa.core.app import AppContext

MAX_MESSAGES_PER_SECOND = 10


def build_router(ctx: AppContext) -> APIRouter:
    router = APIRouter(tags=["realtime"])

    @router.websocket("/ws")
    async def realtime_socket(websocket: WebSocket) -> None:
        settings = ctx.settings
        origin = websocket.headers.get("origin")
        if not origin or origin not in settings.cors_origins:
            await websocket.close(code=1008)
            return
        address = client_key(cast(Request, websocket), settings.trusted_proxies)
        if not await ctx.hub.connect(websocket, address):
            await websocket.close(code=1008)
            return
        hub = ctx.hub
        try:
            await hub.send(websocket, {"type": "hello", "online": hub.online})
            await hub.broadcast({"type": "online", "online": hub.online})
            recent: deque[float] = deque()
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                data = message.get("bytes")
                raw = message.get("text")
                if data is not None and len(data) > settings.ws_max_message_bytes:
                    await websocket.close(code=1009)
                    break
                if raw is not None and len(raw.encode("utf-8")) > settings.ws_max_message_bytes:
                    await websocket.close(code=1009)
                    break
                now = time.monotonic()
                recent.append(now)
                while recent and recent[0] <= now - 1.0:
                    recent.popleft()
                if len(recent) > MAX_MESSAGES_PER_SECOND:
                    await websocket.close(code=1008)
                    break
                if raw is None:
                    continue
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if isinstance(payload, dict) and payload.get("type") == "ping":
                    await hub.send(websocket, {"type": "pong"})
        except WebSocketDisconnect:
            pass
        finally:
            await hub.disconnect(websocket)
            await hub.broadcast({"type": "online", "online": hub.online})

    return router
