from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path

_lock = threading.Lock()
_last_errors: list[str] = []


def log_path(data_dir: Path) -> Path:
    return data_dir / "fic-narrator.log"


def write_log(data_dir: Path, message: str) -> None:
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {message.rstrip()}\n"
    path = log_path(data_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with _lock:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line)
            if "error" in message.lower() or "fail" in message.lower() or "denied" in message.lower():
                _last_errors.append(line.strip())
                del _last_errors[:-20]
    except OSError:
        pass
    desktop = data_dir / "desktop.log"
    try:
        with desktop.open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass


def last_errors() -> list[str]:
    with _lock:
        return list(_last_errors)


def read_log_tail(data_dir: Path, limit: int = 40) -> list[str]:
    path = log_path(data_dir)
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return lines[-limit:]
