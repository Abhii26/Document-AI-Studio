"""Document classification and routing.
Pipeline A: native extraction (DOCX, MD, TXT, digital PDF)  B: image OCR (images, scanned PDF)  C: mixed PDF.
PDF pages are decided one by one, so digital pages are never sent to a model."""
from dataclasses import dataclass, field
from typing import Optional
from parsers import pdf_parser, image_parser
from parsers.errors import DocumentError
from core import config

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}

@dataclass
class PagePlan:
    page_no: int
    route: str          # "native" | "ocr"
    reason: str

@dataclass
class Plan:
    kind: str                       # image | pdf | docx | markdown | text
    pipeline: str                   # A | B | C
    pages: list = field(default_factory=list)
    page_count: Optional[int] = None  # real page count; None for formats without fixed pages (DOCX, MD, TXT)
    warnings: list = field(default_factory=list)

    @property
    def needs_ocr(self) -> bool:
        return any(p.route == "ocr" for p in self.pages)

def plan_document(path, ext: str) -> Plan:
    if ext in IMAGE_EXT:
        n = image_parser.count_frames(path)
        if n > config.MAX_PAGES:
            raise DocumentError(f"Image has {n} frames; the limit is {config.MAX_PAGES}")
        return Plan("image", "B", [PagePlan(i, "ocr", "image input") for i in range(1, n + 1)], n)
    if ext == ".pdf":
        doc = pdf_parser.open_pdf(path)
        try:
            pages = []
            for i in range(doc.page_count):
                ok, reason, _ = pdf_parser.assess_text(pdf_parser.native_text(doc[i]))
                pages.append(PagePlan(i + 1, "native" if ok else "ocr", reason))
            n = doc.page_count
        finally:
            doc.close()
        routes = {p.route for p in pages}
        pipeline = "A" if routes == {"native"} else "B" if routes == {"ocr"} else "C"
        return Plan("pdf", pipeline, pages, n)
    kind = {".docx": "docx", ".md": "markdown", ".txt": "text"}.get(ext)
    if not kind:
        raise DocumentError(f"Unsupported file type {ext}")
    return Plan(kind, "A", [PagePlan(1, "native", "native parser")], None)

def models_for(mode: str) -> dict:
    """Model roles per mode: required = needed for OCR pages; optional = used only on escalation."""
    if mode == "handwriting":
        return {"required": "handwriting", "optional": None}
    if mode == "document_ocr":
        return {"required": "document_ocr", "optional": None}
    return {"required": "document_ocr", "optional": "handwriting"}   # automatic
