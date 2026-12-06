import codecs, json, mimetypes, shutil, uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, UploadFile, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from core import config, hardware, job_manager, job_runner, security
from core import document_router as router
from parsers.errors import DocumentError
from pydantic import BaseModel
from core.storage import model_storage
from database.database import init_db, get_db, SessionLocal
from database.models import Document, Job, PageResult, PullRecord, Setting, utcnow
from models import ollama_client as oc

PROFILES = ("low_resource", "balanced", "performance")
ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif", ".bmp", ".pdf", ".docx", ".md", ".txt"}
MAGIC = {".jpg": [b"\xff\xd8"], ".jpeg": [b"\xff\xd8"], ".png": [b"\x89PNG"], ".pdf": [b"%PDF"],
         ".docx": [b"PK"], ".bmp": [b"BM"], ".tif": [b"II*\x00", b"MM\x00*"], ".tiff": [b"II*\x00", b"MM\x00*"]}

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as s:
        job_manager.mark_interrupted(s)
    job_runner.requeue_pending()
    yield

app = FastAPI(title="Document AI Studio", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=sorted(config.ALLOWED_ORIGINS),
                   allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def security_headers(request: Request, call_next):
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    return r

TEXT_HEAD_BYTES = 64 * 1024
SIGNATURE_BYTES = 16

@app.middleware("http")
async def host_and_origin_guard(request: Request, call_next):
    """Outermost guard: rejects DNS-rebinding (Host) and cross-site state changes (Origin/Referer)."""
    reason = security.check_request(request.method, request.headers, config.ALLOWED_HOSTS,
                                    config.ALLOWED_ORIGINS, config.STRICT_ORIGIN)
    if reason:
        return JSONResponse({"detail": reason}, status_code=403, headers={"X-Content-Type-Options": "nosniff"})
    return await call_next(request)

def valid_content(path: Path, ext: str) -> bool:
    """Reads only the bytes needed: a 16-byte signature, or the first 64 KB for text files."""
    with path.open("rb") as f:
        head = f.read(TEXT_HEAD_BYTES if ext in (".md", ".txt") else SIGNATURE_BYTES)
    if ext == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext in (".md", ".txt"):
        try:  # incremental decoder: a multibyte character cut at the 64 KB boundary is not an error
            codecs.getincrementaldecoder("utf-8")().decode(head, final=False); return True
        except UnicodeDecodeError:
            return False
    return any(head.startswith(m) for m in MAGIC[ext])

def get_setting(db: Session, key: str, default=None):
    s = db.get(Setting, key)
    return s.value if s else default

def doc_dict(d: Document) -> dict:
    return {"id": d.id, "name": d.original_name, "format": d.format, "size_bytes": d.size_bytes,
            "page_count": d.page_count, "uploaded_at": d.uploaded_at.isoformat()}

def job_dict(j: Job, name: str | None) -> dict:
    return {"id": j.id, "document_id": j.document_id, "document_name": name, "status": j.status, "mode": j.mode,
            "model": j.model, "error": j.error, "created_at": j.created_at.isoformat(), "duration_s": j.duration_s,
            "pages_processed": j.pages_processed, "page_count": j.page_count, "pipeline": j.pipeline,
            "has_result": bool(j.result_path), "warnings": (json.loads(j.meta).get("warnings", []) if j.meta else [])}

@app.get("/api/health")
def health():
    return {"ok": True, "ocr_engine": "integrated"}

@app.get("/api/hardware")
def hw(db: Session = Depends(get_db)):
    h = hardware.detect(config.DATA_DIR)
    rec = hardware.recommend_profile(h)
    loaded = oc.loaded()
    return {**h, "recommended_profile": rec, "selected_profile": get_setting(db, "profile", rec),
            "ollama": oc.status(), "loaded_models": loaded, "gpu_acceleration": hardware.acceleration_status(loaded)}

@app.get("/api/settings")
def settings(db: Session = Depends(get_db)):
    rec = hardware.recommend_profile(hardware.detect(config.DATA_DIR))
    return {"profile": get_setting(db, "profile", rec), "recommended_profile": rec,
            "max_upload_mb": config.MAX_UPLOAD_MB, "ollama_url": config.OLLAMA_URL,
            "data_dir": str(config.DATA_DIR), "allowed_extensions": sorted(ALLOWED)}

@app.put("/api/settings/profile/{name}")
def set_profile(name: str, db: Session = Depends(get_db)):
    if name not in PROFILES:
        raise HTTPException(400, "Unknown profile")
    db.merge(Setting(key="profile", value=name)); db.commit()
    return {"profile": name}

@app.get("/api/models")
def models():
    st = oc.status()
    cfg = [(r, n) for r, n in config.MODELS.items()]
    if not st["running"]:
        return {"ollama": st, "storage": model_storage(), "help": "Ollama is not reachable at " + config.OLLAMA_URL +
                ". Install it from https://ollama.com/download and run `ollama serve`.",
                "models": [{"role": r, "name": n, "purpose": config.MODEL_PURPOSE[r], "installed": None,
                            "size_bytes": None} for r, n in cfg]}
    inst = oc.installed()
    return {"ollama": st, "storage": model_storage(), "models": [{"role": r, "name": n, "purpose": config.MODEL_PURPOSE[r],
                                      "installed": n in inst, "size_bytes": inst.get(n)} for r, n in cfg]}

@app.post("/api/models/verify")
def verify():
    if not oc.status()["running"]:
        raise HTTPException(503, "Ollama is not running")
    out = []
    for role, name in config.MODELS.items():
        try:
            info = oc.show(name)
            out.append({"name": name, "verified": True,
                        "detail": "Registered locally (metadata check). Inference is verified in Milestone 2.",
                        "family": (info.get("details") or {}).get("family")})
        except Exception as e:
            out.append({"name": name, "verified": False, "detail": f"Not available locally: {type(e).__name__}"})
    return {"results": out}

@app.get("/api/models/pulls")
def pulls(db: Session = Depends(get_db)):
    rows = db.query(PullRecord).order_by(PullRecord.id.desc()).limit(20).all()
    return [{"model": r.model, "status": r.status, "error": r.error, "started_at": r.started_at.isoformat()} for r in rows]

@app.post("/api/models/pull")
def pull(name: str):
    if name not in config.MODELS.values():
        raise HTTPException(400, "Only configured models may be downloaded")
    if not oc.status()["running"]:
        raise HTTPException(503, "Ollama is not running. Start it with `ollama serve`.")
    store = model_storage()  # the volume where Ollama keeps weights, not the app's data directory
    if store["free_gb"] is not None and store["free_gb"] < config.MODEL_MIN_FREE_GB:
        raise HTTPException(507, f"Only {store['free_gb']} GB free on the model storage volume ({store['path']}); "
                                 f"about {config.MODEL_MIN_FREE_GB:g} GB is required. Free space or set MODEL_STORE_DIR.")
    def gen():
        with SessionLocal() as s:
            rec = PullRecord(model=name, status="running"); s.add(rec); s.commit()
            outcome, err = "success", None
            for ev in oc.pull_stream(name):
                if ev.get("status") == "error" or ev.get("error"):
                    outcome, err = "failed", str(ev.get("error"))[:500]
                yield f"data: {json.dumps(ev)}\n\n"
            rec.status, rec.error, rec.finished_at = outcome, err, utcnow()
            s.commit()
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"X-Storage-Check": "ok" if store["determined"] else "unverified"})

@app.post("/api/upload")
async def upload(file: UploadFile, db: Session = Depends(get_db)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(415, f"Unsupported file type '{ext}'")
    doc_id = uuid.uuid4().hex
    dest = config.UPLOAD_DIR / f"{doc_id}{ext}"  # server-generated name prevents path traversal
    size, limit = 0, config.MAX_UPLOAD_MB * 2**20
    with dest.open("wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > limit:
                f.close(); dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File exceeds {config.MAX_UPLOAD_MB} MB")
            f.write(chunk)
    if size == 0 or not valid_content(dest, ext):
        dest.unlink(missing_ok=True)
        raise HTTPException(422, "File content does not match its extension (or file is empty)")
    pages = 1 if ext in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp") else None
    doc = Document(id=doc_id, original_name=Path(file.filename).name[:200], stored_name=dest.name,
                   format=ext.lstrip("."), size_bytes=size, page_count=pages)
    db.add(doc); db.commit()
    return doc_dict(doc)

@app.get("/api/documents")
def documents(db: Session = Depends(get_db)):
    return [doc_dict(d) for d in db.query(Document).order_by(Document.uploaded_at.desc())]

@app.get("/api/documents/{doc_id}/file")
def document_file(doc_id: str, db: Session = Depends(get_db)):
    d = db.get(Document, doc_id)
    if not d or not (config.UPLOAD_DIR / d.stored_name).exists():
        raise HTTPException(404, "Document not found")
    return FileResponse(config.UPLOAD_DIR / d.stored_name,
                        media_type=mimetypes.guess_type(d.stored_name)[0] or "application/octet-stream")

def _purge_job(db: Session, job_id: str) -> None:
    db.query(PageResult).filter(PageResult.job_id == job_id).delete()
    shutil.rmtree(config.OUTPUT_DIR / job_id, ignore_errors=True)

def _delete_doc(db: Session, d: Document) -> None:
    for (jid,) in db.query(Job.id).filter(Job.document_id == d.id).all():
        _purge_job(db, jid)
    db.query(Job).filter(Job.document_id == d.id).delete()
    (config.UPLOAD_DIR / d.stored_name).unlink(missing_ok=True)
    db.delete(d)

@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str, db: Session = Depends(get_db)):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    _delete_doc(db, d); db.commit()
    return {"deleted": doc_id}

@app.delete("/api/data")
def delete_all(db: Session = Depends(get_db)):
    """Deletes uploaded documents, jobs and pull history. Model weights (Ollama storage) are never touched."""
    n = 0
    for d in db.query(Document).all():
        _delete_doc(db, d); n += 1
    db.query(Job).delete(); db.query(PageResult).delete(); db.query(PullRecord).delete(); db.commit()
    shutil.rmtree(config.OUTPUT_DIR, ignore_errors=True); config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return {"documents_deleted": n}

@app.get("/api/jobs")
def jobs(db: Session = Depends(get_db)):
    rows = db.query(Job, Document.original_name).outerjoin(Document, Job.document_id == Document.id) \
             .order_by(Job.created_at.desc()).all()
    return [job_dict(j, n) for j, n in rows]

@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str, db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    if j.status in ("queued", "running"):
        raise HTTPException(409, "Cancel the job before deleting it")
    _purge_job(db, job_id); db.delete(j); db.commit()
    return {"deleted": job_id}

@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    done = db.query(Job).filter(Job.status == "completed")
    avg = db.query(func.avg(Job.duration_s)).filter(Job.status == "completed").scalar()
    return {"documents": db.query(Document).count(), "jobs_total": db.query(Job).count(),
            "jobs_completed": done.count(), "pages_processed": sum(j.pages_processed for j in done),
            "avg_duration_s": avg, "ocr_engine": "integrated"}


# ---------------------------------------------------------------- OCR engine (Milestone 2)
class JobCreate(BaseModel):
    document_id: str
    mode: str = "automatic"      # automatic | handwriting | document_ocr
    language: str = "auto"

@app.get("/api/engine")
def engine_status():
    st = oc.status()
    models_ = []
    if st["running"]:
        inst = oc.installed()
        models_ = [{"role": r, "name": n, "installed": oc.find_installed(n, inst) is not None} for r, n in config.MODELS.items()]
    missing = [m["name"] for m in models_ if not m["installed"]]
    ready = st["running"] and not missing
    msg = None if ready else ("Ollama is not running. Start it with `ollama serve`." if not st["running"]
                              else "Missing models: " + ", ".join(missing) + ". Install them from the Model Manager.")
    return {"ollama": st, "models": models_, "ready": ready, "missing": missing, "message": msg,
            "native_formats_need_no_models": True}

@app.post("/api/jobs")
def create_job(body: JobCreate, db: Session = Depends(get_db)):
    if body.mode not in ("automatic", "handwriting", "document_ocr"):
        raise HTTPException(400, "mode must be automatic, handwriting or document_ocr")
    doc = db.get(Document, body.document_id)
    if not doc or not (config.UPLOAD_DIR / doc.stored_name).exists():
        raise HTTPException(404, "Document not found")
    try:
        plan = router.plan_document(config.UPLOAD_DIR / doc.stored_name, "." + doc.format)
    except DocumentError as e:
        raise HTTPException(422, str(e))
    if plan.needs_ocr:   # fail fast with instructions instead of queueing a job that cannot run
        role = router.models_for(body.mode)["required"]
        name = config.MODELS[role]
        if not oc.status()["running"]:
            raise HTTPException(409, "Ollama is not running. Start it with `ollama serve`, then try again.")
        if oc.find_installed(name, oc.installed()) is None:
            raise HTTPException(409, f"Model '{name}' is required for this document but is not installed. "
                                     f"Install it with `ollama pull {name}` or from the Model Manager page.")
    job = job_manager.create_job(db, doc.id, mode=body.mode, language=body.language)
    job_runner.submit(job.id)
    return job_dict(job, doc.original_name)

@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str, db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    try:
        job_runner.cancel(job_id)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"cancelled": job_id}

@app.get("/api/jobs/{job_id}/result")
def job_result(job_id: str, db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    path = (config.OUTPUT_DIR / (j.result_path or "")).resolve()
    if not j.result_path or config.OUTPUT_DIR.resolve() not in path.parents or not path.exists():
        raise HTTPException(404, "No result available for this job")
    return json.loads(path.read_text(encoding="utf-8"))
