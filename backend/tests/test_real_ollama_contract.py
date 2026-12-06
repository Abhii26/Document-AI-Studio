"""Contract tests against a REAL Ollama server (no models installed). Opt-in: DAS_REAL_OLLAMA=1 and OLLAMA_URL set.
They verify real error bodies, model discovery and failure handling; they do NOT run model inference."""
import os, time, pytest
from fastapi.testclient import TestClient
from core import config, model_runtime as rt, profiles
from models import ollama_client as oc
import main

pytestmark = pytest.mark.skipif(os.getenv("DAS_REAL_OLLAMA") != "1", reason="needs a real Ollama server (DAS_REAL_OLLAMA=1)")

@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        c.delete("/api/data"); yield c

def test_real_server_status_and_empty_inventory():
    st = oc.status()
    assert st["running"] and st["version"]
    assert oc.installed() == {} and oc.loaded() == []
    print("REAL OLLAMA VERSION:", st["version"])

def test_real_missing_model_errors_are_mapped():
    with pytest.raises(oc.ModelNotInstalled) as e1:
        oc.show("glm-ocr:latest")
    with pytest.raises(oc.ModelNotInstalled) as e2:
        oc.chat_stream("glm-ocr:latest", [{"role": "user", "content": "Text Recognition:"}], {"temperature": 0}, timeout_s=20)
    print("REAL show error:", e1.value, "| REAL chat error:", e2.value)
    assert oc.unload("glm-ocr:latest") is False

def test_real_ensure_ready_explains_how_to_install():
    with pytest.raises(oc.ModelNotInstalled, match="ollama pull qwen3.5:9b"):
        rt.ensure_ready("handwriting", "qwen3.5:9b", profiles.get_profile("low_resource"))

def test_real_engine_endpoint_and_job_refusal(client):
    e = client.get("/api/engine").json()
    assert e["ready"] is False and sorted(e["missing"]) == ["glm-ocr:latest", "qwen3.5:9b"]
    import cv2, numpy as np
    png = cv2.imencode(".png", np.full((300, 400, 3), 255, np.uint8))[1].tobytes()
    d = client.post("/api/upload", files={"file": ("a.png", png)}).json()
    r = client.post("/api/jobs", json={"document_id": d["id"]})
    assert r.status_code == 409 and "ollama pull glm-ocr:latest" in r.json()["detail"]

def test_real_native_document_completes_while_real_ollama_has_no_models(client, tmp_path):
    d = client.post("/api/upload", files={"file": ("a.txt", b"hello local world")}).json()
    jid = client.post("/api/jobs", json={"document_id": d["id"]}).json()["id"]
    for _ in range(100):
        j = next(x for x in client.get("/api/jobs").json() if x["id"] == jid)
        if j["status"] in ("completed", "failed"): break
        time.sleep(0.1)
    assert j["status"] == "completed" and client.get(f"/api/jobs/{jid}/result").json()["pages"][0]["text"] == "hello local world"

def test_real_pull_failure_is_reported_not_raised():
    ev = list(oc.pull_stream("glm-ocr:latest"))
    print("REAL pull events (registry unreachable in this sandbox):", ev[-1])
    assert ev and (ev[-1].get("error") or ev[-1].get("status") == "error")
