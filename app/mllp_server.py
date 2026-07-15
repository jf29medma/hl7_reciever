"""Asyncio TCP server with MLLP framing for HL7 v2 messages."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from app.ack import build_ack
from app.storage import extract_msh10, save_message

logger = logging.getLogger(__name__)

START_BLOCK = 0x0B
END_BLOCK = 0x1C
CR = 0x0D


class MllpFramingError(Exception):
    """Raised when the MLLP byte stream is invalid or exceeds size limits."""


class MllpFramer:
    """Accumulate TCP bytes into complete MLLP frames.

    Frame format: ``0x0B + payload + 0x1C + 0x0D``
    """

    def __init__(self, max_message_size_bytes: int) -> None:
        self._max_size = max_message_size_bytes
        self._buffer = bytearray()
        self._in_message = False
        self._payload = bytearray()

    def feed(self, data: bytes) -> list[bytes]:
        """Feed incoming bytes and return any complete HL7 payloads (no framing)."""
        messages: list[bytes] = []
        for byte in data:
            if not self._in_message:
                if byte == START_BLOCK:
                    self._in_message = True
                    self._payload = bytearray()
                # Ignore leading noise until a start block appears.
                continue

            if byte == END_BLOCK:
                # Next expected byte is CR; store a sentinel state via buffer.
                self._buffer = bytearray([END_BLOCK])
                continue

            if self._buffer == bytearray([END_BLOCK]):
                if byte == CR:
                    messages.append(bytes(self._payload))
                    self._in_message = False
                    self._payload = bytearray()
                    self._buffer = bytearray()
                else:
                    raise MllpFramingError(
                        f"expected CR (0x0D) after END_BLOCK, got 0x{byte:02X}"
                    )
                continue

            self._payload.append(byte)
            if len(self._payload) > self._max_size:
                raise MllpFramingError(
                    f"message exceeds max size of {self._max_size} bytes"
                )

        return messages

    def reset(self) -> None:
        self._buffer = bytearray()
        self._in_message = False
        self._payload = bytearray()


def frame_message(payload: bytes) -> bytes:
    """Wrap an HL7 payload in an MLLP frame."""
    return bytes([START_BLOCK]) + payload + bytes([END_BLOCK, CR])


class MllpServer:
    """HL7 MLLP receiver that stores messages and returns ACK/NACK."""

    def __init__(
        self,
        host: str,
        port: int,
        storage_path: Path,
        max_message_size_bytes: int,
    ) -> None:
        self._host = host
        self._port = port
        self._storage_path = storage_path
        self._max_message_size_bytes = max_message_size_bytes
        self._server: asyncio.Server | None = None

    @property
    def port(self) -> int:
        if self._server is None:
            return self._port
        sockets = self._server.sockets
        if not sockets:
            return self._port
        return sockets[0].getsockname()[1]

    async def start(self) -> None:
        self._storage_path.mkdir(parents=True, exist_ok=True)
        self._server = await asyncio.start_server(
            self._handle_client,
            host=self._host,
            port=self._port,
        )
        logger.info(
            "HL7 MLLP receiver started host=%s port=%s storage=%s",
            self._host,
            self.port,
            self._storage_path,
        )

    async def serve_forever(self) -> None:
        if self._server is None:
            raise RuntimeError("server not started")
        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()
        logger.info("HL7 MLLP receiver stopped")

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        peer = writer.get_extra_info("peername")
        remote = f"{peer[0]}:{peer[1]}" if peer else "unknown"
        logger.info("connection opened remote=%s", remote)

        framer = MllpFramer(self._max_message_size_bytes)
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                try:
                    messages = framer.feed(data)
                except MllpFramingError as exc:
                    logger.error(
                        "MLLP framing error remote=%s error=%s",
                        remote,
                        exc,
                    )
                    break

                for message in messages:
                    await self._process_message(message, writer, remote)
        except Exception as exc:
            logger.error("connection error remote=%s error=%s", remote, exc)
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
            logger.info("connection closed remote=%s", remote)

    async def _process_message(
        self,
        message: bytes,
        writer: asyncio.StreamWriter,
        remote: str,
    ) -> None:
        control_id = extract_msh10(message)
        logger.info(
            "HL7 message received remote=%s control_id=%s size=%s",
            remote,
            control_id,
            len(message),
        )

        try:
            path = await asyncio.to_thread(
                save_message,
                message,
                self._storage_path,
            )
            ack_payload = build_ack(message, ack_code="AA")
            logger.info(
                "ACK sent remote=%s control_id=%s path=%s",
                remote,
                control_id,
                path,
            )
        except Exception as exc:
            logger.error(
                "failed to store message remote=%s control_id=%s error=%s",
                remote,
                control_id,
                exc,
            )
            ack_payload = build_ack(
                message,
                ack_code="AE",
                error_message=str(exc)[:120],
            )

        writer.write(frame_message(ack_payload))
        await writer.drain()
