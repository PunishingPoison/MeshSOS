"""Coordinates TCP server/client transport for a MeshSOS peer."""

from __future__ import annotations

import logging
import ssl

from app.networking.message_framing import WireEnvelope
from app.networking.tcp_client import AsyncTCPClient
from app.networking.tcp_server import AsyncTCPServer, FrameHandler, SecurityFailureCallback


class ConnectionManager:
    """Manages inbound and outbound peer TCP connections."""

    def __init__(
        self,
        peer_id: str,
        host: str,
        tcp_port: int,
        frame_handler: FrameHandler,
        logger: logging.Logger,
        server_ssl_context: ssl.SSLContext | None = None,
        client_ssl_context: ssl.SSLContext | None = None,
        require_tls: bool = False,
        on_security_failure: SecurityFailureCallback | None = None,
    ) -> None:
        self.peer_id = peer_id
        self.server = AsyncTCPServer(
            peer_id=peer_id,
            host=host,
            port=tcp_port,
            handler=frame_handler,
            logger=logger,
            ssl_context=server_ssl_context,
            require_tls=require_tls,
            on_security_failure=on_security_failure,
        )
        self.client = AsyncTCPClient(
            peer_id=peer_id,
            logger=logger,
            ssl_context=client_ssl_context,
            require_tls=require_tls,
        )

    async def start(self) -> None:
        await self.server.start()

    async def stop(self) -> None:
        await self.server.stop()

    async def send(
        self,
        host: str,
        port: int,
        msg_type: str,
        payload: dict,
        expected_peer_id: str | None = None,
        expect_response: bool = True,
    ) -> WireEnvelope | None:
        envelope = WireEnvelope(
            msg_type=msg_type,
            sender_peer_id=self.peer_id,
            payload=payload,
        )
        return await self.client.send_envelope(
            host=host,
            port=port,
            envelope=envelope,
            expected_peer_id=expected_peer_id,
            expect_response=expect_response,
        )
