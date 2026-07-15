"""Integration tests for the MLLP TCP server."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any, TypeVar

from app.mllp_server import (
    CR,
    END_BLOCK,
    START_BLOCK,
    MllpFramer,
    MllpServer,
    frame_message,
)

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

T = TypeVar("T")


def run(coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


async def _read_mllp_response(reader: asyncio.StreamReader) -> bytes:
    framer = MllpFramer(max_message_size_bytes=1_048_576)
    while True:
        data = await asyncio.wait_for(reader.read(65536), timeout=5.0)
        if not data:
            raise AssertionError("connection closed before ACK")
        messages = framer.feed(data)
        if messages:
            return messages[0]


async def _with_server(
    storage_path: Path,
    body: Callable[[MllpServer], Coroutine[Any, Any, None]],
) -> None:
    server = MllpServer(
        host="127.0.0.1",
        port=0,
        storage_path=storage_path,
        max_message_size_bytes=1_048_576,
    )
    await server.start()
    try:
        await body(server)
    finally:
        await server.stop()


def test_receive_complete_message(tmp_path: Path) -> None:
    async def body(server: MllpServer) -> None:
        reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
        try:
            writer.write(frame_message(SAMPLE_HL7))
            await writer.drain()
            ack = await _read_mllp_response(reader)
        finally:
            writer.close()
            await writer.wait_closed()

        text = ack.decode("utf-8")
        assert "MSA|AA|MSG123" in text
        stored = list(tmp_path.rglob("*.hl7"))
        assert len(stored) == 1
        assert stored[0].read_bytes() == SAMPLE_HL7

    run(_with_server(tmp_path, body))


def test_fragmented_tcp_packets(tmp_path: Path) -> None:
    async def body(server: MllpServer) -> None:
        framed = frame_message(SAMPLE_HL7)
        reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
        try:
            for i in range(0, len(framed), 7):
                writer.write(framed[i : i + 7])
                await writer.drain()
                await asyncio.sleep(0)
            ack = await _read_mllp_response(reader)
        finally:
            writer.close()
            await writer.wait_closed()

        assert b"MSA|AA|MSG123" in ack
        assert len(list(tmp_path.rglob("*.hl7"))) == 1

    run(_with_server(tmp_path, body))


def test_multiple_messages_same_connection(tmp_path: Path) -> None:
    async def body(server: MllpServer) -> None:
        msg2 = SAMPLE_HL7.replace(b"MSG123", b"MSG456")
        reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
        try:
            writer.write(frame_message(SAMPLE_HL7) + frame_message(msg2))
            await writer.drain()
            ack1 = await _read_mllp_response(reader)
            ack2 = await _read_mllp_response(reader)
        finally:
            writer.close()
            await writer.wait_closed()

        assert b"MSA|AA|MSG123" in ack1
        assert b"MSA|AA|MSG456" in ack2
        assert len(list(tmp_path.rglob("*.hl7"))) == 2

    run(_with_server(tmp_path, body))


def test_ack_returned_after_successful_store(tmp_path: Path) -> None:
    async def body(server: MllpServer) -> None:
        reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
        try:
            writer.write(frame_message(SAMPLE_HL7))
            await writer.drain()
            ack = await _read_mllp_response(reader)
        finally:
            writer.close()
            await writer.wait_closed()

        framed_ack = frame_message(ack)
        assert framed_ack[0] == START_BLOCK
        assert framed_ack[-2] == END_BLOCK
        assert framed_ack[-1] == CR
        assert b"MSA|AA|MSG123" in ack
        assert list(tmp_path.rglob("*.hl7"))

    run(_with_server(tmp_path, body))
