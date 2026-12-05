"""Local CA and peer X.509 certificate generation and fingerprint helpers."""

from __future__ import annotations

import hashlib
import shutil
import ssl
import subprocess
from pathlib import Path

GIT_OPENSSL_FALLBACK = Path(r"C:\Program Files\Git\usr\bin\openssl.exe")


def find_openssl_executable() -> str:
    """Locate openssl on PATH or fall back to Git for Windows' bundled openssl.exe."""
    on_path = shutil.which("openssl")
    if on_path:
        return on_path
    if GIT_OPENSSL_FALLBACK.exists():
        return str(GIT_OPENSSL_FALLBACK)
    raise FileNotFoundError(
        "OpenSSL executable not found on PATH or at C:\\Program Files\\Git\\usr\\bin\\openssl.exe"
    )


def _run_openssl(openssl_bin: str, args: list[str], cwd: Path) -> None:
    proc = subprocess.run(
        [openssl_bin, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"OpenSSL failed ({' '.join(args)}): {proc.stderr or proc.stdout}")


def generate_ca(output_dir: Path, common_name: str = "MeshSOS-Root-CA") -> tuple[Path, Path]:
    """Generate a local root CA key and self-signed certificate."""
    output_dir.mkdir(parents=True, exist_ok=True)
    openssl_bin = find_openssl_executable()
    ca_key = output_dir / "ca.key"
    ca_crt = output_dir / "ca.crt"

    _run_openssl(openssl_bin, ["genrsa", "-out", str(ca_key), "2048"], output_dir)
    _run_openssl(
        openssl_bin,
        [
            "req",
            "-x509",
            "-new",
            "-nodes",
            "-key",
            str(ca_key),
            "-sha256",
            "-days",
            "365",
            "-subj",
            f"/CN={common_name}/O=MeshSOS",
            "-out",
            str(ca_crt),
        ],
        output_dir,
    )
    return ca_crt, ca_key


def generate_peer_certificate(
    output_dir: Path,
    peer_id: str,
    ca_crt: Path,
    ca_key: Path,
    filename_prefix: str | None = None,
) -> tuple[Path, Path]:
    """Generate a private key and CA-signed X.509 certificate for a peer with SANs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    openssl_bin = find_openssl_executable()
    prefix = filename_prefix or peer_id.lower()

    key_path = output_dir / f"{prefix}.key"
    csr_path = output_dir / f"{prefix}.csr"
    crt_path = output_dir / f"{prefix}.crt"
    ext_path = output_dir / f"{prefix}.ext"

    ext_path.write_text(
        "\n".join(
            [
                "basicConstraints=CA:FALSE",
                "keyUsage=digitalSignature,keyEncipherment",
                "extendedKeyUsage=serverAuth,clientAuth",
                f"subjectAltName=DNS:{peer_id},DNS:localhost,IP:127.0.0.1",
            ]
        ),
        encoding="utf-8",
    )

    try:
        _run_openssl(openssl_bin, ["genrsa", "-out", str(key_path), "2048"], output_dir)
        _run_openssl(
            openssl_bin,
            [
                "req",
                "-new",
                "-key",
                str(key_path),
                "-subj",
                f"/CN={peer_id}/O=MeshSOS",
                "-out",
                str(csr_path),
            ],
            output_dir,
        )
        _run_openssl(
            openssl_bin,
            [
                "x509",
                "-req",
                "-in",
                str(csr_path),
                "-CA",
                str(ca_crt),
                "-CAkey",
                str(ca_key),
                "-CAcreateserial",
                "-out",
                str(crt_path),
                "-days",
                "365",
                "-sha256",
                "-extfile",
                str(ext_path),
            ],
            output_dir,
        )
    finally:
        for temp in (csr_path, ext_path):
            if temp.exists():
                temp.unlink()

    return crt_path, key_path


def generate_cluster_certificates(output_dir: Path) -> dict[str, tuple[Path, Path]]:
    """Generate ca.crt and certificates for PEER_A, PEER_B, and PEER_C."""
    ca_crt, ca_key = generate_ca(output_dir)
    certs: dict[str, tuple[Path, Path]] = {"CA": (ca_crt, ca_key)}
    for peer_id in ("PEER_A", "PEER_B", "PEER_C"):
        certs[peer_id] = generate_peer_certificate(output_dir, peer_id, ca_crt, ca_key)
    return certs


def get_certificate_sha256_fingerprint(cert_path: Path) -> str | None:
    """Return SHA-256 hex fingerprint of a PEM certificate file."""
    if not cert_path.exists():
        return None
    pem_text = cert_path.read_text(encoding="utf-8")
    der_bytes = ssl.PEM_cert_to_DER_cert(pem_text)
    return hashlib.sha256(der_bytes).hexdigest()
