# Implementation status — Milestone 2 (OCR engine) — awaiting your review

**Headline: the OCR engine is fully implemented and tested up to the model boundary. It has NOT been run against the real
`glm-ocr` or `qwen3.5:9b` models, because this sandbox cannot download them (registry unreachable) and has 3 GB RAM
(qwen3.5:9b is ~6.6 GB). No accuracy, speed or quality figure exists for either model, and none is claimed.**
Please run `backend/tests/real_models/run_real_model_checks.py` on your machine; it measures CER/WER on real inference.

## What was built
1. **.env loading (done first, as requested).** `core/config.py` loads `.env` (python-dotenv) before reading settings; real environment
   variables win; relative paths resolve against the project folder; bad values give a clear error naming the file; remote
   Ollama / frontend URLs are rejected. `DAS_ENV_FILE` selects another file. `setup.sh` creates `.env` from `.env.example`.
   Offline/telemetry flags (`HF_HUB_OFFLINE`, `HF_HUB_DISABLE_TELEMETRY`, `DO_NOT_TRACK`) are set for dependencies.
2. **Ollama client** (`models/ollama_client.py`): streaming chat with a wall-clock timeout and cancellation, real error mapping
   (not installed / out of memory / transient / permanent / timeout / unreachable), capability lookup, documented unload
   (`keep_alive: 0`), loaded-model query.
3. **Model-specific adapters (not identical formats):**
   - `models/glm_ocr.py` — GLM-OCR is a 0.9B "prompt-limited" OCR model: only the fixed task prompt `Text Recognition:` plus an
     image; no system prompt, no free-form instructions, no `think` parameter (not a thinking model).
   - `models/qwen_ocr.py` — Qwen3.5 is multimodal with thinking on by default: sends `think: false`; overrides its shipped
     sampling (temperature 1, presence_penalty 1.5) with temperature 0 / presence_penalty 0 because that penalty would corrupt
     verbatim transcription; a reply containing only reasoning is an error; no JSON mode (Ollama may ignore `format` when
     think is false, ollama#14645).
   - *Source of these facts:* the GLM-OCR model cards (Hugging Face) and Ollama GitHub issues/model listings for qwen3.5:9b. The
     ollama.com library pages could not be retrieved. **Whether the real models accept exactly these requests is unverified.**
4. **Document engine.** `core/document_router.py` classifies and routes: pipeline A (DOCX, MD, TXT, digital PDF), B (images,
   scanned PDF), C (mixed PDF, decided per page by PyMuPDF text-layer quality). `parsers/`: PyMuPDF (PDF), Pillow (images incl.
   multi-frame TIFF and EXIF orientation), **Docling via docling-slim (DOCX structure, verified running)** with python-docx fallback
   (the parser actually used is always recorded), Markdown/TXT decoded unchanged (encoding detected).
5. **OpenCV preprocessing** (`core/preprocessing.py`): measurement-driven and conservative: deskew (projection profile, +-10 deg),
   margin crop, noise-gated denoise, CLAHE only for low contrast, unsharp only for blur, downscale only (never upscale), blank
   page detection (skips the model to avoid hallucinated text), low-resolution warning. Output is grayscale PNG in memory;
   the original is never touched (SHA-256 tested). Every step and measurement is recorded per page.
6. **Automatic routing.** By file type and per-page content (above), then by mode: Automatic = GLM-OCR first; if it returns almost
   no text although the page has marks, the page is retried with Qwen3.5 and later pages stay on Qwen (avoids model thrash).
   Handwriting / Document OCR modes force a model. There is **no handwriting-vs-print classifier**; this heuristic is unmeasured.
7. **Sequential, memory-conscious processing** (`core/processor.py`, `core/model_runtime.py`, `core/job_runner.py`): one worker, one
   page in memory at a time, one model resident at a time. Before loading a model: installed? vision-capable? enough RAM
   (size x 1.15, counting memory freed by unloading the other model; skipped only if a discrete GPU can hold it)? Then the other
   model is unloaded and confirmed gone. Low Resource unloads after each job. Profiles now set render DPI, image size, context
   length, output cap.
8. **Failure handling:** missing model / Ollama down -> refused at job creation with the install command; insufficient RAM ->
   job fails with needed vs available GB and a suggested profile; transient failures retried once; permanent page failures ->
   page failed, job `partial` (or `failed` if every page failed); timeouts; truncated output flagged; cancellation; restart
   recovery (running -> failed, queued -> resubmitted).
9. **Database v2 (migration from v1 keeps data):** `jobs` gains page_count, pipeline, result_path, meta; new `page_results`
   (per-page method, parser, model, status, chars, duration, preprocessing report, error). Real page counts are recorded on
   documents (images 1, TIFF frames, PDF pages; DOCX/MD/TXT stay null because they have no fixed pages). Extracted text lives in
   `data/outputs/<job>/` (per page + result.txt/json), never in the database or logs.
10. **API + UI:** `POST /api/jobs`, `/jobs/{id}/cancel`, `/jobs/{id}/result`, `/api/engine`. Upload page: mode and language
   selectors, "Save & start OCR". Documents: "Run OCR". History: progress, cancel, delete, view per-page text with method/model/
   warnings. Dashboard shows real model readiness. M1 design and security (Host/Origin guard) unchanged.

## Not done / limitations (honest list)
- **No real-model inference run (see headline).** Defaults that depend on it are unbenchmarked: profile DPI / image size /
  context / output caps, the 15-character escalation threshold, blank-page and noise thresholds, 900 s page timeout.
- GLM-OCR receives the whole page. Its official pipeline adds layout analysis (PP-DocLayoutV3) and region-wise recognition;
  through Ollama only the recognition model is available, so complex layouts and tables may be weaker. Unmeasured.
- Docling is used for DOCX only. The Docling **PDF** pipeline (PyTorch + layout models from Hugging Face) is not integrated; PDFs use
  PyMuPDF text, which flattens tables. Embedded images inside DOCX are not OCR'd (a warning says so).
- Orientation: only EXIF and +-10 deg deskew. No 90/180/270 detection for scans (needs a model or OCR feedback).
- A scanned PDF that already has a text layer is read natively (its OCR quality is whatever that layer holds).
- Text-file validation checks the first 64 KB for UTF-8. Cancel while a model is still prefilling takes effect at the next chunk.
- Not in this milestone by design: live SSE timeline, OCR quality score, results workspace/compare, prescription mode (M3);
  exports, batch UI, offline network test, telemetry audit (M4). Language hint affects Qwen only.
- Browser-rendered UI not checked visually; setup.sh not run end to end; Windows untested.

## Bugs found and fixed during this milestone
- PDF render: wrapping the pixmap in a second `Pixmap(...)` added an alpha channel -> wrong array shape (caught by tests).
- Test fixture replaced `psutil.virtual_memory` module-wide (broke hardware detection); now patched only in the runtime module.
- `run_job` resolved the profile outside its error handling (a failure there could leave a job stuck "running"); moved inside.
- `release()` sent unload requests for models that were not resident; now only resident models.
- A shell quirk (`pkill -f` matching my own command line) killed my test shell once; process cleanup now uses exact names.

## Environment used for verification
Sandbox: 1 CPU, 3 GB RAM, no GPU. Real Ollama 0.40.19 (installed from the official GitHub release, CUDA libs omitted) was used for
the API-contract tests only. See TEST_RESULTS.txt for every test and what kind it is.

---
# Earlier milestones (still in place; statements below are current)
**Milestone 1 (approved):** FastAPI backend on 127.0.0.1 and React/TypeScript/Vite/Tailwind frontend (sidebar, Dashboard, New OCR,
Documents, Processing History, Hardware & Runtime, Model Manager, Settings, dark/light theme); SQLite storage; upload validation
(extension, size, header-only signature check); hardware detection (GPU acceleration is reported verified only from Ollama
runtime evidence); Model Manager download/verify/progress against Ollama; model-volume disk-space check; Host/Origin validation on
every request; `start.sh` / `stop.sh` / `setup.sh`. Limitations carried forward: the Model Manager download, verify and progress
UI has never been run against a model download (no registry access here); "Verify" is a metadata check, not inference; hand-written
shadcn-style components rather than the shadcn package; no Alembic (a small explicit migration handles v1 -> v2); GPU
classification is name/PCI-bus heuristics tested on synthetic fixtures only; Linux only; browser-rendered UI never inspected.
