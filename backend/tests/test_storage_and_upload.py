import pathlib, pytest
from fastapi.testclient import TestClient
from core import storage
import main

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32

@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        c.delete("/api/data")
        yield c

def test_storage_explicit_override_walks_to_existing_parent(tmp_path):
    s = storage.model_storage(env={"MODEL_STORE_DIR": str(tmp_path / "not" / "yet")}, home=tmp_path)
    assert s["determined"] and s["source"] == "MODEL_STORE_DIR" and s["free_gb"] > 0

def test_storage_detects_user_default(tmp_path):
    (tmp_path / ".ollama" / "models").mkdir(parents=True)
    s = storage.model_storage(env={}, home=tmp_path, service_default=tmp_path / "none")
    assert s["determined"] and s["source"] == "ollama-user-default" and s["path"].endswith(".ollama/models")

def test_storage_undetermined_is_reported_not_guessed(tmp_path):
    s = storage.model_storage(env={}, home=tmp_path, service_default=tmp_path / "none")
    assert s == {"path": None, "free_gb": None, "source": None, "determined": False, "note": s["note"]}

def test_pull_blocked_by_model_volume_space_not_data_dir(client, monkeypatch):
    monkeypatch.setattr(main.oc, "status", lambda: {"running": True, "version": "x"})
    monkeypatch.setattr(main, "model_storage", lambda: {"path": "/models", "free_gb": 1.0, "determined": True})
    r = client.post("/api/models/pull", params={"name": "qwen3.5:9b"})
    assert r.status_code == 507 and "/models" in r.json()["detail"]

def test_pull_proceeds_flagged_when_storage_undetermined(client, monkeypatch):
    monkeypatch.setattr(main.oc, "status", lambda: {"running": True, "version": "x"})
    monkeypatch.setattr(main, "model_storage", lambda: {"path": None, "free_gb": None, "determined": False})
    monkeypatch.setattr(main.oc, "pull_stream", lambda n: iter([{"status": "success"}]))
    r = client.post("/api/models/pull", params={"name": "qwen3.5:9b"})
    assert r.status_code == 200 and r.headers["x-storage-check"] == "unverified"
    assert client.get("/api/models/pulls").json()[0]["status"] == "success"

def test_models_endpoint_includes_storage(client, monkeypatch):
    monkeypatch.setattr(main.oc, "status", lambda: {"running": False, "error": "x"})
    assert "determined" in client.get("/api/models").json()["storage"]

def test_validation_never_reads_whole_file(client, monkeypatch):
    def boom(*a, **k): raise AssertionError("read_bytes() loads the whole file")
    monkeypatch.setattr(pathlib.Path, "read_bytes", boom)
    assert client.post("/api/upload", files={"file": ("a.png", PNG)}).status_code == 200

def test_validation_reads_only_header_bytes(tmp_path, monkeypatch):
    p = tmp_path / "big.pdf"; p.write_bytes(b"%PDF-1.7" + b"x" * 5_000_000)
    reads = []
    real_open = pathlib.Path.open
    class Spy:
        def __init__(self, f): self.f = f
        def __enter__(self): return self
        def __exit__(self, *a): self.f.close()
        def read(self, n=-1): reads.append(n); return self.f.read(n)
    monkeypatch.setattr(pathlib.Path, "open", lambda self, *a, **k: Spy(real_open(self, *a, **k)))
    assert main.valid_content(p, ".pdf") is True
    assert reads == [main.SIGNATURE_BYTES]

def test_text_multibyte_char_split_at_boundary_is_accepted(tmp_path):
    p = tmp_path / "t.txt"; p.write_bytes(("a" + "é" * 40000).encode())   # 64 KB cut lands inside an é
    assert main.valid_content(p, ".txt") is True
    bad = tmp_path / "b.txt"; bad.write_bytes(b"ok\xff\xfe")
    assert main.valid_content(bad, ".txt") is False
