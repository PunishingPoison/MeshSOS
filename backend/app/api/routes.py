"""FastAPI REST API routes and state aggregation helpers for MeshSOS."""

from __future__ import annotations

import asyncio
import json
import socket
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.monitoring.metrics import aggregate_metrics
from app.process_manager.peer_process_manager import PeerProcessManager
from app.storage.database import utc_now_iso


def detect_lan_ip() -> str:
    """Detect the host's active local LAN IPv4 address at runtime without hardcoding."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = str(info[4][0])
            if not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


class SendMessageRequest(BaseModel):
    source_id: str = Field(..., min_length=1, max_length=64)
    destination_id: str = Field(..., min_length=1, max_length=64)
    payload: str = Field(..., min_length=1, max_length=65536)
    priority: str = Field(default="NORMAL", pattern="^(NORMAL|HIGH)$")
    ttl_seconds: float | None = Field(default=None, gt=0.0, le=86400.0)


class LinkToggleRequest(BaseModel):
    peer_a: str = Field(..., min_length=1, max_length=64)
    peer_b: str = Field(..., min_length=1, max_length=64)
    cost: float | None = Field(default=None, gt=0.0)


async def collect_per_peer_messages(
    pm: PeerProcessManager, reachable_peer_ids: list[str] | None = None
) -> dict[str, list[dict[str, Any]]]:
    """Return each peer's own SQLite message history keyed by peer_id."""
    peer_ids = reachable_peer_ids if reachable_peer_ids is not None else pm.list_peer_ids()
    if not peer_ids:
        return {}
    responses = await asyncio.gather(
        *(pm.query_peer(pid, "GET", "/control/messages?limit=200") for pid in peer_ids)
    )
    per_peer: dict[str, list[dict[str, Any]]] = {}
    for pid, resp in zip(peer_ids, responses):
        if resp and "messages" in resp:
            per_peer[pid] = resp["messages"]
    return per_peer


async def collect_aggregated_messages(
    pm: PeerProcessManager, reachable_peer_ids: list[str] | None = None
) -> list[dict[str, Any]]:
    """Query reachable peers and merge message views by message_id."""
    peer_ids = reachable_peer_ids if reachable_peer_ids is not None else pm.list_peer_ids()
    if not peer_ids:
        return []
    responses = await asyncio.gather(
        *(pm.query_peer(pid, "GET", "/control/messages?limit=200") for pid in peer_ids)
    )
    status_rank = {
        "DELIVERED": 6,
        "EXPIRED": 5,
        "FAILED": 4,
        "STORED": 3,
        "FORWARDED": 2,
        "SENT": 1,
        "CREATED": 0,
    }
    merged: dict[str, dict[str, Any]] = {}
    for pid, resp in zip(peer_ids, responses):
        if not resp or "messages" not in resp:
            continue
        for msg in resp["messages"]:
            mid = msg["message_id"]
            existing = merged.get(mid)
            if existing is None:
                merged[mid] = {**msg, "observed_on": [pid]}
                continue

            observed = set(existing.get("observed_on", []))
            observed.add(pid)
            existing_rank = status_rank.get(existing.get("status", ""), -1)
            new_rank = status_rank.get(msg.get("status", ""), -1)

            # Prefer higher lifecycle status or destination/sender authoritative view
            best = dict(msg) if new_rank > existing_rank else dict(existing)
            if len(msg.get("route_trace", [])) > len(best.get("route_trace", [])):
                best["route_trace"] = msg["route_trace"]
            if best.get("latency_ms") is None and msg.get("latency_ms") is not None:
                best["latency_ms"] = msg["latency_ms"]
            best["hop_count"] = max(int(existing.get("hop_count", 0)), int(msg.get("hop_count", 0)))
            best["observed_on"] = sorted(observed)
            merged[mid] = best

    return sorted(
        merged.values(),
        key=lambda m: (0 if m.get("priority") == "HIGH" else 1, m.get("created_at", "")),
        reverse=False,
    )


async def collect_aggregated_events(
    pm: PeerProcessManager,
    limit: int = 150,
    reachable_peer_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Query reachable peers and merge recent delivery events and UDP packets."""
    peer_ids = reachable_peer_ids if reachable_peer_ids is not None else pm.list_peer_ids()
    if not peer_ids:
        return {"events": [], "udp_packets": []}
    responses = await asyncio.gather(
        *(pm.query_peer(pid, "GET", f"/control/events?limit={limit}") for pid in peer_ids)
    )
    all_events: list[dict[str, Any]] = []
    all_udp: list[dict[str, Any]] = []
    for pid, resp in zip(peer_ids, responses):
        if not resp or "_http_error" in resp:
            continue
        for ev in resp.get("events", []):
            parsed_ev = dict(ev)
            if isinstance(parsed_ev.get("details"), str):
                try:
                    parsed_ev["details"] = json.loads(parsed_ev["details"])
                except Exception:
                    pass
            all_events.append(parsed_ev)
        for pkt in resp.get("udp_packets", []):
            all_udp.append({"receiver_peer": pid, **pkt})

    all_events.sort(key=lambda e: e.get("event_timestamp", ""), reverse=True)
    all_udp.sort(key=lambda p: p.get("timestamp", ""), reverse=True)
    return {"events": all_events[:limit], "udp_packets": all_udp[:limit]}


async def build_dashboard_snapshot(pm: PeerProcessManager) -> dict[str, Any]:
    """Build full dashboard state snapshot for REST and WebSocket consumers."""
    statuses = await pm.get_all_statuses()
    reachable_ids = [s["peer_id"] for s in statuses if s.get("reachable")]
    per_peer_messages, ev_bundle = await asyncio.gather(
        collect_per_peer_messages(pm, reachable_peer_ids=reachable_ids),
        collect_aggregated_events(pm, limit=150, reachable_peer_ids=reachable_ids),
    )

    # Merge aggregated messages from already-fetched per_peer_messages without redundant HTTP calls
    status_rank = {
        "DELIVERED": 6,
        "EXPIRED": 5,
        "FAILED": 4,
        "STORED": 3,
        "FORWARDED": 2,
        "SENT": 1,
        "CREATED": 0,
    }
    merged: dict[str, dict[str, Any]] = {}
    for pid, msgs in per_peer_messages.items():
        for msg in msgs:
            mid = msg["message_id"]
            existing = merged.get(mid)
            if existing is None:
                merged[mid] = {**msg, "observed_on": [pid]}
                continue
            observed = set(existing.get("observed_on", []))
            observed.add(pid)
            existing_rank = status_rank.get(existing.get("status", ""), -1)
            new_rank = status_rank.get(msg.get("status", ""), -1)
            best = dict(msg) if new_rank > existing_rank else dict(existing)
            if len(msg.get("route_trace", [])) > len(best.get("route_trace", [])):
                best["route_trace"] = msg["route_trace"]
            if best.get("latency_ms") is None and msg.get("latency_ms") is not None:
                best["latency_ms"] = msg["latency_ms"]
            best["hop_count"] = max(int(existing.get("hop_count", 0)), int(msg.get("hop_count", 0)))
            best["observed_on"] = sorted(observed)
            merged[mid] = best

    messages = sorted(
        merged.values(),
        key=lambda m: (0 if m.get("priority") == "HIGH" else 1, m.get("created_at", "")),
        reverse=False,
    )
    topology = build_topology_payload(pm, statuses)
    metrics = aggregate_metrics(statuses, messages, ev_bundle["events"])
    return {
        "timestamp": utc_now_iso(),
        "peers": statuses,
        "messages": messages,
        "peer_messages": per_peer_messages,
        "topology": topology,
        "events": ev_bundle["events"],
        "udp_packets": ev_bundle["udp_packets"],
        "metrics": metrics,
    }


def build_topology_payload(
    pm: PeerProcessManager, statuses: list[dict[str, Any]]
) -> dict[str, Any]:
    """Build nodes, logical links, and active routes from live peer snapshots."""
    status_by_id = {s["peer_id"]: s for s in statuses}
    default_positions = {
        "PEER_A": {"x": 240, "y": 30},
        "PEER_B": {"x": 115, "y": 215},
        "PEER_C": {"x": 385, "y": 215},
    }
    nodes = []
    for pid in pm.list_peer_ids():
        s = status_by_id.get(pid, {})
        nodes.append(
            {
                "id": pid,
                "label": pid.replace("_", " "),
                "status": "ONLINE" if s.get("reachable") else "OFFLINE",
                "tcp_port": s.get("tcp_port"),
                "udp_port": s.get("udp_port"),
                "pending_count": s.get("pending_count", 0),
                "position": default_positions.get(pid, {"x": 200, "y": 150}),
            }
        )

    # Merge link state from first reachable peer (or config defaults)
    link_map: dict[tuple[str, str], dict[str, Any]] = {}
    for s in statuses:
        if not s.get("reachable"):
            continue
        for lnk in s.get("links", []):
            key = tuple(sorted((lnk["source"], lnk["target"])))
            link_map[key] = {
                "id": f"{key[0]}-{key[1]}",
                "source": key[0],
                "target": key[1],
                "enabled": lnk["enabled"],
                "cost": lnk["cost"],
                "active": (
                    lnk["enabled"]
                    and status_by_id.get(key[0], {}).get("reachable", False)
                    and status_by_id.get(key[1], {}).get("reachable", False)
                ),
            }
        break

    if not link_map:
        peer_ids = pm.list_peer_ids()
        for i in range(len(peer_ids)):
            for j in range(i + 1, len(peer_ids)):
                u, v = sorted((peer_ids[i], peer_ids[j]))
                link_map[(u, v)] = {
                    "id": f"{u}-{v}",
                    "source": u,
                    "target": v,
                    "enabled": True,
                    "cost": 1.0,
                    "active": False,
                }

    routes = []
    route_history = []
    for s in statuses:
        if s.get("reachable"):
            routes.extend(s.get("routes", []))
            for h in s.get("route_history", []):
                route_history.append({"peer_id": s["peer_id"], **h})

    route_history.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    return {
        "nodes": nodes,
        "links": sorted(link_map.values(), key=lambda x: x["id"]),
        "routes": routes,
        "route_history": route_history[:50],
    }


def create_api_router() -> APIRouter:
    router = APIRouter(prefix="/api")

    def _pm(request: Request) -> PeerProcessManager:
        return request.app.state.process_manager

    def _ws(request: Request):
        return request.app.state.ws_manager

    async def _broadcast_now(request: Request) -> None:
        pm = _pm(request)
        ws = _ws(request)
        if ws.client_count > 0:
            snapshot = await build_dashboard_snapshot(pm)
            await ws.broadcast({"type": "STATE_UPDATE", "data": snapshot})

    @router.get("/health")
    async def health(request: Request) -> dict[str, Any]:
        pm = _pm(request)
        statuses = await pm.get_all_statuses()
        lan_ip = detect_lan_ip()
        port = getattr(request.app.state, "dashboard_port", 8000)
        return {
            "status": "ok",
            "timestamp": utc_now_iso(),
            "lan_ip": lan_ip,
            "dashboard_port": port,
            "dashboard_url": f"http://{lan_ip}:{port}",
            "peers_online": sum(1 for s in statuses if s.get("reachable")),
            "total_peers": len(statuses),
        }

    @router.get("/snapshot")
    async def get_snapshot(request: Request) -> dict[str, Any]:
        return await build_dashboard_snapshot(_pm(request))

    @router.get("/peers")
    async def list_peers(request: Request) -> dict[str, Any]:
        pm = _pm(request)
        statuses = await pm.get_all_statuses()
        online = sum(1 for s in statuses if s.get("reachable"))
        return {
            "peers": statuses,
            "summary": {
                "total": len(statuses),
                "online": online,
                "offline": len(statuses) - online,
            },
        }

    @router.get("/peers/{peer_id}")
    async def get_peer(peer_id: str, request: Request) -> dict[str, Any]:
        pm = _pm(request)
        try:
            return await pm.get_peer_status(peer_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/peers/{peer_id}/messages")
    async def get_peer_messages(peer_id: str, request: Request) -> dict[str, Any]:
        pm = _pm(request)
        try:
            pid = pm.validate_peer_id(peer_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        resp = await pm.query_peer(pid, "GET", "/control/messages?limit=200")
        if resp is None:
            return {"peer_id": pid, "reachable": False, "messages": []}
        return {"peer_id": pid, "reachable": True, "messages": resp.get("messages", [])}

    @router.post("/peers/start-all")
    async def start_all_peers(request: Request) -> dict[str, Any]:
        pm = _pm(request)
        peers = await pm.start_all()
        await _broadcast_now(request)
        return {"peers": peers}

    @router.post("/peers/stop-all")
    async def stop_all_peers(request: Request) -> dict[str, Any]:
        pm = _pm(request)
        peers = await pm.stop_all()
        await _broadcast_now(request)
        return {"peers": peers}

    @router.post("/peers/{peer_id}/start")
    async def start_peer(peer_id: str, request: Request) -> dict[str, Any]:
        pm = _pm(request)
        try:
            res = await pm.start_peer(peer_id)
            await _broadcast_now(request)
            return res
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/peers/{peer_id}/stop")
    async def stop_peer(peer_id: str, request: Request) -> dict[str, Any]:
        pm = _pm(request)
        try:
            res = await pm.stop_peer(peer_id)
            await _broadcast_now(request)
            return res
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/peers/{peer_id}/restart")
    async def restart_peer(peer_id: str, request: Request) -> dict[str, Any]:
        pm = _pm(request)
        try:
            res = await pm.restart_peer(peer_id)
            await _broadcast_now(request)
            return res
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/messages")
    async def get_messages(request: Request) -> dict[str, Any]:
        messages = await collect_aggregated_messages(_pm(request))
        return {"messages": messages}

    @router.get("/messages/{message_id}")
    async def get_message(message_id: str, request: Request) -> dict[str, Any]:
        messages = await collect_aggregated_messages(_pm(request))
        for msg in messages:
            if msg["message_id"] == message_id:
                return msg
        raise HTTPException(status_code=404, detail=f"Message {message_id} not found")

    @router.post("/messages/send")
    async def send_message(body: SendMessageRequest, request: Request) -> dict[str, Any]:
        pm = _pm(request)
        try:
            src = pm.validate_peer_id(body.source_id)
            dst = pm.validate_peer_id(body.destination_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if src == dst:
            raise HTTPException(status_code=400, detail="Source and destination must be different")

        res = await pm.query_peer(
            src,
            "POST",
            "/control/messages/send",
            json_body={
                "destination_id": dst,
                "payload": body.payload,
                "priority": body.priority,
                "ttl_seconds": body.ttl_seconds,
            },
        )
        if res is None:
            raise HTTPException(
                status_code=503,
                detail=f"Source peer {src} is currently offline or unreachable",
            )
        if "_http_error" in res:
            raise HTTPException(status_code=res["_http_error"], detail=res.get("error", "Send failed"))

        await _broadcast_now(request)
        return res

    @router.get("/network/topology")
    async def get_topology(request: Request) -> dict[str, Any]:
        pm = _pm(request)
        statuses = await pm.get_all_statuses()
        return build_topology_payload(pm, statuses)

    @router.get("/network/routes")
    async def get_routes(request: Request) -> dict[str, Any]:
        pm = _pm(request)
        statuses = await pm.get_all_statuses()
        topo = build_topology_payload(pm, statuses)
        return {"routes": topo["routes"], "route_history": topo["route_history"]}

    async def _toggle_link(body: LinkToggleRequest, enabled: bool, request: Request) -> dict[str, Any]:
        pm = _pm(request)
        try:
            a = pm.validate_peer_id(body.peer_a)
            b = pm.validate_peer_id(body.peer_b)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if a == b:
            raise HTTPException(status_code=400, detail="Cannot toggle self-link")

        await asyncio.gather(
            *(
                pm.query_peer(
                    pid,
                    "POST",
                    "/control/links",
                    json_body={"peer_a": a, "peer_b": b, "enabled": enabled, "cost": body.cost},
                )
                for pid in pm.list_peer_ids()
            )
        )
        statuses = await pm.get_all_statuses()
        await _broadcast_now(request)
        return build_topology_payload(pm, statuses)

    @router.post("/network/links/enable")
    async def enable_link(body: LinkToggleRequest, request: Request) -> dict[str, Any]:
        return await _toggle_link(body, True, request)

    @router.post("/network/links/disable")
    async def disable_link(body: LinkToggleRequest, request: Request) -> dict[str, Any]:
        return await _toggle_link(body, False, request)

    @router.get("/events")
    async def get_events(request: Request, limit: int = 150) -> dict[str, Any]:
        return await collect_aggregated_events(_pm(request), limit=min(max(limit, 1), 500))

    @router.get("/metrics")
    async def get_metrics(request: Request) -> dict[str, Any]:
        pm = _pm(request)
        statuses = await pm.get_all_statuses()
        messages = await collect_aggregated_messages(pm)
        ev_bundle = await collect_aggregated_events(pm, limit=300)
        return aggregate_metrics(statuses, messages, ev_bundle["events"])

    return router
