from __future__ import annotations

from ficnarrator.discovery import DiscoveryServer, discover_once
from ficnarrator.loopback import is_loopback_host
from ficnarrator.pairing import pairing_uri, rank_candidates
from ficnarrator.updates import DEFAULT_UPDATE_FEED_URL, feed_url, newer, parse_version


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
    assert parse_version("1.1.1") > parse_version("1.1.0")
    assert newer("1.1.1", "1.1.0")
    assert not newer("1.1.1", "1.1.1")


def test_default_update_feed_points_at_github_latest(monkeypatch):
    monkeypatch.delenv("FIC_NARRATOR_UPDATE_FEED", raising=False)
    assert DEFAULT_UPDATE_FEED_URL == (
        "https://github.com/derolong6392-hue/fic-narrator-app/releases/latest/download/latest.json"
    )
    assert feed_url() == DEFAULT_UPDATE_FEED_URL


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


def test_loopback_accepts_mapped_ipv4():
    assert is_loopback_host("127.0.0.1")
    assert is_loopback_host("::1")
    assert is_loopback_host("::ffff:127.0.0.1")
    assert not is_loopback_host("192.168.1.10")
    assert not is_loopback_host("")


def test_pair_request_needs_pc_allow(client):
    started = client.post("/api/pair/request", json={"device": "Galaxy S24"})
    assert started.status_code == 200
    request_id = started.json()["request_id"]
    pending = client.get(f"/api/pair/request/{request_id}")
    assert pending.json()["status"] == "pending"
    assert "token" not in pending.json()
    listed = client.get("/api/desktop/pair-requests")
    assert any(item["id"] == request_id for item in listed.json()["requests"])
    allowed = client.post(f"/api/desktop/pair-requests/{request_id}/allow")
    assert allowed.status_code == 200
    approved = client.get(f"/api/pair/request/{request_id}")
    assert approved.json()["status"] == "approved"
    assert approved.json()["token"] == "test-token"


def test_diagnostics_report_is_plain_text(client):
    response = client.get("/api/desktop/diagnostics")
    assert response.status_code == 200
    body = response.json()
    assert "Fic Narrator" in body["text"]
    assert "Listen:" in body["text"]
    assert body["log_path"].endswith("fic-narrator.log")


def test_connection_report_lists_candidates(client):
    report = client.get("/api/desktop/connection-test")
    assert report.status_code == 200
    body = report.json()
    assert "candidates" in body
    assert "summary" in body
