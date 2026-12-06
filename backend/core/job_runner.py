"""Single-worker background runner: jobs execute one at a time so only one model is ever resident."""
import logging, threading
from concurrent.futures import ThreadPoolExecutor
from core import job_manager, processor
from database.database import SessionLocal
from database.models import Job, utcnow

log = logging.getLogger("das.runner")
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr")
_cancel: dict = {}

def _run(job_id: str) -> None:
    try:
        processor.run_job(job_id, _cancel[job_id])
    except Exception as e:
        log.error("runner error for job %s: %s", job_id, type(e).__name__)
        with SessionLocal() as db:
            j = db.get(Job, job_id)
            if j and j.status in ("queued", "running"):
                j.status, j.error, j.finished_at = "failed", f"Internal error ({type(e).__name__})", utcnow()
                db.commit()
    finally:
        _cancel.pop(job_id, None)

def submit(job_id: str) -> None:
    _cancel[job_id] = threading.Event()
    _executor.submit(_run, job_id)

def cancel(job_id: str) -> None:
    ev = _cancel.get(job_id)
    if ev:
        ev.set()
    with SessionLocal() as db:
        job_manager.cancel_job(db, job_id)

def requeue_pending() -> int:
    """Jobs still 'queued' after a restart never ran; submit them again."""
    with SessionLocal() as db:
        ids = [j.id for j in db.query(Job).filter(Job.status == "queued").order_by(Job.created_at)]
    for i in ids:
        submit(i)
    return len(ids)
