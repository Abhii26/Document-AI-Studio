import pytest
from fastapi.testclient import TestClient
from core import config, security
import main

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
GOOD = "http://127.0.0.1:5173"

@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        c.delete("/api/data")
        yield c

def test_check_request_unit():
    H, O = config.ALLOWED_HOSTS, config.ALLOWED_ORIGINS
    assert security.check_request("GET", {"host": "[::1]:8000"}, H, O) is None
    assert security.check_request("GET", {"host": "evil.com"}, H, O)
    assert security.check_request("GET", {"host": "127.0.0.1:9999"}, H, O)      # wrong port
    assert security.check_request("POST", {"host": "127.0.0.1:8000", "origin": "null"}, H, O)
    assert security.check_request("POST", {"host": "127.0.0.1:8000", "origin": "http://localhost:5173"}, H, O) is None

def test_dns_rebinding_host_rejected_for_reads(client):
    assert client.get("/api/documents", headers={"host": "evil.example:8000"}).status_code == 403
    assert client.get("/api/documents", headers={"host": "127.0.0.1:8000"}).status_code == 200

def test_cross_origin_state_change_rejected_and_has_no_effect(client):
    before = client.get("/api/settings").json()["profile"]
    target = "balanced" if before != "balanced" else "low_resource"
    r = client.put(f"/api/settings/profile/{target}", headers={"origin": "http://evil.example"})
    assert r.status_code == 403
    assert client.get("/api/settings").json()["profile"] == before
    assert client.put(f"/api/settings/profile/{target}", headers={"origin": GOOD}).status_code == 200

def test_destructive_and_upload_endpoints_guarded(client):
    d = client.post("/api/upload", files={"file": ("a.png", PNG)}, headers={"origin": GOOD}).json()
    evil = {"origin": "http://evil.example"}
    assert client.delete("/api/data", headers=evil).status_code == 403
    assert client.delete(f"/api/documents/{d['id']}", headers=evil).status_code == 403
    assert client.post("/api/upload", files={"file": ("b.png", PNG)}, headers=evil).status_code == 403
    assert client.post("/api/models/pull", params={"name": "qwen3.5:9b"}, headers=evil).status_code == 403
    assert len(client.get("/api/documents").json()) == 1

def test_referer_and_fetch_metadata(client):
    assert client.put("/api/settings/profile/balanced", headers={"referer": "http://evil.example/x"}).status_code == 403
    assert client.put("/api/settings/profile/balanced", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.put("/api/settings/profile/balanced", headers={"sec-fetch-site": "same-origin"}).status_code == 200

def test_non_browser_client_allowed_unless_strict(client, monkeypatch):
    assert client.put("/api/settings/profile/balanced").status_code == 200
    monkeypatch.setattr(config, "STRICT_ORIGIN", True)
    assert client.put("/api/settings/profile/balanced").status_code == 403
    assert client.put("/api/settings/profile/balanced", headers={"origin": GOOD}).status_code == 200

def test_frontend_origin_must_be_loopback():
    with pytest.raises(RuntimeError):
        config.assert_local("http://evil.example:5173")
