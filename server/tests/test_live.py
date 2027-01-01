def test_live_status_requires_token(client):
    assert client.get("/api/live").status_code == 401
    response = client.get("/api/live", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["summary"]
    assert "lines" in payload
    assert payload["worker_running"] is True


def test_health_includes_setup_progress(client):
    payload = client.get("/api/health").json()
    assert "setup_progress" in payload
    assert "model_loading" in payload
