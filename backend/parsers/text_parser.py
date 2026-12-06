"""Markdown and plain-text extraction: the file's own text, decoded faithfully (no normalisation)."""
from markdown_it import MarkdownIt

def decode_text(raw: bytes) -> tuple:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-bom", []
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16", []
    try:
        return raw.decode("utf-8"), "utf-8", []
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "cp1252", ["not valid UTF-8; decoded as Windows-1252, check special characters"]

def parse_text_file(path, ext: str) -> dict:
    with open(path, "rb") as f:
        text, enc, warnings = decode_text(f.read())
    out = {"text": text, "parser": "markdown-it-py" if ext == ".md" else "text", "encoding": enc, "warnings": warnings}
    if ext == ".md":
        out["headings"] = sum(1 for t in MarkdownIt().parse(text) if t.type == "heading_open")
    return out
