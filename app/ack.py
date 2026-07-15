"""HL7 ACK / NACK message construction."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone


def _decode_message(message: bytes) -> str:
    return message.decode("utf-8", errors="replace")


def _split_segments(text: str) -> list[str]:
    # Normalize to \r segment separators.
    normalized = text.replace("\r\n", "\r").replace("\n", "\r")
    return [seg for seg in normalized.split("\r") if seg]


def _parse_msh_fields(message: bytes) -> list[str] | None:
    text = _decode_message(message)
    segments = _split_segments(text)
    if not segments or not segments[0].startswith("MSH"):
        return None
    fields = segments[0].split("|")
    # Expect at least MSH through MSH-12 for a useful ACK.
    if len(fields) < 12:
        return None
    return fields


def _hl7_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")


def _new_control_id() -> str:
    return uuid.uuid4().hex[:16].upper()


def build_ack(
    original: bytes,
    *,
    ack_code: str = "AA",
    error_message: str | None = None,
) -> bytes:
    """Build an HL7 v2 ACK/NACK based on the original MSH segment.

    On success ``ack_code`` is typically ``AA``. On processing errors use ``AE``.
    When the original MSH cannot be parsed, a minimal NACK is returned.
    """
    fields = _parse_msh_fields(original)
    if fields is None:
        return _minimal_nack(error_message or "unable to parse MSH")

    # Field layout after split on '|':
    # 0:MSH 1:encoding 2:sending_app 3:sending_fac
    # 4:receiving_app 5:receiving_fac 6:datetime 7:security
    # 8:message_type 9:control_id 10:processing_id 11:version
    encoding = fields[1] if len(fields) > 1 else r"^~\&"
    sending_app = fields[2] if len(fields) > 2 else ""
    sending_fac = fields[3] if len(fields) > 3 else ""
    receiving_app = fields[4] if len(fields) > 4 else "HL7_RECEIVER"
    receiving_fac = fields[5] if len(fields) > 5 else "POC"
    original_control_id = fields[9] if len(fields) > 9 and fields[9] else "unknown"
    processing_id = fields[10] if len(fields) > 10 else "P"
    version = fields[11] if len(fields) > 11 else "2.5"

    # Swap sending/receiving application and facility.
    msh = "|".join(
        [
            "MSH",
            encoding,
            receiving_app or "HL7_RECEIVER",
            receiving_fac or "POC",
            sending_app or "UNKNOWN",
            sending_fac or "UNKNOWN",
            _hl7_timestamp(),
            "",
            "ACK",
            _new_control_id(),
            processing_id,
            version,
        ]
    )

    if ack_code == "AA":
        msa = f"MSA|{ack_code}|{original_control_id}"
    else:
        short_error = (error_message or "processing error").replace("\r", " ").replace(
            "\n", " "
        )[:120]
        msa = f"MSA|{ack_code}|{original_control_id}|{short_error}"

    return f"{msh}\r{msa}\r".encode("utf-8")


def _minimal_nack(error_message: str) -> bytes:
    short_error = error_message.replace("\r", " ").replace("\n", " ")[:120]
    msh = "|".join(
        [
            "MSH",
            r"^~\&",
            "HL7_RECEIVER",
            "POC",
            "UNKNOWN",
            "UNKNOWN",
            _hl7_timestamp(),
            "",
            "ACK",
            _new_control_id(),
            "P",
            "2.5",
        ]
    )
    msa = f"MSA|AE|unknown|{short_error}"
    return f"{msh}\r{msa}\r".encode("utf-8")
