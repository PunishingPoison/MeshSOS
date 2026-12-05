"""CLI entrypoint to run the MeshSOS FastAPI dashboard backend on 0.0.0.0:8000."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import uvicorn

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.routes import detect_lan_ip
from app.api.server import create_dashboard_app


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the MeshSOS Dashboard API & Web UI server.")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0 for LAN mobile access)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    args = parser.parse_args()

    lan_ip = detect_lan_ip()
    print(f"MeshSOS Dashboard starting on http://127.0.0.1:{args.port}")
    print(f"Mobile LAN Dashboard URL: http://{lan_ip}:{args.port}")

    app = create_dashboard_app(dashboard_port=args.port)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
