"""DOCX extraction. Docling (docling-slim) provides structure-preserving Markdown; python-docx is the fallback.
The parser actually used is always reported; Docling is never claimed when it did not run."""
import zipfile
from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from parsers.errors import DocumentError

def _md_table(rows: list) -> str:
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)

def _python_docx(path) -> str:
    doc = DocxDocument(path)
    blocks = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, doc)
            t = p.text.strip()
            if not t:
                continue
            style = (p.style.name if p.style is not None else "") or ""
            if style == "Title":
                t = "# " + t
            elif style.startswith("Heading "):
                lvl = style.split()[-1]
                t = "#" * (int(lvl) if lvl.isdigit() else 1) + " " + t
            elif style.startswith("List"):
                t = "- " + t
            blocks.append(t)
        elif tag == "tbl":
            tbl = Table(child, doc)
            blocks.append(_md_table([[c.text.strip().replace("\n", " ") for c in r.cells] for r in tbl.rows]))
    return "\n\n".join(blocks)

def parse_docx(path) -> dict:
    warnings = []
    try:
        with zipfile.ZipFile(path) as z:
            images = sum(1 for n in z.namelist() if n.startswith("word/media/"))
    except zipfile.BadZipFile as e:
        raise DocumentError("File is not a valid DOCX (corrupt or wrong format)") from e
    if images:
        warnings.append(f"document contains {images} embedded image(s); their content is not OCR'd in this version")
    try:
        from docling.document_converter import DocumentConverter
        text = DocumentConverter().convert(str(path)).document.export_to_markdown()
        parser = "docling"
    except Exception as e:   # Docling unavailable or failed: fall back, and say so
        warnings.append(f"Docling not used ({type(e).__name__}); parsed with python-docx")
        try:
            text = _python_docx(path)
        except Exception as e2:
            raise DocumentError(f"Cannot read DOCX: {type(e2).__name__}") from e2
        parser = "python-docx"
    return {"text": text, "parser": parser, "warnings": warnings}
