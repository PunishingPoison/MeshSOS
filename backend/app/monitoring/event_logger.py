"""Structured JSON logging for independent MeshSOS peer processes."""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON objects with peer context."""

    def __init__(self, peer_id: str) -> None:
        super().__init__()
        self.peer_id = peer_id
        self.pid = os.getpid()

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "peer_id": self.peer_id,
            "pid": self.pid,
            "logger": record.name,
            "event": getattr(record, "event_type", "LOG"),
            "message": record.getMessage(),
        }
        details = getattr(record, "details", None)
        if details is not None:
            payload["details"] = details
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_peer_logger(peer_id: str, log_path: Path | None = None, level: int = logging.INFO) -> logging.Logger:
    """Configure a dedicated logger for a peer process with stdout and optional file output."""
    logger = logging.getLogger(f"meshsos.{peer_id}")
    logger.setLevel(level)
    logger.propagate = False

    # Reset existing handlers if reconfigured in tests
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = StructuredJsonFormatter(peer_id=peer_id)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def log_event(
    logger: logging.Logger,
    event_type: str,
    message: str,
    level: int = logging.INFO,
    details: dict[str, Any] | None = None,
) -> None:
    """Emit a structured log record with event_type and optional details."""
    logger.log(level, message, extra={"event_type": event_type, "details": details})
