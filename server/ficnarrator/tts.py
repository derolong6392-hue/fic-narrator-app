from __future__ import annotations

import os
import threading
from pathlib import Path

from ficnarrator.audio import write_tone_wav
from ficnarrator.config import Settings

XTTS_MODEL = "tts_models/multilingual/multi-dataset/xtts_v2"
XTTS_TEMPERATURE = 0.65
INDEXTTS_TEMPERATURE = 0.8
INDEXTTS_TOP_P = 0.8
INDEXTTS_TOP_K = 30
INDEXTTS_NUM_BEAMS = 3
INDEXTTS_REPETITION_PENALTY = 10.0
INDEXTTS_DIFFUSION_STEPS = 25
INDEXTTS_CFG_RATE = 0.7


class TtsEngine:
    name = "base"
    sample_rate = 24000
    max_chars = 240

    def __init__(self, settings: Settings):
        self.settings = settings
        self.ready = False
        self.loading = False
        self.device = "cpu"
        self._lock = threading.Lock()

    def load(self) -> None:
        self.ready = True

    def transcribe(self, wav_path: Path) -> str:
        return ""

    def prepare_speaker(self, ref_wav: Path) -> None:
        return None

    def synthesize(self, text: str, ref_wav: Path, ref_text: str, out_wav: Path, seed: int | None = None) -> None:
        raise NotImplementedError


class MockTtsEngine(TtsEngine):
    name = "mock"

    def load(self) -> None:
        self.device = "cpu"
        self.ready = True

    def transcribe(self, wav_path: Path) -> str:
        return "This is a short reference clip used for testing."

    def synthesize(self, text: str, ref_wav: Path, ref_text: str, out_wav: Path, seed: int | None = None) -> None:
        # Duration scales with text so progress and playback lengths stay plausible.
        seconds = min(32.0, max(0.4, len(text) / 14.0))
        frequency = 220.0 + float((seed or 0) % 160)
        write_tone_wav(out_wav, duration_s=seconds, sample_rate=self.sample_rate, frequency=frequency)


class IndexTtsEngine(TtsEngine):
    """IndexTTS-2 zero-shot cloning. Quality defaults, no distilled decoder."""

    name = "indextts-2"
    sample_rate = 24000
    max_chars = 360

    def __init__(self, settings: Settings):
        super().__init__(settings)
        self._tts = None
        self._speaker_key: str | None = None

    def _resolve_device(self) -> str:
        requested = (self.settings.device or "auto").lower()
        try:
            import torch
        except Exception:
            return "cpu"
        if requested == "cpu":
            return "cpu"
        if requested == "cuda" or requested == "auto":
            return "cuda:0" if torch.cuda.is_available() else "cpu"
        return "cpu"

    def _model_dir(self) -> Path:
        override = os.environ.get("FIC_NARRATOR_INDEXTTS_DIR")
        if override:
            return Path(override)
        return self.settings.data_dir / "models" / "IndexTTS-2"

    def load(self) -> None:
        with self._lock:
            if self._tts is not None:
                self.ready = True
                return
            self.loading = True
            try:
                self._load_locked()
            finally:
                self.loading = False

    def _load_locked(self) -> None:
        model_dir = self._model_dir()
        cfg = model_dir / "config.yaml"
        if not cfg.exists():
            raise RuntimeError(
                f"IndexTTS-2 weights were not found in {model_dir}. Open Fic Narrator and let setup finish."
            )
        from indextts.infer_v2 import IndexTTS2

        self.device = self._resolve_device()
        # FP16 is required on an 8 GB card. FP32 peaks above 8 GB.
        # The text-emotion model is left unloaded so the clone model stays in VRAM.
        # Emotion and pacing still follow the reference clip.
        self._tts = IndexTTS2(
            cfg_path=str(cfg),
            model_dir=str(model_dir),
            use_fp16=self.device.startswith("cuda"),
            device=self.device,
            use_cuda_kernel=False,
            use_deepspeed=False,
            use_accel=False,
            use_torch_compile=False,
            use_qwen_emo=False,
        )
        self.ready = True

    def prepare_speaker(self, ref_wav: Path) -> None:
        self.load()
        self._speaker_key = str(ref_wav.resolve())

    def synthesize(self, text: str, ref_wav: Path, ref_text: str, out_wav: Path, seed: int | None = None) -> None:
        spoken = text.strip()
        self._render(spoken, ref_wav, out_wav, seed=seed)
        if looks_truncated(spoken, out_wav) and len(spoken) > 40:
            from ficnarrator.audio import concat_audio
            from ficnarrator.textutil import split_long_paragraph

            parts = split_long_paragraph(spoken, max(40, len(spoken) // 2))
            if len(parts) > 1:
                pieces: list[Path] = []
                for index, part in enumerate(parts):
                    piece = out_wav.with_name(f"{out_wav.stem}.retry{index}.wav")
                    self.synthesize(part, ref_wav, ref_text, piece, seed=seed)
                    pieces.append(piece)
                concat_audio(pieces, out_wav, pause_ms=80)
                for piece in pieces:
                    piece.unlink(missing_ok=True)

    def _render(self, text: str, ref_wav: Path, out_wav: Path, seed: int | None = None) -> None:
        self.prepare_speaker(ref_wav)
        assert self._tts is not None
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        raw = out_wav.with_suffix(".indextts.wav")
        # Same reference path every chunk, so IndexTTS reuses the cached speaker
        # and emotion conditioning instead of re-reading a slightly different clip.
        with self._lock:
            if seed is not None:
                _apply_seed(seed)
            self._tts.infer(
                spk_audio_prompt=str(ref_wav),
                text=text,
                output_path=str(raw),
                emo_audio_prompt=str(ref_wav),
                emo_alpha=1.0,
                use_random=False,
                interval_silence=180,
                max_text_tokens_per_segment=120,
                do_sample=True,
                temperature=INDEXTTS_TEMPERATURE,
                top_p=INDEXTTS_TOP_P,
                top_k=INDEXTTS_TOP_K,
                num_beams=INDEXTTS_NUM_BEAMS,
                repetition_penalty=INDEXTTS_REPETITION_PENALTY,
                max_mel_tokens=1800,
            )
        from ficnarrator.audio import run_ffmpeg

        if not raw.exists() or raw.stat().st_size < 1000:
            raise RuntimeError("IndexTTS-2 did not write audio for this passage.")
        run_ffmpeg(
            [
                "-y",
                "-i",
                str(raw),
                "-ac",
                "1",
                "-ar",
                "24000",
                str(out_wav),
            ]
        )
        raw.unlink(missing_ok=True)


class XttsEngine(TtsEngine):
    """XTTS-v2 zero-shot cloning. Fits an 8 GB RTX 4060 and needs no reference transcript."""

    name = "xtts-v2"
    sample_rate = 24000
    max_chars = 240

    def __init__(self, settings: Settings):
        super().__init__(settings)
        self._model = None
        self._speaker_key: str | None = None
        self._gpt_cond_latent = None
        self._speaker_embedding = None

    def _resolve_device(self) -> str:
        requested = (self.settings.device or "auto").lower()
        if requested in {"cpu", "cuda"}:
            if requested == "cuda":
                try:
                    import torch

                    if not torch.cuda.is_available():
                        return "cpu"
                except Exception:
                    return "cpu"
            return requested
        try:
            import torch

            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                self.ready = True
                return
            os.environ.setdefault("COQUI_TOS_AGREED", "1")
            _patch_torchaudio()
            from TTS.api import TTS

            self.device = self._resolve_device()
            tts = TTS(XTTS_MODEL).to(self.device)
            self._model = tts.synthesizer.tts_model
            self.ready = True

    def prepare_speaker(self, ref_wav: Path) -> None:
        self.load()
        key = str(ref_wav.resolve())
        cache = ref_wav.with_name("xtts-latents.pt")
        with self._lock:
            if self._speaker_key == key and self._gpt_cond_latent is not None:
                return
            import torch

            if cache.exists() and cache.stat().st_mtime >= ref_wav.stat().st_mtime:
                payload = torch.load(cache, map_location="cpu", weights_only=True)
                self._gpt_cond_latent = payload["gpt_cond_latent"]
                self._speaker_embedding = payload["speaker_embedding"]
                self._speaker_key = key
                return
            assert self._model is not None
            gpt_cond_latent, speaker_embedding = self._model.get_conditioning_latents(
                audio_path=str(ref_wav),
                max_ref_length=30,
                gpt_cond_len=12,
                gpt_cond_chunk_len=6,
            )
            self._gpt_cond_latent = gpt_cond_latent.detach().cpu()
            self._speaker_embedding = speaker_embedding.detach().cpu()
            self._speaker_key = key
            torch.save(
                {
                    "gpt_cond_latent": self._gpt_cond_latent,
                    "speaker_embedding": self._speaker_embedding,
                },
                cache,
            )

    def synthesize(self, text: str, ref_wav: Path, ref_text: str, out_wav: Path, seed: int | None = None) -> None:
        self.prepare_speaker(ref_wav)
        assert self._model is not None
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        spoken = text.strip()
        if len(spoken) > self.max_chars:
            spoken = spoken[: self.max_chars].rsplit(" ", 1)[0] or spoken[: self.max_chars]
        with self._lock:
            if seed is not None:
                _apply_seed(seed)
            result = self._model.inference(
                spoken,
                "en",
                self._gpt_cond_latent,
                self._speaker_embedding,
                temperature=XTTS_TEMPERATURE,
                repetition_penalty=5.0,
                top_k=50,
                top_p=0.85,
                enable_text_splitting=False,
            )
        wav = result["wav"]
        import numpy as np
        import soundfile as sf

        audio = np.asarray(wav, dtype=np.float32).reshape(-1)
        sf.write(str(out_wav), audio, self.sample_rate)


def _apply_seed(seed: int) -> None:
    import random

    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed % (2**32 - 1))
    except Exception:
        pass
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except Exception:
        pass


def _patch_torchaudio() -> None:
    """torchaudio 2.9+ routes load/save through torchcodec, which is unreliable here.

    XTTS only needs waveform plus sample rate, so soundfile is enough.
    """
    import soundfile as sf
    import torch
    import torchaudio

    if getattr(torchaudio.load, "_fic_narrator", False):
        return

    def load(path, *args, **kwargs):
        data, sample_rate = sf.read(str(path), dtype="float32", always_2d=True)
        waveform = torch.from_numpy(data.T.copy())
        return waveform, sample_rate

    def save(path, waveform, sample_rate, *args, **kwargs):
        data = waveform.detach().cpu().numpy()
        if getattr(data, "ndim", 1) == 2:
            data = data.T
        sf.write(str(path), data, int(sample_rate))

    load._fic_narrator = True  # type: ignore[attr-defined]
    torchaudio.load = load  # type: ignore[assignment]
    torchaudio.save = save  # type: ignore[assignment]


def looks_truncated(text: str, wav_path: Path) -> bool:
    """True when the clip is far shorter than the words that were requested.

    IndexTTS can stop early when a segment hits the mel-token limit. A retry
    with a shorter split is cheaper than leaving a clipped sentence in the chapter.
    """
    from ficnarrator.audio import probe_duration_ms

    duration = probe_duration_ms(wav_path) / 1000.0
    letters = sum(char.isalnum() for char in text)
    if letters < 8:
        return duration < 0.12
    # Fast English is still well above about 22 letters per second.
    expected_min = max(0.45, letters / 22.0)
    return duration < expected_min * 0.5


def build_engine(settings: Settings) -> TtsEngine:
    backend = (settings.tts_backend or "indextts").lower()
    if backend == "mock":
        return MockTtsEngine(settings)
    if backend in {"xtts", "xtts-v2"}:
        return XttsEngine(settings)
    return IndexTtsEngine(settings)
