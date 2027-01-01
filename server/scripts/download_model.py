"""Download IndexTTS-2 weights into the Fic Narrator data directory."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> None:
    from huggingface_hub import snapshot_download

    from ficnarrator.config import load_settings

    settings = load_settings()
    target = Path(os.environ.get("FIC_NARRATOR_INDEXTTS_DIR") or (settings.data_dir / "models" / "IndexTTS-2"))
    target.mkdir(parents=True, exist_ok=True)
    print(f"Downloading IndexTTS-2 to {target}...")
    snapshot_download("IndexTeam/IndexTTS-2", local_dir=str(target))
    if not (target / "config.yaml").exists():
        raise SystemExit("IndexTTS-2 download finished, but config.yaml is missing.")
    try:
        from indextts.utils.model_download import ensure_models_available

        print("Downloading IndexTTS-2 helper models...")
        ensure_models_available(str(target))
    except Exception as exc:
        print(f"Helper models will download on the first narration: {exc}")
    print("IndexTTS-2 weights are ready.")


if __name__ == "__main__":
    main()
