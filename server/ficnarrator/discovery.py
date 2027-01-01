from __future__ import annotations

import json
import socket
import threading
from typing import Callable

DISCOVERY_PORT = 8788
QUERY = b"FICNARRATOR?"


class DiscoveryServer:
    def __init__(self, payload_factory: Callable[[], dict]) -> None:
        self.payload_factory = payload_factory
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.error = ""

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="fic-discovery", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", DISCOVERY_PORT))
            sock.settimeout(0.5)
            while not self._stop.is_set():
                try:
                    data, addr = sock.recvfrom(2048)
                except socket.timeout:
                    continue
                except OSError as exc:
                    self.error = str(exc)
                    break
                if not data.startswith(QUERY):
                    continue
                try:
                    payload = json.dumps(self.payload_factory()).encode("utf-8")
                    sock.sendto(payload, addr)
                except OSError:
                    continue
        except OSError as exc:
            self.error = str(exc)
        finally:
            sock.close()


def discover_once(timeout: float = 1.5, port: int = DISCOVERY_PORT) -> list[dict]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(timeout)
    found: list[dict] = []
    try:
        sock.sendto(QUERY, ("255.255.255.255", port))
        while True:
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                break
            try:
                payload = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if payload.get("service") != "fic-narrator":
                continue
            payload["from"] = addr[0]
            found.append(payload)
    finally:
        sock.close()
    return found
