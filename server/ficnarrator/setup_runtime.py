from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

from ficnarrator.config import Settings
from ficnarrator.gpu import check_gpu

INDEX_COMMIT = "d9e41aac89fd00b3d71497fddb287b7f24613712"
INDEX_ZIP = f"https://codeload.github.com/index-tts/index-tts/zip/{INDEX_COMMIT}"
TORCH_INDEX = "https://download.pytorch.org/whl/cu128"


class SetupController:
    def __init__(self, settings: Settings, engine_name: str):
        self.settings = settings
        self.engine_name = engine_name
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.state = {
            "required": self.required(),
            "status": "ready" if not self.required() else "idle",
            "progress": 1.0 if not self.required() else 0.0,
            "message": "Ready." if not self.required() else "Fic Narrator needs to finish setup.",
            "error": "",
            "gpu": None,
        }

    def marker_path(self) -> Path:
        return self.settings.data_dir / "setup-complete.json"

    def model_dir(self) -> Path:
        override = os.environ.get("FIC_NARRATOR_INDEXTTS_DIR")
        if override:
            return Path(override)
        return self.settings.data_dir / "models" / "IndexTTS-2"

    def required(self) -> bool:
        if self.engine_name == "mock" or os.environ.get("FIC_NARRATOR_SKIP_SETUP") == "1":
            return False
        if self.engine_name != "indextts-2":
            return False
        return not (self.marker_path().exists() and (self.model_dir() / "config.yaml").exists())

    def snapshot(self) -> dict:
        with self._lock:
            payload = dict(self.state)
        payload["required"] = self.required()
        if not payload["required"] and payload["status"] != "running":
            payload["status"] = "ready"
            payload["progress"] = 1.0
        return payload

    def start(self) -> dict:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return dict(self.state)
            if not self.required():
                self.state.update(required=False, status="ready", progress=1.0, message="Ready.", error="")
                return dict(self.state)
            self.state.update(status="running", progress=0.02, message="Starting setup…", error="")
            self._thread = threading.Thread(target=self._run, name="fic-setup", daemon=True)
            self._thread.start()
            return dict(self.state)

    def _update(self, progress: float, message: str) -> None:
        with self._lock:
            self.state.update(status="running", progress=progress, message=message, error="")

    def _fail(self, message: str, gpu: dict | None = None) -> None:
        with self._lock:
            self.state.update(status="error", message=message, error=message, gpu=gpu)

    def _run(self) -> None:
        try:
            self._update(0.05, "Checking the NVIDIA GPU and driver…")
            gpu = check_gpu()
            with self._lock:
                self.state["gpu"] = gpu
            if not gpu["ok"]:
                self._fail(gpu["message"], gpu)
                return

            self._update(0.12, f"{gpu['message']} Downloading the IndexTTS-2 program files…")
            source = self._download_index_source()

            self._update(0.28, "Downloading CUDA PyTorch for the NVIDIA GPU. This is a large download…")
            self._pip(
                [
                    "install",
                    "torch==2.8.0",
                    "torchaudio==2.8.0",
                    "--index-url",
                    TORCH_INDEX,
                ]
            )

            self._update(0.62, "Installing IndexTTS-2 and its voice libraries…")
            self._pip(["install", str(source)])

            self._update(0.78, "Downloading the IndexTTS-2 voice model…")
            self._download_weights()

            self._update(0.94, "Checking that the voice model can load…")
            self._verify_import()

            self.marker_path().write_text(
                json.dumps({"commit": INDEX_COMMIT, "gpu": gpu}, indent=2),
                encoding="utf-8",
            )
            with self._lock:
                self.state.update(
                    required=False,
                    status="ready",
                    progress=1.0,
                    message="Setup finished. Fic Narrator is ready.",
                    error="",
                    gpu=gpu,
                )
        except Exception as exc:
            self._fail(str(exc) or "Setup failed.")

    def _download_index_source(self) -> Path:
        vendor = self.settings.data_dir / "vendor"
        vendor.mkdir(parents=True, exist_ok=True)
        target = vendor / "index-tts"
        marker = target / ".fic-commit"
        if marker.exists() and marker.read_text(encoding="utf-8").strip() == INDEX_COMMIT and (target / "pyproject.toml").exists():
            return target
        archive = vendor / "index-tts.zip"
        urlretrieve(INDEX_ZIP, archive)
        extract_root = vendor / "index-tts-extract"
        if extract_root.exists():
            shutil.rmtree(extract_root)
        extract_root.mkdir()
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(extract_root)
        extracted = next(extract_root.iterdir())
        if target.exists():
            shutil.rmtree(target)
        extracted.rename(target)
        shutil.rmtree(extract_root, ignore_errors=True)
        archive.unlink(missing_ok=True)
        marker.write_text(INDEX_COMMIT, encoding="utf-8")
        return target

    def _pip(self, args: list[str]) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", *args],
            capture_output=True,
            text=True,
        )
        log = self.settings.data_dir / "setup.log"
        with log.open("a", encoding="utf-8") as handle:
            handle.write(proc.stdout or "")
            handle.write(proc.stderr or "")
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "pip failed").strip().splitlines()
            raise RuntimeError(detail[-1] if detail else "A setup download failed.")

    def _download_weights(self) -> None:
        from huggingface_hub import snapshot_download

        target = self.model_dir()
        target.mkdir(parents=True, exist_ok=True)
        snapshot_download("IndexTeam/IndexTTS-2", local_dir=str(target))
        if not (target / "config.yaml").exists():
            raise RuntimeError("The IndexTTS-2 download finished, but the model files are incomplete.")
        try:
            from indextts.utils.model_download import ensure_models_available

            ensure_models_available(str(target))
        except Exception as exc:
            # Helper weights can also download on the first narration.
            log = self.settings.data_dir / "setup.log"
            with log.open("a", encoding="utf-8") as handle:
                handle.write(f"Helper model download deferred: {exc}\n")

    def _verify_import(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-c", "import torch, indextts; print(torch.__version__)"],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "import failed").strip().splitlines()
            raise RuntimeError(detail[-1] if detail else "IndexTTS-2 did not install correctly.")
        if not (self.model_dir() / "config.yaml").exists():
            raise RuntimeError("IndexTTS-2 weights are missing after setup.")
