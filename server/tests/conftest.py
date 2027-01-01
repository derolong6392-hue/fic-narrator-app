from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ficnarrator.app import create_app
from ficnarrator.audio import write_tone_wav
from ficnarrator.config import Settings
from ficnarrator.db import Database
from ficnarrator.tts import MockTtsEngine


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    data = tmp_path / "data"
    data.mkdir()
    (data / "voices").mkdir()
    (data / "audio").mkdir()
    return Settings(
        data_dir=data,
        host="127.0.0.1",
        port=8787,
        token="test-token",
        device="cpu",
        tts_backend="mock",
        nfe_step=16,
        model_name="IndexTTS-2",
    )


@pytest.fixture()
def client(settings: Settings) -> TestClient:
    db = Database(settings.db_path)
    engine = MockTtsEngine(settings)
    engine.load()
    app = create_app(settings=settings, db=db, engine=engine, start_worker=True)
    with TestClient(app) as test_client:
        yield test_client
    db.close()


@pytest.fixture()
def auth() -> dict[str, str]:
    return {"Authorization": "Bearer test-token"}


@pytest.fixture()
def sample_wav(tmp_path: Path) -> Path:
    path = tmp_path / "sample.wav"
    write_tone_wav(path, duration_s=8.0)
    return path


@pytest.fixture(autouse=True)
def _no_live_network(monkeypatch: pytest.MonkeyPatch) -> None:
    # Individual tests opt into live fetches explicitly.
    os.environ.setdefault("FIC_NARRATOR_TTS", "mock")
