"""FastAPI application factory for the MeshSOS dashboard backend."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import build_dashboard_snapshot, create_api_router
from app.api.websocket import DashboardWebSocketManager, run_state_broadcaster
from app.config.settings import PROJECT_ROOT
from app.process_manager.peer_process_manager import PeerProcessManager


def create_dashboard_app(
    process_manager: PeerProcessManager | None = None,
    dashboard_port: int = 8000,
    frontend_dist_dir: Path | None = None,
) -> FastAPI:
    """Create and configure the FastAPI dashboard backend."""
    pm = process_manager or PeerProcessManager()
    ws_manager = DashboardWebSocketManager()
    dist_dir = frontend_dist_dir or (PROJECT_ROOT / "frontend" / "dist")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        broadcaster = asyncio.create_task(
            run_state_broadcaster(
                ws_manager=ws_manager,
                snapshot_fn=lambda: build_dashboard_snapshot(pm),
                interval_sec=1.0,
            )
        )
        try:
            yield
        finally:
            broadcaster.cancel()
            try:
                await broadcaster
            except asyncio.CancelledError:
                pass
            await pm.aclose()

    app = FastAPI(
        title="MeshSOS Dashboard API",
        description="Monitoring and control API for the MeshSOS P2P emergency overlay network",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.process_manager = pm
    app.state.ws_manager = ws_manager
    app.state.dashboard_port = dashboard_port

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(create_api_router())

    @app.websocket("/ws/events")
    async def websocket_events(websocket: WebSocket) -> None:
        await ws_manager.connect(websocket)
        try:
            initial = await build_dashboard_snapshot(pm)
            await websocket.send_json({"type": "SNAPSHOT", "data": initial})
            while True:
                # Keep socket open and listen for optional ping/refresh commands from client
                text = await websocket.receive_text()
                if text.strip().upper() == "REFRESH":
                    snap = await build_dashboard_snapshot(pm)
                    await websocket.send_json({"type": "SNAPSHOT", "data": snap})
        except WebSocketDisconnect:
            await ws_manager.disconnect(websocket)
        except Exception:
            await ws_manager.disconnect(websocket)

    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/") or full_path == "api" or full_path.startswith("ws/"):
                raise HTTPException(status_code=404, detail=f"Not found: /{full_path}")
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and str(candidate).startswith(str(dist_dir.resolve())):
                return FileResponse(str(candidate))
            return FileResponse(
                str(dist_dir / "index.html"),
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )

    return app
