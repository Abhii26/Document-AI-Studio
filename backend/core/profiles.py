"""Processing profiles. Defaults are conservative starting points that have NOT been benchmarked on real models;
every value can be overridden with OCR_DPI / OCR_MAX_SIDE / OCR_NUM_CTX / OCR_NUM_PREDICT in .env."""
import os

PROFILES = {
    "low_resource": dict(dpi=150, max_side=1400, num_ctx=6144, num_predict=3072, unload_after_job=True),
    "balanced":     dict(dpi=200, max_side=1800, num_ctx=8192, num_predict=4096, unload_after_job=False),
    "performance":  dict(dpi=200, max_side=2200, num_ctx=8192, num_predict=4096, unload_after_job=False),
}

def get_profile(name: str) -> dict:
    p = dict(PROFILES.get(name) or PROFILES["low_resource"])
    p["name"] = name if name in PROFILES else "low_resource"
    for env, key in (("OCR_DPI", "dpi"), ("OCR_MAX_SIDE", "max_side"), ("OCR_NUM_CTX", "num_ctx"), ("OCR_NUM_PREDICT", "num_predict")):
        raw = os.getenv(env, "").strip()
        if raw:
            try:
                p[key] = int(raw)
            except ValueError:
                raise ValueError(f"{env} must be an integer, got {raw!r}")
    return p

def build_options(profile: dict, role: str) -> dict:
    """Per-model Ollama `options`. Deterministic decoding for OCR; Qwen3.5 ships with temperature 1 and
    presence_penalty 1.5 (penalises repeated tokens), which would corrupt verbatim transcription, so both are overridden."""
    import psutil
    o = {"temperature": 0, "num_ctx": profile["num_ctx"], "num_predict": profile["num_predict"]}
    cores = psutil.cpu_count(logical=False)
    if cores and profile["name"] != "performance":
        o["num_thread"] = cores          # avoid hyper-thread oversubscription on CPU inference
    if role == "handwriting":
        o["presence_penalty"] = 0.0
    return o
