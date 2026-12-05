"""CLI entrypoint for launching an independent MeshSOS peer process."""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys
from pathlib import Path

# Ensure backend/ is on sys.path when invoked from repository root or backend/
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config.peer_config import PeerConfig, load_peer_config, load_peer_config_by_id
from app.main import PeerNode


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run an independent MeshSOS peer process.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--config",
        type=str,
        help="Path to the peer JSON config file (e.g., configs/peer_a.json).",
    )
    group.add_argument(
        "--peer",
        type=str,
        help="Peer ID shorthand (e.g., PEER_A -> configs/peer_a.json).",
    )
    return parser.parse_args(argv)


async def _run_peer(config: PeerConfig) -> None:
    node = PeerNode(config)
    loop = asyncio.get_running_loop()

    def _handle_signal(signum: int, _frame: object) -> None:
        loop.call_soon_threadsafe(node.request_shutdown)

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _handle_signal)

    await node.run_until_stopped()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = load_peer_config(args.config) if args.config else load_peer_config_by_id(args.peer)
    try:
        asyncio.run(_run_peer(config))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
