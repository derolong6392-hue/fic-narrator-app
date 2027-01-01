"""CPU end-to-end check: fetch a short AO3 work, clone a LibriVox clip, write audio."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def wait_job(client: httpx.Client, job_id: str, timeout: float) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()["job"]
        print(f"  job {job['status']} {job['progress']:.0%} {job['message']}", flush=True)
        if job["status"] in {"done", "error"}:
            return job
        time.sleep(5)
    raise SystemExit("timed out waiting for narration")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8787")
    parser.add_argument("--token", required=True)
    parser.add_argument("--url", default="https://archiveofourown.org/works/13167675")
    parser.add_argument("--voice", required=True)
    parser.add_argument("--timeout", type=float, default=3600)
    args = parser.parse_args()

    headers = {"Authorization": f"Bearer {args.token}"}
    with httpx.Client(base_url=args.base, headers=headers, timeout=120.0) as client:
        health = client.get("/api/health").json()
        print("health", health)
        with open(args.voice, "rb") as handle:
            voice = client.post(
                "/api/voices",
                data={"name": "LibriVox Betsie Bush"},
                files={"file": ("librivox-ref.wav", handle, "audio/wav")},
            )
        voice.raise_for_status()
        voice_id = voice.json()["voice"]["id"]
        print("voice", voice.json()["voice"])

        fic_resp = client.post("/api/fics", json={"url": args.url})
        if fic_resp.status_code >= 400:
            raise SystemExit(fic_resp.text)
        fic = fic_resp.json()["fic"]
        print("fic", fic["title"], "by", fic["author"], "chapters", fic["chapter_count"])
        chapter = client.get(f"/api/fics/{fic['id']}/chapters/0").json()["chapter"]
        print("chapter words", len(chapter["body"].split()), "paragraphs", len(chapter["paragraphs"]))

        job = client.post(
            f"/api/fics/{fic['id']}/generate",
            json={"voice_id": voice_id, "chapter_index": 0},
        ).json()["job"]
        job = wait_job(client, job["id"], args.timeout)
        if job["status"] != "done":
            raise SystemExit(job.get("error") or "generation failed")

        playback = client.get(
            f"/api/fics/{fic['id']}/chapters/0/playback",
            params={"voice_id": voice_id},
        ).json()
        print("playback", playback["status"], playback["chunks_ready"], "/", playback["chunks_total"])
        audio = client.get(playback["complete_url"])
        audio.raise_for_status()
        out = Path("/tmp/fic-e2e/chapter.m4a")
        out.write_bytes(audio.content)
        print("wrote", out, "bytes", out.stat().st_size, "duration_ms", playback["duration_ms"])
        if out.stat().st_size < 1000 or playback["duration_ms"] < 1000:
            raise SystemExit("generated audio is too small")


if __name__ == "__main__":
    main()
