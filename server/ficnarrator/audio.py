from __future__ import annotations

import json
import shutil
import subprocess
import wave
from pathlib import Path

from ficnarrator.hidden import run_hidden


class AudioError(Exception):
    pass


def require_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise AudioError("The bundled ffmpeg program is missing. Reinstall Fic Narrator.")
    return path


def run_ffmpeg(args: list[str]) -> None:
    ffmpeg = require_ffmpeg()
    proc = run_hidden(
        [ffmpeg, "-hide_banner", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "ffmpeg failed").strip()
        raise AudioError(detail)


def probe_duration_ms(path: Path) -> int:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        proc = run_hidden(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            try:
                duration = float(json.loads(proc.stdout)["format"]["duration"])
                return max(0, int(duration * 1000))
            except (KeyError, ValueError, json.JSONDecodeError):
                pass
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wav:
            frames = wav.getnframes()
            rate = wav.getframerate() or 1
            return int(frames * 1000 / rate)
    return 0


def convert_voice_clip(src: Path, dest: Path, max_seconds: float = 30.0, min_seconds: float = 6.0) -> int:
    """Convert an uploaded clip to mono 24 kHz WAV and keep about 10-30 seconds of speech."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp.wav")
    # Decode, downmix, resample, trim leading silence, then normalize.
    # areverse is avoided: on some ffmpeg builds it stalls when chained with silenceremove.
    run_ffmpeg(
        [
            "-y",
            "-i",
            str(src),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-af",
            "silenceremove=start_periods=1:start_duration=0.15:start_threshold=-40dB,"
            "loudnorm=I=-16:TP=-1.5:LRA=11",
            str(tmp),
        ]
    )
    duration_ms = probe_duration_ms(tmp)
    if duration_ms < int(min_seconds * 1000):
        tmp.unlink(missing_ok=True)
        raise AudioError(
            f"The clip is only {duration_ms / 1000:.1f}s of speech. Upload or record at least {min_seconds:.0f} seconds."
        )
    if duration_ms > int(max_seconds * 1000):
        trimmed = dest.with_suffix(".trim.wav")
        # Keep a window from a little after the start so the sample is steady speech.
        start = 0.4 if duration_ms > 20000 else 0.0
        run_ffmpeg(
            [
                "-y",
                "-ss",
                f"{start:.2f}",
                "-t",
                f"{max_seconds:.2f}",
                "-i",
                str(tmp),
                "-ac",
                "1",
                "-ar",
                "24000",
                str(trimmed),
            ]
        )
        tmp.unlink(missing_ok=True)
        trimmed.replace(dest)
    else:
        tmp.replace(dest)
    return probe_duration_ms(dest)


def polish_chunk(path: Path) -> None:
    """Pad and fade chunk edges, then match loudness so joined narration stays even.

    Fast models often clip the last consonant and jump in volume between chunks.
    A short fade, a little silence on each edge, and the same loudness target
    keep words intact and stop one chunk from shouting over the next.
    """
    duration = max(probe_duration_ms(path) / 1000.0, 0.25)
    fade = 0.045
    fade_out_at = max(0.0, duration - fade)
    tmp = path.with_suffix(".polish.wav")
    run_ffmpeg(
        [
            "-y",
            "-i",
            str(path),
            "-af",
            (
                f"afade=t=in:st=0:d={fade:.3f},"
                f"afade=t=out:st={fade_out_at:.3f}:d={fade:.3f},"
                "adelay=80:all=1,"
                "apad=pad_dur=0.14,"
                "loudnorm=I=-16:TP=-1.5:LRA=7"
            ),
            "-ac",
            "1",
            "-ar",
            "24000",
            str(tmp),
        ]
    )
    tmp.replace(path)


def wav_to_mp3(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-y",
            "-i",
            str(src),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "128k",
            str(dest),
        ]
    )


def wav_to_m4a(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "-y",
            "-i",
            str(src),
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            "-movflags",
            "+faststart",
            str(dest),
        ]
    )


def concat_audio(parts: list[Path], dest: Path, pause_ms: int = 280) -> int:
    if not parts:
        raise AudioError("No audio chunks to join.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if len(parts) == 1 and pause_ms <= 0:
        if parts[0].suffix.lower() == dest.suffix.lower():
            shutil.copyfile(parts[0], dest)
        else:
            wav_to_m4a(parts[0], dest)
        return probe_duration_ms(dest)

    list_file = dest.with_suffix(".concat.txt")
    silence = dest.with_suffix(".silence.wav")
    if pause_ms > 0:
        run_ffmpeg(
            [
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=24000:cl=mono",
                "-t",
                f"{pause_ms / 1000:.3f}",
                str(silence),
            ]
        )
    lines: list[str] = []
    for i, part in enumerate(parts):
        lines.append(f"file '{part.resolve().as_posix()}'")
        if pause_ms > 0 and i < len(parts) - 1:
            lines.append(f"file '{silence.resolve().as_posix()}'")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    joined = dest.with_suffix(".joined.wav")
    run_ffmpeg(
        [
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-ac",
            "1",
            "-ar",
            "24000",
            str(joined),
        ]
    )
    if dest.suffix.lower() == ".m4a":
        wav_to_m4a(joined, dest)
        joined.unlink(missing_ok=True)
    else:
        joined.replace(dest)
    list_file.unlink(missing_ok=True)
    silence.unlink(missing_ok=True)
    return probe_duration_ms(dest)


def write_tone_wav(path: Path, duration_s: float = 0.4, sample_rate: int = 24000, frequency: float = 220.0) -> None:
    """Tiny valid WAV used by the mock TTS engine in tests."""
    import math
    import struct

    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(duration_s * sample_rate)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n):
            sample = int(8000 * math.sin(2 * math.pi * frequency * i / sample_rate))
            frames += struct.pack("<h", sample)
        wav.writeframes(frames)
