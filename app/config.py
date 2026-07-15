"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the HL7 MLLP receiver."""

    hl7_host: str
    hl7_port: int
    hl7_storage_path: str
    log_level: str
    max_message_size_bytes: int

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from environment variables with sensible defaults."""
        host = os.environ.get("HL7_HOST", "0.0.0.0")
        port = _parse_int("HL7_PORT", os.environ.get("HL7_PORT", "2575"))
        storage_path = os.environ.get("HL7_STORAGE_PATH", "/data/hl7-raw")
        log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
        max_size = _parse_int(
            "MAX_MESSAGE_SIZE_BYTES",
            os.environ.get("MAX_MESSAGE_SIZE_BYTES", "10485760"),
        )

        if not 1 <= port <= 65535:
            raise ValueError(f"HL7_PORT must be between 1 and 65535, got {port}")
        if max_size <= 0:
            raise ValueError(
                f"MAX_MESSAGE_SIZE_BYTES must be positive, got {max_size}"
            )

        return cls(
            hl7_host=host,
            hl7_port=port,
            hl7_storage_path=storage_path,
            log_level=log_level,
            max_message_size_bytes=max_size,
        )


def _parse_int(name: str, value: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc
