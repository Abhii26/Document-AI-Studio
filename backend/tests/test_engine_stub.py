"""Engine tests against a STUB Ollama server (see fake_ollama.py): request formats, routing, switching, errors, records.
These do NOT exercise real model inference."""
import base64, hashlib, json, time, types
import cv2, numpy as np, pytest
from fastapi.testclient import TestClient
from core import config, job_runner, model_runtime as rt
from models import ollama_client as oc
from fake_ollama import FakeOllama
from test_parsers_and_routing import make_pdf, make_docx, text_image
import main

TERMINAL = {"completed", "partial", "failed", "cancelled"}

def set_ram(monkeypatch, gb):
    """Pretend `gb` GiB is available to the model runtime only (other modules keep the real psutil)."""
    monkeypatch.setattr(rt, "psutil", types.SimpleNamespace(virtual_memory=lambda: types.SimpleNamespace(available=gb * 2**30)))

@pytest.fixture()
def stub(monkeypatch):
    s = FakeOllama()
    monkeypatch.setattr(config, "OLLAMA_URL", s.url)
    set_ram(monkeypatch, 64)
    yield s
    s.stop()

@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        wait_idle()
        c.delete("/api/data")
        yield c

def wait_idle(t=30):
    end = time.time() + t
    while job_runner._cancel and time.time() < end:
        time.sleep(0.05)

def png_bytes(img):
    return cv2.imencode(".png", img)[1].tobytes()

def upload(client, name, data):
    r = client.post("/api/upload", files={"file": (name, data)})
    assert r.status_code == 200, r.text
    return r.json()

def run(client, doc, mode="automatic", language="auto", timeout=60):
    r = client.post("/api/jobs", json={"document_id": doc["id"], "mode": mode, "language": language})
    assert r.status_code == 200, r.text
    jid = r.json()["id"]
    end = time.time() + timeout
    while time.time() < end:
        j = next(x for x in client.get("/api/jobs").json() if x["id"] == jid)
        if j["status"] in TERMINAL:
            wait_idle()
            return j
        time.sleep(0.1)
    raise AssertionError("job did not finish")

def pages_for(job_id):
    from database.database import SessionLocal
    from database.models import PageResult
    with SessionLocal() as db:
        return [(p.page_no, p.method, p.parser, p.model, p.status) for p in db.query(PageResult).filter_by(job_id=job_id).order_by(PageResult.page_no)]

# ---------------- model-specific request formats ----------------
def test_glm_ocr_request_format_and_records(client, stub, tmp_path):
    doc = upload(client, "printed.png", png_bytes(text_image()))
    orig = (config.UPLOAD_DIR / f"{doc['id']}.png"); h = hashlib.sha256(orig.read_bytes()).hexdigest()
    stub.responder = lambda m, p: "Invoice line 1 total 1234.50"
    job = run(client, doc, "automatic")
    assert job["status"] == "completed" and job["pipeline"] == "B" and job["page_count"] == 1 and job["pages_processed"] == 1
    (req,) = stub.chats()
    assert req["model"] == "glm-ocr:latest" and req["stream"] is True
    assert len(req["messages"]) == 1 and req["messages"][0]["content"] == "Text Recognition:"      # fixed GLM-OCR task prompt only
    assert base64.b64decode(req["messages"][0]["images"][0])[:4] == b"\x89PNG"
    assert "think" not in req                                                                      # non-thinking model: parameter not sent
    assert req["options"]["temperature"] == 0 and req["options"]["num_ctx"] > 0 and "presence_penalty" not in req["options"]
    assert pages_for(job["id"]) == [(1, "ocr", "ollama", "glm-ocr:latest", "ok")]
    res = client.get(f"/api/jobs/{job['id']}/result").json()
    assert res["pages"][0]["text"] == "Invoice line 1 total 1234.50" and res["models_used"] == ["glm-ocr:latest"]
    docs = client.get("/api/documents").json()
    assert docs[0]["page_count"] == 1
    assert hashlib.sha256(orig.read_bytes()).hexdigest() == h                                     # original preserved

def test_qwen_request_format_think_false_and_sampling_overrides(client, stub):
    doc = upload(client, "note.png", png_bytes(text_image()))
    stub.responder = lambda m, p: "Take twice daily"
    job = run(client, doc, "handwriting", language="Hindi")
    assert job["status"] == "completed" and job["model"] == "qwen3.5:9b"
    (req,) = stub.chats()
    assert req["model"] == "qwen3.5:9b" and req["think"] is False
    assert req["options"]["temperature"] == 0 and req["options"]["presence_penalty"] == 0.0
    prompt = req["messages"][0]["content"]
    assert "[illegible]" in prompt and "do not translate" in prompt.lower() and "The document language is Hindi." in prompt
    assert base64.b64decode(req["messages"][0]["images"][0])[:4] == b"\x89PNG"

def test_qwen_reasoning_only_reply_is_an_error_not_empty_text(client, stub):
    stub.thinking_only = True
    job = run(client, upload(client, "n.png", png_bytes(text_image())), "handwriting")
    assert job["status"] == "failed" and any(p[4] == "failed" for p in pages_for(job["id"]))

# ---------------- routing ----------------
def test_mixed_pdf_only_scanned_page_goes_to_model(client, stub, tmp_path):
    p = tmp_path / "m.pdf"; make_pdf(p, ["digital", "scanned", "digital"])
    stub.responder = lambda m, pl: "SCANNED PAGE TEXT"
    job = run(client, upload(client, "m.pdf", p.read_bytes()))
    assert job["status"] == "completed" and job["pipeline"] == "C" and job["page_count"] == 3 and job["pages_processed"] == 3
    assert len(stub.chats()) == 1
    assert [(n, m, par) for n, m, par, *_ in pages_for(job["id"])] == [(1, "native_text", "pymupdf"), (2, "ocr", "ollama"), (3, "native_text", "pymupdf")]
    assert client.get("/api/documents").json()[0]["page_count"] == 3
    res = client.get(f"/api/jobs/{job['id']}/result").json()
    assert "revenue grew" in res["pages"][0]["text"] and res["pages"][1]["text"] == "SCANNED PAGE TEXT"

def test_scanned_pdf_pages_processed_sequentially_in_order(client, stub, tmp_path):
    p = tmp_path / "s.pdf"; make_pdf(p, ["scanned"] * 3)
    stub.responder = lambda m, pl: f"call{stub.chat_calls}"
    job = run(client, upload(client, "s.pdf", p.read_bytes()), "document_ocr")
    assert job["pipeline"] == "B" and [x["text"] for x in client.get(f"/api/jobs/{job['id']}/result").json()["pages"]] == ["call1", "call2", "call3"]

def test_native_formats_need_no_ollama_at_all(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")      # nothing listens here
    d = tmp_path / "a.docx"; make_docx(d); p = tmp_path / "d.pdf"; make_pdf(p, ["digital", "digital"])
    cases = [("a.docx", d.read_bytes(), "docling", None), ("n.md", b"# Title\n\nbody\n", "markdown-it-py", None),
             ("n.txt", b"plain text", "text", None), ("d.pdf", p.read_bytes(), "pymupdf", 2)]
    for name, data, parser, pages in cases:
        job = run(client, upload(client, name, data))
        assert job["status"] == "completed" and job["pipeline"] == "A", (name, job)
        assert job["page_count"] == pages and pages_for(job["id"])[0][2] == parser
    doc = next(x for x in client.get("/api/documents").json() if x["name"] == "a.docx")
    assert doc["page_count"] is None                                       # no fixed pages: not invented

def test_blank_page_is_skipped_without_a_model_call(client, stub):
    job = run(client, upload(client, "blank.png", png_bytes(np.full((600, 800, 3), 250, np.uint8))))
    assert job["status"] == "completed" and stub.chats() == [] and pages_for(job["id"])[0][1] == "skipped_blank"

# ---------------- memory-conscious switching & escalation ----------------
def test_automatic_escalates_to_handwriting_model_with_unload_first_and_sticks(client, stub):
    from PIL import Image
    fr = [Image.fromarray(text_image()[:, :, ::-1]) for _ in range(2)]
    import io; buf = io.BytesIO(); fr[0].save(buf, "TIFF", save_all=True, append_images=fr[1:])
    client.put("/api/settings/profile/balanced")          # balanced keeps models resident after the job
    stub.responder = lambda m, p: "" if m == "glm-ocr:latest" else "QWEN HANDWRITING TEXT"
    job = run(client, upload(client, "hw.tiff", buf.getvalue()))
    assert job["status"] == "completed" and job["page_count"] == 2
    assert stub.sequence() == [("chat", "glm-ocr:latest"), ("unload", "glm-ocr:latest"), ("chat", "qwen3.5:9b"), ("chat", "qwen3.5:9b")]
    res = client.get(f"/api/jobs/{job['id']}/result").json()
    assert [p["text"] for p in res["pages"]] == ["QWEN HANDWRITING TEXT"] * 2 and res["pages"][0]["details"]["escalated_from"] == "glm-ocr:latest"
    assert sorted(res["models_used"]) == ["glm-ocr:latest", "qwen3.5:9b"]

def test_escalation_unavailable_keeps_primary_result_with_warning(client, stub):
    stub.installed.pop("qwen3.5:9b"); stub.responder = lambda m, p: ""
    job = run(client, upload(client, "x.png", png_bytes(text_image())))
    assert job["status"] == "completed" and any("handwriting model could not be used" in w for w in job["warnings"])

def test_insufficient_ram_fails_cleanly_with_suggestion(client, stub, monkeypatch):
    set_ram(monkeypatch, 1)
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "handwriting")
    assert job["status"] == "failed" and "Not enough free memory" in job["error"] and "GLM-OCR" in job["error"]
    assert stub.chats() == [] and stub.loaded == []

def test_ram_check_counts_memory_freed_by_unloading_the_other_model(client, stub, monkeypatch):
    stub.loaded.append("glm-ocr:latest")        # 2 GiB resident; only 5 GiB free; qwen needs ~7.6 GiB -> fits only after unload
    set_ram(monkeypatch, 6)
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "handwriting")
    assert job["status"] == "completed" and stub.sequence()[0] == ("unload", "glm-ocr:latest")

# ---------------- failure handling ----------------
def test_transient_failure_is_retried_once(client, stub):
    stub.chat_error = lambda m, n: (500, "llama runner process has terminated: exit status 2") if n == 1 else None
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "document_ocr")
    assert job["status"] == "completed" and stub.chat_calls == 2

def test_persistent_failure_marks_page_failed_with_memory_hint(client, stub):
    stub.chat_error = lambda m, n: (500, "llama runner process has terminated: exit status 2")
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "document_ocr")
    assert job["status"] == "failed" and stub.chat_calls == 2 and pages_for(job["id"])[0][4] == "failed"
    assert "running out of memory" in client.get(f"/api/jobs/{job['id']}/result").json()["pages"][0]["error"] if job["has_result"] else True

def test_partial_when_one_page_fails(client, stub, tmp_path):
    p = tmp_path / "s.pdf"; make_pdf(p, ["scanned", "scanned"])
    stub.chat_error = lambda m, n: (400, "bad image input") if n == 2 else None
    job = run(client, upload(client, "s.pdf", p.read_bytes()), "document_ocr")
    assert job["status"] == "partial" and job["pages_processed"] == 1 and "1 of 2" in job["error"]

def test_ollama_memory_error_is_fatal_and_not_retried(client, stub):
    stub.chat_error = lambda m, n: (500, "model requires more system memory (12.0 GiB) than is available (3.0 GiB)")
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "document_ocr")
    assert job["status"] == "failed" and "more system memory" in job["error"] and stub.chat_calls == 1

def test_model_without_vision_capability_is_rejected(client, stub):
    stub.capabilities["glm-ocr:latest"] = ["completion"]
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "document_ocr")
    assert job["status"] == "failed" and "vision" in job["error"] and stub.chats() == []

def test_truncated_output_is_flagged(client, stub):
    stub.done_reason = "length"
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "document_ocr")
    assert job["status"] == "completed" and any("cut off" in w for w in job["warnings"])

def test_inference_timeout_marks_page_failed(client, stub, monkeypatch):
    monkeypatch.setattr(config, "OCR_TIMEOUT_S", 1); stub.chat_delay = 2.5
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "document_ocr")
    assert job["status"] == "failed" and stub.chat_calls == 1

def test_cancel_running_job(client, stub):
    stub.chat_delay = 2.0
    doc = upload(client, "x.png", png_bytes(text_image()))
    jid = client.post("/api/jobs", json={"document_id": doc["id"], "mode": "document_ocr"}).json()["id"]
    end = time.time() + 20
    while time.time() < end and next(j for j in client.get("/api/jobs").json() if j["id"] == jid)["status"] != "running":
        time.sleep(0.05)
    assert client.post(f"/api/jobs/{jid}/cancel").status_code == 200
    wait_idle()
    assert next(j for j in client.get("/api/jobs").json() if j["id"] == jid)["status"] == "cancelled"

# ---------------- preflight / API ----------------
def test_job_creation_refused_with_instructions_when_model_missing(client, stub):
    stub.installed.pop("glm-ocr:latest")
    doc = upload(client, "x.png", png_bytes(text_image()))
    r = client.post("/api/jobs", json={"document_id": doc["id"]})
    assert r.status_code == 409 and "ollama pull glm-ocr:latest" in r.json()["detail"]

def test_job_creation_refused_when_ollama_down(client, monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    doc = upload(client, "x.png", png_bytes(text_image()))
    r = client.post("/api/jobs", json={"document_id": doc["id"]})
    assert r.status_code == 409 and "ollama serve" in r.json()["detail"]

def test_bad_job_requests(client, stub):
    assert client.post("/api/jobs", json={"document_id": "nope"}).status_code == 404
    doc = upload(client, "x.png", png_bytes(text_image()))
    assert client.post("/api/jobs", json={"document_id": doc["id"], "mode": "turbo"}).status_code == 400
    assert client.post("/api/jobs", json={"document_id": doc["id"]}, headers={"origin": "http://evil.example"}).status_code == 403

def test_corrupt_pdf_gives_clean_422(client, stub):
    doc = upload(client, "bad.pdf", b"%PDF-1.4 truncated nonsense")
    assert client.post("/api/jobs", json={"document_id": doc["id"]}).status_code == 422

def test_engine_status(client, stub):
    e = client.get("/api/engine").json()
    assert e["ready"] is True and e["missing"] == []
    stub.installed.pop("qwen3.5:9b")
    e = client.get("/api/engine").json()
    assert e["ready"] is False and e["missing"] == ["qwen3.5:9b"] and "Model Manager" in e["message"]

def test_delete_job_removes_outputs_and_page_rows(client, stub):
    job = run(client, upload(client, "x.png", png_bytes(text_image())), "document_ocr")
    d = config.OUTPUT_DIR / job["id"]; assert d.exists()
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 200
    assert not d.exists() and pages_for(job["id"]) == []

def test_error_classification():
    assert isinstance(oc.classify_error(404, "model 'x' not found"), oc.ModelNotInstalled)
    assert isinstance(oc.classify_error(500, "model requires more system memory (9 GiB) than is available (2 GiB)"), oc.InsufficientMemory)
    assert oc.classify_error(400, "bad").retryable is False
    e = oc.classify_error(500, "llama runner process has terminated: signal: killed")
    assert e.retryable is True and "memory" in str(e)

def test_low_resource_profile_unloads_model_after_job_balanced_keeps_it(client, stub):
    png = png_bytes(text_image())
    client.put("/api/settings/profile/low_resource")
    assert run(client, upload(client, "a.png", png), "document_ocr")["status"] == "completed"
    assert stub.loaded == [] and stub.sequence() == [("chat", "glm-ocr:latest"), ("unload", "glm-ocr:latest")]
    client.put("/api/settings/profile/balanced")
    stub.log.clear()
    assert run(client, upload(client, "b.png", png), "document_ocr")["status"] == "completed"
    assert stub.loaded == ["glm-ocr:latest"] and stub.sequence() == [("chat", "glm-ocr:latest")]

def test_profile_settings_reach_the_model_request(client, stub):
    client.put("/api/settings/profile/low_resource")
    run(client, upload(client, "a.png", png_bytes(text_image(size=(3000, 2000), lines=9))), "document_ocr")
    low = stub.chats()[-1]["options"]
    client.put("/api/settings/profile/balanced")
    run(client, upload(client, "b.png", png_bytes(text_image())), "document_ocr")
    bal = stub.chats()[-1]["options"]
    assert low["num_ctx"] == 6144 and bal["num_ctx"] == 8192 and low["num_predict"] < bal["num_predict"]
