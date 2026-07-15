"""Tests for HL7 message storage."""

from __future__ import annotations

from pathlib import Path

from app.storage import extract_msh10, sanitize_filename_part, save_message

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


def test_save_message_creates_file(tmp_path: Path) -> None:
    path = save_message(SAMPLE_HL7, tmp_path)

    assert path.exists()
    assert path.suffix == ".hl7"
    assert "MSG123" in path.name
    assert path.read_bytes() == SAMPLE_HL7

    # YYYY/MM/DD hierarchy under base path
    relative = path.relative_to(tmp_path)
    parts = relative.parts
    assert len(parts) == 4  # year, month, day, filename
    assert parts[0].isdigit() and len(parts[0]) == 4
    assert parts[1].isdigit() and len(parts[1]) == 2
    assert parts[2].isdigit() and len(parts[2]) == 2


def test_save_message_does_not_overwrite(tmp_path: Path) -> None:
    path1 = save_message(SAMPLE_HL7, tmp_path)
    path2 = save_message(SAMPLE_HL7, tmp_path)
    assert path1 != path2
    assert path1.exists() and path2.exists()


def test_sanitize_filename_part_path_traversal() -> None:
    assert sanitize_filename_part("../../etc/passwd") == "etc_passwd"
    assert sanitize_filename_part("MSG/123") == "MSG_123"
    assert sanitize_filename_part("MSG 123!") == "MSG_123"
    assert sanitize_filename_part("") == "unknown"
    assert sanitize_filename_part("..") == "unknown"
    assert sanitize_filename_part("MSG123") == "MSG123"


def test_extract_msh10_used_in_filename(tmp_path: Path) -> None:
    control_id = extract_msh10(SAMPLE_HL7)
    path = save_message(SAMPLE_HL7, tmp_path)
    assert sanitize_filename_part(control_id) in path.name
