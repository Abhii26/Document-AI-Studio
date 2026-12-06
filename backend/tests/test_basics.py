import pytest
from fastapi.testclient import TestClient
from core import config, job_manager
from database.database import SessionLocal
import main

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32

@pytest.fixture()
def client():
    with TestClient(main.app) as c:   # runs lifespan -> init_db
        c.delete("/api/data")
        yield c

def test_rejects_remote_endpoint():
    with pytest.raises(RuntimeError):
        config.assert_local("https://api.example.com")

def test_hardware_and_profile(client):
    r = client.get("/api/hardware").json()
    assert r["selected_profile"] in main.PROFILES and r["ram_total_gb"] > 0
    assert client.put("/api/settings/profile/balanced").json()["profile"] == "balanced"
    assert client.get("/api/hardware").json()["selected_profile"] == "balanced"
    assert client.put("/api/settings/profile/turbo").status_code == 400

def test_upload_validation(client):
    assert client.post("/api/upload", files={"file": ("x.exe", b"a")}).status_code == 415
    assert client.post("/api/upload", files={"file": ("a.png", b"not a png")}).status_code == 422
    assert client.post("/api/upload", files={"file": ("a.png", b"")}).status_code == 422

def test_upload_list_preview_delete(client):
    d = client.post("/api/upload", files={"file": ("../../evil.png", PNG)}).json()
    assert d["name"] == "evil.png" and d["page_count"] == 1
    assert [x["id"] for x in client.get("/api/documents").json()] == [d["id"]]
    assert client.get(f"/api/documents/{d['id']}/file").content == PNG
    assert client.delete(f"/api/documents/{d['id']}").status_code == 200
    assert client.get("/api/documents").json() == []
    assert not list(config.UPLOAD_DIR.iterdir())

def test_job_records_and_cancel(client):
    d = client.post("/api/upload", files={"file": ("n.txt", b"hello")}).json()
    with SessionLocal() as s:
        j = job_manager.create_job(s, d["id"])
        assert job_manager.cancel_job(s, j.id).status == "cancelled"
        with pytest.raises(ValueError):
            job_manager.cancel_job(s, j.id)
    jobs = client.get("/api/jobs").json()
    assert jobs[0]["status"] == "cancelled" and jobs[0]["document_name"] == "n.txt"
    assert client.get("/api/stats").json()["avg_duration_s"] is None

def test_models_when_ollama_down(client, monkeypatch):
    monkeypatch.setattr(main.oc, "status", lambda: {"running": False, "error": "ConnectError"})
    m = client.get("/api/models").json()
    assert all(x["installed"] is None for x in m["models"]) and "ollama serve" in m["help"]
    assert client.post("/api/models/verify").status_code == 503
    assert client.post("/api/models/pull", params={"name": "qwen3.5:9b"}).status_code == 503
    assert client.post("/api/models/pull", params={"name": "evil:latest"}).status_code == 400

def test_models_with_stubbed_ollama(client, monkeypatch):
    """Ollama is stubbed ONLY here to test response mapping; no OCR/inference is simulated."""
    monkeypatch.setattr(main.oc, "status", lambda: {"running": True, "version": "x"})
    monkeypatch.setattr(main.oc, "installed", lambda: {"glm-ocr:latest": 123})
    m = {x["name"]: x for x in client.get("/api/models").json()["models"]}
    assert m["glm-ocr:latest"]["installed"] is True and m["qwen3.5:9b"]["installed"] is False
