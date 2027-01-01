from __future__ import annotations

import ipaddress
import json
import os
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass
from urllib.parse import quote

from ficnarrator.config import Settings
from ficnarrator.hidden import powershell_command, run_hidden

VIRTUAL_MARKERS = (
    "vethernet",
    "hyper-v",
    "wsl",
    "virtualbox",
    "vmware",
    "virtual",
    "vpn",
    "tap-windows",
    "tap ",
    "tun",
    "tailscale",
    "bluetooth",
    "loopback",
    "docker",
    "npcap",
    "pseudo",
    "teredo",
    "isatap",
    "vpn",
    "wireguard",
    "zerotier",
    "hamachi",
    "nordlynx",
    "openvpn",
)
LAN_MARKERS = ("wi-fi", "wifi", "wlan", "wireless", "ethernet", "lan")


@dataclass
class Candidate:
    ip: str
    name: str
    kind: str
    score: int

    @property
    def url_host(self) -> str:
        return self.ip

    def as_dict(self, port: int) -> dict[str, str | int]:
        return {
            "ip": self.ip,
            "name": self.name,
            "kind": self.kind,
            "url": f"http://{self.ip}:{port}",
            "score": self.score,
        }


def _is_usable(ip: str) -> bool:
    try:
        parsed = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return parsed.version == 4 and not parsed.is_loopback and not parsed.is_link_local and not parsed.is_multicast


def classify_adapter(name: str, ip: str) -> tuple[str, int]:
    label = (name or "").lower()
    if ip.startswith("100.") and ("tailscale" in label or _looks_like_tailscale(ip)):
        return "Tailscale", 40
    if any(marker in label for marker in VIRTUAL_MARKERS):
        return "Virtual adapter", 10
    if any(marker in label for marker in ("wi-fi", "wifi", "wlan", "wireless")):
        return "Wi-Fi", 100
    if "ethernet" in label or label.startswith("eth") or "lan" in label:
        return "Ethernet", 90
    if ip.startswith("100."):
        return "Tailscale", 40
    return "Network", 60


def _looks_like_tailscale(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip) in ipaddress.ip_network("100.64.0.0/10")
    except ValueError:
        return False


def rank_candidates(adapters: list[tuple[str, str]]) -> list[Candidate]:
    ranked: list[Candidate] = []
    seen: set[str] = set()
    for name, ip in adapters:
        if not _is_usable(ip) or ip in seen:
            continue
        seen.add(ip)
        kind, score = classify_adapter(name, ip)
        ranked.append(Candidate(ip=ip, name=name or kind, kind=kind, score=score))
    ranked.sort(key=lambda item: (-item.score, item.ip))
    return ranked


def _windows_adapters() -> list[tuple[str, str]]:
    command = (
        "Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object { "
        "$adapter = Get-NetAdapter -InterfaceIndex $_.InterfaceIndex -ErrorAction SilentlyContinue; "
        "[pscustomobject]@{ ip = $_.IPAddress; name = $(if ($adapter) { $adapter.Name + ' ' + $adapter.InterfaceDescription } else { $_.InterfaceAlias }) } "
        "} | ConvertTo-Json -Compress"
    )
    try:
        proc = run_hidden(
            powershell_command(command),
            capture_output=True,
            text=True,
            timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    if isinstance(payload, dict):
        payload = [payload]
    found: list[tuple[str, str]] = []
    for item in payload:
        ip = str(item.get("ip") or "").strip()
        name = str(item.get("name") or "").strip()
        if ip:
            found.append((name, ip))
    return found


def _posix_adapters() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    try:
        proc = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, timeout=3)
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 4 and parts[2] == "inet":
                    found.append((parts[1], parts[3].split("/")[0]))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return found


def _fallback_adapters() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            found.append(("Network", info[4][0]))
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("1.1.1.1", 80))
        found.append(("Default route", probe.getsockname()[0]))
        probe.close()
    except OSError:
        pass
    return found


def _tailscale_adapters() -> list[tuple[str, str]]:
    tailscale = shutil.which("tailscale")
    if not tailscale:
        return []
    try:
        proc = run_hidden([tailscale, "ip", "-4"], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0:
        return []
    return [("Tailscale", line.strip()) for line in proc.stdout.splitlines() if line.strip()]


_CANDIDATE_CACHE: tuple[float, list[Candidate]] | None = None


def list_candidates() -> list[Candidate]:
    global _CANDIDATE_CACHE
    now = time.time()
    if _CANDIDATE_CACHE and now - _CANDIDATE_CACHE[0] < 15:
        return list(_CANDIDATE_CACHE[1])
    found = _list_candidates_uncached()
    _CANDIDATE_CACHE = (now, found)
    return list(found)


def _list_candidates_uncached() -> list[Candidate]:
    adapters: list[tuple[str, str]] = []
    if os.name == "nt":
        adapters.extend(_windows_adapters())
    else:
        adapters.extend(_posix_adapters())
    if not adapters:
        adapters.extend(_fallback_adapters())
    adapters.extend(_tailscale_adapters())
    return rank_candidates(adapters)


def local_ipv4_addresses() -> list[str]:
    return [item.ip for item in list_candidates()]


def pairing_urls(settings: Settings) -> list[str]:
    urls = [f"http://{item.ip}:{settings.port}" for item in list_candidates()]
    if not urls:
        urls = [f"http://127.0.0.1:{settings.port}"]
    return urls


def pairing_uri(settings: Settings, base_url: str | None = None) -> str:
    urls = pairing_urls(settings)
    base = base_url or urls[0]
    joined = ",".join(urls)
    from ficnarrator.rendezvous import channel_id
    from ficnarrator.tunnel import snapshot as tunnel_snapshot

    tunnel = tunnel_snapshot().get("url") or ""
    if tunnel and tunnel not in urls:
        urls = urls + [tunnel]
        joined = ",".join(urls)
    channel = channel_id()
    return (
        f"ficnarrator://pair?url={quote(base, safe='')}"
        f"&token={quote(settings.token, safe='')}"
        f"&urls={quote(joined, safe='')}"
        f"&channel={quote(channel, safe='')}"
    )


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
