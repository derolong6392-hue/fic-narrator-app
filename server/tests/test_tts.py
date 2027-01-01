from pathlib import Path

from ficnarrator.audio import write_tone_wav
from ficnarrator.config import Settings
from ficnarrator.tts import IndexTtsEngine, MockTtsEngine, XttsEngine, build_engine, looks_truncated


def _settings(tmp_path: Path, backend: str) -> Settings:
    return Settings(
        data_dir=tmp_path,
        host="127.0.0.1",
        port=8787,
        token="test-token",
        device="cpu",
        tts_backend=backend,
        nfe_step=32,
        model_name="IndexTTS-2",
    )


def test_default_backend_is_indextts(tmp_path: Path):
    engine = build_engine(_settings(tmp_path, "indextts"))
    assert isinstance(engine, IndexTtsEngine)
    assert engine.name == "indextts-2"
    assert engine.max_chars >= 300


def test_backend_can_be_switched_without_loading_weights(tmp_path: Path):
    assert isinstance(build_engine(_settings(tmp_path, "mock")), MockTtsEngine)
    assert isinstance(build_engine(_settings(tmp_path, "xtts")), XttsEngine)


def test_short_clip_is_treated_as_truncated(tmp_path: Path):
    wav = tmp_path / "short.wav"
    write_tone_wav(wav, duration_s=0.3)
    text = "She opened the book and read the first quiet page aloud, then waited for the kettle."
    assert looks_truncated(text, wav)


def test_plausible_clip_is_not_treated_as_truncated(tmp_path: Path):
    wav = tmp_path / "ok.wav"
    write_tone_wav(wav, duration_s=4.0)
    text = "She opened the book and read the first quiet page aloud."
    assert not looks_truncated(text, wav)
