"""TLS 1.3 mutual-authentication SSLContext builders."""

from __future__ import annotations

import ssl
from pathlib import Path


def _validate_cert_files(ca_cert_path: Path, cert_path: Path, key_path: Path) -> None:
    for label, path in (
        ("CA certificate", ca_cert_path),
        ("Peer certificate", cert_path),
        ("Peer private key", key_path),
    ):
        if not path.exists():
            raise FileNotFoundError(f"{label} not found at {path}")


def create_server_ssl_context(
    ca_cert_path: Path,
    cert_path: Path,
    key_path: Path,
) -> ssl.SSLContext:
    """Create a TLS 1.3 server SSLContext requiring mutual client certificate verification."""
    _validate_cert_files(ca_cert_path, cert_path, key_path)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(cafile=str(ca_cert_path))
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx


def create_client_ssl_context(
    ca_cert_path: Path,
    cert_path: Path,
    key_path: Path,
) -> ssl.SSLContext:
    """Create a TLS 1.3 client SSLContext with mutual authentication and hostname verification."""
    _validate_cert_files(ca_cert_path, cert_path, key_path)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.check_hostname = True
    ctx.load_verify_locations(cafile=str(ca_cert_path))
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx
