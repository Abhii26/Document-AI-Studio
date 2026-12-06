"""Sequential, page-by-page document processing. One page is in memory at a time; one model is resident at a time.
Original uploads are only ever read. Extracted text is written to data/outputs/<job_id>/, never to the database or logs."""
import gc, json, logging, time
from dataclasses import dataclass, field
from pathlib import Path
from core import config, hardware, preprocessing as pp, profiles
from core import document_router as router, model_runtime as rt
from database.database import SessionLocal
from database.models import Document, Job, PageResult, Setting, utcnow
from models import ollama_client as oc, glm_ocr, qwen_ocr
from parsers import docx_parser, image_parser, pdf_parser, text_parser
from parsers.errors import DocumentError

log = logging.getLogger("das.processor")
ADAPTERS = {"document_ocr": glm_ocr, "handwriting": qwen_ocr}
ESCALATE_MAX_CHARS = 15      # automatic mode: a page whose OCR result is shorter than this ...
ESCALATE_MIN_INK = 0.01      # ... although the page clearly contains marks, is retried with the handwriting model
FATAL = (oc.ModelNotInstalled, oc.InsufficientMemory, oc.OllamaUnavailable, oc.ModelIncompatible)

@dataclass
class State:
    mode: str
    language: str
    profile: dict
    pages: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    models_used: set = field(default_factory=set)
    active_role: str = ""
    sticky_handwriting: bool = False
    escalations: int = 0

def _infer(st: State, role: str, png: bytes, cancel):
    name = config.MODELS[role]
    if st.active_role != role:
        rt.ensure_ready(role, name, st.profile)
        st.active_role = role
    st.models_used.add(name)
    attempt = 0
    while True:
        try:
            return ADAPTERS[role].recognize(name, png, options=profiles.build_options(st.profile, role),
                                            keep_alive=config.OCR_KEEP_ALIVE, cancel=cancel, language=st.language)
        except (oc.InferenceFailed, oc.OllamaUnavailable) as e:
            if getattr(e, "retryable", True) and attempt < config.OCR_MAX_RETRIES:
                attempt += 1; time.sleep(min(2 * attempt, 5)); continue
            st.active_role = ""      # force a fresh readiness check on the next page
            raise

def _record(db, job, st, page_no, *, method, parser, model=None, status="ok", text="", dur=None, details=None, error=None, counts=True):
    db.add(PageResult(job_id=job.id, page_no=page_no, method=method, parser=parser, model=model, status=status,
                      chars=len(text), duration_s=dur, details=json.dumps(details or {}), error=error))
    if counts and status != "failed":
        job.pages_processed += 1
    db.commit()
    out = config.OUTPUT_DIR / job.id / "pages"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{page_no:04d}.txt").write_text(text, encoding="utf-8")
    st.pages.append({"page_no": page_no, "method": method, "parser": parser, "model": model, "status": status,
                     "chars": len(text), "duration_s": dur, "text": text, "details": details or {}, "error": error})

def _ocr_page(db, job, st, page_no, bgr, cancel):
    t0 = time.monotonic()
    png, rep = pp.prepare(bgr, max_side=st.profile["max_side"])
    if rep["blank"]:
        return _record(db, job, st, page_no, method="skipped_blank", parser="opencv", status="skipped", dur=time.monotonic() - t0,
                       details={"preprocess": rep, "warnings": rep["warnings"]})
    warnings = list(rep["warnings"])
    role = "handwriting" if st.mode == "handwriting" or (st.mode == "automatic" and st.sticky_handwriting) else "document_ocr"
    details = {"preprocess": rep, "warnings": warnings}
    try:
        res = _infer(st, role, png, cancel)
    except (oc.InferenceFailed, oc.InferenceTimeout) as e:
        return _record(db, job, st, page_no, method="failed", parser="ollama", model=config.MODELS[role], status="failed",
                       dur=time.monotonic() - t0, details=details, error=str(e))
    text, used = res.text, res
    if (st.mode == "automatic" and role == "document_ocr" and len(text.strip()) < ESCALATE_MAX_CHARS
            and rep["before"]["ink_ratio"] > ESCALATE_MIN_INK):
        try:   # little text recognised although the page has marks: try the handwriting model
            alt = _infer(st, "handwriting", png, cancel)
            if len(alt.text.strip()) > len(text.strip()):
                text, used, st.sticky_handwriting = alt.text, alt, True
                details["escalated_from"] = config.MODELS["document_ocr"]; st.escalations += 1
            else:
                st.active_role = ""     # whichever model is resident, re-verify before the next page
        except (oc.ModelNotInstalled, oc.InsufficientMemory, oc.ModelIncompatible) as e:
            warnings.append(f"Page may contain handwriting but the handwriting model could not be used: {e}")
        except (oc.InferenceFailed, oc.InferenceTimeout) as e:
            warnings.append(f"Handwriting model retry failed: {e}")
    if used.truncated:
        warnings.append(f"output was cut off at the token limit ({st.profile['num_predict']}); text may be incomplete")
    if not text.strip():
        warnings.append("no text recognised on this page")
    _record(db, job, st, page_no, method="ocr", parser="ollama", model=used.model, text=text,
            dur=time.monotonic() - t0, details=details)

def _native_page(db, job, st, page_no, text, parser, t0, extra=None, counts=True):
    d = {"warnings": (extra or {}).get("warnings", []), **{k: v for k, v in (extra or {}).items() if k != "warnings"}}
    _record(db, job, st, page_no, method="native_text", parser=parser, text=text, dur=time.monotonic() - t0, details=d, counts=counts)

def _check_cancel(db, job, cancel):
    db.refresh(job)
    if job.status == "cancelled" or cancel.is_set():
        raise oc.Cancelled("Job cancelled")

def _process(db, job, doc, st, cancel):
    path, ext = config.UPLOAD_DIR / doc.stored_name, "." + doc.format
    plan = router.plan_document(path, ext)
    job.pipeline, job.page_count = plan.pipeline, plan.page_count
    if plan.page_count is not None:
        doc.page_count = plan.page_count          # accurate page count recorded on the document
    db.commit()
    if plan.kind in ("docx", "markdown", "text"):
        t0 = time.monotonic()
        r = docx_parser.parse_docx(path) if plan.kind == "docx" else text_parser.parse_text_file(path, ext)
        extra = {k: v for k, v in r.items() if k not in ("text", "parser")}
        _native_page(db, job, st, 1, r["text"], r["parser"], t0, extra, counts=False)
        st.warnings += r.get("warnings", [])
    elif plan.kind == "pdf":
        pdf = pdf_parser.open_pdf(path)
        try:
            for pp_ in plan.pages:
                _check_cancel(db, job, cancel)
                t0 = time.monotonic()
                page = pdf[pp_.page_no - 1]
                if pp_.route == "native":
                    _native_page(db, job, st, pp_.page_no, pdf_parser.native_text(page), "pymupdf", t0, {"reason": pp_.reason})
                else:
                    _ocr_page(db, job, st, pp_.page_no, pdf_parser.render_page(page, st.profile["dpi"]), cancel)
                del page; gc.collect()
        finally:
            pdf.close()
    else:
        for no, frame in enumerate(image_parser.iter_frames(path), start=1):
            _check_cancel(db, job, cancel)
            _ocr_page(db, job, st, no, frame, cancel)
            del frame; gc.collect()

def _finalize(db, job, doc, st, status, error, t0):
    db.refresh(job)
    if job.status != "cancelled":
        job.status = status
    job.error = error or job.error
    job.finished_at, job.duration_s = utcnow(), round(time.monotonic() - t0, 3)
    job.model = ", ".join(sorted(st.models_used)) or None
    job.meta = json.dumps({"warnings": st.warnings + [w for p in st.pages for w in p["details"].get("warnings", [])],
                           "models_used": sorted(st.models_used), "profile": st.profile["name"], "escalations": st.escalations,
                           "mode": st.mode})
    if st.pages:
        d = config.OUTPUT_DIR / job.id
        d.mkdir(parents=True, exist_ok=True)
        (d / "result.txt").write_text("\n\n".join(p["text"] for p in st.pages), encoding="utf-8")
        (d / "result.json").write_text(json.dumps(
            {"job_id": job.id, "document": {"name": doc.original_name, "format": doc.format}, "pipeline": job.pipeline,
             "page_count": job.page_count, "status": job.status, "profile": st.profile["name"], "mode": st.mode,
             "models_used": sorted(st.models_used), "pages": st.pages}, ensure_ascii=False), encoding="utf-8")
        job.result_path = f"{job.id}/result.json"
    db.commit()

def run_job(job_id: str, cancel) -> None:
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None or job.status != "queued":
            return
        doc = db.get(Document, job.document_id)
        job.status, job.started_at = "running", utcnow()
        db.commit()
        t0 = time.monotonic()
        st = State(job.mode, job.language, profiles.get_profile("low_resource"))
        status, error = "completed", None
        try:
            sel = db.get(Setting, "profile")   # resolved inside the try: any failure ends the job cleanly instead of leaving it 'running'
            st.profile = profiles.get_profile(sel.value if sel else hardware.recommend_profile(hardware.detect(config.DATA_DIR)))
            if doc is None:
                raise DocumentError("The document record no longer exists")
            _process(db, job, doc, st, cancel)
            failed = sum(1 for p in st.pages if p["status"] == "failed")
            if failed:
                status = "failed" if failed == len(st.pages) else "partial"
                error = f"{failed} of {len(st.pages)} page(s) could not be recognised; see page details"
        except oc.Cancelled:
            status = "cancelled"
        except DocumentError as e:
            status, error = "failed", str(e)
        except FATAL as e:
            status, error = "failed", str(e)
        except Exception as e:   # never log document content; type and job id only
            log.error("job %s failed unexpectedly: %s", job_id, type(e).__name__)
            status, error = "failed", f"Internal error ({type(e).__name__}); see backend log"
        finally:
            try:
                _finalize(db, job, doc, st, status, error, t0)
            finally:
                if st.profile["unload_after_job"] and st.models_used:
                    try:
                        rt.release(st.models_used)
                    except Exception:
                        pass
                gc.collect()
