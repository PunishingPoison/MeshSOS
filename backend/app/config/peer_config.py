"""Peer configuration models, validation, and JSON loading."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from pydantic import BaseModel, Field, field_validator, model_validator

from app.config.settings import (
    CONFIGS_DIR,
    DEFAULT_DISCOVERY_INTERVAL_SEC,
    DEFAULT_HEARTBEAT_INTERVAL_SEC,
    DEFAULT_MAX_HOPS,
    DEFAULT_PEER_TIMEOUT_SEC,
    DEFAULT_PROTOCOL_VERSION,
    resolve_project_path,
)


class KnownPeerConfig(BaseModel):
    """Configuration for a known logical peer endpoint."""

    peer_id: str = Field(..., min_length=1, max_length=64)
    host: str = Field(default="127.0.0.1", min_length=1)
    tcp_port: int = Field(..., ge=1024, le=65535)
    udp_port: int = Field(..., ge=1024, le=65535)
    link_enabled: bool = Field(default=True)
    link_cost: float = Field(default=1.0, gt=0.0)


class SecurityConfig(BaseModel):
    """TLS and identity configuration for a peer."""

    tls_enabled: bool = Field(default=False)
    ca_cert_path: str = Field(default="backend/certificates/ca.crt")
    cert_path: str
    key_path: str
    cert_identity: str = Field(..., min_length=1)

    def resolved_ca_cert_path(self) -> Path:
        return resolve_project_path(self.ca_cert_path)

    def resolved_cert_path(self) -> Path:
        return resolve_project_path(self.cert_path)

    def resolved_key_path(self) -> Path:
        return resolve_project_path(self.key_path)


class PeerConfig(BaseModel):
    """Complete runtime configuration for a single independent MeshSOS peer."""

    peer_id: str = Field(..., min_length=1, max_length=64)
    host: str = Field(default="127.0.0.1", min_length=1)
    tcp_port: int = Field(..., ge=1024, le=65535)
    udp_port: int = Field(..., ge=1024, le=65535)
    control_port: int | None = Field(default=None, ge=1024, le=65535)
    db_path: str
    log_path: str
    protocol_version: str = Field(default=DEFAULT_PROTOCOL_VERSION)
    local_mode: bool = Field(default=True)
    heartbeat_interval_sec: float = Field(default=DEFAULT_HEARTBEAT_INTERVAL_SEC, gt=0.0)
    peer_timeout_sec: float = Field(default=DEFAULT_PEER_TIMEOUT_SEC, gt=0.0)
    discovery_interval_sec: float = Field(default=DEFAULT_DISCOVERY_INTERVAL_SEC, gt=0.0)
    max_hops: int = Field(default=DEFAULT_MAX_HOPS, ge=1, le=32)
    known_peers: list[KnownPeerConfig] = Field(default_factory=list)
    security: SecurityConfig

    @field_validator("peer_id")
    @classmethod
    def normalize_peer_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("peer_id must not be empty")
        return cleaned

    @model_validator(mode="after")
    def validate_peer_constraints(self) -> "PeerConfig":
        if self.tcp_port == self.udp_port:
            raise ValueError("tcp_port and udp_port must be distinct for a peer")

        if self.local_mode and self.host != "127.0.0.1":
            raise ValueError("In local_mode, peer host must bind to 127.0.0.1")

        if self.peer_timeout_sec <= self.heartbeat_interval_sec:
            raise ValueError("peer_timeout_sec must be greater than heartbeat_interval_sec")

        seen_known: set[str] = set()
        for kp in self.known_peers:
            if kp.peer_id == self.peer_id:
                raise ValueError(f"known_peers must not contain self ({self.peer_id})")
            if kp.peer_id in seen_known:
                raise ValueError(f"Duplicate known peer_id: {kp.peer_id}")
            seen_known.add(kp.peer_id)

        return self

    def resolved_db_path(self) -> Path:
        return resolve_project_path(self.db_path)

    def resolved_log_path(self) -> Path:
        return resolve_project_path(self.log_path)

    @property
    def effective_control_port(self) -> int:
        return self.control_port if self.control_port is not None else 0


def load_peer_config(config_path: str | Path) -> PeerConfig:
    """Load and validate a PeerConfig from a JSON file."""
    resolved = resolve_project_path(config_path)
    if not resolved.exists():
        raise FileNotFoundError(f"Peer configuration file not found: {resolved}")

    raw_data = json.loads(resolved.read_text(encoding="utf-8"))
    return PeerConfig.model_validate(raw_data)


def load_peer_config_by_id(peer_id: str) -> PeerConfig:
    """Load a peer config from configs/<peer_id_lower>.json."""
    filename = f"{peer_id.strip().lower()}.json"
    return load_peer_config(CONFIGS_DIR / filename)


def validate_cluster_uniqueness(configs: Iterable[PeerConfig]) -> None:
    """Ensure all peers in a deployment have unique IDs, ports, and DB paths."""
    peer_ids: set[str] = set()
    tcp_endpoints: set[tuple[str, int]] = set()
    udp_endpoints: set[tuple[str, int]] = set()
    db_paths: set[Path] = set()

    for cfg in configs:
        if cfg.peer_id in peer_ids:
            raise ValueError(f"Duplicate peer_id across cluster: {cfg.peer_id}")
        peer_ids.add(cfg.peer_id)

        tcp_ep = (cfg.host, cfg.tcp_port)
        if tcp_ep in tcp_endpoints:
            raise ValueError(f"Duplicate TCP endpoint across cluster: {tcp_ep}")
        tcp_endpoints.add(tcp_ep)

        udp_ep = (cfg.host, cfg.udp_port)
        if udp_ep in udp_endpoints:
            raise ValueError(f"Duplicate UDP endpoint across cluster: {udp_ep}")
        udp_endpoints.add(udp_ep)

        db_path = cfg.resolved_db_path()
        if db_path in db_paths:
            raise ValueError(f"Peers must not share a SQLite database: {db_path}")
        db_paths.add(db_path)
