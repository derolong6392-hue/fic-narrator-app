from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path


def default_data_dir() -> Path:
    override = os.environ.get("FIC_NARRATOR_DATA")
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "FicNarrator"
    return Path.home() / ".fic-narrator"


@dataclass
class Settings:
    data_dir: Path
    host: str
    port: int
    token: str
    device: str
    tts_backend: str
    nfe_step: int
    model_name: str

    @property
    def db_path(self) -> Path:
        return self.data_dir / "library.db"

    @property
    def voices_dir(self) -> Path:
        return self.data_dir / "voices"

    @property
    def audio_dir(self) -> Path:
        return self.data_dir / "audio"

    @property
    def config_path(self) -> Path:
        return self.data_dir / "config.json"


def _read_config(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def load_settings() -> Settings:
    data_dir = default_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "voices").mkdir(exist_ok=True)
    (data_dir / "audio").mkdir(exist_ok=True)

    stored = _read_config(data_dir / "config.json")
    token = os.environ.get("FIC_NARRATOR_TOKEN") or stored.get("token")
    if not token:
        token = secrets.token_urlsafe(24)

    host = os.environ.get("FIC_NARRATOR_HOST", stored.get("host", "0.0.0.0"))
    port = int(os.environ.get("FIC_NARRATOR_PORT", stored.get("port", 8787)))
    device = os.environ.get("FIC_NARRATOR_DEVICE", stored.get("device", "auto"))
    tts_backend = os.environ.get("FIC_NARRATOR_TTS", stored.get("tts_backend", "indextts"))
    nfe_default = 32
    nfe_step = int(os.environ.get("FIC_NARRATOR_NFE", stored.get("nfe_step", nfe_default)))
    model_name = os.environ.get("FIC_NARRATOR_MODEL", "IndexTTS-2")

    settings = Settings(
        data_dir=data_dir,
        host=host,
        port=port,
        token=token,
        device=device,
        tts_backend=tts_backend,
        nfe_step=nfe_step,
        model_name=model_name,
    )
    save_settings(settings)
    return settings


def save_settings(settings: Settings) -> None:
    payload = {
        "token": settings.token,
        "host": settings.host,
        "port": settings.port,
        "device": settings.device,
        "tts_backend": settings.tts_backend,
        "nfe_step": settings.nfe_step,
    }
    settings.config_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
