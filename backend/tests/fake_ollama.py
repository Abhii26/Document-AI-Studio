"""STUB of the Ollama HTTP API for tests. It performs NO recognition: responses are canned text chosen by the test.
It exists to verify request formats, model-switch ordering, retries, error mapping and database records.
Results from this stub are NOT evidence of OCR quality and are reported separately from real-model tests."""
import json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class FakeOllama:
    def __init__(self):
        self.installed = {"glm-ocr:latest": 2 * 2**30, "qwen3.5:9b": int(6.6 * 2**30)}
        self.capabilities = {"glm-ocr:latest": ["completion", "vision"], "qwen3.5:9b": ["completion", "vision", "tools", "thinking"]}
        self.loaded, self.log = [], []
        self.responder = lambda model, payload: "STUB TEXT"
        self.chat_error = None          # callable(model, call_no) -> (status, message) | None
        self.chat_delay = 0.0
        self.done_reason = "stop"
        self.thinking_only = False
        self.chat_calls = 0
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def _json(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}")
            def do_GET(self):
                outer.log.append({"path": self.path, "payload": None})
                if self.path == "/api/version": return self._json(200, {"version": "0.0.0-stub"})
                if self.path == "/api/tags": return self._json(200, {"models": [{"name": n, "size": s} for n, s in outer.installed.items()]})
                if self.path == "/api/ps": return self._json(200, {"models": [{"name": n, "size": outer.installed[n], "size_vram": 0} for n in outer.loaded]})
                self._json(404, {"error": "not found"})
            def do_POST(self):
                p = self._body(); outer.log.append({"path": self.path, "payload": p}); m = p.get("model")
                if self.path == "/api/show":
                    if m not in outer.installed: return self._json(404, {"error": f"model '{m}' not found"})
                    return self._json(200, {"capabilities": outer.capabilities.get(m)})
                if self.path == "/api/generate":
                    if m not in outer.installed: return self._json(404, {"error": f"model '{m}' not found"})
                    if p.get("keep_alive") == 0 and m in outer.loaded: outer.loaded.remove(m)
                    return self._json(200, {"done": True})
                if self.path == "/api/chat":
                    outer.chat_calls += 1
                    if m not in outer.installed: return self._json(404, {"error": f"model '{m}' not found"})
                    if outer.chat_error and (e := outer.chat_error(m, outer.chat_calls)):
                        return self._json(e[0], {"error": e[1]})
                    time.sleep(outer.chat_delay)
                    if m not in outer.loaded: outer.loaded.append(m)
                    text = outer.responder(m, p)
                    self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.end_headers()
                    half = len(text) // 2
                    parts = [("", "reasoning...")] if outer.thinking_only else [(text[:half], ""), (text[half:], "")]
                    for c, t in parts:
                        self.wfile.write((json.dumps({"message": {"role": "assistant", "content": c, "thinking": t}, "done": False}) + "\n").encode()); self.wfile.flush()
                    self.wfile.write((json.dumps({"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": outer.done_reason,
                                                  "eval_count": len(text.split())}) + "\n").encode())
                    return
                self._json(404, {"error": "not found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown(); self.server.server_close()

    def chats(self):
        return [e["payload"] for e in self.log if e["path"] == "/api/chat"]

    def sequence(self):
        """Ordered list of (action, model) for chat and unload calls."""
        out = []
        for e in self.log:
            if e["path"] == "/api/chat": out.append(("chat", e["payload"]["model"]))
            if e["path"] == "/api/generate" and e["payload"].get("keep_alive") == 0: out.append(("unload", e["payload"]["model"]))
        return out
