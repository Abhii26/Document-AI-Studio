#!/usr/bin/env python3
"""Measure REAL recognition accuracy with the locally installed models. Run on your machine (needs Ollama running and
both models installed). Nothing here is mocked. Output: a table plus real_model_report.json.

  python tests/real_models/run_real_model_checks.py [--handwriting-dir DIR] [--modes document_ocr handwriting]

--handwriting-dir: folder of pairs  name.png|jpg  +  name.txt (the true transcription). Handwriting accuracy can only be
measured on YOUR samples; none are bundled because synthetic 'handwriting' would not be meaningful.
Built-in printed fixtures are synthetic (OpenCV Hershey fonts) and say little about real-world print: add your own pairs too."""
import argparse, json, os, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
os.environ.setdefault("DAS_DATA_DIR", tempfile.mkdtemp(prefix="das-real-"))
os.environ.update({"DAS_TESTING": "1", "DAS_EXTRA_ALLOWED_HOSTS": "testserver", "DAS_ENV_FILE": os.environ.get("DAS_ENV_FILE", str(HERE.parents[2] / ".env"))})
import cv2, numpy as np, pymupdf
from fastapi.testclient import TestClient
from metrics import cer, wer
import main

PRINTED = ["Invoice 2026-0412  Total due: 1,284.50 INR", "Payment terms: net 30 days from the date of issue.",
           "Thank you for your business.", "Customer reference: AB-77-1930"]

def printed_image():
    img = np.full((520, 1100, 3), 255, np.uint8)
    for i, line in enumerate(PRINTED):
        cv2.putText(img, line, (40, 100 + i * 100), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (15, 15, 15), 2, cv2.LINE_AA)
    return img

def scanned_pdf(img) -> bytes:
    doc = pymupdf.open(); page = doc.new_page()
    page.insert_image(page.rect, stream=cv2.imencode(".png", img)[1].tobytes())
    return doc.tobytes()

def run_job(c, name, data, mode):
    d = c.post("/api/upload", files={"file": (name, data)}); d.raise_for_status()
    r = c.post("/api/jobs", json={"document_id": d.json()["id"], "mode": mode})
    if r.status_code != 200:
        return {"error": r.json().get("detail", r.text)}
    jid, t0 = r.json()["id"], time.monotonic()
    while True:
        j = next(x for x in c.get("/api/jobs").json() if x["id"] == jid)
        if j["status"] in ("completed", "partial", "failed", "cancelled"):
            break
        time.sleep(1)
    res = c.get(f"/api/jobs/{jid}/result").json() if j["has_result"] else {"pages": []}
    return {"status": j["status"], "seconds": round(time.monotonic() - t0, 1), "error": j["error"],
            "text": "\n".join(p["text"] for p in res["pages"]), "models": j["model"], "warnings": j["warnings"]}

def main_():
    ap = argparse.ArgumentParser(); ap.add_argument("--handwriting-dir"); ap.add_argument("--modes", nargs="+", default=["document_ocr", "handwriting"])
    a = ap.parse_args()
    ref = "\n".join(PRINTED); img = printed_image()
    samples = [("printed_synthetic.png", cv2.imencode(".png", img)[1].tobytes(), ref),
               ("scanned_synthetic.pdf", scanned_pdf(img), ref)]
    if a.handwriting_dir:
        for p in sorted(Path(a.handwriting_dir).iterdir()):
            if p.suffix.lower() in (".png", ".jpg", ".jpeg") and p.with_suffix(".txt").exists():
                samples.append((p.name, p.read_bytes(), p.with_suffix(".txt").read_text(encoding="utf-8")))
    rows = []
    with TestClient(main.app) as c:
        eng = c.get("/api/engine").json(); print("Engine:", json.dumps(eng))
        if not eng["ready"]:
            sys.exit(f"Not ready: {eng['message']}")
        for name, data, truth in samples:
            for mode in a.modes:
                r = run_job(c, name, data, mode)
                row = {"sample": name, "mode": mode, **{k: r.get(k) for k in ("status", "seconds", "error", "models")}}
                if r.get("text") is not None and r.get("status") in ("completed", "partial"):
                    row.update(cer=round(cer(truth, r["text"]), 4), wer=round(wer(truth, r["text"]), 4), output=r["text"][:400])
                rows.append(row)
                print(f"{name:28} {mode:13} {row['status']:10} {row['seconds']}s  CER={row.get('cer')}  WER={row.get('wer')}")
    Path("real_model_report.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False))
    print("Wrote real_model_report.json. These numbers describe ONLY these samples.")

if __name__ == "__main__":
    main_()
