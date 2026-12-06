"""Memory-conscious model management: at most one OCR model resident at a time. Before activating a model this
verifies it is installed and vision-capable, checks RAM against its size (counting memory that unloading the other
model will free), then unloads the other model and waits until Ollama confirms it is gone."""
import psutil
from core import config, hardware
from models import ollama_client as oc

def _gpu_can_hold(need_bytes: float) -> bool:
    return any(g["kind"] == "discrete" and (g.get("memory_mb") or 0) * 2**20 >= need_bytes for g in hardware.detect_gpus())

def ensure_ready(role: str, name: str, profile: dict) -> dict:
    inst = oc.installed()                                    # raises OllamaUnavailable
    key = oc.find_installed(name, inst)
    if not key:
        raise oc.ModelNotInstalled(f"Model '{name}' is not installed. Install it with `ollama pull {name}` or from the Model Manager page.")
    caps = oc.show(key).get("capabilities")
    if caps is not None and "vision" not in caps:
        raise oc.ModelIncompatible(f"Model '{key}' does not report image (vision) capability, so it cannot read documents.")
    resident = {m["name"]: m for m in oc.loaded()}
    configured = {oc.find_installed(n, inst) or n for n in config.MODELS.values()}
    others = [n for n in resident if n != key and n in configured]
    if key not in resident:                                   # a model that is already loaded needs no new memory
        need = inst[key] * config.RAM_SAFETY_FACTOR
        freeable = sum(resident[n]["size"] for n in others)
        avail = psutil.virtual_memory().available + freeable
        if need > avail and not _gpu_can_hold(need):
            sug = ("Switch to the Low Resource profile and close other applications, or free RAM." if profile["name"] != "low_resource"
                   else "Close other applications or use a machine with more RAM.")
            if role == "handwriting":
                sug += " Document OCR mode uses the much smaller GLM-OCR model."
            raise oc.InsufficientMemory(
                f"Not enough free memory to load '{key}': about {need / 2**30:.1f} GB needed, {avail / 2**30:.1f} GB available. {sug}",
                need / 2**30, avail / 2**30)
    for n in others:                                          # free the other model first (sequential model use)
        oc.unload(n)
    if others and not oc.wait_unloaded(others):
        raise oc.InferenceFailed(f"Could not unload {', '.join(others)} to free memory", retryable=False)
    return {"model": key, "size_bytes": inst[key], "unloaded": others}

def release(names) -> None:
    """Unload only models that are actually resident (used after a job under the Low Resource profile)."""
    inst, resident = oc.installed(), {m["name"] for m in oc.loaded()}
    for n in names:
        key = oc.find_installed(n, inst) or n
        if key in resident:
            oc.unload(key)
