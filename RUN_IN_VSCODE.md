# Run Document AI Studio in VS Code

Needs: Python 3.11+, Node.js 18+, VS Code with the Python extension. Ollama is needed only for image / scanned-page OCR
(DOCX, Markdown, TXT and digital PDFs work without it).

1. Extract the zip, then VS Code -> File -> Open Folder -> the `document-ai-studio` folder (the one containing `backend` and `frontend`).
2. Terminal -> New Terminal, then create the Python environment:
   - Windows (PowerShell):  `py -3.11 -m venv .venv`   (or `python -m venv .venv`)
   - macOS / Linux:         `python3 -m venv .venv`
   Ctrl+Shift+P -> "Python: Select Interpreter" -> choose the `.venv` one. Open a NEW terminal so it shows `(.venv)`.
3. Terminal -> Run Task -> `1. Install backend dependencies`, then `2. Install frontend dependencies` (a few minutes).
4. Optional: copy `.env.example` to `.env` (defaults work without it).
5. Terminal -> Run Task -> `START Document AI Studio (backend + frontend)`. Open http://127.0.0.1:5173
6. Check: Dashboard, Hardware & Runtime, Model Manager load; upload a .txt / .docx / digital PDF on "New OCR" -> "Save & start OCR"
   -> Processing History -> "View text".
7. Models (for images / scans): install Ollama (https://ollama.com/download), then Model Manager -> "Install missing",
   or in a terminal: `ollama pull glm-ocr:latest` and `ollama pull qwen3.5:9b`.
8. Tests: Run Task -> `Backend: run tests`; `Frontend: production build check`.
Stop: press Ctrl+C in each task terminal (or trash the terminals).
