from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RELAYS = (
    "https://ntfy.sh",
    "https://ntfy.adminforge.de",
)
PBKDF2_ROUNDS = 120_000

_lock = threading.Lock()
_channel = ""
_token = ""
_data_dir: Path | None = None
_last_url = ""
_stop = threading.Event()
_thread: threading.Thread | None = None


def derive_key(token: str, channel: str) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", token.encode("utf-8"), channel.encode("utf-8"), PBKDF2_ROUNDS, dklen=32)


def encrypt_payload(token: str, channel: str, payload: dict[str, Any]) -> str:
    key = derive_key(token, channel)
    nonce = os.urandom(12)
    blob = nonce + AESGCM(key).encrypt(nonce, json.dumps(payload, separators=(",", ":")).encode("utf-8"), None)
    return base64.urlsafe_b64encode(blob).decode("ascii")


def decrypt_payload(token: str, channel: str, message: str) -> dict[str, Any]:
    padded = message + "=" * ((4 - len(message) % 4) % 4)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    nonce, blob = raw[:12], raw[12:]
    plain = AESGCM(derive_key(token, channel)).decrypt(nonce, blob, None)
    data = json.loads(plain.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("rendezvous payload was not an object")
    return data


def configure(data_dir: Path, token: str) -> str:
    global _channel, _token, _data_dir
    _data_dir = data_dir
    _token = token
    path = data_dir / "rendezvous.json"
    channel = ""
    if path.exists():
        try:
            channel = str(json.loads(path.read_text(encoding="utf-8")).get("channel") or "")
        except (OSError, json.JSONDecodeError):
            channel = ""
    if not channel:
        channel = secrets.token_hex(16)
        path.write_text(json.dumps({"channel": channel}), encoding="utf-8")
    _channel = channel
    return channel


def channel_id() -> str:
    return _channel


def publish(url: str, lan_urls: list[str] | None = None) -> None:
    global _last_url
    if not _channel or not _token or not url:
        return
    payload = {"url": url.rstrip("/"), "lan": lan_urls or [], "updated": int(time.time())}
    message = encrypt_payload(_token, _channel, payload)
    published = False
    for relay in RELAYS:
        try:
            response = httpx.post(f"{relay}/{_channel}", content=message, timeout=15.0)
            if response.status_code < 300:
                published = True
        except httpx.HTTPError:
            continue
    if published:
        _last_url = url.rstrip("/")


def start_publisher(url_supplier) -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()

    def loop() -> None:
        last = ""
        last_publish = 0.0
        while not _stop.wait(15):
            try:
                url = (url_supplier() or "").rstrip("/")
            except Exception:
                url = ""
            if not url:
                continue
            if url != last or time.time() - last_publish > 1200:
                publish(url)
                last = url
                last_publish = time.time()

    _thread = threading.Thread(target=loop, name="fic-rendezvous", daemon=True)
    _thread.start()


def stop_publisher() -> None:
    _stop.set()
