from __future__ import annotations

import socket
import urllib.error
import urllib.request
from typing import Any

from ficnarrator import __version__
from ficnarrator.applog import last_errors, log_path, read_log_tail
from ficnarrator.config import Settings
from ficnarrator.netinfo import (
    active_profile_is_public,
    firewall_rule_present,
    network_profiles,
)
from ficnarrator.pairing import list_candidates, pairing_urls


def _health(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def connection_report(settings: Settings, discovery_error: str = "") -> dict[str, Any]:
    candidates = [item.as_dict(settings.port) for item in list_candidates()]
    profiles = network_profiles()
    public = active_profile_is_public(profiles)
    from ficnarrator.netinfo import firewall_rules_ready

    firewall = firewall_rules_ready()
    loopback_ok = _health(f"http://127.0.0.1:{settings.port}/api/health")
    lan_results = []
    for item in candidates:
        url = f"http://{item['ip']}:{settings.port}/api/health"
        lan_results.append({**item, "reachable": _health(url)})

    problems: list[str] = []
    fixes: list[str] = []
    if settings.host in {"127.0.0.1", "localhost", "::1"}:
        problems.append("The PC program is listening only on this computer, so the phone cannot reach it.")
        fixes.append("Close Fic Narrator and open it again. This version listens on the local network.")
    if not loopback_ok:
        problems.append("The PC program is not answering on this computer.")
        fixes.append("Close Fic Narrator and open it again.")
    if firewall is False:
        problems.append("Windows Firewall is blocking the phone from reaching Fic Narrator.")
        fixes.append("Tap Repair connection and accept the Windows permission prompt.")
    if public:
        problems.append("This Wi-Fi is set to Public. Windows blocks phone connections on Public networks.")
        fixes.append("Open Windows Settings, choose Network & internet, select this Wi-Fi, and set the network profile to Private. Then test again.")
    lan_ok = any(item["reachable"] for item in lan_results if item["kind"] in {"Wi-Fi", "Ethernet", "Network"})
    if loopback_ok and candidates and not any(item["reachable"] for item in lan_results):
        problems.append("The program answers on this PC, but not on the network addresses the phone would use.")
        fixes.append("Tap Repair connection. If the phone still cannot connect, confirm both devices are on the same Wi-Fi.")
    if not candidates:
        problems.append("This PC has no local network address the phone can use.")
        fixes.append("Connect the PC to Wi-Fi or Ethernet, then test again.")
    if discovery_error:
        problems.append("The phone may not find this PC automatically.")
        fixes.append("Use the QR code or type one of the addresses below.")

    if not problems:
        summary = "The PC is ready for the phone. Open Phone pairing, then tap the PC on the phone or scan the QR code."
    else:
        summary = problems[0]

    return {
        "ok": not problems,
        "summary": summary,
        "problems": problems,
        "fixes": fixes,
        "host": settings.host,
        "port": settings.port,
        "loopback_ok": loopback_ok,
        "firewall_rule": firewall,
        "public_network": public,
        "profiles": profiles,
        "candidates": lan_results,
        "lan_ok": lan_ok,
        "discovery_error": discovery_error,
    }


def diagnostics_report(settings: Settings, discovery_error: str = "") -> dict[str, Any]:
    report = connection_report(settings, discovery_error)
    lines = [
        f"Fic Narrator {__version__}",
        f"Listen: {settings.host}:{settings.port}",
        f"LAN self-test: {'passed' if report.get('lan_ok') else 'failed'}",
        f"Log: {log_path(settings.data_dir)}",
        f"Loopback health: {'yes' if report['loopback_ok'] else 'no'}",
        f"Firewall rule: {report['firewall_rule']}",
        f"Public network: {'yes' if report['public_network'] else 'no'}",
        f"Discovery error: {discovery_error or 'none'}",
        "Addresses:",
    ]
    for url in pairing_urls(settings):
        lines.append(f"  {url}")
    for profile in report.get("profiles") or []:
        lines.append(
            f"Network: {profile.get('interface') or profile.get('name')} "
            f"{profile.get('category')} {profile.get('connectivity')}"
        )
    if report.get("problems"):
        lines.append("Problems:")
        lines.extend(f"  {item}" for item in report["problems"])
    errors = last_errors() or [
        line for line in read_log_tail(settings.data_dir) if "error" in line.lower() or "fail" in line.lower()
    ]
    lines.append("Last errors:")
    if errors:
        lines.extend(f"  {item}" for item in errors[-8:])
    else:
        lines.append("  none")
    text = "\n".join(lines)
    return {"ok": True, "text": text, "report": report, "log_path": str(log_path(settings.data_dir))}


def port_open(host: str, port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False
