"""Loopback-only local HTTP/JSON control interface exposed by each independent PeerNode."""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import sys
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlparse

from app.monitoring.event_logger import log_event

if TYPE_CHECKING:
    from app.main import PeerNode


class PeerControlServer:
    """Lightweight loopback-only (127.0.0.1) HTTP/JSON API for dashboard-to-peer control."""

    def __init__(self, node: "PeerNode", port: int) -> None:
        self.node = node
        self.host = "127.0.0.1"
        self.port = port
        self._server: asyncio.AbstractServer | None = None

    async def start(self) -> None:
        if self._server is not None:
            return
        if sys.platform == "win32":
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((self.host, self.port))
            sock.listen(64)
            sock.setblocking(False)
            self._server = await asyncio.start_server(self._handle_client, sock=sock)
        else:
            self._server = await asyncio.start_server(
                self._handle_client,
                host=self.host,
                port=self.port,
                reuse_address=True,
            )
        sockets = self._server.sockets
        if sockets:
            self.port = sockets[0].getsockname()[1]
        log_event(
            self.node.logger,
            event_type="CONTROL_SERVER_STARTED",
            message=f"Loopback peer control server listening on 127.0.0.1:{self.port}",
        )

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            raw_head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5.0)
            head_text = raw_head.decode("utf-8", errors="replace")
            lines = head_text.split("\r\n")
            if not lines or " " not in lines[0]:
                await self._send_json(writer, 400, {"error": "Invalid HTTP request"})
                return

            parts = lines[0].split(" ")
            method = parts[0].upper()
            target = parts[1]

            headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            content_length = int(headers.get("content-length", "0"))
            body_obj: dict[str, Any] = {}
            if content_length > 0:
                if content_length > 1024 * 1024:
                    await self._send_json(writer, 413, {"error": "Payload too large"})
                    return
                raw_body = await asyncio.wait_for(reader.readexactly(content_length), timeout=5.0)
                body_obj = json.loads(raw_body.decode("utf-8"))

            status_code, resp_body = await self._dispatch(method, target, body_obj)
            await self._send_json(writer, status_code, resp_body)
        except asyncio.IncompleteReadError as exc:
            if len(exc.partial) > 0:
                log_event(
                    self.node.logger,
                    event_type="CONTROL_SERVER_ERROR",
                    message=f"Incomplete control request: {exc}",
                    level=logging.WARNING,
                )
        except Exception as exc:
            log_event(
                self.node.logger,
                event_type="CONTROL_SERVER_ERROR",
                message=f"Control request error: {exc}",
                level=logging.WARNING,
            )
            try:
                await self._send_json(writer, 500, {"error": str(exc)})
            except Exception:
                pass
        finally:
            try:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), timeout=1.0)
            except Exception:
                pass

    async def _send_json(
        self, writer: asyncio.StreamWriter, status_code: int, payload: Any
    ) -> None:
        reason = {200: "OK", 201: "Created", 400: "Bad Request", 404: "Not Found", 413: "Too Large", 500: "Error"}.get(
            status_code, "OK"
        )
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        response = (
            f"HTTP/1.1 {status_code} {reason}\r\n"
            f"Content-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\n"
            f"Connection: close\r\n\r\n"
        ).encode("ascii") + body
        writer.write(response)
        await writer.drain()

    async def _dispatch(
        self, method: str, target: str, body: dict[str, Any]
    ) -> tuple[int, Any]:
        parsed = urlparse(target)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if method == "GET" and path == "/control/status":
            return 200, self.node.get_status_snapshot()

        if method == "GET" and path == "/control/messages":
            limit = int(qs.get("limit", ["100"])[0])
            return 200, {"messages": self.node.message_manager.repo.list_messages(limit=limit)}

        if method == "GET" and path.startswith("/control/messages/"):
            msg_id = path.removeprefix("/control/messages/")
            msg = self.node.message_manager.repo.get_message(msg_id)
            if msg is None:
                return 404, {"error": f"Message {msg_id} not found"}
            return 200, msg

        if method == "POST" and path == "/control/messages/send":
            dest = str(body.get("destination_id", "")).strip()
            payload = str(body.get("payload", ""))
            priority = str(body.get("priority", "NORMAL")).upper()
            ttl_raw = body.get("ttl_seconds")
            ttl = float(ttl_raw) if ttl_raw is not None else None
            if not dest or not payload.strip():
                return 400, {"error": "destination_id and non-empty payload are required"}
            result = await self.node.message_manager.send_message(
                destination_id=dest,
                payload=payload,
                priority=priority,
                ttl_seconds=ttl,
            )
            return 201, result

        if method == "GET" and path == "/control/events":
            limit = int(qs.get("limit", ["100"])[0])
            return 200, {
                "events": self.node.db.list_events(limit=limit),
                "udp_packets": self.node.udp_discovery.recent_packets[-limit:],
            }

        if method == "POST" and path == "/control/links":
            peer_a = str(body.get("peer_a", "")).strip()
            peer_b = str(body.get("peer_b", "")).strip()
            enabled = bool(body.get("enabled", True))
            cost_raw = body.get("cost")
            cost = float(cost_raw) if cost_raw is not None else None
            if not peer_a or not peer_b:
                return 400, {"error": "peer_a and peer_b are required"}
            self.node.set_logical_link(peer_a, peer_b, enabled=enabled, cost=cost)
            return 200, {
                "links": self.node.network_graph.list_links(),
                "routes": self.node.routing_table.list_routes(),
            }

        if method == "POST" and path == "/control/shutdown":
            asyncio.get_running_loop().call_later(0.05, self.node.request_shutdown)
            return 200, {"status": "shutting_down", "peer_id": self.node.config.peer_id}

        return 404, {"error": f"Unknown control route: {method} {path}"}
