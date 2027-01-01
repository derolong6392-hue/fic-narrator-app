from __future__ import annotations

import time
from pathlib import Path

from ficnarrator.fetch import FetchedChapter, FetchedStory


def wait_job(client, auth, job_id: str, timeout: float = 8.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        response = client.get(f"/api/jobs/{job_id}", headers=auth)
        assert response.status_code == 200
        job = response.json()["job"]
        if job["status"] in {"done", "error"}:
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_health_is_public(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_status_requires_token(client):
    assert client.get("/api/status").status_code == 401
    ok = client.get("/api/status", headers={"Authorization": "Bearer test-token"})
    assert ok.status_code == 200


def test_desktop_page_is_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "Preview voice" in page.text
    assert "Save MP3" in page.text


def test_voice_upload_preview_and_generate(client, auth, sample_wav: Path, monkeypatch):
    with sample_wav.open("rb") as handle:
        response = client.post(
            "/api/voices",
            headers=auth,
            data={"name": "Test Reader"},
            files={"file": ("sample.wav", handle, "audio/wav")},
        )
    assert response.status_code == 200, response.text
    voice = response.json()["voice"]
    assert voice["name"] == "Test Reader"
    assert voice["duration_ms"] >= 6000

    preview = client.post(f"/api/voices/{voice['id']}/preview", headers=auth)
    assert preview.status_code == 200
    job = wait_job(client, auth, preview.json()["job"]["id"])
    assert job["status"] == "done", job
    audio = client.get(f"/api/voices/{voice['id']}/preview/audio", headers=auth)
    assert audio.status_code == 200
    assert audio.content[:4] != b""

    story = FetchedStory(
        url="https://archiveofourown.org/works/99",
        title="Lantern",
        author="willow",
        source="archiveofourown.org",
        summary="A quiet evening.",
        chapters=[
            FetchedChapter(
                index=0,
                title="One",
                paragraphs=["The path was wet with rain.", "She kept walking toward the yellow window."],
            )
        ],
    )

    def fake_fetch(url: str) -> FetchedStory:
        return story

    monkeypatch.setattr("ficnarrator.app.fetch_story", fake_fetch)
    added = client.post("/api/fics", headers=auth, json={"url": story.url})
    assert added.status_code == 200, added.text
    fic = added.json()["fic"]
    assert fic["title"] == "Lantern"
    assert fic["chapter_count"] == 1

    chapter = client.get(f"/api/fics/{fic['id']}/chapters/0", headers=auth)
    assert chapter.status_code == 200
    assert "yellow window" in chapter.json()["chapter"]["body"]

    blocked = client.post(
        f"/api/fics/{fic['id']}/generate",
        headers=auth,
        json={"voice_id": voice["id"], "chapter_index": 0},
    )
    assert blocked.status_code == 409

    approval = client.post(
        f"/api/fics/{fic['id']}/approval",
        headers=auth,
        json={"voice_id": voice["id"]},
    )
    assert approval.status_code == 200, approval.text
    preview_job = wait_job(client, auth, approval.json()["job"]["id"])
    assert preview_job["status"] == "done", preview_job
    ready = client.get(
        f"/api/fics/{fic['id']}/approval",
        headers=auth,
        params={"voice_id": voice["id"]},
    )
    assert ready.status_code == 200
    assert ready.json()["ready"] is True
    assert "yellow window" in ready.json()["text"] or "path was wet" in ready.json()["text"]
    preview_audio = client.get(
        f"/api/fics/{fic['id']}/approval/audio",
        headers=auth,
        params={"voice_id": voice["id"]},
    )
    assert preview_audio.status_code == 200
    assert len(preview_audio.content) > 100
    first_seed = ready.json()["seed"]

    reroll = client.post(
        f"/api/fics/{fic['id']}/approval",
        headers=auth,
        json={"voice_id": voice["id"], "reroll": True},
    )
    assert reroll.status_code == 200
    reroll_job = wait_job(client, auth, reroll.json()["job"]["id"])
    assert reroll_job["status"] == "done", reroll_job
    rerolled = client.get(
        f"/api/fics/{fic['id']}/approval",
        headers=auth,
        params={"voice_id": voice["id"]},
    ).json()
    assert rerolled["seed"] != first_seed
    assert rerolled["approved"] is False

    approved = client.post(
        f"/api/fics/{fic['id']}/approval/approve",
        headers=auth,
        json={"voice_id": voice["id"], "chapter_index": 0},
    )
    assert approved.status_code == 200, approved.text
    job = wait_job(client, auth, approved.json()["job"]["id"])
    assert job["status"] == "done", job

    playback = client.get(
        f"/api/fics/{fic['id']}/chapters/0/playback",
        headers=auth,
        params={"voice_id": voice["id"]},
    )
    assert playback.status_code == 200
    payload = playback.json()
    assert payload["chunks_ready"] == payload["chunks_total"] >= 1
    assert payload["chunks"][0]["paragraph_start"] == 0
    chunk_url = payload["chunks"][0]["url"]
    streamed = client.get(chunk_url, headers=auth)
    assert streamed.status_code == 200
    assert len(streamed.content) > 100

    download = client.get(
        f"/api/fics/{fic['id']}/chapters/0/download",
        headers=auth,
        params={"voice_id": voice["id"]},
    )
    assert download.status_code == 200
    assert len(download.content) > 100


def test_setup_is_not_required_for_the_mock_engine(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["setup_required"] is False
    setup = client.get("/api/setup")
    assert setup.status_code == 200
    assert setup.json()["status"] == "ready"


def test_blocked_fetch_returns_clear_error(client, auth, monkeypatch):
    from ficnarrator.fetch import FetchError

    def blocked(url: str):
        raise FetchError(
            "fanfiction.net blocked this download. The site uses Cloudflare.",
            code="blocked",
            status_code=502,
        )

    monkeypatch.setattr("ficnarrator.app.fetch_story", blocked)
    response = client.post(
        "/api/fics",
        headers=auth,
        json={"url": "https://www.fanfiction.net/s/1/1"},
    )
    assert response.status_code == 502
    detail = response.json()["detail"]
    assert detail["code"] == "blocked"
    assert "fanfiction.net" in detail["message"]


def test_paste_and_import_fallback(client, auth):
    pasted = client.post(
        "/api/fics/text",
        headers=auth,
        json={
            "title": "Pasted Zoo",
            "author": "Small_Hobbit",
            "text": "Maybe the nose only glows when the reindeer is awake, Mrs Hudson said.\n\nHow do you wake a reindeer, Mrs Turner asked.",
        },
    )
    assert pasted.status_code == 200, pasted.text
    assert pasted.json()["fic"]["title"] == "Pasted Zoo"
    assert pasted.json()["fic"]["source"] == "pasted text"

    html = b"<html><body><p>Imported paragraph one is long enough to keep.</p><p>Imported paragraph two follows.</p></body></html>"
    imported = client.post(
        "/api/fics/import",
        headers=auth,
        files={"file": ("saved.html", html, "text/html")},
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["fic"]["source"] == "imported file"
