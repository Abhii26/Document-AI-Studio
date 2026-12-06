import os, subprocess, sys, sqlite3, textwrap
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

def run_config(env_file: Path, extra_env=None, expr="print(config.MAX_UPLOAD_MB, config.OLLAMA_URL, config.DATA_DIR, config.ENV_FILE_LOADED)"):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MAX_UPLOAD", "OLLAMA_URL", "DAS_DATA", "MODEL_", "OCR_"))}
    env.update({"DAS_ENV_FILE": str(env_file), "PYTHONPATH": str(BACKEND), **(extra_env or {})})
    return subprocess.run([sys.executable, "-c", f"from core import config; {expr}"], capture_output=True, text=True, env=env, cwd=BACKEND)

def test_env_file_is_loaded(tmp_path):
    f = tmp_path / ".env"
    f.write_text("MAX_UPLOAD_MB=7\nOLLAMA_URL=http://localhost:11434\nDAS_DATA_DIR=relative/data\n")
    r = run_config(f)
    assert r.returncode == 0, r.stderr
    mb, url, data, loaded = r.stdout.split()
    assert mb == "7" and url == "http://localhost:11434" and loaded == "True"
    assert data.endswith("relative/data") and Path(data).is_absolute()      # relative -> project root

def test_real_environment_overrides_env_file(tmp_path):
    f = tmp_path / ".env"; f.write_text("MAX_UPLOAD_MB=7\n")
    assert run_config(f, {"MAX_UPLOAD_MB": "9"}).stdout.split()[0] == "9"

def test_missing_env_file_uses_defaults(tmp_path):
    r = run_config(tmp_path / "nope.env")
    assert r.stdout.split()[0] == "50" and r.stdout.split()[-1] == "False"

def test_bad_value_gives_clear_error(tmp_path):
    f = tmp_path / ".env"; f.write_text("MAX_UPLOAD_MB=lots\n")
    r = run_config(f)
    assert r.returncode != 0 and "MAX_UPLOAD_MB must be an integer" in r.stderr

def test_remote_ollama_in_env_file_is_rejected(tmp_path):
    f = tmp_path / ".env"; f.write_text("OLLAMA_URL=https://api.example.com\n")
    r = run_config(f)
    assert r.returncode != 0 and "Refusing non-local endpoint" in r.stderr

def test_telemetry_and_offline_flags_set(tmp_path):
    r = run_config(tmp_path / "x.env", expr="import os; print(os.environ['HF_HUB_OFFLINE'], os.environ['DO_NOT_TRACK'])")
    assert r.stdout.split() == ["1", "1"]

def test_v1_database_migrates_without_losing_rows(tmp_path):
    db = tmp_path / "studio.db"
    c = sqlite3.connect(db)
    c.executescript("""
      CREATE TABLE documents (id VARCHAR(32) PRIMARY KEY, original_name VARCHAR(255), stored_name VARCHAR(64), format VARCHAR(10),
        size_bytes INTEGER, page_count INTEGER, uploaded_at DATETIME);
      CREATE TABLE jobs (id VARCHAR(32) PRIMARY KEY, document_id VARCHAR(32), status VARCHAR(16), mode VARCHAR(16), language VARCHAR(16),
        model VARCHAR(64), error TEXT, created_at DATETIME, started_at DATETIME, finished_at DATETIME, duration_s FLOAT, pages_processed INTEGER);
      CREATE TABLE settings (key VARCHAR(64) PRIMARY KEY, value VARCHAR(255));
      INSERT INTO settings VALUES ('schema_version','1');
      INSERT INTO jobs (id, document_id, status, mode, language, pages_processed) VALUES ('j1','d1','cancelled','automatic','auto',0);
    """); c.commit(); c.close()
    code = textwrap.dedent("""
        from database.database import init_db, engine
        from sqlalchemy import inspect, text
        init_db()
        cols = {c['name'] for c in inspect(engine).get_columns('jobs')}
        with engine.connect() as c:
            print(sorted(cols & {'page_count','pipeline','result_path','meta'}), c.execute(text("select id,status from jobs")).all(),
                  c.execute(text("select value from settings where key='schema_version'")).scalar(),
                  'page_results' in inspect(engine).get_table_names())
    """)
    env = {**os.environ, "DAS_DATA_DIR": str(tmp_path), "PYTHONPATH": str(BACKEND), "DAS_ENV_FILE": str(tmp_path / "none")}
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=BACKEND)
    assert r.returncode == 0, r.stderr
    assert "['meta', 'page_count', 'pipeline', 'result_path']" in r.stdout and "('j1', 'cancelled')" in r.stdout
    assert "2 True" in r.stdout

def test_env_example_parses_cleanly(tmp_path):
    ex = BACKEND.parent / ".env.example"
    r = run_config(ex, expr="print(config.MAX_UPLOAD_MB, config.OCR_TIMEOUT_S, config.MIN_NATIVE_CHARS, config.RAM_SAFETY_FACTOR, config.ENV_FILE_LOADED)")
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["50", "900", "25", "1.15", "True"]
