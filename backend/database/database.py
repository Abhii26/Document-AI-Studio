from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from core.config import DB_URL

engine = create_engine(DB_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
SCHEMA_VERSION = "2"

@event.listens_for(engine, "connect")
def _pragmas(conn, _):
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")   # API threads and the OCR worker thread both use the database
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.close()

JOB_V2_COLUMNS = {"page_count": "INTEGER", "pipeline": "VARCHAR(16)", "result_path": "VARCHAR(255)", "meta": "TEXT"}

def _migrate() -> None:
    """v1 -> v2: add columns to an existing `jobs` table without losing rows (create_all never alters tables)."""
    insp = inspect(engine)
    if "jobs" not in insp.get_table_names():
        return
    have = {c["name"] for c in insp.get_columns("jobs")}
    with engine.begin() as c:
        for col, typ in JOB_V2_COLUMNS.items():
            if col not in have:
                c.execute(text(f"ALTER TABLE jobs ADD COLUMN {col} {typ}"))

def init_db() -> None:
    from database.models import Base, Setting
    _migrate()
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        s.merge(Setting(key="schema_version", value=SCHEMA_VERSION))
        s.commit()

def get_db():
    with SessionLocal() as s:
        yield s
