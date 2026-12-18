import asyncio
from typing import Any

from fastapi import WebSocket


class RealtimeHub:
    def __init__(self, *, max_connections: int = 1000, max_per_ip: int = 10) -> None:
        self._connections: set[WebSocket] = set()
        self._client_ids: dict[WebSocket, str] = {}
        self._per_client: dict[str, int] = {}
        self._lock = asyncio.Lock()
        self.max_connections = max_connections
        self.max_per_ip = max_per_ip

    @property
    def online(self) -> int:
        return len(self._connections)

    async def connect(self, websocket: WebSocket, client_id: str) -> bool:
        async with self._lock:
            if len(self._connections) >= self.max_connections:
                return False
            if self._per_client.get(client_id, 0) >= self.max_per_ip:
                return False
            await websocket.accept()
            self._connections.add(websocket)
            self._client_ids[websocket] = client_id
            self._per_client[client_id] = self._per_client.get(client_id, 0) + 1
            return True

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            if websocket in self._connections:
                self._connections.discard(websocket)
                client_id = self._client_ids.pop(websocket, None)
                if client_id is not None:
                    remaining = self._per_client.get(client_id, 1) - 1
                    if remaining > 0:
                        self._per_client[client_id] = remaining
                    else:
                        self._per_client.pop(client_id, None)

    async def send(self, websocket: WebSocket, payload: dict[str, Any]) -> None:
        try:
            await websocket.send_json(payload)
        except Exception:
            await self.disconnect(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections)
        if not targets:
            return
        results = await asyncio.gather(
            *(websocket.send_json(payload) for websocket in targets),
            return_exceptions=True,
        )
        for websocket, result in zip(targets, results, strict=True):
            if isinstance(result, Exception):
                await self.disconnect(websocket)
