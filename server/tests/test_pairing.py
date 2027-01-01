from __future__ import annotations

from ficnarrator.discovery import DiscoveryServer, discover_once
from ficnarrator.pairing import pairing_uri, rank_candidates
from ficnarrator.updates import newer, parse_version


def test_wifi_ranks_ahead_of_virtual_adapters():
    ranked = rank_candidates(
        [
            ("vEthernet (WSL)", "172.22.16.1"),
            ("Wi-Fi", "192.168.1.40"),
            ("Bluetooth Network Connection", "192.168.137.1"),
            ("Tailscale", "100.64.1.8"),
        ]
    )
    assert [item.ip for item in ranked] == ["192.168.1.40", "100.64.1.8", "172.22.16.1", "192.168.137.1"]
    assert ranked[0].kind == "Wi-Fi"


def test_pairing_uri_includes_every_candidate(settings, monkeypatch):
    monkeypatch.setattr(
        "ficnarrator.pairing.pairing_urls",
        lambda _settings: ["http://192.168.1.40:8787", "http://172.22.16.1:8787"],
    )
    uri = pairing_uri(settings)
    assert "192.168.1.40" in uri
    assert "urls=" in uri
    assert "token=" in uri


def test_discovery_answers_a_lan_search():
    server = DiscoveryServer(
        lambda: {
            "service": "fic-narrator",
            "name": "Fic Narrator",
            "port": 8787,
            "urls": ["http://192.168.1.40:8787"],
            "pairing_open": True,
        }
    )
    server.start()
    try:
        found = discover_once(timeout=1.0)
    finally:
        server.stop()
    assert any(item.get("urls") == ["http://192.168.1.40:8787"] for item in found)


def test_version_compare():
    assert parse_version("1.1.0") > parse_version("1.0.0")
    assert newer("1.1.0", "1.0.0")
    assert not newer("1.1.0", "1.1.0")


def test_pair_claim_requires_the_pairing_window(client):
    closed = client.post("/api/pair/claim")
    assert closed.status_code == 403
    opened = client.post("/api/desktop/pairing-open")
    assert opened.status_code == 200
    claimed = client.post("/api/pair/claim")
    assert claimed.status_code == 200
    assert claimed.json()["token"] == "test-token"
    client.post("/api/desktop/pairing-close")
    assert client.post("/api/pair/claim").status_code == 403


def test_connection_report_lists_candidates(client):
    report = client.get("/api/desktop/connection-test")
    assert report.status_code == 200
    body = report.json()
    assert "candidates" in body
    assert "summary" in body
