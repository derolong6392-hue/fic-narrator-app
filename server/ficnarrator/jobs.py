from __future__ import annotations

import queue
import threading
import traceback
from pathlib import Path

from ficnarrator.audio import concat_audio, polish_chunk, probe_duration_ms, wav_to_m4a
from ficnarrator.config import Settings
from ficnarrator.db import Database
from ficnarrator.textutil import approval_preview_text, chunk_paragraphs, prepare_tts_text
from ficnarrator.tts import TtsEngine
from ficnarrator.voices import ensure_reference_text

PREVIEW_LINE = (
    "The lamp was lit, and the kettle began to sing. "
    "She opened the book and read the first quiet page aloud."
)


class JobQueue:
    def __init__(self, db: Database, settings: Settings, engine: TtsEngine):
        self.db = db
        self.settings = settings
        self.engine = engine
        self._queue: queue.Queue[str] = queue.Queue()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="fic-narrator-jobs", daemon=True)
        self._started = False

    def start(self) -> None:
        if not self._started:
            self._started = True
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._queue.put("")

    def enqueue(self, job_id: str) -> None:
        self._queue.put(job_id)

    def worker_alive(self) -> bool:
        return self._started and self._thread.is_alive()

    def _run(self) -> None:
        while not self._stop.is_set():
            job_id = self._queue.get()
            if not job_id or self._stop.is_set():
                continue
            job = self.db.get_job(job_id)
            if not job or job["status"] not in {"queued", "running"}:
                continue
            try:
                self.db.update_job(job_id, status="running", message="Starting")
                if not self.engine.ready:
                    self.db.update_job(job_id, message="Loading the voice model")
                if job["kind"] == "preview":
                    self._run_preview(job)
                elif job["kind"] == "approval":
                    self._run_approval(job)
                elif job["kind"] == "generate":
                    self._run_generate(job)
                else:
                    raise RuntimeError(f"Unknown job kind {job['kind']}")
                self.db.update_job(job_id, status="done", progress=1.0, message="Finished", error="")
            except Exception as exc:
                self.db.update_job(
                    job_id,
                    status="error",
                    message="Failed",
                    error=str(exc) or traceback.format_exc(limit=2),
                )

    def _run_preview(self, job: dict) -> None:
        voice = self.db.get_voice(job["voice_id"])
        if not voice:
            raise RuntimeError("Voice not found.")
        self.engine.load()
        ref_text = ensure_reference_text(self.db, self.engine, voice)
        out_dir = self.settings.voices_dir / voice["id"]
        # reference.wav lives in a per-voice folder; previews sit beside it.
        wav_parent = Path(voice["wav_path"]).parent
        out_dir = wav_parent if wav_parent.exists() else out_dir
        wav_path = out_dir / "preview.wav"
        m4a_path = out_dir / "preview.m4a"
        self.db.update_job(job["id"], message="Generating preview", progress=0.2)
        ref_wav = Path(voice["wav_path"])
        self.engine.prepare_speaker(ref_wav)
        self.engine.synthesize(prepare_tts_text(PREVIEW_LINE), ref_wav, ref_text, wav_path)
        polish_chunk(wav_path)
        wav_to_m4a(wav_path, m4a_path)
        self.db.update_job(job["id"], progress=1.0, message="Preview ready")

    def _run_approval(self, job: dict) -> None:
        fic = self.db.get_fic(job["fic_id"])
        voice = self.db.get_voice(job["voice_id"])
        if not fic or not voice:
            raise RuntimeError("Fic or voice not found.")
        approval = self.db.get_approval(fic["id"], voice["id"])
        if not approval:
            raise RuntimeError("Approval preview was not prepared.")
        chapters = self.db.list_chapters(fic["id"])
        if not chapters:
            raise RuntimeError("This fic has no chapters.")
        preview_text = approval_preview_text(chapters[0]["paragraphs"])
        if not preview_text:
            raise RuntimeError("This fic has no text to preview.")
        self.engine.load()
        ref_text = ensure_reference_text(self.db, self.engine, voice)
        ref_wav = Path(voice["wav_path"])
        self.engine.prepare_speaker(ref_wav)
        out_dir = self.settings.audio_dir / fic["id"] / voice["id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        wav_path = out_dir / "approval.wav"
        m4a_path = out_dir / "approval.m4a"
        self.db.update_job(job["id"], message="Rendering the opening preview", progress=0.25)
        seed = int(approval["seed"])
        self.engine.synthesize(prepare_tts_text(preview_text), ref_wav, ref_text, wav_path, seed=seed)
        polish_chunk(wav_path)
        wav_to_m4a(wav_path, m4a_path)
        duration = probe_duration_ms(m4a_path) or probe_duration_ms(wav_path)
        wav_path.unlink(missing_ok=True)
        self.db.save_approval(
            fic["id"],
            voice["id"],
            seed,
            "ready",
            text=preview_text,
            path=str(m4a_path),
            duration_ms=duration,
        )
        self.db.update_job(job["id"], progress=1.0, message="Preview ready. Does this sound good?")

    def _run_generate(self, job: dict) -> None:
        fic = self.db.get_fic(job["fic_id"])
        voice = self.db.get_voice(job["voice_id"])
        if not fic or not voice:
            raise RuntimeError("Fic or voice not found.")
        approval = self.db.get_approval(fic["id"], voice["id"])
        if not approval or approval["status"] != "approved":
            raise RuntimeError("Approve the preview before generating the full fic.")
        seed = int(approval["seed"])
        self.engine.load()
        ref_text = ensure_reference_text(self.db, self.engine, voice)
        ref_wav = Path(voice["wav_path"])
        self.engine.prepare_speaker(ref_wav)
        chapters = self.db.list_chapters(fic["id"])
        if job["chapter_index"] is not None:
            chapters = [c for c in chapters if c["index"] == job["chapter_index"]]
        if not chapters:
            raise RuntimeError("No chapters to generate.")

        total_chunks = 0
        prepared: list[tuple[dict, list]] = []
        for chapter in chapters:
            chunks = chunk_paragraphs(chapter["paragraphs"], max_chars=self.engine.max_chars)
            if not chunks:
                continue
            existing = self.db.list_chunks(fic["id"], voice["id"], chapter["index"])
            same = (
                len(existing) == len(chunks)
                and all(existing[i]["text"] == chunks[i].text for i in range(len(chunks)))
                and all(row["status"] == "ready" and Path(row["path"]).exists() for row in existing)
            )
            audio_row = self.db.get_chapter_audio(fic["id"], voice["id"], chapter["index"])
            if same and audio_row and audio_row["status"] == "ready" and Path(audio_row["path"]).exists():
                prepared.append((chapter, []))
                continue
            if not same:
                self.db.replace_chunks(
                    fic["id"],
                    voice["id"],
                    chapter["index"],
                    [
                        {
                            "index": chunk.index,
                            "text": chunk.text,
                            "paragraph_start": chunk.paragraph_start,
                            "paragraph_end": chunk.paragraph_end,
                        }
                        for chunk in chunks
                    ],
                )
            prepared.append((chapter, chunks))
            total_chunks += len(chunks)

        done_chunks = 0
        if total_chunks == 0:
            self.db.update_job(job["id"], progress=1.0, message="Already generated")
            return

        for chapter, chunks in prepared:
            if not chunks:
                continue
            chapter_dir = self.settings.audio_dir / fic["id"] / voice["id"] / f"ch{chapter['index']:04d}"
            chapter_dir.mkdir(parents=True, exist_ok=True)
            ready_paths: list[Path] = []
            stored = self.db.list_chunks(fic["id"], voice["id"], chapter["index"])
            for chunk in chunks:
                row = stored[chunk.index]
                out_m4a = chapter_dir / f"{chunk.index:04d}.m4a"
                if row["status"] == "ready" and row["path"] and Path(row["path"]).exists():
                    ready_paths.append(Path(row["path"]))
                    done_chunks += 1
                    continue
                self.db.update_job(
                    job["id"],
                    message=f"Chapter {chapter['index'] + 1}: part {chunk.index + 1} of {len(chunks)}",
                    progress=done_chunks / total_chunks,
                )
                wav_path = chapter_dir / f"{chunk.index:04d}.wav"
                self.engine.synthesize(prepare_tts_text(chunk.text), ref_wav, ref_text, wav_path, seed=seed)
                polish_chunk(wav_path)
                wav_to_m4a(wav_path, out_m4a)
                duration = probe_duration_ms(out_m4a) or probe_duration_ms(wav_path)
                self.db.mark_chunk_ready(
                    fic["id"],
                    voice["id"],
                    chapter["index"],
                    chunk.index,
                    str(out_m4a),
                    duration,
                )
                wav_path.unlink(missing_ok=True)
                ready_paths.append(out_m4a)
                done_chunks += 1
                self.db.update_job(job["id"], progress=done_chunks / total_chunks)

            full_path = chapter_dir / "chapter.m4a"
            duration = concat_audio(ready_paths, full_path)
            self.db.mark_chapter_audio(
                fic["id"],
                voice["id"],
                chapter["index"],
                str(full_path),
                duration,
                "ready",
            )
