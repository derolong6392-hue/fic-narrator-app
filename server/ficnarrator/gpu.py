from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

from ficnarrator.hidden import run_hidden

_GPU_CACHE: tuple[float, dict] | None = None
_GPU_CACHE_SECONDS = 300.0

# CUDA 12.8 Windows toolkit driver. Older drivers can fail to start the CUDA runtime.
MIN_WINDOWS_DRIVER = (570, 65)
MIN_MEMORY_MIB = 7000


def _nvidia_smi() -> str | None:
    found = shutil.which("nvidia-smi")
    if found:
        return found
    candidates = [
        Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe",
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    return None


def parse_driver(version: str) -> tuple[int, int]:
    parts = version.strip().split(".")
    major = int(parts[0]) if parts and parts[0].isdigit() else 0
    minor = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    return major, minor


def check_gpu(max_age: float = _GPU_CACHE_SECONDS) -> dict:
    """Return whether this PC can run IndexTTS-2 on the NVIDIA GPU."""
    global _GPU_CACHE
    now = time.time()
    if _GPU_CACHE and now - _GPU_CACHE[0] < max_age:
        return dict(_GPU_CACHE[1])
    result = _check_gpu_uncached()
    _GPU_CACHE = (now, result)
    return dict(result)


def _check_gpu_uncached() -> dict:
    smi = _nvidia_smi()
    if not smi:
        return {
            "ok": False,
            "name": "",
            "driver": "",
            "memory_mib": 0,
            "message": (
                "Fic Narrator needs an NVIDIA GPU and driver. "
                "No NVIDIA driver was found on this PC. "
                "Install the current NVIDIA driver for the RTX 4060, then open Fic Narrator again."
            ),
        }
    try:
        proc = run_hidden(
            [
                smi,
                "--query-gpu=name,driver_version,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "ok": False,
            "name": "",
            "driver": "",
            "memory_mib": 0,
            "message": f"The NVIDIA driver did not respond ({exc}). Reinstall the NVIDIA driver, then open Fic Narrator again.",
        }
    if proc.returncode != 0 or not proc.stdout.strip():
        detail = (proc.stderr or proc.stdout or "nvidia-smi failed").strip()
        return {
            "ok": False,
            "name": "",
            "driver": "",
            "memory_mib": 0,
            "message": f"The NVIDIA driver check failed: {detail}",
        }

    line = proc.stdout.strip().splitlines()[0]
    pieces = [part.strip() for part in line.split(",")]
    name = pieces[0] if pieces else "NVIDIA GPU"
    driver = pieces[1] if len(pieces) > 1 else ""
    try:
        memory = int(float(pieces[2])) if len(pieces) > 2 else 0
    except ValueError:
        memory = 0

    if os.name == "nt" and driver and parse_driver(driver) < MIN_WINDOWS_DRIVER:
        return {
            "ok": False,
            "name": name,
            "driver": driver,
            "memory_mib": memory,
            "message": (
                f"The NVIDIA driver is {driver}. Fic Narrator needs driver 570.65 or newer "
                "for the RTX 4060. Update the NVIDIA driver, then open Fic Narrator again."
            ),
        }
    if memory and memory < MIN_MEMORY_MIB:
        return {
            "ok": False,
            "name": name,
            "driver": driver,
            "memory_mib": memory,
            "message": (
                f"{name} has {memory} MB of memory. IndexTTS-2 needs an NVIDIA GPU with 8 GB, "
                "such as the RTX 4060."
            ),
        }
    return {
        "ok": True,
        "name": name,
        "driver": driver,
        "memory_mib": memory,
        "message": f"{name} is ready" + (f" with driver {driver}." if driver else "."),
    }
