"""HL7 message storage helpers."""

from __future__ import annotations

import logging
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_-]+")


def extract_msh10(message: bytes) -> str:
    """Extract MSH-10 (Message Control ID) from a raw HL7 v2 message.

    Returns ``unknown`` when the field is missing or cannot be parsed.
    """
    try:
        text = message.decode("utf-8", errors="replace")
    except Exception:
        return "unknown"

    # Segments may be separated by \r, \n, or \r\n.
    first_segment = text.split("\r")[0].split("\n")[0]
    if not first_segment.startswith("MSH"):
        return "unknown"

    # MSH-1 is the field separator character itself (usually '|').
    # After splitting on '|': [MSH, encoding, sending_app, ..., msh-10 at index 9]
    fields = first_segment.split("|")
    if len(fields) < 10:
        return "unknown"

    control_id = fields[9].strip()
    return control_id if control_id else "unknown"


def sanitize_filename_part(value: str) -> str:
    """Sanitize a value for use in a filename (no path traversal)."""
    if not value:
        return "unknown"

    cleaned = value.replace("\\", "_").replace("/", "_")
    cleaned = cleaned.replace("..", "_")
    cleaned = _SAFE_FILENAME_RE.sub("_", cleaned).strip("._")

    return cleaned if cleaned else "unknown"


def save_message(raw: bytes, base_path: Path) -> Path:
    """Persist a raw HL7 message (without MLLP framing) under a date hierarchy.

    Filename pattern::

        YYYYMMDD_HHMMSS_mmm_<message_control_id>_<uuid>.hl7

    Writes atomically via a temporary file and ``os.replace``.
    """
    now = datetime.now(timezone.utc)
    day_dir = base_path / f"{now.year:04d}" / f"{now.month:02d}" / f"{now.day:02d}"
    day_dir.mkdir(parents=True, exist_ok=True)

    control_id = sanitize_filename_part(extract_msh10(raw))
    short_uuid = uuid.uuid4().hex[:8]
    filename = (
        f"{now.strftime('%Y%m%d')}_{now.strftime('%H%M%S')}_"
        f"{now.microsecond // 1000:03d}_{control_id}_{short_uuid}.hl7"
    )
    target = day_dir / filename

    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", suffix=".hl7", dir=day_dir)
    try:
        with os.fdopen(fd, "wb") as tmp_file:
            tmp_file.write(raw)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    logger.info(
        "HL7 message stored control_id=%s path=%s",
        control_id,
        target,
    )
    return target
