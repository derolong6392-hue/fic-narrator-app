from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from ficnarrator.hidden import popen_hidden

TUNNEL_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.I)

_lock = threading.Lock()
_process: subprocess.Popen[str] | None = None
_url = ""
_error = ""
_enabled = True
_port = 8787
_data_dir: Path | None = None
_reader: threading.Thread | None = None


def tunnel_binary() -> str | None:
    override = os.environ.get("FIC_CLOUDFLARED")
    if override and Path(override).exists():
        return override
    names = ["cloudflared.exe", "cloudflared"]
    roots = []
    if getattr(os, "frozen", False):
        roots.append(Path(os.executable).resolve().parent)
    roots.append(Path(__file__).resolve().parents[2])
    roots.append(Path.cwd())
    for root in roots:
        for name in names:
            candidate = root / name
            if candidate.exists():
                return str(candidate)
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def parse_tunnel_url(text: str) -> str:
    match = TUNNEL_URL.search(text or "")
    return match.group(0).rstrip("/") if match else ""


def configure(data_dir: Path, port: int) -> None:
    global _data_dir, _port, _enabled
    _data_dir = data_dir
    _port = port
    stored = _read_flag()
    if stored is not None:
        _enabled = stored


def snapshot() -> dict[str, Any]:
    running = _process is not None and _process.poll() is None
    return {
        "enabled": _enabled,
        "running": running,
        "url": _url if _enabled else "",
        "error": _error,
    }


def set_enabled(enabled: bool) -> dict[str, Any]:
    global _enabled
    _enabled = bool(enabled)
    _write_flag(_enabled)
    if _enabled:
        start()
    else:
        stop()
    return snapshot()


def start() -> None:
    global _process, _url, _error, _reader
    if os.environ.get("FIC_NARRATOR_TUNNEL", "1") == "0":
        return
    if not _enabled:
        return
    with _lock:
        if _process is not None and _process.poll() is None:
            return
        binary = tunnel_binary()
        if not binary:
            _error = "cloudflared is not installed with Fic Narrator."
            _url = ""
            return
        _url = ""
        _error = ""
        command = [
            binary,
            "tunnel",
            "--no-autoupdate",
            "--protocol",
            "http2",
            "--url",
            f"http://127.0.0.1:{_port}",
        ]
        try:
            _process = popen_hidden(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except OSError as exc:
            _process = None
            _error = f"Could not start remote access: {exc}"
            return
        _reader = threading.Thread(target=_read_output, name="fic-tunnel", daemon=True)
        _reader.start()


def stop() -> None:
    global _process, _url
    with _lock:
        process = _process
        _process = None
        _url = ""
    if process is None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()


def _read_output() -> None:
    global _url, _error
    process = _process
    if process is None or process.stdout is None:
        return
    deadline = time.time() + 45
    for line in process.stdout:
        found = parse_tunnel_url(line)
        if found:
            _url = found
            _error = ""
            try:
                from ficnarrator.rendezvous import publish

                publish(found)
            except Exception:
                pass
        if not _url and time.time() > deadline:
            _error = "Remote access did not publish an address."
    if _enabled and not _url and not _error:
        _error = "Remote access stopped."


def _flag_path() -> Path | None:
    if _data_dir is None:
        return None
    return _data_dir / "remote.json"


def _read_flag() -> bool | None:
    path = _flag_path()
    if path is None or not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if "enabled" not in data:
        return None
    return bool(data["enabled"])


def _write_flag(enabled: bool) -> None:
    path = _flag_path()
    if path is None:
        return
    path.write_text(json.dumps({"enabled": enabled}), encoding="utf-8")
