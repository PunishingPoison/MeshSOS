"""Asynchronous TCP client for MeshSOS peer-to-peer communication."""

from __future__ import annotations

import asyncio
import logging
import ssl

from app.monitoring.event_logger import log_event
from app.networking.message_framing import FramingError, WireEnvelope, read_frame, write_frame
from app.networking.tcp_server import extract_authenticated_identity


class TCPTransportError(Exception):
    """Raised when a TCP send/receive operation fails."""


class AsyncTCPClient:
    """Non-blocking asyncio TCP client with timeout handling and optional TLS 1.3."""

    def __init__(
        self,
        peer_id: str,
        logger: logging.Logger,
        ssl_context: ssl.SSLContext | None = None,
        require_tls: bool = False,
        connect_timeout: float = 5.0,
        io_timeout: float = 10.0,
    ) -> None:
        self.peer_id = peer_id
        self.logger = logger
        self.ssl_context = ssl_context
        self.require_tls = require_tls
        self.connect_timeout = connect_timeout
        self.io_timeout = io_timeout

    async def send_envelope(
        self,
        host: str,
        port: int,
        envelope: WireEnvelope,
        expected_peer_id: str | None = None,
        expect_response: bool = True,
    ) -> WireEnvelope | None:
        """Open a TCP/TLS connection, send a framed WireEnvelope, and optionally read a response."""
        if self.require_tls and self.ssl_context is None:
            raise TCPTransportError("TLS is required but no client SSLContext was configured")

        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(
                    host=host,
                    port=port,
                    ssl=self.ssl_context,
                    server_hostname=expected_peer_id if self.ssl_context is not None else None,
                ),
                timeout=self.connect_timeout,
            )

            if self.require_tls and expected_peer_id is not None:
                auth_id = extract_authenticated_identity(writer)
                if auth_id != expected_peer_id:
                    raise TCPTransportError(
                        f"TLS server identity mismatch: expected {expected_peer_id}, got {auth_id}"
                    )

            await write_frame(writer, envelope, write_timeout=self.io_timeout)
            if not expect_response:
                return None

            response = await read_frame(reader, read_timeout=self.io_timeout)
            if response is None:
                raise TCPTransportError(
                    f"Peer {host}:{port} closed connection without response (possible TLS/auth rejection)"
                )
            return response
        except (asyncio.TimeoutError, OSError, ssl.SSLError, FramingError, TCPTransportError) as exc:
            log_event(
                self.logger,
                event_type="TCP_SEND_FAILED",
                message=f"Failed to send TCP frame to {host}:{port}: {exc}",
                level=logging.WARNING,
                details={
                    "target_host": host,
                    "target_port": port,
                    "expected_peer_id": expected_peer_id,
                    "error": str(exc),
                },
            )
            raise TCPTransportError(f"TCP send to {host}:{port} failed: {exc}") from exc
        finally:
            if writer is not None:
                try:
                    writer.close()
                    await asyncio.wait_for(writer.wait_closed(), timeout=2.0)
                except Exception:
                    pass
