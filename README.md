# Document AI Studio

**An AI-powered document processing and OCR application for extracting text from PDFs, scanned documents, images, and handwritten content.**

Document AI Studio combines document parsing, image preprocessing, OCR models, and a clean web interface to help users upload, process, and manage documents.

\<p align="center">   \<img src="assets/readme/dashboard.png" alt="Document AI Studio Dashboard" width="100%"> \</p>

\<p align="center">   \<b>Python · FastAPI · React · TypeScript · Ollama · OpenCV\</b> \</p>

---

## Overview

Document AI Studio is a document OCR application designed to process different document formats through a unified interface.

It supports native text extraction for digital documents and OCR-based text recognition for scanned pages and images.

The application uses local Ollama models for image-based OCR, keeping document processing on the user's machine in its current configuration.

## Features

- **Multiple document formats:** PDF, DOCX, Markdown, TXT, PNG, JPG, JPEG, and supported image formats.
- **Automatic document routing:** Selects the appropriate processing pipeline based on document type and page content.
- **OCR processing:** Uses GLM-OCR for printed/document text recognition.
- **Handwriting support:** Includes an optional Qwen3.5 OCR integration.
- **Image preprocessing:** Deskewing, noise reduction, contrast enhancement, margin cropping, and blur handling.
- **Processing history:** Monitor OCR jobs, progress, status, and extracted results.
- **Document management:** Upload, view, process, and delete documents.
- **Hardware monitoring:** View available system resources and model runtime information.
- **Model management:** Check model availability and manage model downloads through the application.
- **Local storage:** Uses SQLite for application metadata and local files for document outputs.

## Screenshots

### 1. Dashboard

The main dashboard provides an overview of document processing and application status.

\<p align="center">
&#x20; \<img src="assets/readme/dashboard.png" width="100%" alt="Dashboard">
\</p>

### 2. Document Upload

Upload supported documents and choose the appropriate OCR processing mode.

\<p align="center">
&#x20; \<img src="assets/readme/document-upload.png" width="100%" alt="Document Upload">
\</p>

### 3. Processing History

Track document processing jobs and access their results.

\<p align="center">
&#x20; \<img src="assets/readme/processing-history.png" width="100%" alt="Processing History">
\</p>

### 4. Extracted Text

Review the text extracted from processed documents.

\<p align="center">
&#x20; \<img src="assets/readme/extracted-text.png" width="100%" alt="Extracted Text">
\</p>

### 5. Model Manager

Manage the OCR models used by the application.

\<p align="center">
&#x20; \<img src="assets/readme/model-manager.png" width="100%" alt="Model Manager">
\</p>

### 6. Stored Document Data

View stored document information.

\<p align="center">
&#x20; \<img src="assets/readme/document-stored-data.png" width="100%" alt="Stored Document Data">
\</p>

### 7. Hardware & Runtime

Inspect hardware information and runtime resources.

\<p align="center">
&#x20; \<img src="assets/readme/hardware-runtime.png" width="100%" alt="Hardware and Runtime">
\</p>

### 8. Settings

Configure application settings and manage local application data.

\<p align="center">
&#x20; \<img src="assets/readme/settings.png" width="100%" alt="Settings">
\</p>

---

## OCR Workflow

1. Upload a document or image.
2. The application identifies the document type.
3. Digital documents use native text extraction where possible.
4. Scanned pages and images are preprocessed before OCR.
5. The selected OCR model processes the page.
6. Extracted text and processing information are saved locally.
7. Review the results through Processing History.

### Processing Modes

| Mode               | Model / Method                                     |
| ------------------ | -------------------------------------------------- |
| Automatic          | GLM-OCR first, with Qwen3.5 escalation when needed |
| Printed / Document | GLM-OCR                                            |
| Handwriting        | Qwen3.5                                            |

Digital PDF pages, DOCX, Markdown, and TXT do not require an OCR model when their text can be extracted directly.

---

## Technology Stack

| Component         | Technologies            |
| ----------------- | ----------------------- |
| Backend           | Python, FastAPI         |
| Frontend          | React, TypeScript, Vite |
| Styling           | Tailwind CSS            |
| Database          | SQLite, SQLAlchemy      |
| OCR Runtime       | Ollama                  |
| OCR Models        | GLM-OCR, Qwen3.5        |
| Image Processing  | OpenCV, Pillow, NumPy   |
| PDF Processing    | PyMuPDF                 |
| Document Parsing  | Docling, python-docx    |
| API Communication | HTTPX                   |

---

## Project Structure

```text
Document-AI-Studio/
│
├── backend/
│   ├── api/
│   ├── core/
│   ├── database/
│   ├── intelligence/
│   ├── models/
│   ├── parsers/
│   ├── tests/
│   ├── main.py
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── hooks/
│   │   ├── layouts/
│   │   ├── pages/
│   │   ├── services/
│   │   └── types/
│   ├── package.json
│   └── vite.config.ts
│
├── assets/
│   └── readme/
│
├── .env.example
├── .gitignore
├── README.md
└── LOCAL_PRIVACY.md
```

## Installation & Setup

### Prerequisites

- Python 3.11+
- Node.js 18+
- npm
- Ollama for scanned-document and image OCR
- Sufficient memory and disk space for the selected OCR models

### 1. Clone the repository

```bash
git clone https://github.com/Abhii26/Document-AI-Studio.git
cd Document-AI-Studio
```

### 2. Backend setup

Create and activate a virtual environment.

**Windows PowerShell:**

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
```

Install backend dependencies:

```powershell
cd backend
pip install -r requirements.txt
```

Start the backend:

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Backend API documentation:

`http://127.0.0.1:8000/docs`

### 3. Frontend setup

Open another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the application:

`http://127.0.0.1:5173`

### 4. Configure Ollama models

Install Ollama and pull the models required for your selected processing modes:

```bash
ollama pull glm-ocr:latest
ollama pull qwen3.5:9b
```

The models can also be managed through the application's Model Manager.

**Note:** Qwen3.5 is a relatively large model and requires substantial RAM. Model availability and successful inference depend on the machine's resources.

---

## Testing

Run backend tests:

```bash
cd backend
python -m pytest -v
```

Build the frontend:

```bash
cd frontend
npm run build
```

For real-model accuracy evaluation, use the provided harness:

```bash
cd backend
python tests/real_models/run_real_model_checks.py
```

The accuracy harness supports reference transcriptions for calculating Character Error Rate (CER) and Word Error Rate (WER).

No general OCR accuracy benchmark is claimed in this repository.

---

## Privacy & Storage

The current application is designed for local execution.

- Documents are stored locally.
- Application metadata is stored in SQLite.
- Extracted text is saved in local output files.
- OCR inference uses the local Ollama runtime.
- The current configuration restricts backend and Ollama communication to local addresses.

See [LOCAL_PRIVACY.md](LOCAL_PRIVACY.md) for more details.

---

## Current Status & Limitations

- The application and OCR processing pipeline are implemented.
- GLM-OCR has been exercised locally; benchmark results are not published.
- Qwen3.5 is integrated as an optional handwriting OCR model.
- Complex layouts and tables may require additional layout-analysis capabilities.
- Embedded images inside DOCX documents are not currently OCR-processed.
- The current configuration is local-only and is not yet a public hosted OCR service.

---

## Future Improvements

- Public cloud deployment with secure API communication.
- Persistent cloud storage for uploaded documents and OCR results.
- Improved layout detection and table extraction.
- OCR accuracy evaluation across different document types.
- Enhanced document search and result management.

---

## Repository

**GitHub:** [Abhii26/Document-AI-Studio](https://github.com/Abhii26/Document-AI-Studio)

---

\<p align="center">
&#x20; Built with Python, FastAPI, React, and Ollama.
\</p>
