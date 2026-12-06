# Document AI Studio — Milestone 2 (OCR engine)

Local-only document OCR studio. Works with DOCX, Markdown, TXT, digital/scanned/mixed PDFs and images using local Ollama models
(`glm-ocr:latest` for print, `qwen3.5:9b` for handwriting). **The engine has not yet been run against the real models by the author
(see IMPLEMENTATION_STATUS.md); please run the accuracy harness below on your machine.**

## Requirements
Ubuntu/Linux, Python 3.11+, Node.js 18+, ~7 GB free disk for models, 16 GB RAM recommended for `qwen3.5:9b` on CPU.

## Install (internet needed once)
    ./setup.sh        # venv, pip, npm, SQLite init; asks before installing Ollama / pulling models
Models (official Ollama registry): `ollama pull qwen3.5:9b` and `ollama pull glm-ocr:latest`
— or use the **Model Manager** page, which streams real download progress.

## Run
    ./start.sh        # backend http://127.0.0.1:8000/docs , frontend http://127.0.0.1:5173
    ./stop.sh         # stops both; uploads, DB and model weights are kept
Ollama must be running (`ollama serve`) for model features; the app itself starts without it.

## Configuration
`setup.sh` copies `.env.example` to `.env`; edit `.env` to change settings (every key is documented there). Real environment
variables override it. Restart the backend (`./stop.sh && ./start.sh`) after editing.

## Use
Open http://127.0.0.1:5173 → **Model Manager** (install both models once) → **New OCR** → drop files → choose a mode →
*Save & start OCR* → watch **Processing History** → *View text*. Modes: Automatic (GLM-OCR, escalating to Qwen3.5 when a page yields
almost no text), Printed/document (GLM-OCR), Handwriting (Qwen3.5). DOCX, MD, TXT and digital PDF pages need no model.
CPU-only note: a 9B model on CPU can take minutes per page; one job and one model run at a time. Low Resource profile unloads
models after each job.
Delete documents on **Documents**, or everything on **Settings** (never deletes model weights).

## Tests
    cd backend && python -m pytest -v        # 30 tests
    cd frontend && npm run build             # type-check + production build
See TEST_RESULTS.txt and IMPLEMENTATION_STATUS.md.

## Model storage and security settings (optional environment variables)
`MODEL_STORE_DIR` — path of the volume where Ollama stores models (used for the pre-download free-space check; set it if your
daemon runs in Docker or with a custom `OLLAMA_MODELS`). `MODEL_MIN_FREE_GB` — required free space (default 7).
`STRICT_ORIGIN=1` — require an allowed Origin header on every state-changing request.

## Privacy (see also LOCAL_PRIVACY.md)
Backend and dev server bind to 127.0.0.1; the Ollama URL must be loopback (checked at startup); CORS allows only the local
frontend; no cloud APIs, analytics or CDN assets. Network is needed only to install packages and download model weights.

## Measure real accuracy (needs Ollama + both models)
    cd backend && python tests/real_models/run_real_model_checks.py --handwriting-dir /path/to/pairs
`--handwriting-dir` holds `name.png|jpg` + `name.txt` (true transcription) pairs. Prints CER/WER per sample and mode and writes
`real_model_report.json`. Optional contract tests against a running real Ollama: `DAS_REAL_OLLAMA=1 python -m pytest tests/test_real_ollama_contract.py`.

## Troubleshooting
- Job refused "model not installed": install it in Model Manager or `ollama pull <name>`.
- "Not enough free memory": use Low Resource, close applications, or use Document OCR mode (GLM-OCR is far smaller).
- "Ollama is not reachable": run `ollama serve`, then Model Manager → Check status.
- Port in use: stop the other process; ports are fixed (8000, 5173).
- Logs: `data/backend.log`, `data/frontend.log` (contain no document content).
