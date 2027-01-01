from __future__ import annotations

import shutil
import socket
import subprocess
from urllib.parse import quote

from ficnarrator.config import Settings


def local_ipv4_addresses() -> list[str]:
    found: list[str] = []

    def add(ip: str) -> None:
        if ip and not ip.startswith("127.") and ip not in found:
            found.append(ip)

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass

    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("1.1.1.1", 80))
        add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass

    tailscale = shutil.which("tailscale")
    if tailscale:
        try:
            proc = subprocess.run(
                [tailscale, "ip", "-4"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    add(line.strip())
        except (OSError, subprocess.TimeoutExpired):
            pass
    return found


def pairing_urls(settings: Settings) -> list[str]:
    urls = [f"http://{ip}:{settings.port}" for ip in local_ipv4_addresses()]
    if not urls:
        urls = [f"http://127.0.0.1:{settings.port}"]
    return urls


def pairing_uri(settings: Settings, base_url: str | None = None) -> str:
    base = base_url or pairing_urls(settings)[0]
    return f"ficnarrator://pair?url={quote(base, safe='')}&token={quote(settings.token, safe='')}"


def print_pairing(settings: Settings) -> None:
    urls = pairing_urls(settings)
    primary = urls[0]
    uri = pairing_uri(settings, primary)
    print()
    print("Fic Narrator server")
    print(f"  Listening on http://{settings.host}:{settings.port}")
    print("  Pair the phone with one of these addresses:")
    for url in urls:
        print(f"    {url}")
    print(f"  Token: {settings.token}")
    print(f"  Pairing link: {uri}")
    print()
    try:
        import qrcode

        qr = qrcode.QRCode(border=1)
        qr.add_data(uri)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
        png_path = settings.data_dir / "pairing-qr.png"
        qr.make_image(fill_color="black", back_color="white").save(png_path)
        print(f"  QR image saved to {png_path}")
    except Exception as exc:
        print(f"  QR code unavailable ({exc}). Enter the URL and token in the app.")
    print()
    print("  Only clone voices you have permission to use.")
    print()
