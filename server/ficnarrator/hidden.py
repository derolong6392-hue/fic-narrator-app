from __future__ import annotations

import os
import subprocess
from typing import Any


def hidden_kwargs() -> dict[str, Any]:
    """Keep console programs from flashing a window on Windows."""
    if os.name != "nt":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "startupinfo": startupinfo,
        "creationflags": subprocess.CREATE_NO_WINDOW,
    }


def run_hidden(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    options = hidden_kwargs()
    options.update(kwargs)
    return subprocess.run(command, **options)


def popen_hidden(command: list[str], **kwargs: Any) -> subprocess.Popen[str]:
    options = hidden_kwargs()
    options.update(kwargs)
    return subprocess.Popen(command, **options)


def powershell_command(command: str) -> list[str]:
    return [
        "powershell",
        "-NoProfile",
        "-NonInteractive",
        "-WindowStyle",
        "Hidden",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        command,
    ]
