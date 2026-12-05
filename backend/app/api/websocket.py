"""WebSocket connection manager and live state broadcaster for the MeshSOS dashboard."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable, Coroutine

from fastapi import WebSocket


class DashboardWebSocketManager:
    """Manages active dashboard WebSocket connections and broadcasts state updates."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections)
        if not targets:
            return

        message = json.dumps(payload, ensure_ascii=False)
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.discard(ws)

    @property
    def client_count(self) -> int:
        return len(self._connections)


async def run_state_broadcaster(
    ws_manager: DashboardWebSocketManager,
    snapshot_fn: Callable[[], Coroutine[Any, Any, dict[str, Any]]],
    interval_sec: float = 1.0,
) -> None:
    """Periodically poll peer state and broadcast snapshots when clients are connected."""
    last_digest = ""
    try:
        while True:
            await asyncio.sleep(interval_sec)
            if ws_manager.client_count == 0:
                continue
            try:
                snapshot = await snapshot_fn()
                digest = json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
                if digest != last_digest:
                    last_digest = digest
                    await ws_manager.broadcast({"type": "STATE_UPDATE", "data": snapshot})
            except Exception:
                pass
    except asyncio.CancelledError:
        pass
