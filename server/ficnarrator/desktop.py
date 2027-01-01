from __future__ import annotations

import os
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

import uvicorn

from ficnarrator.app import create_app
from ficnarrator.applog import write_log
from ficnarrator.config import load_settings


def _install_root() -> Path:
    override = os.environ.get("FIC_NARRATOR_HOME")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2]


def _prepare_environment() -> None:
    root = _install_root()
    ffmpeg_dir = root / "ffmpeg"
    if ffmpeg_dir.exists():
        os.environ["PATH"] = str(ffmpeg_dir) + os.pathsep + os.environ.get("PATH", "")
    os.environ["FIC_NARRATOR_HOST"] = "0.0.0.0"
    os.environ.setdefault("FIC_NARRATOR_OPEN_BROWSER", "0")
    os.environ.setdefault("FIC_NARRATOR_TTS", "indextts")
    os.environ["FIC_NARRATOR_DISCOVERY"] = "1"


def _log(settings_dir: Path, text: str) -> None:
    write_log(settings_dir, text)


def _wait_for_server(port: int, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/api/health"
    last_error = "server did not start"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200 and b"setup_required" in response.read():
                    return
        except Exception as exc:
            last_error = str(exc)
        time.sleep(0.2)
    raise RuntimeError(last_error)


def _pairing_text(port: int) -> str:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/desktop", timeout=3) as response:
            info = __import__("json").loads(response.read().decode("utf-8"))
    except Exception as exc:
        return f"Could not read pairing details. {exc}"
    lines = [
        "Fic Narrator phone pairing",
        f"Port: {info.get('port')}",
        f"Token: {info.get('token')}",
    ]
    for url in info.get("urls") or []:
        lines.append(f"Address: {url}")
    lines.append(f"Log: {info.get('log_path') or ''}")
    return "\n".join(lines)


def _copy_diagnostics(port: int) -> str:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/desktop/diagnostics", timeout=8) as response:
            payload = __import__("json").loads(response.read().decode("utf-8"))
            text = str(payload.get("text") or "")
    except Exception as exc:
        text = f"Could not build diagnostics. {exc}"
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.OpenClipboard(None)
            ctypes.windll.user32.EmptyClipboard()
            handle = ctypes.windll.kernel32.GlobalAlloc(0x0002, (len(text) + 1) * 2)
            locked = ctypes.windll.kernel32.GlobalLock(handle)
            ctypes.cdll.msvcrt.wcscpy(ctypes.c_wchar_p(locked), text)
            ctypes.windll.kernel32.GlobalUnlock(handle)
            ctypes.windll.user32.SetClipboardData(13, handle)
            ctypes.windll.user32.CloseClipboard()
        except Exception:
            pass
    return text


def _allow_pending_phone(port: int) -> str:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/desktop/pair-requests", timeout=3) as response:
            payload = __import__("json").loads(response.read().decode("utf-8"))
        pending = (payload.get("requests") or [None])[0]
        if not pending:
            return "No phone is waiting to pair."
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/desktop/pair-requests/{pending['id']}/allow",
            method="POST",
        )
        urllib.request.urlopen(request, timeout=3).read()
        return f"Allowed {pending.get('device') or 'the phone'}."
    except Exception as exc:
        return f"Could not allow the phone. {exc}"


def _message(text: str) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "Fic Narrator", 0x40)
    except Exception:
        pass


def _start_tray(show_window, quit_app, port: int) -> None:
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception:
        return

    image = Image.new("RGB", (64, 64), "#1d232c")
    draw = ImageDraw.Draw(image)
    draw.ellipse((10, 10, 54, 54), fill="#d7a15c")

    def on_open(icon, item):
        show_window()

    def on_quit(icon, item):
        icon.stop()
        quit_app()

    def on_pairing(icon, item):
        show_window()
        _message(_pairing_text(port))

    def on_allow(icon, item):
        show_window()
        _message(_allow_pending_phone(port))

    def on_diagnostics(icon, item):
        text = _copy_diagnostics(port)
        _message("Diagnostics copied.\n\n" + text)

    menu = pystray.Menu(
        pystray.MenuItem("Open Fic Narrator", on_open, default=True),
        pystray.MenuItem("Phone pairing", on_pairing),
        pystray.MenuItem("Allow waiting phone", on_allow),
        pystray.MenuItem("Copy diagnostics", on_diagnostics),
        pystray.MenuItem("Quit", on_quit),
    )
    icon = pystray.Icon("FicNarrator", image, "Fic Narrator", menu)
    threading.Thread(target=icon.run, name="fic-tray", daemon=True).start()


def _webview2_installed() -> bool:
    if os.name != "nt":
        return False
    roots = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "EdgeWebView" / "Application",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "EdgeWebView" / "Application",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "EdgeWebView" / "Application",
    ]
    return any(root.exists() for root in roots)


def _open_webview(url: str, settings_dir: Path) -> bool:
    if not _webview2_installed():
        _log(settings_dir, "WebView2 runtime was not found")
        return False
    try:
        import webview
    except Exception as exc:
        _log(settings_dir, f"pywebview unavailable: {exc}")
        return False

    window = webview.create_window("Fic Narrator", url, width=1180, height=820)
    hidden = {"value": False}

    def on_closing():
        window.hide()
        hidden["value"] = True
        return False

    def show_window():
        window.show()
        hidden["value"] = False

    def quit_app():
        os._exit(0)

    try:
        window.events.closing += on_closing
    except Exception:
        pass
    _start_tray(show_window, quit_app, int(url.rsplit(":", 1)[-1].rstrip("/")))
    started = time.time()
    try:
        webview.start()
    except Exception as exc:
        _log(settings_dir, "webview failed:\n" + traceback.format_exc())
        _log(settings_dir, str(exc))
        return False
    # A missing WebView2 runtime can make start() return immediately with no window.
    if time.time() - started < 2.0:
        _log(settings_dir, "webview returned immediately; using the setup window")
        return False
    return True


def _attach_stdio(settings_dir: Path) -> None:
    # pythonw starts with no console, and uvicorn expects stdout to exist.
    if sys.stdout is None or sys.stderr is None:
        stream = (settings_dir / "desktop.log").open("a", encoding="utf-8")
        if sys.stdout is None:
            sys.stdout = stream
        if sys.stderr is None:
            sys.stderr = stream


def main() -> None:
    _prepare_environment()
    settings = load_settings()
    settings.host = "0.0.0.0"
    from ficnarrator.config import save_settings

    save_settings(settings)
    _attach_stdio(settings.data_dir)
    if os.name == "nt":
        def repair_firewall_later() -> None:
            try:
                from ficnarrator.netinfo import firewall_rules_ready, repair_firewall

                if firewall_rules_ready() is False:
                    result = repair_firewall(settings.port, allow_public=True)
                    _log(settings.data_dir, f"firewall: {result.get('message')}")
            except Exception as exc:
                _log(settings.data_dir, f"firewall check failed: {exc}")

        threading.Thread(target=repair_firewall_later, name="fic-firewall", daemon=True).start()
    try:
        _run(settings)
    except Exception:
        _log(settings.data_dir, traceback.format_exc())
        raise


def _run(settings) -> None:
    _log(settings.data_dir, f"starting desktop on port {settings.port}")
    app = create_app(settings)
    servers = []
    bound = []
    for host in ("0.0.0.0", "::"):
        try:
            config = uvicorn.Config(app, host=host, port=settings.port, log_level="warning")
            server = uvicorn.Server(config)
            thread = threading.Thread(target=server.run, name=f"fic-server-{host}", daemon=True)
            thread.start()
            servers.append(server)
            bound.append(host)
        except Exception as exc:
            _log(settings.data_dir, f"listen {host} failed: {exc}")
    app.state.listen_hosts = bound or [settings.host]
    try:
        _wait_for_server(settings.port)
    except Exception as exc:
        _log(settings.data_dir, f"server failed: {exc}")
        raise
    _log(settings.data_dir, "listening on " + ", ".join(f"{host}:{settings.port}" for host in app.state.listen_hosts))
    try:
        from ficnarrator.rendezvous import publish, start_publisher
        from ficnarrator.tunnel import snapshot as tunnel_snapshot
        from ficnarrator.tunnel import start as start_tunnel

        start_tunnel()
        start_publisher(lambda: tunnel_snapshot().get("url") or "")
        _log(settings.data_dir, "remote access starting")
    except Exception as exc:
        _log(settings.data_dir, f"remote access failed: {exc}")

    url = f"http://127.0.0.1:{settings.port}/"
    if _open_webview(url, settings.data_dir):
        for server in servers:
            server.should_exit = True
        return

    if os.name == "nt":
        from ficnarrator.win_window import show_setup_window

        show_setup_window(url.rstrip("/"))
        for server in servers:
            server.should_exit = True
        return

    _log(settings.data_dir, "No desktop window backend was available.")
    while True:
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
