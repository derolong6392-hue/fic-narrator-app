from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import UploadFile

from ficnarrator.audio import AudioError, convert_voice_clip, probe_duration_ms
from ficnarrator.config import Settings
from ficnarrator.db import Database
from ficnarrator.tts import TtsEngine

ALLOWED_SUFFIXES = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".aac", ".webm", ".3gp", ".flac", ".mp4"}


class VoiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


async def save_upload(upload: UploadFile, dest_dir: Path) -> Path:
    suffix = Path(upload.filename or "clip.wav").suffix.lower() or ".wav"
    if suffix not in ALLOWED_SUFFIXES:
        raise VoiceError(
            "Upload an audio clip: mp3, m4a, wav, ogg, opus, aac, webm, or flac."
        )
    dest_dir.mkdir(parents=True, exist_ok=True)
    raw_path = dest_dir / f"upload-{uuid.uuid4().hex}{suffix}"
    size = 0
    with raw_path.open("wb") as handle:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > 40 * 1024 * 1024:
                handle.close()
                raw_path.unlink(missing_ok=True)
                raise VoiceError("The audio file is larger than 40 MB.")
            handle.write(chunk)
    if size < 1000:
        raw_path.unlink(missing_ok=True)
        raise VoiceError("The uploaded file is empty or too small.")
    return raw_path


def create_voice(
    db: Database,
    settings: Settings,
    engine: TtsEngine,
    name: str,
    raw_path: Path,
) -> dict:
    name = (name or "").strip()
    if not name:
        raise VoiceError("Give the voice a name.")
    if len(name) > 80:
        raise VoiceError("Voice names must be 80 characters or fewer.")

    voice_dir = settings.voices_dir / uuid.uuid4().hex
    voice_dir.mkdir(parents=True, exist_ok=True)
    wav_path = voice_dir / "reference.wav"
    try:
        duration_ms = convert_voice_clip(raw_path, wav_path)
    except AudioError as exc:
        shutil.rmtree(voice_dir, ignore_errors=True)
        raise VoiceError(str(exc)) from exc
    finally:
        raw_path.unlink(missing_ok=True)

    ref_text = ""
    try:
        engine.prepare_speaker(wav_path)
    except Exception:
        # The first narration job will compute speaker conditioning again.
        pass
    if engine.name not in {"indextts-2", "xtts-v2"}:
        try:
            ref_text = engine.transcribe(wav_path)
        except Exception:
            ref_text = ""

    voice = db.add_voice(name=name, wav_path=str(wav_path), ref_text=ref_text, duration_ms=duration_ms)
    return public_voice(voice)


def public_voice(voice: dict) -> dict:
    return {
        "id": voice["id"],
        "name": voice["name"],
        "ref_text": voice.get("ref_text") or "",
        "duration_ms": voice.get("duration_ms") or 0,
        "created_at": voice.get("created_at"),
    }


def delete_voice_files(voice: dict) -> None:
    wav = Path(voice["wav_path"])
    parent = wav.parent
    if parent.exists() and parent.name != "voices":
        shutil.rmtree(parent, ignore_errors=True)
    elif wav.exists():
        wav.unlink(missing_ok=True)


def f5_reference_wav(voice: dict) -> Path:
    """F5-TTS uses at most about 12 seconds of reference audio."""
    source = Path(voice["wav_path"])
    clipped = source.with_name("reference-f5.wav")
    if clipped.exists() and clipped.stat().st_mtime >= source.stat().st_mtime:
        return clipped
    from ficnarrator.audio import probe_duration_ms, run_ffmpeg

    if probe_duration_ms(source) <= 12500:
        return source
    run_ffmpeg(
        [
            "-y",
            "-i",
            str(source),
            "-t",
            "12",
            "-ac",
            "1",
            "-ar",
            "24000",
            str(clipped),
        ]
    )
    return clipped


def ensure_reference_text(db: Database, engine: TtsEngine, voice: dict) -> str:
    text = (voice.get("ref_text") or "").strip()
    if engine.name in {"indextts-2", "xtts-v2", "mock"}:
        return text
    ref = f5_reference_wav(voice)
    if text and ref == Path(voice["wav_path"]):
        return text
    # Re-transcribe when the synthesis clip is shorter than the stored sample,
    # so the reference text matches the audio F5-TTS actually hears.
    fresh = engine.transcribe(ref)
    if fresh:
        db.update_voice_text(voice["id"], fresh)
        return fresh
    return text


def voice_duration_ok(path: Path) -> bool:
    return probe_duration_ms(path) >= 6000
