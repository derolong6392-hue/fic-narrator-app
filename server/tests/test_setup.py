from pathlib import Path

from ficnarrator.config import Settings
from ficnarrator.setup_runtime import SetupController


def _settings(tmp_path: Path) -> Settings:
    data = tmp_path / "data"
    data.mkdir()
    return Settings(
        data_dir=data,
        host="127.0.0.1",
        port=8787,
        token="test-token",
        device="cpu",
        tts_backend="indextts",
        nfe_step=16,
        model_name="IndexTTS-2",
    )


def test_setup_is_required_when_the_marker_survives_but_indextts_is_missing(tmp_path, monkeypatch):
    settings = _settings(tmp_path)
    model = settings.data_dir / "models" / "IndexTTS-2"
    model.mkdir(parents=True)
    (model / "config.yaml").write_text("model: test\n", encoding="utf-8")
    (settings.data_dir / "setup-complete.json").write_text("{}", encoding="utf-8")
    setup = SetupController(settings, "indextts-2")
    monkeypatch.setattr(setup, "engine_installed", lambda: False)
    assert setup.required() is True


def test_setup_is_not_required_when_engine_and_weights_are_present(tmp_path, monkeypatch):
    settings = _settings(tmp_path)
    model = settings.data_dir / "models" / "IndexTTS-2"
    model.mkdir(parents=True)
    (model / "config.yaml").write_text("model: test\n", encoding="utf-8")
    (settings.data_dir / "setup-complete.json").write_text("{}", encoding="utf-8")
    setup = SetupController(settings, "indextts-2")
    monkeypatch.setattr(setup, "engine_installed", lambda: True)
    assert setup.required() is False
