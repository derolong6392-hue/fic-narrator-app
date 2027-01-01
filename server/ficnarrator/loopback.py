from __future__ import annotations

import ipaddress


LOCAL_NAMES = {"localhost", "testclient-local"}
DESKTOP_TEST_HOSTS = {"testclient"}


def is_desktop_host(host: str | None) -> bool:
    value = (host or "").strip().lower()
    return value in DESKTOP_TEST_HOSTS or is_loopback_host(value)


def is_loopback_host(host: str | None) -> bool:
    value = (host or "").strip().lower()
    if not value:
        return False
    if value in LOCAL_NAMES:
        return True
    if value.startswith("::ffff:"):
        value = value.split("::ffff:", 1)[1]
    if "%" in value:
        value = value.split("%", 1)[0]
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False
