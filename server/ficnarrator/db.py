from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS voices (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    wav_path TEXT NOT NULL,
    ref_text TEXT NOT NULL DEFAULT '',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS fics (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS chapters (
    id TEXT PRIMARY KEY,
    fic_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    paragraphs_json TEXT NOT NULL,
    UNIQUE(fic_id, idx),
    FOREIGN KEY(fic_id) REFERENCES fics(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    fic_id TEXT,
    voice_id TEXT,
    chapter_index INTEGER,
    status TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    fic_id TEXT NOT NULL,
    voice_id TEXT NOT NULL,
    chapter_index INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    paragraph_start INTEGER NOT NULL,
    paragraph_end INTEGER NOT NULL,
    path TEXT NOT NULL DEFAULT '',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    PRIMARY KEY (fic_id, voice_id, chapter_index, chunk_index)
);

CREATE TABLE IF NOT EXISTS chapter_audio (
    fic_id TEXT NOT NULL,
    voice_id TEXT NOT NULL,
    chapter_index INTEGER NOT NULL,
    path TEXT NOT NULL DEFAULT '',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    chunks_total INTEGER NOT NULL DEFAULT 0,
    chunks_ready INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (fic_id, voice_id, chapter_index)
);

CREATE TABLE IF NOT EXISTS approvals (
    fic_id TEXT NOT NULL,
    voice_id TEXT NOT NULL,
    seed INTEGER NOT NULL,
    status TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL DEFAULT '',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL,
    PRIMARY KEY (fic_id, voice_id)
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, params).fetchall())

    def query_one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    # --- voices ---

    def add_voice(self, name: str, wav_path: str, ref_text: str, duration_ms: int) -> dict[str, Any]:
        voice_id = uuid.uuid4().hex
        now = time.time()
        self.execute(
            "INSERT INTO voices (id, name, wav_path, ref_text, duration_ms, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (voice_id, name, wav_path, ref_text, duration_ms, now),
        )
        return self.get_voice(voice_id)  # type: ignore[return-value]

    def list_voices(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.query("SELECT * FROM voices ORDER BY created_at DESC")]

    def get_voice(self, voice_id: str) -> dict[str, Any] | None:
        row = self.query_one("SELECT * FROM voices WHERE id = ?", (voice_id,))
        return dict(row) if row else None

    def update_voice_text(self, voice_id: str, ref_text: str) -> None:
        self.execute("UPDATE voices SET ref_text = ? WHERE id = ?", (ref_text, voice_id))

    def delete_voice(self, voice_id: str) -> dict[str, Any] | None:
        voice = self.get_voice(voice_id)
        if not voice:
            return None
        self.execute("DELETE FROM voices WHERE id = ?", (voice_id,))
        self.execute("DELETE FROM chunks WHERE voice_id = ?", (voice_id,))
        self.execute("DELETE FROM chapter_audio WHERE voice_id = ?", (voice_id,))
        return voice

    # --- fics ---

    def upsert_fic(
        self,
        url: str,
        title: str,
        author: str,
        source: str,
        summary: str,
        chapters: list[dict[str, Any]],
    ) -> dict[str, Any]:
        now = time.time()
        existing = self.query_one("SELECT id FROM fics WHERE url = ?", (url,))
        if existing:
            fic_id = existing["id"]
            self.execute(
                "UPDATE fics SET title = ?, author = ?, source = ?, summary = ?, updated_at = ? WHERE id = ?",
                (title, author, source, summary, now, fic_id),
            )
            self.execute("DELETE FROM chapters WHERE fic_id = ?", (fic_id,))
        else:
            fic_id = uuid.uuid4().hex
            self.execute(
                "INSERT INTO fics (id, url, title, author, source, summary, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (fic_id, url, title, author, source, summary, now, now),
            )
        for chapter in chapters:
            self.execute(
                "INSERT INTO chapters (id, fic_id, idx, title, body, paragraphs_json) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    uuid.uuid4().hex,
                    fic_id,
                    chapter["index"],
                    chapter["title"],
                    chapter["body"],
                    json.dumps(chapter["paragraphs"], ensure_ascii=False),
                ),
            )
        return self.get_fic(fic_id)  # type: ignore[return-value]

    def list_fics(self) -> list[dict[str, Any]]:
        rows = self.query("SELECT * FROM fics ORDER BY updated_at DESC")
        result = []
        for row in rows:
            fic = dict(row)
            count = self.query_one("SELECT COUNT(*) AS n FROM chapters WHERE fic_id = ?", (fic["id"],))
            fic["chapter_count"] = int(count["n"]) if count else 0
            result.append(fic)
        return result

    def get_fic(self, fic_id: str) -> dict[str, Any] | None:
        row = self.query_one("SELECT * FROM fics WHERE id = ?", (fic_id,))
        if not row:
            return None
        fic = dict(row)
        chapters = self.query(
            "SELECT id, idx, title, length(body) AS chars FROM chapters WHERE fic_id = ? ORDER BY idx",
            (fic_id,),
        )
        fic["chapters"] = [
            {"id": c["id"], "index": c["idx"], "title": c["title"], "chars": c["chars"]} for c in chapters
        ]
        fic["chapter_count"] = len(fic["chapters"])
        return fic

    def get_fic_by_url(self, url: str) -> dict[str, Any] | None:
        row = self.query_one("SELECT id FROM fics WHERE url = ?", (url,))
        return self.get_fic(row["id"]) if row else None

    def get_chapter(self, fic_id: str, index: int) -> dict[str, Any] | None:
        row = self.query_one(
            "SELECT * FROM chapters WHERE fic_id = ? AND idx = ?",
            (fic_id, index),
        )
        if not row:
            return None
        chapter = dict(row)
        chapter["index"] = chapter.pop("idx")
        chapter["paragraphs"] = json.loads(chapter.pop("paragraphs_json"))
        return chapter

    def list_chapters(self, fic_id: str) -> list[dict[str, Any]]:
        rows = self.query("SELECT * FROM chapters WHERE fic_id = ? ORDER BY idx", (fic_id,))
        chapters = []
        for row in rows:
            chapter = dict(row)
            chapter["index"] = chapter.pop("idx")
            chapter["paragraphs"] = json.loads(chapter.pop("paragraphs_json"))
            chapters.append(chapter)
        return chapters

    def delete_fic(self, fic_id: str) -> bool:
        existing = self.get_fic(fic_id)
        if not existing:
            return False
        self.execute("DELETE FROM chapters WHERE fic_id = ?", (fic_id,))
        self.execute("DELETE FROM chunks WHERE fic_id = ?", (fic_id,))
        self.execute("DELETE FROM chapter_audio WHERE fic_id = ?", (fic_id,))
        self.execute("DELETE FROM approvals WHERE fic_id = ?", (fic_id,))
        self.execute("DELETE FROM fics WHERE id = ?", (fic_id,))
        return True

    # --- jobs ---

    def create_job(
        self,
        kind: str,
        fic_id: str | None = None,
        voice_id: str | None = None,
        chapter_index: int | None = None,
        message: str = "",
    ) -> dict[str, Any]:
        job_id = uuid.uuid4().hex
        now = time.time()
        self.execute(
            """INSERT INTO jobs (id, kind, fic_id, voice_id, chapter_index, status, progress, message, error, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'queued', 0, ?, '', ?, ?)""",
            (job_id, kind, fic_id, voice_id, chapter_index, message, now, now),
        )
        return self.get_job(job_id)  # type: ignore[return-value]

    def update_job(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = time.time()
        assignments = ", ".join(f"{key} = ?" for key in fields)
        values = tuple(fields.values()) + (job_id,)
        self.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", values)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        row = self.query_one("SELECT * FROM jobs WHERE id = ?", (job_id,))
        return dict(row) if row else None

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        return [dict(row) for row in self.query("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,))]

    def get_approval(self, fic_id: str, voice_id: str) -> dict[str, Any] | None:
        row = self.query_one(
            "SELECT * FROM approvals WHERE fic_id = ? AND voice_id = ?",
            (fic_id, voice_id),
        )
        return dict(row) if row else None

    def save_approval(
        self,
        fic_id: str,
        voice_id: str,
        seed: int,
        status: str,
        text: str = "",
        path: str = "",
        duration_ms: int = 0,
    ) -> dict[str, Any]:
        self.execute(
            """INSERT INTO approvals (fic_id, voice_id, seed, status, text, path, duration_ms, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(fic_id, voice_id) DO UPDATE SET
                 seed = excluded.seed,
                 status = excluded.status,
                 text = excluded.text,
                 path = excluded.path,
                 duration_ms = excluded.duration_ms,
                 updated_at = excluded.updated_at""",
            (fic_id, voice_id, seed, status, text, path, duration_ms, time.time()),
        )
        return self.get_approval(fic_id, voice_id)  # type: ignore[return-value]

    def active_job_for(self, fic_id: str, voice_id: str, chapter_index: int | None) -> dict[str, Any] | None:
        if chapter_index is None:
            row = self.query_one(
                """SELECT * FROM jobs WHERE fic_id = ? AND voice_id = ? AND chapter_index IS NULL
                   AND status IN ('queued', 'running') ORDER BY created_at DESC LIMIT 1""",
                (fic_id, voice_id),
            )
        else:
            row = self.query_one(
                """SELECT * FROM jobs WHERE fic_id = ? AND voice_id = ? AND chapter_index = ?
                   AND status IN ('queued', 'running') ORDER BY created_at DESC LIMIT 1""",
                (fic_id, voice_id, chapter_index),
            )
        return dict(row) if row else None

    # --- chunks / chapter audio ---

    def replace_chunks(
        self,
        fic_id: str,
        voice_id: str,
        chapter_index: int,
        chunks: list[dict[str, Any]],
    ) -> None:
        self.execute(
            "DELETE FROM chunks WHERE fic_id = ? AND voice_id = ? AND chapter_index = ?",
            (fic_id, voice_id, chapter_index),
        )
        for chunk in chunks:
            self.execute(
                """INSERT INTO chunks (fic_id, voice_id, chapter_index, chunk_index, text, paragraph_start, paragraph_end, path, duration_ms, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, '', 0, 'pending')""",
                (
                    fic_id,
                    voice_id,
                    chapter_index,
                    chunk["index"],
                    chunk["text"],
                    chunk["paragraph_start"],
                    chunk["paragraph_end"],
                ),
            )
        self.execute(
            """INSERT INTO chapter_audio (fic_id, voice_id, chapter_index, path, duration_ms, status, chunks_total, chunks_ready)
               VALUES (?, ?, ?, '', 0, 'pending', ?, 0)
               ON CONFLICT(fic_id, voice_id, chapter_index) DO UPDATE SET
                 path = '', duration_ms = 0, status = 'pending', chunks_total = excluded.chunks_total, chunks_ready = 0""",
            (fic_id, voice_id, chapter_index, len(chunks)),
        )

    def list_chunks(self, fic_id: str, voice_id: str, chapter_index: int) -> list[dict[str, Any]]:
        rows = self.query(
            """SELECT * FROM chunks WHERE fic_id = ? AND voice_id = ? AND chapter_index = ?
               ORDER BY chunk_index""",
            (fic_id, voice_id, chapter_index),
        )
        return [dict(row) for row in rows]

    def get_chunk(self, fic_id: str, voice_id: str, chapter_index: int, chunk_index: int) -> dict[str, Any] | None:
        row = self.query_one(
            """SELECT * FROM chunks WHERE fic_id = ? AND voice_id = ? AND chapter_index = ? AND chunk_index = ?""",
            (fic_id, voice_id, chapter_index, chunk_index),
        )
        return dict(row) if row else None

    def mark_chunk_ready(
        self,
        fic_id: str,
        voice_id: str,
        chapter_index: int,
        chunk_index: int,
        path: str,
        duration_ms: int,
    ) -> None:
        self.execute(
            """UPDATE chunks SET path = ?, duration_ms = ?, status = 'ready'
               WHERE fic_id = ? AND voice_id = ? AND chapter_index = ? AND chunk_index = ?""",
            (path, duration_ms, fic_id, voice_id, chapter_index, chunk_index),
        )
        ready = self.query_one(
            """SELECT COUNT(*) AS n FROM chunks
               WHERE fic_id = ? AND voice_id = ? AND chapter_index = ? AND status = 'ready'""",
            (fic_id, voice_id, chapter_index),
        )
        self.execute(
            """UPDATE chapter_audio SET chunks_ready = ?, status = 'generating'
               WHERE fic_id = ? AND voice_id = ? AND chapter_index = ?""",
            (int(ready["n"]) if ready else 0, fic_id, voice_id, chapter_index),
        )

    def mark_chapter_audio(
        self,
        fic_id: str,
        voice_id: str,
        chapter_index: int,
        path: str,
        duration_ms: int,
        status: str,
    ) -> None:
        self.execute(
            """UPDATE chapter_audio SET path = ?, duration_ms = ?, status = ?
               WHERE fic_id = ? AND voice_id = ? AND chapter_index = ?""",
            (path, duration_ms, status, fic_id, voice_id, chapter_index),
        )

    def get_chapter_audio(self, fic_id: str, voice_id: str, chapter_index: int) -> dict[str, Any] | None:
        row = self.query_one(
            "SELECT * FROM chapter_audio WHERE fic_id = ? AND voice_id = ? AND chapter_index = ?",
            (fic_id, voice_id, chapter_index),
        )
        return dict(row) if row else None

    def list_chapter_audio(self, fic_id: str, voice_id: str | None = None) -> list[dict[str, Any]]:
        if voice_id:
            rows = self.query(
                "SELECT * FROM chapter_audio WHERE fic_id = ? AND voice_id = ? ORDER BY chapter_index",
                (fic_id, voice_id),
            )
        else:
            rows = self.query(
                "SELECT * FROM chapter_audio WHERE fic_id = ? ORDER BY voice_id, chapter_index",
                (fic_id,),
            )
        return [dict(row) for row in rows]
