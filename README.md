# HL7 v2 MLLP Receiver (PoC)

Minimaler Proof-of-Concept für einen dockerisierten HL7-v2-Receiver über TCP/MLLP.
Empfangene Nachrichten werden unverändert als `.hl7`-Dateien gespeichert und mit einem ACK beantwortet.

## Voraussetzungen

* Docker
* Docker Compose

## Start

```bash
cp .env.example .env
docker compose up -d --build
```

## Logs

```bash
docker compose logs -f hl7-receiver
```

## Status prüfen

```bash
docker compose ps
```

## Daten ansehen

```bash
find data -type f -name "*.hl7"
```

## Testnachricht senden

Speichere das folgende Skript als `send_test_message.py` und führe es aus
(`python send_test_message.py`). Der Port wird aus der Umgebungsvariable
`HL7_PORT` gelesen (Default: `2575`).

```python
#!/usr/bin/env python3
"""Send a synthetic HL7 v2 message via MLLP and print the ACK."""

from __future__ import annotations

import os
import socket

START_BLOCK = b"\x0b"
END_BLOCK = b"\x1c"
CR = b"\x0d"

HL7_MESSAGE = (
    r"MSH|^~\&|TEST_SENDER|TEST_FACILITY|HL7_RECEIVER|POC|20260715220000||ADT^A01|MSG123|P|2.5"
    "\r"
    "EVN|A01|20260715220000"
    "\r"
    "PID|1||TEST001^^^TEST||Mustermann^Max"
    "\r"
    "PV1|1|I"
    "\r"
).encode("utf-8")


def frame_mllp(payload: bytes) -> bytes:
    return START_BLOCK + payload + END_BLOCK + CR


def read_ack(sock: socket.socket) -> bytes:
    buffer = bytearray()
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        buffer.extend(chunk)
        start = buffer.find(START_BLOCK)
        end = buffer.find(END_BLOCK + CR)
        if start != -1 and end != -1 and end > start:
            return bytes(buffer[start + 1 : end])
    raise RuntimeError("no ACK received")


def main() -> None:
    host = "127.0.0.1"
    port = int(os.environ.get("HL7_PORT", "2575"))
    framed = frame_mllp(HL7_MESSAGE)

    with socket.create_connection((host, port), timeout=5) as sock:
        sock.sendall(framed)
        ack = read_ack(sock)

    print("ACK received:")
    print(ack.decode("utf-8", errors="replace").replace("\r", "\n"))


if __name__ == "__main__":
    main()
```

Beispiel:

```bash
export HL7_PORT=2575
python send_test_message.py
```

## Tests lokal ausführen

```bash
pip install -r requirements.txt
pytest -q
```

## Externer Serverbetrieb

* In `.env` beispielsweise `HL7_PORT=2575` setzen.
* Port in der Firewall nur für die IP des HL7-Senders freigeben.
* Sender auf die IP-Adresse des Docker-Servers und diesen Port konfigurieren.
* Der Receiver lauscht auf `0.0.0.0`, damit Verbindungen von außerhalb des Containers möglich sind.
* HL7 MLLP ist standardmäßig nicht verschlüsselt und sollte nur in einem
  vertrauenswürdigen internen Netzwerk oder über VPN/TLS-Tunnel verwendet werden.

## Konfiguration

| Variable | Default | Beschreibung |
|---|---|---|
| `HL7_HOST` | `0.0.0.0` | Bind-Adresse |
| `HL7_PORT` | `2575` | TCP-Port (Host und Container) |
| `HL7_STORAGE_PATH` | `/data/hl7-raw` | Ablageort im Container |
| `LOG_LEVEL` | `INFO` | Log-Level |
| `MAX_MESSAGE_SIZE_BYTES` | `10485760` | Maximale Nachrichtengröße |

Rohdaten landen unter `./data/YYYY/MM/DD/` mit Dateinamen der Form
`YYYYMMDD_HHMMSS_mmm_<MSH-10>_<uuid>.hl7`.
