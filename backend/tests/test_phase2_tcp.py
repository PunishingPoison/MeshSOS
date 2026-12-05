"""Phase 2 acceptance tests: TCP server/client, length-prefixed framing, and error handling."""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import struct
from pathlib import Path

import pytest

from app.config.peer_config import PeerConfig, SecurityConfig
from app.main import PeerNode
from app.networking.message_framing import (
    FramingError,
    WireEnvelope,
    encode_frame,
    read_frame,
)
from app.networking.tcp_client import AsyncTCPClient, TCPTransportError
from app.networking.tcp_server import AsyncTCPServer, PeerConnectionContext


def _free_tcp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _make_test_peer_config(tmp_path: Path, peer_id: str, tcp_port: int, udp_port: int) -> PeerConfig:
    return PeerConfig(
        peer_id=peer_id,
        host="127.0.0.1",
        tcp_port=tcp_port,
        udp_port=udp_port,
        db_path=str(tmp_path / f"{peer_id.lower()}.db"),
        log_path=str(tmp_path / f"{peer_id.lower()}.log"),
        security=SecurityConfig(
            tls_enabled=False,
            cert_path="backend/certificates/peer_a.crt",
            key_path="backend/certificates/peer_a.key",
            cert_identity=peer_id,
        ),
    )


def test_tcp_send_receive_between_peers(tmp_path: Path) -> None:
    async def scenario() -> None:
        port_a = _free_tcp_port()
        port_b = _free_tcp_port()
        node_a = PeerNode(_make_test_peer_config(tmp_path, "PEER_A", port_a, _free_udp_port()), pid_dir=tmp_path)
        node_b = PeerNode(_make_test_peer_config(tmp_path, "PEER_B", port_b, _free_udp_port()), pid_dir=tmp_path)

        await node_a.start()
        await node_b.start()
        try:
            response = await node_a.connection_manager.send(
                host="127.0.0.1",
                port=port_b,
                msg_type="PING",
                payload={"text": "hello from A"},
            )
            assert response is not None
            assert response.msg_type == "PONG"
            assert response.sender_peer_id == "PEER_B"
            assert response.payload["echo"] == {"text": "hello from A"}
        finally:
            await node_a.stop()
            await node_b.stop()

    asyncio.run(scenario())


def test_fragmented_and_back_to_back_tcp_framing() -> None:
    async def scenario() -> None:
        received: list[WireEnvelope] = []
        logger = logging.getLogger("test.tcp.fragment")

        async def handler(env: WireEnvelope, _ctx: PeerConnectionContext) -> WireEnvelope:
            received.append(env)
            return WireEnvelope(msg_type="ACK", sender_peer_id="SERVER", payload={"n": len(received)})

        server = AsyncTCPServer("SERVER", "127.0.0.1", 0, handler, logger)
        await server.start()
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
            frame1 = encode_frame(WireEnvelope(msg_type="TEST", sender_peer_id="CLIENT", payload={"seq": 1}))
            frame2 = encode_frame(WireEnvelope(msg_type="TEST", sender_peer_id="CLIENT", payload={"seq": 2}))
            combined = frame1 + frame2

            # Send 1-3 bytes at a time to simulate arbitrary TCP packet boundaries
            for i in range(0, len(combined), 2):
                writer.write(combined[i : i + 2])
                await writer.drain()
                await asyncio.sleep(0.002)

            resp1 = await read_frame(reader)
            resp2 = await read_frame(reader)
            assert resp1 is not None and resp1.payload["n"] == 1
            assert resp2 is not None and resp2.payload["n"] == 2
            assert [r.payload["seq"] for r in received] == [1, 2]

            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()

    asyncio.run(scenario())


def test_malformed_and_oversized_frames_do_not_crash_server() -> None:
    async def scenario() -> None:
        logger = logging.getLogger("test.tcp.malformed")

        async def handler(env: WireEnvelope, _ctx: PeerConnectionContext) -> WireEnvelope:
            return WireEnvelope(msg_type="OK", sender_peer_id="SERVER", payload=env.payload)

        server = AsyncTCPServer("SERVER", "127.0.0.1", 0, handler, logger)
        await server.start()
        try:
            # 1. Invalid JSON payload
            _, writer1 = await asyncio.open_connection("127.0.0.1", server.port)
            bad_bytes = b"{not-valid-json"
            writer1.write(struct.pack("!I", len(bad_bytes)) + bad_bytes)
            await writer1.drain()
            writer1.close()
            await writer1.wait_closed()

            # 2. Oversized length header
            _, writer2 = await asyncio.open_connection("127.0.0.1", server.port)
            writer2.write(struct.pack("!I", 50 * 1024 * 1024))
            await writer2.drain()
            writer2.close()
            await writer2.wait_closed()

            await asyncio.sleep(0.05)

            # 3. Valid client still works cleanly
            client = AsyncTCPClient("CLIENT", logger)
            resp = await client.send_envelope(
                "127.0.0.1",
                server.port,
                WireEnvelope(msg_type="PING", sender_peer_id="CLIENT", payload={"ok": True}),
            )
            assert resp is not None
            assert resp.payload == {"ok": True}
        finally:
            await server.stop()

    asyncio.run(scenario())


def test_concurrent_tcp_clients_and_unreachable_timeout() -> None:
    async def scenario() -> None:
        logger = logging.getLogger("test.tcp.concurrent")

        async def handler(env: WireEnvelope, _ctx: PeerConnectionContext) -> WireEnvelope:
            await asyncio.sleep(0.02)
            return WireEnvelope(msg_type="PONG", sender_peer_id="SERVER", payload=env.payload)

        server = AsyncTCPServer("SERVER", "127.0.0.1", 0, handler, logger)
        await server.start()
        try:
            client = AsyncTCPClient("CLIENT", logger, connect_timeout=0.5, io_timeout=2.0)
            tasks = [
                client.send_envelope(
                    "127.0.0.1",
                    server.port,
                    WireEnvelope(msg_type="PING", sender_peer_id="CLIENT", payload={"idx": idx}),
                )
                for idx in range(15)
            ]
            responses = await asyncio.gather(*tasks)
            assert [r.payload["idx"] for r in responses if r is not None] == list(range(15))

            closed_port = _free_tcp_port()
            with pytest.raises(TCPTransportError):
                await client.send_envelope(
                    "127.0.0.1",
                    closed_port,
                    WireEnvelope(msg_type="PING", sender_peer_id="CLIENT", payload={}),
                )
        finally:
            await server.stop()

    asyncio.run(scenario())
