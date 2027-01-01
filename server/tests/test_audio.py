from pathlib import Path

from ficnarrator.audio import convert_voice_clip, polish_chunk, probe_duration_ms, wav_to_mp3, write_tone_wav


def test_convert_voice_clip_trims_long_audio(tmp_path: Path):
    src = tmp_path / "long.wav"
    dest = tmp_path / "clean.wav"
    write_tone_wav(src, duration_s=36.0)
    duration = convert_voice_clip(src, dest, max_seconds=30.0, min_seconds=6.0)
    assert dest.exists()
    assert 8000 <= duration <= 31000
    assert probe_duration_ms(dest) == duration


def test_convert_voice_clip_rejects_short_audio(tmp_path: Path):
    src = tmp_path / "short.wav"
    dest = tmp_path / "clean.wav"
    write_tone_wav(src, duration_s=2.0)
    try:
        convert_voice_clip(src, dest)
        assert False, "expected failure"
    except Exception as exc:
        assert "at least" in str(exc)


def test_polish_chunk_pads_and_keeps_audio(tmp_path: Path):
    src = tmp_path / "chunk.wav"
    write_tone_wav(src, duration_s=1.0)
    before = probe_duration_ms(src)
    polish_chunk(src)
    after = probe_duration_ms(src)
    assert after > before
    mp3 = tmp_path / "chunk.mp3"
    wav_to_mp3(src, mp3)
    assert mp3.exists() and mp3.stat().st_size > 200
