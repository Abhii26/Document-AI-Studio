"""Locate the volume that holds Ollama's model weights and report its free space.
Ollama's API does not expose its model directory, so the location is resolved from configuration and
well-known defaults. If it cannot be determined, that is reported as such instead of guessing."""
import os, shutil
from pathlib import Path
from typing import Mapping, Optional

SERVICE_DEFAULT = Path("/usr/share/ollama/.ollama/models")  # Linux systemd-service install

def _free_gb(p: Path) -> float:
    while not p.exists() and p != p.parent:
        p = p.parent
    return round(shutil.disk_usage(p).free / 2**30, 1)

def model_storage(env: Optional[Mapping[str, str]] = None, home: Optional[Path] = None,
                  service_default: Path = SERVICE_DEFAULT) -> dict:
    env = os.environ if env is None else env
    home = home or Path.home()
    # 1) Explicit configuration wins. MODEL_STORE_DIR is this app's override; OLLAMA_MODELS is Ollama's own variable
    #    (valid only if the daemon runs with the same value).
    for var in ("MODEL_STORE_DIR", "OLLAMA_MODELS"):
        if env.get(var):
            p = Path(env[var]).expanduser()
            return {"path": str(p), "free_gb": _free_gb(p), "source": var, "determined": True,
                    "note": None if var == "MODEL_STORE_DIR" else "Assumes the Ollama daemon uses the same OLLAMA_MODELS value."}
    # 2) Well-known default locations that actually exist.
    found = [(p, s) for p, s in ((service_default, "ollama-linux-service-default"),
                                 (home / ".ollama" / "models", "ollama-user-default")) if p.exists()]
    if not found:
        return {"path": None, "free_gb": None, "source": None, "determined": False,
                "note": "Model directory not found. Set MODEL_STORE_DIR to the volume Ollama stores models on."}
    best = min(found, key=lambda ps: _free_gb(ps[0]))  # if several exist, be conservative: lowest free space
    return {"path": str(best[0]), "free_gb": _free_gb(best[0]),
            "source": best[1] if len(found) == 1 else f"lowest free space of {len(found)} candidate directories",
            "determined": True,
            "note": None if len(found) == 1 else "Several Ollama model directories exist; the one with least free space is reported."}
