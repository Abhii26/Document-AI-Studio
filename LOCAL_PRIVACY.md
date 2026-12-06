# Local privacy (Milestone 1)
- Documents are stored only in `data/uploads/`; metadata in `data/studio.db` (SQLite).
- Server-generated filenames; extension, size and file-signature validation on upload.
- No telemetry, cloud AI, or external services in the code. The only outbound traffic the app can cause is the
  Model Manager's download request to the local Ollama daemon, which itself contacts the official registry for weights.
- Frontend uses system fonts and bundled assets only. Its CSP is relaxed for the Vite dev server (`unsafe-inline`).
- NOT yet done: automated offline/network-isolation test (planned for Milestone 4).
- API requests are accepted only for Host 127.0.0.1/localhost/[::1] on the app ports; cross-origin state changes are rejected (see IMPLEMENTATION_STATUS.md, fix 5).
- Extracted text is written only to `data/outputs/<job>/`; the database stores metadata only; logs carry job ids and error types, never content.
- Inference requests go only to the loopback Ollama URL; dependencies are told to stay offline (`HF_HUB_OFFLINE=1`) and not to track.
