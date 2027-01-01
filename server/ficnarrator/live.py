from __future__ import annotations

import time
from typing import Any

from ficnarrator import __version__
from ficnarrator.gpu import check_gpu


def _mb(value: int) -> str:
    return f"{value / (1024 * 1024):.1f} MB"


def live_status(settings, engine, jobs, setup, db) -> dict[str, Any]:
    snapshot = setup.snapshot()
    gpu = snapshot.get("gpu")
    if not isinstance(gpu, dict):
        try:
            gpu = check_gpu()
        except Exception as exc:
            gpu = {"ok": False, "name": "", "message": str(exc)}
    active = [
        job
        for job in db.list_jobs(100)
        if job.get("status") in {"queued", "running"}
    ]
    active.sort(key=lambda job: float(job.get("created_at") or 0))
    current = next((job for job in active if job.get("status") == "running"), None)
    queued = [job for job in active if job.get("status") == "queued"]
    focus = current or (queued[0] if queued else None)
    position = 0
    if focus and focus.get("status") == "queued":
        position = queued.index(focus) + 1
    worker = jobs.worker_alive()
    lines = []
    from ficnarrator.fetch import fetch_progress

    progress_text = fetch_progress()
    if progress_text:
        lines.append(progress_text)
    if snapshot.get("required") or snapshot.get("status") in {"running", "error", "idle"}:
        percent = int(round(float(snapshot.get("progress") or 0) * 100))
        downloaded = int(snapshot.get("downloaded_bytes") or 0)
        total = int(snapshot.get("download_total") or 0)
        stage = snapshot.get("message") or snapshot.get("stage") or snapshot.get("status")
        if snapshot.get("status") == "error" or snapshot.get("stalled"):
            lines.append(snapshot.get("error") or stage or "Setup failed.")
        elif snapshot.get("required"):
            detail = f"Setup {percent}%: {stage}"
            if downloaded:
                detail += f" ({_mb(downloaded)}"
                if total:
                    detail += f" of {_mb(total)}"
                detail += ")"
            lines.append(detail)
    if gpu.get("ok"):
        lines.append(f"GPU detected: {gpu.get('name') or 'NVIDIA GPU'}")
    elif snapshot.get("required") or snapshot.get("status") == "error":
        lines.append(gpu.get("message") or "No NVIDIA GPU detected.")
    else:
        lines.append("GPU not detected.")
    if getattr(engine, "loading", False):
        lines.append("Loading the voice model.")
    elif engine.ready:
        lines.append(f"Voice model ready on {getattr(engine, 'device', settings.device)}.")
    else:
        lines.append("Voice model is not loaded yet. It loads when the first preview or chapter starts.")
    if not worker:
        lines.append("The narration worker is not running.")
    if focus:
        progress = int(round(float(focus.get("progress") or 0) * 100))
        if focus.get("status") == "queued":
            lines.append(f"Job queued at position {position}: {focus.get('message') or focus.get('kind')}")
        else:
            lines.append(f"{focus.get('message') or 'Working'} ({progress}%)")
        if focus.get("error"):
            lines.append(str(focus["error"]))
    elif not lines:
        lines.append("The PC is ready.")
    latest_error = ""
    if snapshot.get("error"):
        latest_error = str(snapshot["error"])
    elif focus and focus.get("error"):
        latest_error = str(focus["error"])
    return {
        "ok": True,
        "version": __version__,
        "model": engine.name,
        "model_ready": bool(engine.ready),
        "model_loading": bool(getattr(engine, "loading", False)),
        "device": getattr(engine, "device", settings.device),
        "gpu": gpu,
        "setup": snapshot,
        "worker_running": worker,
        "job": focus,
        "queue_position": position,
        "queued": len(queued),
        "error": latest_error,
        "summary": " ".join(lines),
        "lines": lines,
        "server_time": time.time(),
        "tunnel": _tunnel_snapshot(),
    }


def _tunnel_snapshot() -> dict:
    from ficnarrator.tunnel import snapshot

    return snapshot()
