from __future__ import annotations

import os
import random
import secrets
import shutil
import time
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ficnarrator import __version__
from ficnarrator.applog import last_errors, log_path, read_log_tail, write_log
from ficnarrator.config import Settings, load_settings
from ficnarrator.db import Database
from ficnarrator.fetch import FetchError, canonical_ao3_url, fetch_story, normalize_url, story_from_text, story_from_upload
from ficnarrator.jobs import JobQueue
from ficnarrator.tts import TtsEngine, build_engine
from ficnarrator.audio import wav_to_mp3
from ficnarrator.diagnose import connection_report, diagnostics_report
from ficnarrator.discovery import DiscoveryServer
from ficnarrator.loopback import is_desktop_host, is_loopback_host, tunneled
from ficnarrator.netinfo import ensure_firewall, repair_firewall
from ficnarrator.pairing import list_candidates, pairing_uri, pairing_urls
from ficnarrator.setup_runtime import SetupController
from ficnarrator.updates import UpdateController
from ficnarrator.voices import VoiceError, create_voice, delete_voice_files, public_voice, save_upload

WEB_DIR = Path(__file__).resolve().parent / "web"


def secrets_token() -> str:
    return secrets.token_urlsafe(12)


class AddFicBody(BaseModel):
    url: str = Field(min_length=4)


class Ao3LoginBody(BaseModel):
    username: str = ""
    password: str = ""


class AddTextBody(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=20)
    author: str = "Unknown"


class GenerateBody(BaseModel):
    voice_id: str
    chapter_index: int | None = None


class ApprovalBody(BaseModel):
    voice_id: str
    reroll: bool = False


class ApproveBody(BaseModel):
    voice_id: str
    chapter_index: int | None = None


class PairRequestBody(BaseModel):
    device: str = "Android phone"


def create_app(
    settings: Settings | None = None,
    db: Database | None = None,
    engine: TtsEngine | None = None,
    start_worker: bool = True,
) -> FastAPI:
    settings = settings or load_settings()
    from ficnarrator.fetch import configure_ao3_store
    from ficnarrator.rendezvous import configure as configure_rendezvous
    from ficnarrator.tunnel import configure as configure_tunnel

    configure_ao3_store(settings.data_dir / "ao3.json")
    configure_tunnel(settings.data_dir, settings.port)
    configure_rendezvous(settings.data_dir, settings.token)
    db = db or Database(settings.db_path)
    engine = engine or build_engine(settings)
    if engine.name == "mock":
        engine.load()
    jobs = JobQueue(db, settings, engine)
    setup = SetupController(settings, engine.name)
    if setup.required():
        setup.start()
    updates = UpdateController(settings.data_dir)
    desktop_mode = os.environ.get("FIC_NARRATOR_DISCOVERY") == "1"
    pairing_gate = {"open_until": time.time() + 10**9 if desktop_mode else 0.0}
    pair_requests: dict[str, dict[str, Any]] = {}
    write_log(settings.data_dir, f"server start version={__version__} host={settings.host} port={settings.port} desktop={desktop_mode}")

    app = FastAPI(title="Fic Narrator", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.settings = settings
    app.state.db = db
    app.state.engine = engine
    app.state.jobs = jobs
    app.state.updates = updates
    app.state.pairing_gate = pairing_gate

    @app.middleware("http")
    async def protect_desktop_from_tunnel(request: Request, call_next):
        path = request.url.path
        if tunneled(request.headers) and (path == "/" or path.startswith("/static") or path.startswith("/api/desktop") or path.startswith("/api/setup")):
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": "This page is only available on the PC."}, status_code=403)
        return await call_next(request)

    if start_worker:
        jobs.start()

    discovery = None
    if os.environ.get("FIC_NARRATOR_DISCOVERY") == "1":
        def discovery_payload() -> dict[str, Any]:
            return {
                "service": "fic-narrator",
                "name": "Fic Narrator",
                "version": __version__,
                "port": settings.port,
                "urls": pairing_urls(settings),
                "pairing_open": time.time() < pairing_gate["open_until"],
            }

        discovery = DiscoveryServer(discovery_payload)
        discovery.start()
        app.state.discovery = discovery

    def require_token(
        request: Request,
        authorization: str | None = Header(default=None),
        token: str | None = Query(default=None),
    ) -> None:
        # The desktop window is the browser on this PC. Phone and Tailscale clients still need the token.
        host = request.client.host if request.client else ""
        # cloudflared reaches the server from localhost. A Cloudflare header means the caller is remote.
        if is_loopback_host(host) and not tunneled(request.headers):
            return
        presented = token
        if authorization and authorization.lower().startswith("bearer "):
            presented = authorization.split(" ", 1)[1].strip()
        if not presented or presented != settings.token:
            raise HTTPException(status_code=401, detail="Pair the app with the server token.")

    @app.get("/")
    def desktop() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.get("/api/desktop")
    def desktop_info(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Pairing details are shown only on this PC.")
        urls = pairing_urls(settings)
        return {
            "token": settings.token,
            "urls": urls,
            "candidates": [item.as_dict(settings.port) for item in list_candidates()],
            "pairing_uri": pairing_uri(settings, urls[0]),
            "qr_url": "/api/desktop/qr.png",
            "autostart": _autostart_enabled(),
            "port": settings.port,
            "host": settings.host,
            "model": engine.name,
            "device": getattr(engine, "device", settings.device),
            "version": __version__,
            "log_path": str(log_path(settings.data_dir)),
            "tunnel": __import__("ficnarrator.tunnel", fromlist=["snapshot"]).snapshot(),
            "pending_pair_requests": [
                item for item in pair_requests.values() if item["status"] == "pending"
            ],
        }

    @app.get("/api/desktop/qr.png")
    def desktop_qr(request: Request):
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Pairing details are shown only on this PC.")
        import io

        import qrcode
        from fastapi.responses import Response

        urls = pairing_urls(settings)
        image = qrcode.make(pairing_uri(settings, urls[0]))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return Response(content=buffer.getvalue(), media_type="image/png")

    @app.post("/api/desktop/pairing-open")
    def desktop_pairing_open(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Pairing details are shown only on this PC.")
        pairing_gate["open_until"] = time.time() + (10**9 if desktop_mode else 300)
        write_log(settings.data_dir, "pairing opened")
        return {"ok": True, "pairing_open": True}

    @app.post("/api/desktop/pairing-close")
    def desktop_pairing_close(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Pairing details are shown only on this PC.")
        if not desktop_mode:
            pairing_gate["open_until"] = 0.0
        write_log(settings.data_dir, "pairing dialog closed")
        return {"ok": True, "pairing_open": time.time() < pairing_gate["open_until"]}

    @app.get("/api/desktop/connection-test")
    def desktop_connection_test(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="This check is only available on this PC.")
        discovery_error = ""
        server = getattr(app.state, "discovery", None)
        if server is not None:
            discovery_error = server.error
        return connection_report(settings, discovery_error)

    @app.post("/api/desktop/firewall-repair")
    def desktop_firewall_repair(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="This repair is only available on this PC.")
        from ficnarrator.netinfo import active_profile_is_public

        result = repair_firewall(settings.port, allow_public=True)
        write_log(settings.data_dir, f"firewall repair: {result.get('message')}")
        return result

    @app.get("/api/desktop/diagnostics")
    def desktop_diagnostics(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Diagnostics are only available on this PC.")
        discovery_error = ""
        server = getattr(app.state, "discovery", None)
        if server is not None:
            discovery_error = server.error
        report = diagnostics_report(settings, discovery_error)
        from ficnarrator.live import live_status

        live = live_status(settings, engine, jobs, setup, db)
        report["text"] = report.get("text", "") + "\nPC status:\n" + "\n".join(f"  {line}" for line in live["lines"])
        report["live"] = live
        write_log(settings.data_dir, "diagnostics copied")
        return report

    @app.get("/api/desktop/update")
    def desktop_update_status(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Updates are checked on this PC.")
        return updates.check()

    @app.post("/api/desktop/update")
    def desktop_update_start(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Updates are installed on this PC.")
        return updates.start()

    @app.get("/api/desktop/update/progress")
    def desktop_update_progress(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Updates are checked on this PC.")
        return updates.snapshot()

    @app.get("/api/desktop/update/result")
    def desktop_update_result(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Updates are checked on this PC.")
        from ficnarrator.updates import read_update_result

        result = read_update_result(settings.data_dir)
        if not result:
            return {"ok": True, "pending": False}
        return {"pending": True, **result}

    @app.post("/api/desktop/update/result")
    def desktop_update_result_clear(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Updates are checked on this PC.")
        from ficnarrator.updates import clear_update_result

        clear_update_result(settings.data_dir)
        return {"ok": True}

    @app.post("/api/desktop/update/download")
    def desktop_update_download(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Updates are checked on this PC.")
        import webbrowser

        from ficnarrator.updates import read_update_result

        result = read_update_result(settings.data_dir) or {}
        url = str(result.get("url") or updates.snapshot().get("download_url") or "")
        if not url:
            url = "https://github.com/derolong6392-hue/fic-narrator-app/releases/latest"
        webbrowser.open(url)
        return {"ok": True, "url": url}

    def _pair_payload() -> dict[str, Any]:
        from ficnarrator.rendezvous import channel_id
        from ficnarrator.tunnel import snapshot as tunnel_snapshot

        urls = pairing_urls(settings)
        tunnel = tunnel_snapshot().get("url") or ""
        if tunnel and tunnel not in urls:
            urls = urls + [tunnel]
        return {
            "ok": True,
            "token": settings.token,
            "urls": urls,
            "url": urls[0],
            "channel": channel_id(),
            "tunnel_url": tunnel,
            "version": __version__,
        }

    def _clean_pair_requests() -> None:
        cutoff = time.time() - 600
        stale = [key for key, item in pair_requests.items() if item["created"] < cutoff]
        for key in stale:
            pair_requests.pop(key, None)

    @app.post("/api/pair/claim")
    def pair_claim(request: Request) -> dict[str, Any]:
        if time.time() >= pairing_gate["open_until"]:
            raise HTTPException(
                status_code=403,
                detail="On the PC, allow this phone, or open Phone pairing.",
            )
        return _pair_payload()

    @app.post("/api/pair/request")
    def pair_request(request: Request, body: PairRequestBody | None = None) -> dict[str, Any]:
        _clean_pair_requests()
        request_id = secrets_token()
        device = str((body.device if body else "") or "Android phone").strip()[:80] or "Android phone"
        client = request.client.host if request.client else ""
        pair_requests[request_id] = {
            "id": request_id,
            "device": device,
            "client": client,
            "status": "pending",
            "created": time.time(),
        }
        write_log(settings.data_dir, f"pair request {request_id} from {device} {client}")
        return {"ok": True, "request_id": request_id, "status": "pending"}

    @app.get("/api/pair/request/{request_id}")
    def pair_request_status(request_id: str) -> dict[str, Any]:
        item = pair_requests.get(request_id)
        if not item:
            raise HTTPException(status_code=404, detail="That pairing request expired. Tap the PC again.")
        if item["status"] == "approved":
            return {**_pair_payload(), "status": "approved", "request_id": request_id}
        return {"ok": True, "status": item["status"], "request_id": request_id}

    @app.get("/api/desktop/pair-requests")
    def desktop_pair_requests(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Pairing requests are shown only on this PC.")
        _clean_pair_requests()
        pending = [item for item in pair_requests.values() if item["status"] == "pending"]
        return {"requests": pending}

    @app.post("/api/desktop/pair-requests/{request_id}/allow")
    def desktop_pair_allow(request_id: str, request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Pairing requests are shown only on this PC.")
        item = pair_requests.get(request_id)
        if not item:
            raise HTTPException(status_code=404, detail="That pairing request is gone.")
        item["status"] = "approved"
        pairing_gate["open_until"] = time.time() + (10**9 if desktop_mode else 300)
        write_log(settings.data_dir, f"pair request {request_id} allowed")
        return {"ok": True, "status": "approved"}

    @app.post("/api/desktop/pair-requests/{request_id}/deny")
    def desktop_pair_deny(request_id: str, request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Pairing requests are shown only on this PC.")
        item = pair_requests.get(request_id)
        if not item:
            raise HTTPException(status_code=404, detail="That pairing request is gone.")
        item["status"] = "denied"
        write_log(settings.data_dir, f"pair request {request_id} denied")
        return {"ok": True, "status": "denied"}

    @app.post("/api/desktop/remote")
    def desktop_remote(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host) or tunneled(request.headers):
            raise HTTPException(status_code=403, detail="Remote access is controlled on this PC.")
        from ficnarrator.tunnel import set_enabled

        return set_enabled(bool(body.get("enabled")))

    @app.post("/api/desktop/autostart")
    def desktop_autostart(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="This setting is only available on this PC.")
        enabled = bool(body.get("enabled"))
        _set_autostart(enabled)
        return {"autostart": _autostart_enabled()}

    @app.get("/api/setup")
    def setup_status(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Setup is only available on this PC.")
        return setup.snapshot()

    @app.get("/api/live", dependencies=[Depends(require_token)])
    def live() -> dict[str, Any]:
        from ficnarrator.live import live_status

        return live_status(settings, engine, jobs, setup, db)

    @app.post("/api/setup/retry", dependencies=[Depends(require_token)])
    def setup_retry() -> dict[str, Any]:
        return setup.start()

    @app.post("/api/setup/start")
    def setup_start(request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else ""
        if not is_desktop_host(host):
            raise HTTPException(status_code=403, detail="Setup is only available on this PC.")
        return setup.start()

    @app.get("/api/health")
    def health(request: Request, authorization: str | None = Header(default=None), token: str | None = Query(default=None)) -> dict[str, Any]:
        if tunneled(request.headers):
            require_token(request, authorization, token)
        snapshot = setup.snapshot()
        return {
            "ok": True,
            "version": __version__,
            "model": engine.name,
            "model_ready": engine.ready,
            "device": getattr(engine, "device", settings.device),
            "setup_required": snapshot["required"],
            "setup_status": snapshot["status"],
            "setup_progress": snapshot.get("progress") or 0,
            "setup_message": snapshot.get("message") or "",
            "setup_error": snapshot.get("error") or "",
            "setup_stalled": bool(snapshot.get("stalled")),
            "downloaded_bytes": snapshot.get("downloaded_bytes") or 0,
            "download_total": snapshot.get("download_total") or 0,
            "model_loading": bool(getattr(engine, "loading", False)),
            "listen": f"{settings.host}:{settings.port}",
            "listen_hosts": getattr(app.state, "listen_hosts", [settings.host]),
        }

    @app.get("/api/status", dependencies=[Depends(require_token)])
    def status() -> dict[str, Any]:
        return {
            "ok": True,
            "version": __version__,
            "model": engine.name,
            "model_ready": engine.ready,
            "device": getattr(engine, "device", settings.device),
            "voices": len(db.list_voices()),
            "fics": len(db.list_fics()),
        }

    @app.get("/api/voices", dependencies=[Depends(require_token)])
    def list_voices() -> dict[str, Any]:
        return {"voices": [public_voice(v) for v in db.list_voices()]}

    @app.post("/api/voices", dependencies=[Depends(require_token)])
    async def upload_voice(name: str = Form(...), file: UploadFile = File(...)) -> dict[str, Any]:
        try:
            raw = await save_upload(file, settings.data_dir / "uploads")
            voice = create_voice(db, settings, engine, name, raw)
        except VoiceError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
        return {"voice": voice}

    @app.delete("/api/voices/{voice_id}", dependencies=[Depends(require_token)])
    def remove_voice(voice_id: str) -> dict[str, Any]:
        voice = db.delete_voice(voice_id)
        if not voice:
            raise HTTPException(status_code=404, detail="Voice not found.")
        delete_voice_files(voice)
        return {"ok": True}

    @app.post("/api/voices/{voice_id}/preview", dependencies=[Depends(require_token)])
    def preview_voice(voice_id: str, force: bool = False) -> dict[str, Any]:
        voice = db.get_voice(voice_id)
        if not voice:
            raise HTTPException(status_code=404, detail="Voice not found.")
        preview = Path(voice["wav_path"]).parent / "preview.m4a"
        if force and preview.exists():
            preview.unlink()
        if preview.exists():
            return {"ready": True, "url": f"/api/voices/{voice_id}/preview/audio"}
        job = db.create_job("preview", voice_id=voice_id, message="Queued preview")
        jobs.enqueue(job["id"])
        return {"ready": False, "job": job}

    @app.get("/api/voices/{voice_id}/preview/audio", dependencies=[Depends(require_token)])
    def preview_audio(voice_id: str) -> FileResponse:
        voice = db.get_voice(voice_id)
        if not voice:
            raise HTTPException(status_code=404, detail="Voice not found.")
        preview = Path(voice["wav_path"]).parent / "preview.m4a"
        if not preview.exists():
            raise HTTPException(status_code=404, detail="Preview is not ready yet.")
        return FileResponse(preview, media_type="audio/mp4", filename=f"{voice['name']}-preview.m4a")

    @app.get("/api/fics", dependencies=[Depends(require_token)])
    def list_fics() -> dict[str, Any]:
        fics = []
        for fic in db.list_fics():
            fics.append(_fic_summary(db, fic))
        return {"fics": fics}

    @app.get("/api/ao3", dependencies=[Depends(require_token)])
    def ao3_status() -> dict[str, Any]:
        from ficnarrator.fetch import load_ao3_login

        creds = load_ao3_login()
        return {"configured": bool(creds), "username": creds.get("username") or ""}

    @app.post("/api/ao3", dependencies=[Depends(require_token)])
    def ao3_save(body: Ao3LoginBody) -> dict[str, Any]:
        from ficnarrator.fetch import FetchError, ao3_login, clear_ao3_login, save_ao3_login

        username = body.username.strip()
        if not username or not body.password:
            clear_ao3_login()
            return {"configured": False, "username": ""}
        save_ao3_login(username, body.password)
        try:
            ao3_login(username, body.password)
        except FetchError as exc:
            clear_ao3_login()
            raise HTTPException(status_code=exc.status_code, detail={"message": exc.message, "code": exc.code}) from exc
        return {"configured": True, "username": username}

    @app.post("/api/fics", dependencies=[Depends(require_token)])
    def add_fic(body: AddFicBody) -> dict[str, Any]:
        try:
            url = canonical_ao3_url(normalize_url(body.url))
            existing = db.get_fic_by_url(url)
            if existing:
                return {"fic": _fic_detail(db, existing), "already_saved": True}
            story = fetch_story(url)
        except FetchError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"message": exc.message, "code": exc.code}) from exc
        stored = story.as_store()
        fic = db.upsert_fic(
            url=stored["url"],
            title=stored["title"],
            author=stored["author"],
            source=stored["source"],
            summary=stored["summary"],
            chapters=stored["chapters"],
        )
        return {"fic": _fic_detail(db, fic), "already_saved": False}

    @app.post("/api/fics/text", dependencies=[Depends(require_token)])
    def add_fic_text(body: AddTextBody) -> dict[str, Any]:
        try:
            story = story_from_text(body.title, body.text, body.author)
        except FetchError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"message": exc.message, "code": exc.code}) from exc
        return {"fic": _fic_detail(db, _store_story(db, story)), "already_saved": False}

    @app.post("/api/fics/import", dependencies=[Depends(require_token)])
    async def import_fic(file: UploadFile = File(...)) -> dict[str, Any]:
        blob = await file.read()
        if not blob:
            raise HTTPException(status_code=400, detail={"message": "That file was empty.", "code": "empty"})
        if len(blob) > 40 * 1024 * 1024:
            raise HTTPException(status_code=400, detail={"message": "That file is larger than 40 MB.", "code": "too_large"})
        try:
            story = story_from_upload(file.filename or "import.txt", blob)
        except FetchError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"message": exc.message, "code": exc.code}) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail={"message": f"Could not read that file: {exc}", "code": "import_failed"},
            ) from exc
        return {"fic": _fic_detail(db, _store_story(db, story)), "already_saved": False}

    @app.get("/api/fics/{fic_id}", dependencies=[Depends(require_token)])
    def get_fic(fic_id: str, voice_id: str | None = None) -> dict[str, Any]:
        fic = db.get_fic(fic_id)
        if not fic:
            raise HTTPException(status_code=404, detail="Fic not found.")
        return {"fic": _fic_detail(db, fic, voice_id)}

    @app.delete("/api/fics/{fic_id}", dependencies=[Depends(require_token)])
    def delete_fic(fic_id: str) -> dict[str, Any]:
        if not db.delete_fic(fic_id):
            raise HTTPException(status_code=404, detail="Fic not found.")
        audio_root = settings.audio_dir / fic_id
        if audio_root.exists():
            shutil.rmtree(audio_root, ignore_errors=True)
        return {"ok": True}

    @app.get("/api/fics/{fic_id}/chapters/{chapter_index}", dependencies=[Depends(require_token)])
    def get_chapter(fic_id: str, chapter_index: int) -> dict[str, Any]:
        chapter = db.get_chapter(fic_id, chapter_index)
        if not chapter:
            raise HTTPException(status_code=404, detail="Chapter not found.")
        return {
            "chapter": {
                "index": chapter["index"],
                "title": chapter["title"],
                "body": chapter["body"],
                "paragraphs": chapter["paragraphs"],
            }
        }

    def _approval_payload(fic_id: str, voice_id: str, job: dict[str, Any] | None = None) -> dict[str, Any]:
        approval = db.get_approval(fic_id, voice_id)
        ready = bool(approval and approval["status"] in {"ready", "approved"} and approval.get("path") and Path(approval["path"]).exists())
        return {
            "status": (approval or {}).get("status") or "none",
            "approved": bool(approval and approval["status"] == "approved"),
            "ready": ready,
            "seed": (approval or {}).get("seed"),
            "text": (approval or {}).get("text") or "",
            "duration_ms": (approval or {}).get("duration_ms") or 0,
            "audio_url": f"/api/fics/{fic_id}/approval/audio?voice_id={voice_id}" if ready else None,
            "job": job,
        }

    @app.get("/api/fics/{fic_id}/approval", dependencies=[Depends(require_token)])
    def get_approval(fic_id: str, voice_id: str) -> dict[str, Any]:
        if not db.get_fic(fic_id):
            raise HTTPException(status_code=404, detail="Fic not found.")
        if not db.get_voice(voice_id):
            raise HTTPException(status_code=404, detail="Voice not found.")
        return _approval_payload(fic_id, voice_id)

    @app.post("/api/fics/{fic_id}/approval", dependencies=[Depends(require_token)])
    def start_approval(fic_id: str, body: ApprovalBody) -> dict[str, Any]:
        fic = db.get_fic(fic_id)
        voice = db.get_voice(body.voice_id)
        if not fic:
            raise HTTPException(status_code=404, detail="Fic not found.")
        if not voice:
            raise HTTPException(status_code=404, detail="Voice not found.")
        current = db.get_approval(fic_id, body.voice_id)
        if current and current["status"] == "approved" and not body.reroll:
            return _approval_payload(fic_id, body.voice_id)
        if current and current["status"] == "ready" and not body.reroll and Path(current["path"]).exists():
            return _approval_payload(fic_id, body.voice_id)
        active = db.active_job_for(fic_id, body.voice_id, None)
        if active and active["kind"] == "approval" and not body.reroll:
            return _approval_payload(fic_id, body.voice_id, active)
        seed = random.randint(1, 2_000_000_000)
        if current and body.reroll:
            seed = int(current["seed"]) + random.randint(1, 10_000)
        db.save_approval(fic_id, body.voice_id, seed, "rendering")
        job = db.create_job("approval", fic_id=fic_id, voice_id=body.voice_id, message="Queued opening preview")
        jobs.enqueue(job["id"])
        return _approval_payload(fic_id, body.voice_id, job)

    @app.get("/api/fics/{fic_id}/approval/audio", dependencies=[Depends(require_token)])
    def approval_audio(fic_id: str, voice_id: str) -> FileResponse:
        approval = db.get_approval(fic_id, voice_id)
        if not approval or not approval.get("path") or not Path(approval["path"]).exists():
            raise HTTPException(status_code=404, detail="Preview is not ready yet.")
        return FileResponse(approval["path"], media_type="audio/mp4", filename="opening-preview.m4a")

    @app.post("/api/fics/{fic_id}/approval/approve", dependencies=[Depends(require_token)])
    def approve_preview(fic_id: str, body: ApproveBody) -> dict[str, Any]:
        approval = db.get_approval(fic_id, body.voice_id)
        if not approval or approval["status"] not in {"ready", "approved"}:
            raise HTTPException(status_code=409, detail={"message": "Listen to the preview before approving it.", "code": "preview_not_ready"})
        db.save_approval(
            fic_id,
            body.voice_id,
            int(approval["seed"]),
            "approved",
            text=approval.get("text") or "",
            path=approval.get("path") or "",
            duration_ms=int(approval.get("duration_ms") or 0),
        )
        return _start_generate(fic_id, body.voice_id, body.chapter_index)

    def _start_generate(fic_id: str, voice_id: str, chapter_index: int | None) -> dict[str, Any]:
        existing = db.active_job_for(fic_id, voice_id, chapter_index)
        if existing and existing["kind"] == "generate":
            return {"job": existing, "approved": True}
        job = db.create_job(
            "generate",
            fic_id=fic_id,
            voice_id=voice_id,
            chapter_index=chapter_index,
            message="Queued",
        )
        jobs.enqueue(job["id"])
        return {"job": job, "approved": True}

    @app.post("/api/fics/{fic_id}/generate", dependencies=[Depends(require_token)])
    def generate(fic_id: str, body: GenerateBody) -> dict[str, Any]:
        fic = db.get_fic(fic_id)
        voice = db.get_voice(body.voice_id)
        if not fic:
            raise HTTPException(status_code=404, detail="Fic not found.")
        if not voice:
            raise HTTPException(status_code=404, detail="Voice not found.")
        if body.chapter_index is not None and not db.get_chapter(fic_id, body.chapter_index):
            raise HTTPException(status_code=404, detail="Chapter not found.")
        approval = db.get_approval(fic_id, body.voice_id)
        if not approval or approval["status"] != "approved":
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Listen to the opening preview and approve it before generating the full fic.",
                    "code": "needs_approval",
                },
            )
        return _start_generate(fic_id, body.voice_id, body.chapter_index)

    @app.get("/api/jobs", dependencies=[Depends(require_token)])
    def list_jobs() -> dict[str, Any]:
        return {"jobs": db.list_jobs()}

    @app.get("/api/jobs/{job_id}", dependencies=[Depends(require_token)])
    def get_job(job_id: str) -> dict[str, Any]:
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"job": job}

    @app.get("/api/fics/{fic_id}/chapters/{chapter_index}/playback", dependencies=[Depends(require_token)])
    def playback(fic_id: str, chapter_index: int, voice_id: str) -> dict[str, Any]:
        chapter = db.get_chapter(fic_id, chapter_index)
        if not chapter:
            raise HTTPException(status_code=404, detail="Chapter not found.")
        chunks = db.list_chunks(fic_id, voice_id, chapter_index)
        audio = db.get_chapter_audio(fic_id, voice_id, chapter_index)
        return {
            "chapter_index": chapter_index,
            "title": chapter["title"],
            "paragraphs": chapter["paragraphs"],
            "status": (audio or {}).get("status") or ("pending" if not chunks else "generating"),
            "chunks_ready": sum(1 for c in chunks if c["status"] == "ready"),
            "chunks_total": len(chunks),
            "duration_ms": (audio or {}).get("duration_ms") or 0,
            "complete_url": (
                f"/api/audio/{fic_id}/{voice_id}/{chapter_index}/chapter.m4a"
                if audio and audio.get("status") == "ready"
                else None
            ),
            "chunks": [
                {
                    "index": chunk["chunk_index"],
                    "status": chunk["status"],
                    "duration_ms": chunk["duration_ms"],
                    "paragraph_start": chunk["paragraph_start"],
                    "paragraph_end": chunk["paragraph_end"],
                    "text": chunk["text"],
                    "url": (
                        f"/api/audio/{fic_id}/{voice_id}/{chapter_index}/{chunk['chunk_index']}.m4a"
                        if chunk["status"] == "ready"
                        else None
                    ),
                }
                for chunk in chunks
            ],
        }

    @app.get("/api/audio/{fic_id}/{voice_id}/{chapter_index}/{name}", dependencies=[Depends(require_token)])
    def stream_audio(fic_id: str, voice_id: str, chapter_index: int, name: str) -> FileResponse:
        if name == "chapter.m4a":
            audio = db.get_chapter_audio(fic_id, voice_id, chapter_index)
            if not audio or audio["status"] != "ready" or not Path(audio["path"]).exists():
                raise HTTPException(status_code=404, detail="Chapter audio is not ready.")
            return FileResponse(audio["path"], media_type="audio/mp4", filename=name)
        if not name.endswith(".m4a"):
            raise HTTPException(status_code=404, detail="Unknown audio file.")
        try:
            chunk_index = int(name[: -len(".m4a")])
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="Unknown audio file.") from exc
        chunk = db.get_chunk(fic_id, voice_id, chapter_index, chunk_index)
        if not chunk or chunk["status"] != "ready" or not Path(chunk["path"]).exists():
            raise HTTPException(status_code=404, detail="That part is not ready yet.")
        return FileResponse(chunk["path"], media_type="audio/mp4", filename=name)

    @app.get(
        "/api/fics/{fic_id}/chapters/{chapter_index}/download",
        dependencies=[Depends(require_token)],
    )
    def download_chapter(fic_id: str, chapter_index: int, voice_id: str, format: str = "mp3") -> FileResponse:
        audio = db.get_chapter_audio(fic_id, voice_id, chapter_index)
        if not audio or audio["status"] != "ready" or not Path(audio["path"]).exists():
            raise HTTPException(status_code=409, detail="Generate the chapter before downloading it.")
        fic = db.get_fic(fic_id)
        title = (fic or {}).get("title") or "chapter"
        safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in title)[:60]
        source = Path(audio["path"])
        if format == "m4a":
            filename = f"{safe}-ch{chapter_index + 1}.m4a"
            return FileResponse(source, media_type="audio/mp4", filename=filename)
        mp3 = source.with_suffix(".mp3")
        if not mp3.exists() or mp3.stat().st_mtime < source.stat().st_mtime:
            wav_to_mp3(source, mp3)
        filename = f"{safe}-ch{chapter_index + 1}.mp3"
        return FileResponse(mp3, media_type="audio/mpeg", filename=filename)

    return app


def _store_story(db: Database, story) -> dict[str, Any]:
    stored = story.as_store()
    return db.upsert_fic(
        url=stored["url"],
        title=stored["title"],
        author=stored["author"],
        source=stored["source"],
        summary=stored["summary"],
        chapters=stored["chapters"],
    )


def _fic_summary(db: Database, fic: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": fic["id"],
        "url": fic["url"],
        "title": fic["title"],
        "author": fic["author"],
        "source": fic["source"],
        "summary": fic["summary"],
        "chapter_count": fic.get("chapter_count") or 0,
        "updated_at": fic["updated_at"],
    }


def _fic_detail(db: Database, fic: dict[str, Any], voice_id: str | None = None) -> dict[str, Any]:
    detail = _fic_summary(db, fic)
    chapters = []
    audio_rows = {row["chapter_index"]: row for row in db.list_chapter_audio(fic["id"], voice_id)} if voice_id else {}
    for chapter in fic.get("chapters") or []:
        item = dict(chapter)
        if voice_id:
            audio = audio_rows.get(chapter["index"])
            item["audio_status"] = audio["status"] if audio else "none"
            item["chunks_ready"] = audio["chunks_ready"] if audio else 0
            item["chunks_total"] = audio["chunks_total"] if audio else 0
            item["duration_ms"] = audio["duration_ms"] if audio else 0
        chapters.append(item)
    detail["chapters"] = chapters
    return detail


def _autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
            value, _ = winreg.QueryValueEx(key, "FicNarrator")
            return bool(value)
    except OSError:
        return False


def _set_autostart(enabled: bool) -> None:
    if os.name != "nt":
        return
    import winreg

    exe = os.environ.get("FIC_NARRATOR_EXE")
    if not exe:
        return
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            winreg.SetValueEx(key, "FicNarrator", 0, winreg.REG_SZ, f'"{exe}"')
        else:
            try:
                winreg.DeleteValue(key, "FicNarrator")
            except OSError:
                pass


app = None  # created by python -m ficnarrator
