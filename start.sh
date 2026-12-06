#!/usr/bin/env bash
# Starts backend (127.0.0.1:8000) and frontend (127.0.0.1:5173). Loopback only.
cd "$(dirname "$0")"; ROOT=$PWD; mkdir -p data
[ -d .venv ] || { echo "Run ./setup.sh first (no .venv)"; exit 1; }
[ -d frontend/node_modules ] || { echo "Run ./setup.sh first (no node_modules)"; exit 1; }
for f in data/backend.pid data/frontend.pid; do
  [ -f $f ] && kill -0 "$(cat $f)" 2>/dev/null && { echo "Already running ($f). Run ./stop.sh first."; exit 1; }
done
OLLAMA_URL=${OLLAMA_URL:-$(grep -E '^OLLAMA_URL=' .env 2>/dev/null | tail -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//')}
OLLAMA_URL=${OLLAMA_URL:-http://127.0.0.1:11434}
[ -f .env ] || echo "Note: no .env file (using defaults). setup.sh creates one from .env.example."
if curl -fs "$OLLAMA_URL/api/version" >/dev/null; then
  echo "Ollama: running ($OLLAMA_URL)"
  have=$(curl -fs "$OLLAMA_URL/api/tags" || echo "")
  for m in qwen3.5:9b glm-ocr:latest; do echo "$have" | grep -q "\"$m\"" && echo "  model $m: installed" || echo "  model $m: NOT installed (use the Model Manager page)"; done
else
  echo "WARNING: Ollama is not running at $OLLAMA_URL (run 'ollama serve'). The app starts; DOCX/MD/TXT/digital-PDF extraction works, image OCR does not."
fi
. .venv/bin/activate
# `;` not `&&`: only setsid is backgrounded, so $! is the server's own process-group leader.
(cd backend; setsid nohup uvicorn main:app --host 127.0.0.1 --port 8000 > "$ROOT/data/backend.log" 2>&1 & echo $! > "$ROOT/data/backend.pid")
(cd frontend; setsid nohup npm run dev > "$ROOT/data/frontend.log" 2>&1 & echo $! > "$ROOT/data/frontend.pid")
for i in $(seq 1 30); do
  curl -fs http://127.0.0.1:8000/api/health >/dev/null && curl -fs http://127.0.0.1:5173 >/dev/null && break; sleep 1
done
curl -fs http://127.0.0.1:8000/api/health >/dev/null && echo "Backend : http://127.0.0.1:8000/docs" || echo "Backend failed: see data/backend.log"
curl -fs http://127.0.0.1:5173 >/dev/null && echo "Frontend: http://127.0.0.1:5173" || echo "Frontend failed: see data/frontend.log"
