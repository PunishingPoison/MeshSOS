"""Phase 7 acceptance tests: TLS 1.3 mutual authentication, untrusted rejection, and SHA-256 integrity."""

from __future__ import annotations

import asyncio
import logging
import ssl
from pathlib import Path

import pytest

from app.config.peer_config import KnownPeerConfig, PeerConfig, SecurityConfig
from app.main import PeerNode
from app.messaging.message_model import MeshMessage
from app.networking.message_framing import WireEnvelope
from app.networking.tcp_client import AsyncTCPClient, TCPTransportError
from app.security.certificate_manager import (
    generate_ca,
    generate_cluster_certificates,
    generate_peer_certificate,
)
from app.security.tls_context import create_client_ssl_context
from tests.test_phase3_discovery import _free_ports, _wait_until


def _build_tls_configs(tmp_path: Path, cert_dir: Path) -> dict[str, PeerConfig]:
    endpoints = {pid: _free_ports() for pid in ("PEER_A", "PEER_B", "PEER_C")}
    configs: dict[str, PeerConfig] = {}
    for pid in ("PEER_A", "PEER_B", "PEER_C"):
        tcp_p, udp_p = endpoints[pid]
        known = [
            KnownPeerConfig(
                peer_id=other,
                host="127.0.0.1",
                tcp_port=endpoints[other][0],
                udp_port=endpoints[other][1],
            )
            for other in ("PEER_A", "PEER_B", "PEER_C")
            if other != pid
        ]
        configs[pid] = PeerConfig(
            peer_id=pid,
            host="127.0.0.1",
            tcp_port=tcp_p,
            udp_port=udp_p,
            db_path=str(tmp_path / f"{pid.lower()}.db"),
            log_path=str(tmp_path / f"{pid.lower()}.log"),
            heartbeat_interval_sec=0.2,
            peer_timeout_sec=0.7,
            discovery_interval_sec=0.2,
            known_peers=known,
            security=SecurityConfig(
                tls_enabled=True,
                ca_cert_path=str(cert_dir / "ca.crt"),
                cert_path=str(cert_dir / f"{pid.lower()}.crt"),
                key_path=str(cert_dir / f"{pid.lower()}.key"),
                cert_identity=pid,
            ),
        )
    return configs


def test_tls13_mutual_auth_and_security_rejections(tmp_path: Path) -> None:
    cert_dir = tmp_path / "certs"
    generate_cluster_certificates(cert_dir)

    # Generate an untrusted CA & cert to test rejection
    rogue_dir = tmp_path / "rogue"
    rogue_ca_crt, rogue_ca_key = generate_ca(rogue_dir, common_name="Rogue-CA")
    rogue_crt, rogue_key = generate_peer_certificate(
        rogue_dir, "PEER_A", rogue_ca_crt, rogue_ca_key, filename_prefix="rogue_peer"
    )

    async def scenario() -> None:
        configs = _build_tls_configs(tmp_path, cert_dir)
        node_a = PeerNode(configs["PEER_A"], pid_dir=tmp_path)
        node_b = PeerNode(configs["PEER_B"], pid_dir=tmp_path)
        node_c = PeerNode(configs["PEER_C"], pid_dir=tmp_path)

        await node_a.start()
        await node_b.start()
        await node_c.start()
        try:
            await _wait_until(
                lambda: node_a.registry.online_peer_ids() == {"PEER_B", "PEER_C"}
                and node_c.registry.online_peer_ids() == {"PEER_A", "PEER_B"}
            )

            # 1. Verify negotiated TLS version is strictly TLSv1.3
            client_ssl = create_client_ssl_context(
                cert_dir / "ca.crt", cert_dir / "peer_a.crt", cert_dir / "peer_a.key"
            )
            reader, writer = await asyncio.open_connection(
                "127.0.0.1",
                configs["PEER_B"].tcp_port,
                ssl=client_ssl,
                server_hostname="PEER_B",
            )
            ssl_obj = writer.get_extra_info("ssl_object")
            assert ssl_obj is not None
            assert ssl_obj.version() == "TLSv1.3"
            writer.close()
            await writer.wait_closed()

            # 2. Trusted peers deliver message end-to-end over TLS 1.3 (multi-hop via B)
            node_a.set_logical_link("PEER_A", "PEER_C", enabled=False)
            node_b.set_logical_link("PEER_A", "PEER_C", enabled=False)
            node_c.set_logical_link("PEER_A", "PEER_C", enabled=False)

            sent = await node_a.message_manager.send_message("PEER_C", "Encrypted TLS 1.3 SOS")
            msg_id = sent["message_id"]
            await _wait_until(
                lambda: (node_a.message_manager.repo.get_message(msg_id) or {}).get("status")
                == "DELIVERED"
            )

            # 3. Untrusted certificate is rejected during mTLS handshake
            untrusted_ssl = create_client_ssl_context(cert_dir / "ca.crt", rogue_crt, rogue_key)
            untrusted_client = AsyncTCPClient("ROGUE", logging.getLogger("test.rogue"), ssl_context=untrusted_ssl, require_tls=True)
            with pytest.raises(TCPTransportError):
                await untrusted_client.send_envelope(
                    "127.0.0.1",
                    configs["PEER_B"].tcp_port,
                    WireEnvelope(msg_type="PING", sender_peer_id="PEER_A", payload={}),
                    expected_peer_id="PEER_B",
                )

            # 4. Spoofed sender_peer_id (PEER_A cert claiming sender_peer_id="PEER_C") is rejected
            trusted_a_client = AsyncTCPClient("PEER_A", logging.getLogger("test.spoof"), ssl_context=client_ssl, require_tls=True)
            with pytest.raises(TCPTransportError):
                await trusted_a_client.send_envelope(
                    "127.0.0.1",
                    configs["PEER_B"].tcp_port,
                    WireEnvelope(msg_type="PING", sender_peer_id="PEER_C", payload={}),
                    expected_peer_id="PEER_B",
                )
            assert node_b.security_failure_count >= 1

            # 5. Plaintext client is rejected by TLS server (never silently falls back)
            plain_client = AsyncTCPClient("PLAIN", logging.getLogger("test.plain"), ssl_context=None, require_tls=False)
            with pytest.raises(TCPTransportError):
                await plain_client.send_envelope(
                    "127.0.0.1",
                    configs["PEER_B"].tcp_port,
                    WireEnvelope(msg_type="PING", sender_peer_id="PEER_A", payload={}),
                )

            # 6. Modified message content fails SHA-256 integrity validation over TLS
            msg = MeshMessage.create("PEER_A", "PEER_C", "Authentic payload")
            tampered = msg.model_copy(update={"hop_count": 1, "payload": "Tampered payload"}).model_dump(mode="json")
            tamper_resp = await node_a.connection_manager.send(
                "127.0.0.1",
                configs["PEER_B"].tcp_port,
                "DATA",
                tampered,
                expected_peer_id="PEER_B",
            )
            assert tamper_resp is not None
            assert tamper_resp.payload["ack_type"] == "FAILED"
            assert tamper_resp.payload["details"]["error_code"] == "CHECKSUM_MISMATCH"
        finally:
            await node_a.stop()
            await node_b.stop()
            await node_c.stop()

    asyncio.run(scenario())
