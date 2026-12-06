"""Persistent job records. Milestone 1: records + state transitions only; no worker executes jobs yet."""
import uuid
from sqlalchemy.orm import Session
from database.models import Job, utcnow

TERMINAL = {"completed", "partial", "failed", "cancelled"}

def create_job(db: Session, document_id: str, mode="automatic", language="auto", model=None) -> Job:
    job = Job(id=uuid.uuid4().hex, document_id=document_id, mode=mode, language=language, model=model)
    db.add(job); db.commit()
    return job

def cancel_job(db: Session, job_id: str) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise KeyError(job_id)
    if job.status in TERMINAL:
        raise ValueError(f"Job already {job.status}")
    job.status, job.finished_at = "cancelled", utcnow()
    db.commit()
    return job

def mark_interrupted(db: Session) -> int:
    """On startup, jobs left 'running' by a previous process cannot be resumed; mark them failed honestly."""
    n = 0
    for j in db.query(Job).filter(Job.status == "running"):
        j.status, j.error, j.finished_at, n = "failed", "Interrupted by application restart", utcnow(), n + 1
    db.commit()
    return n
