"""Application-wide path and runtime settings for MeshSOS."""

from pathlib import Path

# Resolve repository root assuming this file is at backend/app/config/settings.py
PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]
BACKEND_DIR: Path = PROJECT_ROOT / "backend"
CONFIGS_DIR: Path = PROJECT_ROOT / "configs"
DATA_DIR: Path = BACKEND_DIR / "data"
PIDS_DIR: Path = DATA_DIR / "pids"
LOGS_DIR: Path = DATA_DIR / "logs"

DEFAULT_PROTOCOL_VERSION: str = "1.0"
DEFAULT_HEARTBEAT_INTERVAL_SEC: float = 2.0
DEFAULT_PEER_TIMEOUT_SEC: float = 6.0
DEFAULT_DISCOVERY_INTERVAL_SEC: float = 2.0
DEFAULT_MAX_HOPS: int = 5


def resolve_project_path(raw_path: str | Path) -> Path:
    """Resolve a path relative to the repository root if not already absolute."""
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()
