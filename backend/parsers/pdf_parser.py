"""PDF reading with PyMuPDF: per-page native-text extraction and memory-conscious one-page-at-a-time rendering."""
import numpy as np
import pymupdf
from core import config
from parsers.errors import DocumentError

MAX_RENDER_PIXELS = 40_000_000

def open_pdf(path):
    try:
        doc = pymupdf.open(path)
    except Exception as e:
        raise DocumentError(f"Cannot open PDF: {type(e).__name__}") from e
    if doc.needs_pass:
        doc.close(); raise DocumentError("PDF is password-protected; remove the password and upload again")
    if doc.page_count > config.MAX_PAGES:
        n = doc.page_count; doc.close()
        raise DocumentError(f"PDF has {n} pages; the limit is {config.MAX_PAGES} (MAX_PAGES in .env)")
    return doc

def native_text(page) -> str:
    return page.get_text("text", sort=True)

def assess_text(text: str) -> tuple:
    """(is_reliable, reason, char_count). Judges whether extracted digital text can be trusted instead of OCR."""
    s = "".join(text.split())
    n = len(s)
    if n < config.MIN_NATIVE_CHARS:
        return False, f"only {n} extractable characters (scanned or image-only page)", n
    bad = sum(1 for c in s if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF)
    if bad / n > 0.2:
        return False, "text layer contains mostly unmapped glyphs", n
    if sum(c.isalnum() for c in s) / n < 0.5:
        return False, "text layer is mostly symbols", n
    return True, "reliable digital text", n

def render_page(page, dpi: int) -> np.ndarray:
    """Render to a BGR array; the DPI is reduced for very large pages to bound memory."""
    r = page.rect
    px = (r.width / 72 * dpi) * (r.height / 72 * dpi)
    if px > MAX_RENDER_PIXELS:
        dpi = max(72, int(dpi * (MAX_RENDER_PIXELS / px) ** 0.5))
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3][:, :, ::-1].copy()
    del pix   # release the pixmap buffer immediately; only one page is ever held in memory
    return arr
