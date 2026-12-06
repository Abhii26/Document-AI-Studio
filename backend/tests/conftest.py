import os, sys, tempfile
from pathlib import Path
os.environ["DAS_DATA_DIR"] = tempfile.mkdtemp(prefix="das-test-")
os.environ["DAS_ENV_FILE"] = str(Path(__file__).parent / "no-such.env")   # tests never read a developer .env
os.environ["DAS_TESTING"] = "1"                  # enables the extra-host hook below (never used outside tests)
os.environ["DAS_EXTRA_ALLOWED_HOSTS"] = "testserver"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
