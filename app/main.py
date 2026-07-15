"""Entry point for the HL7 MLLP receiver."""

from __future__ import annotations

import asyncio
import logging
import signal
from pathlib import Path

from app.config import Settings
from app.mllp_server import MllpServer


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


async def run() -> None:
    settings = Settings.from_env()
    configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    server = MllpServer(
        host=settings.hl7_host,
        port=settings.hl7_port,
        storage_path=Path(settings.hl7_storage_path),
        max_message_size_bytes=settings.max_message_size_bytes,
    )

    await server.start()

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _request_shutdown() -> None:
        logger.info("shutdown signal received")
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _request_shutdown)
        except NotImplementedError:
            # Windows / restricted environments may lack signal handlers.
            signal.signal(sig, lambda *_: _request_shutdown())

    stop_task = asyncio.create_task(stop_event.wait())
    serve_task = asyncio.create_task(server.serve_forever())

    done, pending = await asyncio.wait(
        {stop_task, serve_task},
        return_when=asyncio.FIRST_COMPLETED,
    )

    for task in pending:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    await server.stop()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
