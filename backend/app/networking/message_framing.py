"""Length-prefixed UTF-8 JSON message framing for TCP byte streams."""

from __future__ import annotations

import asyncio
import json
import struct
from typing import Any

from pydantic import BaseModel, Field

HEADER_FORMAT = "!I"  # 4-byte unsigned integer in network byte order
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
MAX_FRAME_SIZE = 1024 * 1024  # 1 MiB safety limit against malformed headers


class FramingError(Exception):
    """Raised when a TCP frame cannot be decoded or violates framing constraints."""


class WireEnvelope(BaseModel):
    """Top-level envelope exchanged over length-prefixed TCP frames."""

    msg_type: str = Field(..., min_length=1, max_length=64)
    sender_peer_id: str = Field(..., min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


def encode_frame(data: dict[str, Any] | WireEnvelope) -> bytes:
    """Serialize a dict or WireEnvelope to a 4-byte length-prefixed UTF-8 JSON frame."""
    raw_obj = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    try:
        json_bytes = json.dumps(raw_obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise FramingError(f"Failed to serialize frame to JSON: {exc}") from exc

    if len(json_bytes) == 0 or len(json_bytes) > MAX_FRAME_SIZE:
        raise FramingError(f"Frame payload size out of bounds: {len(json_bytes)} bytes")

    header = struct.pack(HEADER_FORMAT, len(json_bytes))
    return header + json_bytes


async def read_frame(
    reader: asyncio.StreamReader,
    read_timeout: float = 10.0,
    max_frame_size: int = MAX_FRAME_SIZE,
) -> WireEnvelope | None:
    """Read one length-prefixed JSON frame from an asyncio StreamReader.

    Returns None on clean EOF before the 4-byte header starts.
    Raises FramingError on truncated frames, oversized headers, invalid UTF-8/JSON, or schema failure.
    Raises asyncio.TimeoutError if a read times out.
    """
    try:
        header = await asyncio.wait_for(reader.readexactly(HEADER_SIZE), timeout=read_timeout)
    except asyncio.IncompleteReadError as exc:
        if len(exc.partial) == 0:
            return None
        raise FramingError(f"Incomplete frame header ({len(exc.partial)}/{HEADER_SIZE} bytes)") from exc

    (length,) = struct.unpack(HEADER_FORMAT, header)
    if length == 0 or length > max_frame_size:
        raise FramingError(f"Invalid frame length: {length} (max {max_frame_size})")

    try:
        payload_bytes = await asyncio.wait_for(reader.readexactly(length), timeout=read_timeout)
    except asyncio.IncompleteReadError as exc:
        raise FramingError(
            f"Incomplete frame body ({len(exc.partial)}/{length} bytes)"
        ) from exc

    try:
        decoded_text = payload_bytes.decode("utf-8")
        raw_obj = json.loads(decoded_text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FramingError(f"Malformed JSON payload: {exc}") from exc

    if not isinstance(raw_obj, dict):
        raise FramingError("Frame JSON root must be an object")

    try:
        return WireEnvelope.model_validate(raw_obj)
    except Exception as exc:
        raise FramingError(f"Envelope schema validation failed: {exc}") from exc


async def write_frame(
    writer: asyncio.StreamWriter,
    data: dict[str, Any] | WireEnvelope,
    write_timeout: float = 10.0,
) -> None:
    """Write one length-prefixed frame and flush the stream with timeout."""
    frame = encode_frame(data)
    writer.write(frame)
    await asyncio.wait_for(writer.drain(), timeout=write_timeout)
