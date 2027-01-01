from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from ficnarrator.hidden import powershell_command, run_hidden

RULE_NAME = "Fic Narrator"
DISCOVERY_RULE = "Fic Narrator Discovery"
_FIREWALL_CACHE: dict[str, tuple[float, bool | None]] = {}
_PROFILE_CACHE: tuple[float, list[dict[str, str]]] | None = None
_CACHE_SECONDS = 30.0


def install_root() -> Path:
    override = os.environ.get("FIC_NARRATOR_HOME")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2]


def _run(command: list[str], timeout: float = 8.0) -> subprocess.CompletedProcess[str]:
    return run_hidden(command, capture_output=True, text=True, timeout=timeout)


def network_profiles() -> list[dict[str, str]]:
    global _PROFILE_CACHE
    if os.name != "nt":
        return []
    now = time.time()
    if _PROFILE_CACHE and now - _PROFILE_CACHE[0] < _CACHE_SECONDS:
        return list(_PROFILE_CACHE[1])
    command = (
        "Get-NetConnectionProfile | Select-Object Name,InterfaceAlias,NetworkCategory,IPv4Connectivity "
        "| ConvertTo-Json -Compress"
    )
    try:
        proc = _run(powershell_command(command))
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
    profiles = []
    for item in payload:
        profiles.append(
            {
                "name": str(item.get("Name") or ""),
                "interface": str(item.get("InterfaceAlias") or ""),
                "category": str(item.get("NetworkCategory") or ""),
                "connectivity": str(item.get("IPv4Connectivity") or ""),
            }
        )
    _PROFILE_CACHE = (now, profiles)
    return profiles


def active_profile_is_public(profiles: list[dict[str, str]] | None = None) -> bool:
    profiles = network_profiles() if profiles is None else profiles
    active = [
        item
        for item in profiles
        if item.get("connectivity") in {"Internet", "LocalNetwork", "ConstrainedInternet"}
    ]
    if not active:
        active = profiles
    return any(item.get("category", "").lower() == "public" for item in active)


def _rule_text(rule_name: str) -> str | None:
    if os.name != "nt":
        return None
    try:
        proc = _run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule_name}", "verbose"])
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (proc.stdout or "") + (proc.stderr or "")
    if "No rules match" in text:
        return ""
    return text


def clear_firewall_cache() -> None:
    _FIREWALL_CACHE.clear()


def firewall_rule_present(rule_name: str = RULE_NAME) -> bool | None:
    now = time.time()
    cached = _FIREWALL_CACHE.get(rule_name)
    if cached and now - cached[0] < _CACHE_SECONDS:
        return cached[1]
    present = _firewall_rule_present_uncached(rule_name)
    _FIREWALL_CACHE[rule_name] = (now, present)
    return present


def _firewall_rule_present_uncached(rule_name: str = RULE_NAME) -> bool | None:
    text = _rule_text(rule_name)
    if text is None:
        return None
    if not text:
        return False
    lowered = text.lower()
    if rule_name == RULE_NAME:
        return "8787" in text and "tcp" in lowered and "allow" in lowered
    return rule_name.lower() in lowered


def firewall_rules_ready() -> bool | None:
    tcp = firewall_rule_present(RULE_NAME)
    udp = firewall_rule_present(DISCOVERY_RULE)
    if tcp is None or udp is None:
        return None
    return bool(tcp and udp)


def firewall_helper() -> Path:
    return install_root() / "FicNarratorFirewall.exe"


def repair_firewall(port: int, allow_public: bool = False) -> dict[str, str | bool]:
    if os.name != "nt":
        return {"ok": False, "message": "Firewall repair runs on the Windows PC."}
    helper = firewall_helper()
    # Windows 11 often marks home Wi-Fi as Public. A Private-only rule then
    # blocks the phone even though the server is listening on the LAN.
    profiles = "any"
    if not helper.exists():
        return {
            "ok": False,
            "message": "The firewall helper is missing. Reinstall Fic Narrator, then open it again.",
        }
    try:
        import ctypes

        result = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            str(helper),
            f"add {int(port)} {profiles}",
            str(helper.parent),
            1,
        )
    except Exception as exc:
        return {"ok": False, "message": f"Windows did not start the firewall repair. {exc}"}
    if result <= 32:
        return {
            "ok": False,
            "message": "Windows needs permission to allow the phone through the firewall. Accept the prompt, then test the connection again.",
        }
    clear_firewall_cache()
    deadline = time.time() + 20
    while time.time() < deadline:
        if firewall_rules_ready():
            return {"ok": True, "message": "Windows Firewall now allows Fic Narrator on this network."}
        time.sleep(0.4)
    return {
        "ok": False,
        "message": "The firewall rule is still missing. Accept the Windows permission prompt if it is open, then test again.",
    }


def ensure_firewall(port: int) -> dict[str, str | bool]:
    present = firewall_rules_ready()
    if present:
        return {"ok": True, "message": "Windows Firewall already allows Fic Narrator."}
    return repair_firewall(port, allow_public=True)
