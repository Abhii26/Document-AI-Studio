"""All configuration lives here. A local .env file is loaded first; real environment variables win over it.
Local-only: the Ollama URL and the frontend origin are validated as loopback."""
import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = Path(os.getenv("DAS_ENV_FILE", BASE_DIR / ".env"))
ENV_FILE_LOADED = load_dotenv(ENV_FILE, override=False)  # True only if the file existed and was read

# Never let a dependency reach the network or phone home at runtime.
for _k, _v in (("HF_HUB_OFFLINE", "1"), ("HF_HUB_DISABLE_TELEMETRY", "1"), ("DO_NOT_TRACK", "1"),
               ("DOCLING_ARTIFACTS_PATH", "")):
    if _v:
        os.environ.setdefault(_k, _v)

class ConfigError(RuntimeError):
    pass

def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip() or str(default)
    try:
        return int(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be an integer, got {raw!r} (check {ENV_FILE})") from e

def _float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip() or str(default)
    try:
        return float(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be a number, got {raw!r} (check {ENV_FILE})") from e

def _path(name: str, default: Path) -> Path:
    raw = os.getenv(name, "").strip()
    p = Path(raw).expanduser() if raw else default
    return p if p.is_absolute() else BASE_DIR / p   # relative paths in .env are relative to the project root

DATA_DIR = _path("DAS_DATA_DIR", BASE_DIR / "data")
UPLOAD_DIR = DATA_DIR / "uploads"
OUTPUT_DIR = DATA_DIR / "outputs"
DB_URL = f"sqlite:///{DATA_DIR / 'studio.db'}"

OLLAMA_URL = os.getenv("OLLAMA_URL", "").strip() or "http://127.0.0.1:11434"
MODELS = {
    "handwriting": os.getenv("MODEL_HANDWRITING", "").strip() or "qwen3.5:9b",
    "document_ocr": os.getenv("MODEL_DOCUMENT_OCR", "").strip() or "glm-ocr:latest",
}
MODEL_PURPOSE = {
    "handwriting": "Handwriting, prescriptions, visual document interpretation",
    "document_ocr": "Printed text, scanned pages, tables, complex layouts",
}
MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 50)
MODEL_MIN_FREE_GB = _float("MODEL_MIN_FREE_GB", 7)

# --- OCR engine tuning (Milestone 2) ---
OCR_TIMEOUT_S = _int("OCR_TIMEOUT_S", 900)       # per page; CPU inference of a 9B model can take minutes
OCR_MAX_RETRIES = _int("OCR_MAX_RETRIES", 1)     # retries for transient local inference failures only
OCR_KEEP_ALIVE = os.getenv("OCR_KEEP_ALIVE", "").strip() or "5m"
MIN_NATIVE_CHARS = _int("MIN_NATIVE_CHARS", 25)  # PDF page with fewer extractable characters is treated as scanned
MAX_PAGES = _int("MAX_PAGES", 200)
RAM_SAFETY_FACTOR = _float("RAM_SAFETY_FACTOR", 1.15)

BACKEND_PORT = 8000   # fixed: start.sh and the Vite proxy use the same ports
FRONTEND_PORT = 5173
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "").strip() or f"http://127.0.0.1:{FRONTEND_PORT}"
STRICT_ORIGIN = os.getenv("STRICT_ORIGIN", "0").strip() == "1"

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")

def assert_local(url: str) -> None:
    host = urlparse(url).hostname
    if host not in LOOPBACK_HOSTS:
        raise RuntimeError(f"Refusing non-local endpoint: {host}")

def _allowed_hosts() -> frozenset:
    hosts = {f"{h}:{p}" for h in ("127.0.0.1", "localhost", "[::1]") for p in (BACKEND_PORT, FRONTEND_PORT)}
    if os.getenv("DAS_TESTING") == "1":  # test hook only (TestClient sends Host: testserver)
        hosts |= {h.strip().lower() for h in os.getenv("DAS_EXTRA_ALLOWED_HOSTS", "").split(",") if h.strip()}
    return frozenset(hosts)

assert_local(OLLAMA_URL)
assert_local(FRONTEND_ORIGIN)
ALLOWED_HOSTS = _allowed_hosts()
ALLOWED_ORIGINS = frozenset({f"http://{h}" for h in ALLOWED_HOSTS} | {FRONTEND_ORIGIN.rstrip("/").lower()})
for d in (UPLOAD_DIR, OUTPUT_DIR):
    d.mkdir(parents=True, exist_ok=True)
