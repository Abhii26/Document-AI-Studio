#!/usr/bin/env bash
# Ubuntu/Linux setup. Needs internet once (packages, optional Ollama install, model weights).
set -e; cd "$(dirname "$0")"
command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info<(3,11))' || { echo "Python 3.11+ required"; exit 1; }
command -v node >/dev/null && [ "$(node -p 'process.versions.node.split(".")[0]')" -ge 18 ] || { echo "Node.js 18+ required"; exit 1; }
echo "RAM: $(free -h | awk '/Mem/{print $2" total, "$7" available"}')   Free disk: $(df -h . | awk 'NR==2{print $4}')"
python3 -m venv .venv; . .venv/bin/activate
pip install -r backend/requirements.txt
(cd frontend && npm install --no-audit --no-fund)
mkdir -p data/uploads data/outputs
[ -f .env ] || { cp .env.example .env && echo "Created .env from .env.example (edit it to change local settings)"; }
(cd backend && python -c "from database.database import init_db; init_db(); print('SQLite initialised')")
if ! command -v ollama >/dev/null; then
  read -r -p "Ollama not found. Download and run the official installer from ollama.com? [y/N] " a
  if [ "$a" = y ]; then curl -fsSL https://ollama.com/install.sh | sh; else echo "Install Ollama later: https://ollama.com/download"; fi
fi
if command -v ollama >/dev/null; then
  curl -fs http://127.0.0.1:11434/api/version >/dev/null || { (nohup ollama serve >/dev/null 2>&1 &); sleep 4; }
  curl -fs http://127.0.0.1:11434/api/version >/dev/null && echo "Ollama reachable." || echo "Ollama not reachable; start it with 'ollama serve'."
  echo "Required models (several GB, downloaded once from the official Ollama registry): qwen3.5:9b, glm-ocr:latest"
  read -r -p "Download missing models now? [y/N] " b
  if [ "$b" = y ]; then for m in qwen3.5:9b glm-ocr:latest; do ollama list | awk '{print $1}' | grep -qx "$m" && echo "$m already installed" || ollama pull "$m"; done; fi
  ollama list || true
fi
echo "Setup complete. Run ./start.sh"
