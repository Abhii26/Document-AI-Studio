"""Client for the LOCAL Ollama API (loopback only, enforced in core.config). No fallback of any kind.
Errors are mapped to specific exception types so callers can react correctly (retry, abort, explain)."""
import json, re, threading, time
from typing import Optional
import httpx
from core import config

class OllamaError(Exception):
    pass
class OllamaUnavailable(OllamaError):
    pass
class ModelNotInstalled(OllamaError):
    pass
class ModelIncompatible(OllamaError):
    pass
class InsufficientMemory(OllamaError):
    def __init__(self, msg, required_gb=None, available_gb=None):
        super().__init__(msg); self.required_gb, self.available_gb = required_gb, available_gb
class InferenceTimeout(OllamaError):
    pass
class InferenceFailed(OllamaError):
    def __init__(self, msg, retryable=False):
        super().__init__(msg); self.retryable = retryable
class Cancelled(OllamaError):
    pass

_MEM = re.compile(r"more system memory|out of memory|insufficient memory|unable to allocate|failed to allocate|cudamalloc|memory layout cannot be allocated", re.I)
_CRASH = re.compile(r"runner process has terminated|exit status|signal: killed|connection reset|EOF", re.I)

def _err_text(body: str) -> str:
    try:
        return str(json.loads(body).get("error", body))
    except Exception:
        return body.strip()[:300]

def classify_error(status: Optional[int], message: str) -> OllamaError:
    if status == 404 or re.search(r"model .*not found", message, re.I):
        return ModelNotInstalled(message)
    if _MEM.search(message):
        return InsufficientMemory(message)
    if status == 400:
        return InferenceFailed(message, retryable=False)
    hint = " (the model runner stopped; this is often caused by running out of memory)" if _CRASH.search(message) else ""
    return InferenceFailed(message + hint, retryable=True)

def _c(timeout=10.0):
    return httpx.Client(base_url=config.OLLAMA_URL, timeout=timeout)

def status() -> dict:
    try:
        with _c(3.0) as c:
            return {"running": True, "version": c.get("/api/version").json().get("version")}
    except Exception as e:
        return {"running": False, "error": type(e).__name__}

def installed() -> dict:
    try:
        with _c() as c:
            tags = c.get("/api/tags").json().get("models", [])
    except Exception as e:
        raise OllamaUnavailable(f"Ollama is not reachable at {config.OLLAMA_URL}: {type(e).__name__}") from e
    return {m["name"]: m.get("size", 0) for m in tags}

def find_installed(name: str, inst: dict) -> Optional[str]:
    if name in inst:
        return name
    return f"{name}:latest" if ":" not in name and f"{name}:latest" in inst else None

def loaded() -> list:
    """Models in memory; size_vram > 0 is the evidence for GPU use, otherwise CPU."""
    try:
        with _c() as c:
            return [{"name": m["name"], "size": m.get("size", 0), "size_vram": m.get("size_vram", 0),
                     "device": "GPU" if m.get("size_vram", 0) > 0 else "CPU"} for m in c.get("/api/ps").json().get("models", [])]
    except Exception:
        return []

def show(name: str) -> dict:
    """Model metadata incl. `capabilities` (e.g. 'vision'). Does not run inference."""
    try:
        with _c() as c:
            r = c.post("/api/show", json={"model": name})
    except httpx.HTTPError as e:
        raise OllamaUnavailable(f"Ollama is not reachable: {type(e).__name__}") from e
    if r.status_code == 404:
        raise ModelNotInstalled(_err_text(r.text))
    r.raise_for_status()
    return r.json()

def unload(name: str) -> bool:
    """Documented way to free a model: a generate request with keep_alive 0."""
    try:
        with _c(30.0) as c:
            return c.post("/api/generate", json={"model": name, "keep_alive": 0}).status_code == 200
    except httpx.HTTPError:
        return False

def wait_unloaded(names, timeout=30.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not {m["name"] for m in loaded()} & set(names):
            return True
        time.sleep(0.25)
    return False

def pull_stream(name: str):
    """Yield real progress events from POST /api/pull (completed/total bytes as reported by Ollama)."""
    try:
        with httpx.stream("POST", f"{config.OLLAMA_URL}/api/pull", json={"model": name, "stream": True}, timeout=None) as r:
            if r.status_code != 200:
                yield {"status": "error", "error": r.read().decode()[:300]}
                return
            for line in r.iter_lines():
                if line:
                    yield json.loads(line)
    except Exception as e:
        yield {"status": "error", "error": f"{type(e).__name__}: {e}"}

def chat_stream(model: str, messages: list, options: dict, *, think: Optional[bool] = None, keep_alive=None,
                timeout_s: Optional[float] = None, cancel: Optional[threading.Event] = None) -> dict:
    """Streaming /api/chat. Enforces a wall-clock deadline and honours cancellation between chunks."""
    timeout_s = timeout_s or config.OCR_TIMEOUT_S
    payload = {"model": model, "messages": messages, "stream": True, "options": options}
    if think is not None:
        payload["think"] = think
    if keep_alive is not None:
        payload["keep_alive"] = keep_alive
    deadline = time.monotonic() + timeout_s
    content, thinking, final = [], [], {}
    try:
        with httpx.stream("POST", f"{config.OLLAMA_URL}/api/chat", json=payload,
                          timeout=httpx.Timeout(timeout_s, connect=10.0)) as r:
            if r.status_code != 200:
                raise classify_error(r.status_code, _err_text(r.read().decode(errors="replace")))
            for line in r.iter_lines():
                if cancel is not None and cancel.is_set():
                    raise Cancelled("cancelled")
                if time.monotonic() > deadline:
                    raise InferenceTimeout(f"No complete response within {int(timeout_s)} s (OCR_TIMEOUT_S)")
                if not line:
                    continue
                ev = json.loads(line)
                if "error" in ev:
                    raise classify_error(None, str(ev["error"]))
                m = ev.get("message") or {}
                content.append(m.get("content") or ""); thinking.append(m.get("thinking") or "")
                if ev.get("done"):
                    final = ev
    except (httpx.ConnectError, httpx.ConnectTimeout) as e:
        raise OllamaUnavailable(f"Ollama is not reachable at {config.OLLAMA_URL}") from e
    except httpx.ReadTimeout as e:
        raise InferenceTimeout(f"No response from the model for {int(timeout_s)} s (OCR_TIMEOUT_S)") from e
    except httpx.HTTPError as e:
        raise InferenceFailed(f"Connection to Ollama failed mid-request: {type(e).__name__}", retryable=True) from e
    if not final:
        raise InferenceFailed("Response stream ended before completion", retryable=True)
    return {"content": "".join(content), "thinking": "".join(thinking), "done_reason": final.get("done_reason"),
            "eval_count": final.get("eval_count"), "prompt_eval_count": final.get("prompt_eval_count"),
            "load_duration_ns": final.get("load_duration"), "total_duration_ns": final.get("total_duration")}
