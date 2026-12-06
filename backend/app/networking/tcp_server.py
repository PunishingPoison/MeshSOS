"""Asynchronous TCP server for MeshSOS peer-to-peer communication."""

from __future__ import annotations

import asyncio
import logging
import socket
import ssl
import sys
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.monitoring.event_logger import log_event
from app.networking.message_framing import FramingError, WireEnvelope, read_frame, write_frame


@dataclass(frozen=True)
class PeerConnectionContext:
    """Metadata about an active inbound TCP connection."""

    remote_addr: str
    authenticated_peer_id: str | None = None


FrameHandler = Callable[
    [WireEnvelope, PeerConnectionContext],
    Awaitable[WireEnvelope | None],
]

SecurityFailureCallback = Callable[[str, str], None]


def extract_authenticated_identity(writer: asyncio.StreamWriter) -> str | None:
    """Extract Common Name (CN) from a peer's verified TLS certificate, if present."""
    ssl_obj = writer.get_extra_info("ssl_object")
    if ssl_obj is None:
        return None
    cert = ssl_obj.getpeercert()
    if not cert:
        return None
    for rdn in cert.get("subject", ()):
        for key, value in rdn:
            if key == "commonName":
                return str(value)
    return None


class AsyncTCPServer:
    """Non-blocking asyncio TCP server with optional TLS 1.3 and framed envelope dispatch."""

    def __init__(
        self,
        peer_id: str,
        host: str,
        port: int,
        handler: FrameHandler,
        logger: logging.Logger,
        ssl_context: ssl.SSLContext | None = None,
        require_tls: bool = False,
        read_timeout: float = 10.0,
        on_security_failure: SecurityFailureCallback | None = None,
    ) -> None:
        self.peer_id = peer_id
        self.host = host
        self.port = port
        self.handler = handler
        self.logger = logger
        self.ssl_context = ssl_context
        self.require_tls = require_tls
        self.read_timeout = read_timeout
        self.on_security_failure = on_security_failure
        self._server: asyncio.AbstractServer | None = None
        self._active_tasks: set[asyncio.Task[None]] = set()

    @property
    def is_running(self) -> bool:
        return self._server is not None and self._server.is_serving()

    async def start(self) -> None:
        """Bind and start listening for incoming peer TCP connections."""
        if self._server is not None:
            return
        if self.require_tls and self.ssl_context is None:
            raise RuntimeError("TLS is required but no SSLContext was provided")

        if sys.platform == "win32":
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((self.host, self.port))
            sock.listen(128)
            sock.setblocking(False)
            self._server = await asyncio.start_server(
                self._accept_client,
                sock=sock,
                ssl=self.ssl_context,
            )
        else:
            self._server = await asyncio.start_server(
                self._accept_client,
                host=self.host,
                port=self.port,
                ssl=self.ssl_context,
                reuse_address=True,
            )
        # Update bound port if 0 was passed in tests
        sockets = self._server.sockets
        if sockets:
            self.port = sockets[0].getsockname()[1]

        log_event(
            self.logger,
            event_type="TCP_SERVER_STARTED",
            message=f"TCP server listening on {self.host}:{self.port}",
            details={"host": self.host, "port": self.port, "tls": self.ssl_context is not None},
        )

    async def stop(self) -> None:
        """Stop accepting new connections and cleanly cancel/await active client tasks."""
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

        for task in list(self._active_tasks):
            task.cancel()
        if self._active_tasks:
            await asyncio.gather(*self._active_tasks, return_exceptions=True)
            self._active_tasks.clear()

        log_event(
            self.logger,
            event_type="TCP_SERVER_STOPPED",
            message=f"TCP server on {self.host}:{self.port} stopped",
        )

    def _accept_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task = asyncio.create_task(self._handle_connection(reader, writer))
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)

    async def _handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        peername = writer.get_extra_info("peername")
        remote_addr = f"{peername[0]}:{peername[1]}" if peername else "unknown"
        auth_identity = extract_authenticated_identity(writer)
        ctx = PeerConnectionContext(
            remote_addr=remote_addr,
            authenticated_peer_id=auth_identity,
        )

        try:
            while True:
                envelope = await read_frame(reader, read_timeout=self.read_timeout)
                if envelope is None:
                    break

                if self.require_tls:
                    if auth_identity is None:
                        reason = f"Missing TLS peer certificate identity from {remote_addr}"
                        self._notify_security_failure("TLS_MISSING_IDENTITY", reason)
                        break
                    if auth_identity != envelope.sender_peer_id:
                        reason = (
                            f"Certificate identity {auth_identity} does not match "
                            f"claimed sender_peer_id {envelope.sender_peer_id}"
                        )
                        self._notify_security_failure("TLS_IDENTITY_MISMATCH", reason)
                        break

                response = await self.handler(envelope, ctx)
                if response is not None:
                    await write_frame(writer, response, write_timeout=self.read_timeout)
        except FramingError as exc:
            log_event(
                self.logger,
                event_type="TCP_FRAMING_ERROR",
                message=f"Rejected malformed TCP frame from {remote_addr}: {exc}",
                level=logging.WARNING,
                details={"remote_addr": remote_addr, "error": str(exc)},
            )
        except asyncio.TimeoutError:
            log_event(
                self.logger,
                event_type="TCP_READ_TIMEOUT",
                message=f"TCP connection timed out from {remote_addr}",
                level=logging.WARNING,
                details={"remote_addr": remote_addr},
            )
        except (ConnectionResetError, BrokenPipeError, OSError) as exc:
            log_event(
                self.logger,
                event_type="TCP_CONNECTION_ERROR",
                message=f"TCP connection closed with error from {remote_addr}: {exc}",
                level=logging.WARNING,
                details={"remote_addr": remote_addr, "error": str(exc)},
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log_event(
                self.logger,
                event_type="TCP_HANDLER_ERROR",
                message=f"Unexpected error handling TCP client {remote_addr}: {exc}",
                level=logging.ERROR,
                details={"remote_addr": remote_addr, "error": str(exc)},
            )
        finally:
            try:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), timeout=2.0)
            except Exception:
                pass

    def _notify_security_failure(self, event_type: str, reason: str) -> None:
        log_event(
            self.logger,
            event_type=event_type,
            message=reason,
            level=logging.WARNING,
        )
        if self.on_security_failure is not None:
            self.on_security_failure(event_type, reason)
