"""Tests for ACK construction and MLLP framing helpers."""

from __future__ import annotations

from app.ack import build_ack
from app.mllp_server import CR, END_BLOCK, START_BLOCK, frame_message
from app.storage import extract_msh10

SAMPLE_HL7 = (
    r"MSH|^~\&|TEST_SENDER|TEST_FACILITY|HL7_RECEIVER|POC|20260715220000||ADT^A01|MSG123|P|2.5"
    "\r"
    "EVN|A01|20260715220000"
    "\r"
    "PID|1||TEST001^^^TEST||Mustermann^Max"
    "\r"
    "PV1|1|I"
    "\r"
).encode("utf-8")


def test_extract_msh10() -> None:
    assert extract_msh10(SAMPLE_HL7) == "MSG123"


def test_extract_msh10_missing() -> None:
    msg = b"MSH|^~\\&|A|B|C|D|20260715220000||ADT^A01\r"
    assert extract_msh10(msg) == "unknown"


def test_build_ack_success() -> None:
    ack = build_ack(SAMPLE_HL7, ack_code="AA")
    text = ack.decode("utf-8")
    segments = [s for s in text.split("\r") if s]

    assert segments[0].startswith("MSH|")
    msh_fields = segments[0].split("|")
    # Swapped sender/receiver
    assert msh_fields[2] == "HL7_RECEIVER"
    assert msh_fields[3] == "POC"
    assert msh_fields[4] == "TEST_SENDER"
    assert msh_fields[5] == "TEST_FACILITY"
    assert msh_fields[8] == "ACK"
    assert msh_fields[9]  # new control id
    assert msh_fields[9] != "MSG123"

    assert segments[1] == "MSA|AA|MSG123"


def test_build_ack_error() -> None:
    ack = build_ack(SAMPLE_HL7, ack_code="AE", error_message="disk full")
    text = ack.decode("utf-8")
    segments = [s for s in text.split("\r") if s]
    assert segments[1] == "MSA|AE|MSG123|disk full"


def test_build_ack_minimal_nack_on_bad_msh() -> None:
    ack = build_ack(b"NOT_HL7", ack_code="AE", error_message="bad msh")
    text = ack.decode("utf-8")
    assert "MSA|AE|unknown|" in text


def test_mllp_framing() -> None:
    payload = b"MSH|^~\\&|A|B|C|D|20260715220000||ACK|ID1|P|2.5\rMSA|AA|MSG123\r"
    framed = frame_message(payload)
    assert framed[0] == START_BLOCK
    assert framed[-2] == END_BLOCK
    assert framed[-1] == CR
    assert framed[1:-2] == payload
