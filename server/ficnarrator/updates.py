from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path
from typing import Any

from ficnarrator import __version__

# Public GitHub release feed. The apps never ask the user for this address.
DEFAULT_UPDATE_FEED_URL = (
    "https://github.com/derolong6392-hue/fic-narrator-app/releases/latest/download/latest.json"
)
UPDATE_FEED_URL = os.environ.get("FIC_NARRATOR_UPDATE_FEED", DEFAULT_UPDATE_FEED_URL).strip()


def feed_url() -> str:
    return os.environ.get("FIC_NARRATOR_UPDATE_FEED", UPDATE_FEED_URL).strip()


def parse_version(value: str) -> tuple[int, ...]:
    parts = []
    for piece in (value or "0").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits or "0"))
    return tuple(parts or (0,))


def newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def fetch_manifest(url: str | None = None, timeout: float = 20.0) -> dict[str, Any]:
    target = (url or feed_url()).strip()
    if not target:
        raise RuntimeError("The update site has not been published yet.")
    request = urllib.request.Request(target, headers={"User-Agent": "FicNarrator"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or not payload.get("version"):
        raise RuntimeError("The update site returned an unreadable manifest.")
    return payload


def check_for_update() -> dict[str, Any]:
    if not feed_url():
        return {
            "ok": False,
            "available": False,
            "current": __version__,
            "message": "Updates are not available yet because the update site has not been published.",
        }
    try:
        manifest = fetch_manifest()
    except Exception as exc:
        return {
            "ok": False,
            "available": False,
            "current": __version__,
            "message": f"Could not check for updates. {exc}",
        }
    remote = str(manifest.get("version") or "")
    available = newer(remote)
    windows = manifest.get("windows") or {}
    return {
        "ok": True,
        "available": available,
        "current": __version__,
        "latest": remote,
        "sha256": windows.get("sha256") or "",
        "size": windows.get("size") or 0,
        "url": windows.get("url") or "",
        "message": f"Update available: {remote}" if available else "Fic Narrator is up to date.",
    }


def update_log_path(data_dir: Path) -> Path:
    return data_dir / "update.log"


def update_result_path(data_dir: Path) -> Path:
    return data_dir / "update-result.json"


def write_update_log(data_dir: Path, message: str) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    line = message.rstrip() + "\n"
    with update_log_path(data_dir).open("a", encoding="utf-8") as handle:
        handle.write(line)


def read_update_result(data_dir: Path) -> dict[str, Any] | None:
    path = update_result_path(data_dir)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    return payload


def clear_update_result(data_dir: Path) -> None:
    update_result_path(data_dir).unlink(missing_ok=True)


def _unblock_download(path: Path) -> None:
    if os.name != "nt":
        return
    zone = str(path) + ":Zone.Identifier"
    try:
        os.remove(zone)
    except OSError:
        pass


def _download(url: str, dest: Path, expected_sha256: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_suffix(dest.suffix + ".part")
    digest = hashlib.sha256()
    request = urllib.request.Request(url, headers={"User-Agent": "FicNarrator"})
    with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as handle:
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            digest.update(chunk)
            handle.write(chunk)
    actual = digest.hexdigest()
    if expected_sha256 and actual.lower() != expected_sha256.lower():
        partial.unlink(missing_ok=True)
        raise RuntimeError("The downloaded update did not match its checksum, so it was discarded.")
    partial.replace(dest)
    _unblock_download(dest)


def apply_windows_update(installer: Path, data_dir: Path, download_url: str = "") -> None:
    exe = os.environ.get("FIC_NARRATOR_EXE") or ""
    if not exe:
        raise RuntimeError("This copy of Fic Narrator was not started from the installed program.")
    source = Path(exe).resolve().parent / "FicNarratorUpdate.exe"
    if not source.is_file():
        raise RuntimeError("The updater is missing. Download the installer and run it.")
    updates_dir = data_dir / "updates"
    updates_dir.mkdir(parents=True, exist_ok=True)
    stub = updates_dir / "FicNarratorUpdate.exe"
    stub.write_bytes(source.read_bytes())
    log_path = update_log_path(data_dir)
    result_path = update_result_path(data_dir)
    clear_update_result(data_dir)
    write_update_log(data_dir, f"Starting updater for {installer}")
    flags = (
        getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    )
    command = [
        str(stub),
        str(os.getpid()),
        str(installer),
        exe,
        str(log_path),
        str(result_path),
        download_url,
    ]
    try:
        subprocess.Popen(command, close_fds=True, creationflags=flags, cwd=str(updates_dir))
    except OSError:
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(command, close_fds=True, creationflags=flags, cwd=str(updates_dir))


class UpdateController:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self._lock = threading.Lock()
        self._state = {
            "status": "idle",
            "progress": 0.0,
            "message": "",
            "available": False,
            "current": __version__,
            "latest": "",
            "download_url": "",
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def _set(self, **fields: Any) -> None:
        with self._lock:
            self._state.update(fields)

    def check(self) -> dict[str, Any]:
        result = check_for_update()
        self._set(
            available=bool(result.get("available")),
            latest=str(result.get("latest") or ""),
            message=str(result.get("message") or ""),
            status="available" if result.get("available") else "idle",
        )
        return {**self.snapshot(), **result}

    def start(self) -> dict[str, Any]:
        with self._lock:
            if self._state["status"] == "downloading":
                return dict(self._state)
            self._state.update(status="downloading", progress=0.05, message="Checking for an update…")
        threading.Thread(target=self._run, name="fic-update", daemon=True).start()
        return self.snapshot()

    def _run(self) -> None:
        try:
            info = check_for_update()
            if not info.get("ok"):
                self._set(status="error", message=info.get("message") or "Update check failed.")
                return
            if not info.get("available"):
                self._set(status="idle", available=False, message="Fic Narrator is up to date.", progress=1.0)
                return
            url = str(info.get("url") or "")
            sha256 = str(info.get("sha256") or "")
            self._set(download_url=url)
            if not url or not sha256:
                raise RuntimeError("The update manifest is missing the Windows download.")
            dest = self.data_dir / "updates" / "FicNarrator-Setup.exe"
            self._set(message="Downloading the update…", progress=0.2, latest=str(info.get("latest") or ""))
            write_update_log(self.data_dir, f"Downloading {url}")
            _download(url, dest, sha256)
            write_update_log(self.data_dir, "Download verified.")
            self._set(message="Updating...", progress=0.9)
            if os.name != "nt":
                self._set(status="ready", message="The update is downloaded and verified.", progress=1.0)
                return
            apply_windows_update(dest, self.data_dir, url)
            self._set(status="restarting", message="Updating...", progress=1.0)
            threading.Timer(1.0, lambda: os._exit(0)).start()
        except Exception as exc:
            write_update_log(self.data_dir, f"Update failed: {exc}")
            self._set(status="error", message=str(exc), progress=0.0)
