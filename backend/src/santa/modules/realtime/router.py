import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from santa.core.app import AppContext


def build_router(ctx: AppContext) -> APIRouter:
    router = APIRouter(tags=["realtime"])

    @router.websocket("/ws")
    async def realtime_socket(websocket: WebSocket) -> None:
        hub = ctx.hub
        await hub.connect(websocket)
        try:
            await hub.send(websocket, {"type": "hello", "online": hub.online})
            await hub.broadcast({"type": "online", "online": hub.online})
            while True:
                raw = await websocket.receive_text()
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
