import hashlib, cv2, numpy as np, pymupdf, pytest
from docx import Document as DocxDocument
from core import preprocessing as pp, document_router as router
from parsers import pdf_parser, docx_parser, text_parser, image_parser
from parsers.errors import DocumentError

def text_image(angle=0.0, noise=0.0, size=(1000, 700), lines=7):
    img = np.full((size[1], size[0], 3), 255, np.uint8)
    for i in range(lines):
        cv2.putText(img, f"Invoice line {i+1} total 1234.50 paid in full", (40, 90 + i * 80), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (20, 20, 20), 2, cv2.LINE_AA)
    if angle:
        img = pp._rotate(img, angle)
    if noise:
        img = np.clip(img.astype(np.float32) + np.random.default_rng(1).normal(0, noise, img.shape), 0, 255).astype(np.uint8)
    return img

# ---------- preprocessing ----------
def test_deskew_recovers_rotation():
    g = pp._gray(text_image(angle=4.0))
    est = pp.estimate_skew(g)
    assert abs(est - (-4.0)) < 0.6                      # rotation to apply is the inverse of the skew
    fixed = pp._rotate(g, est)
    assert abs(pp.estimate_skew(fixed)) < 0.6           # residual skew small

def test_clean_straight_page_is_left_alone():
    png, rep = pp.prepare(text_image(), max_side=2000)
    assert not any(isinstance(s, dict) and "deskew_deg" in s for s in rep["steps"])
    assert "denoise_h" not in str(rep["steps"]) and rep["before"]["noise_sigma"] < 5

def test_noisy_image_is_denoised_and_never_upscaled():
    png, rep = pp.prepare(text_image(noise=25), max_side=2000)
    assert "denoise_h" in str(rep["steps"])
    assert rep["output_size"][0] <= 1000 and rep["output_size"][1] <= 700   # no upscaling

def test_large_image_downscaled_to_max_side():
    img = text_image(size=(3000, 2000), lines=9)
    cv2.rectangle(img, (3, 3), (2996, 1996), (0, 0, 0), 6)       # content out to the edges, so margin-cropping does not apply
    _, rep = pp.prepare(img, max_side=1400)
    assert max(rep["output_size"]) == 1400 and {"downscale_to": rep["output_size"]} in rep["steps"]

def test_margins_are_cropped_when_content_is_small():
    _, rep = pp.prepare(text_image(size=(3000, 2000), lines=3), max_side=1400)
    assert "crop_margins" in rep["steps"] and rep["output_size"][0] < 3000

def test_blank_page_detected():
    _, rep = pp.prepare(np.full((600, 800, 3), 250, np.uint8), max_side=1400)
    assert rep["blank"] is True

def test_low_resolution_warning():
    _, rep = pp.prepare(text_image(size=(480, 300), lines=2), max_side=1400)
    assert any("low resolution" in w for w in rep["warnings"])

def test_prepare_output_is_decodable_png():
    png, _ = pp.prepare(text_image(), max_side=1400)
    assert cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE) is not None

# ---------- PDF routing (native / scanned / mixed) ----------
def make_pdf(path, kinds):
    doc = pymupdf.open()
    for k in kinds:
        page = doc.new_page()
        if k == "digital":
            page.insert_text((72, 100), "Quarterly report: revenue grew by twelve percent over the previous quarter.", fontsize=12)
        else:   # scanned: text exists only as pixels
            _, buf = cv2.imencode(".png", text_image(size=(800, 500), lines=4))
            page.insert_image(page.rect, stream=buf.tobytes())
    doc.save(path); doc.close()

@pytest.mark.parametrize("kinds,pipeline,routes", [
    (["digital", "digital"], "A", ["native", "native"]),
    (["scanned", "scanned"], "B", ["ocr", "ocr"]),
    (["digital", "scanned", "digital"], "C", ["native", "ocr", "native"]),
])
def test_pdf_pipeline_selection(tmp_path, kinds, pipeline, routes):
    p = tmp_path / "t.pdf"; make_pdf(p, kinds)
    plan = router.plan_document(p, ".pdf")
    assert plan.pipeline == pipeline and [x.route for x in plan.pages] == routes and plan.page_count == len(kinds)

def test_pdf_native_text_and_render(tmp_path):
    p = tmp_path / "m.pdf"; make_pdf(p, ["digital", "scanned"])
    doc = pdf_parser.open_pdf(p)
    assert "revenue grew" in pdf_parser.native_text(doc[0])
    img = pdf_parser.render_page(doc[1], 100)
    assert img.ndim == 3 and img.shape[2] == 3 and img.shape[0] > 300
    doc.close()

def test_pdf_limits_and_errors(tmp_path, monkeypatch):
    p = tmp_path / "t.pdf"; make_pdf(p, ["digital"] * 3)
    monkeypatch.setattr(pdf_parser.config, "MAX_PAGES", 2)
    with pytest.raises(DocumentError, match="limit"):
        pdf_parser.open_pdf(p)
    bad = tmp_path / "bad.pdf"; bad.write_bytes(b"%PDF-1.4 not really")
    with pytest.raises(DocumentError):
        router.plan_document(bad, ".pdf")

def test_assess_text_rejects_garbage():
    assert pdf_parser.assess_text("\ufffd" * 80)[0] is False
    assert pdf_parser.assess_text("hi")[0] is False
    assert pdf_parser.assess_text("This page has plenty of ordinary readable words in it.")[0] is True

# ---------- images ----------
def test_image_plan_and_multiframe_tiff(tmp_path):
    from PIL import Image
    frames = [Image.fromarray(text_image(size=(400, 300), lines=2)[:, :, ::-1]) for _ in range(3)]
    p = tmp_path / "m.tiff"; frames[0].save(p, save_all=True, append_images=frames[1:])
    plan = router.plan_document(p, ".tiff")
    assert plan.page_count == 3 and plan.pipeline == "B" and len(list(image_parser.iter_frames(p))) == 3

def test_exif_orientation_applied(tmp_path):
    from PIL import Image
    im = Image.fromarray(np.zeros((100, 200, 3), np.uint8)); ex = im.getexif(); ex[0x0112] = 6   # rotate 90 CW on display
    p = tmp_path / "o.jpg"; im.save(p, exif=ex)
    assert next(image_parser.iter_frames(p)).shape[:2] == (200, 100)

def test_corrupt_image_is_a_clean_error(tmp_path):
    p = tmp_path / "x.png"; p.write_bytes(b"\x89PNG not an image")
    with pytest.raises(DocumentError):
        router.plan_document(p, ".png")

# ---------- DOCX / MD / TXT ----------
def make_docx(path):
    d = DocxDocument(); d.add_heading("Annual Report", 1); d.add_paragraph("Revenue increased steadily.")
    t = d.add_table(rows=2, cols=2); t.cell(0, 0).text, t.cell(0, 1).text, t.cell(1, 0).text, t.cell(1, 1).text = "Region", "Sales", "North", "42"
    d.save(path)

def test_docx_parsed_with_docling_preserves_structure(tmp_path):
    p = tmp_path / "a.docx"; make_docx(p)
    r = docx_parser.parse_docx(p)
    assert r["parser"] == "docling", r["warnings"]
    assert "Annual Report" in r["text"] and "Revenue increased" in r["text"] and "North" in r["text"] and "42" in r["text"]

def test_docx_fallback_reports_parser_honestly(tmp_path, monkeypatch):
    p = tmp_path / "a.docx"; make_docx(p)
    import builtins; real = builtins.__import__
    monkeypatch.setattr(builtins, "__import__", lambda n, *a, **k: (_ for _ in ()).throw(ImportError("x")) if n.startswith("docling") else real(n, *a, **k))
    r = docx_parser.parse_docx(p)
    assert r["parser"] == "python-docx" and any("Docling not used" in w for w in r["warnings"])
    assert "# Annual Report" in r["text"] and "| North | 42 |" in r["text"]

def test_docx_corrupt(tmp_path):
    p = tmp_path / "b.docx"; p.write_bytes(b"PK not a zip")
    with pytest.raises(DocumentError):
        docx_parser.parse_docx(p)

def test_markdown_and_text_decoding(tmp_path):
    md = tmp_path / "a.md"; md.write_text("# Title\n\nbody\n\n## Sub\n", encoding="utf-8")
    r = text_parser.parse_text_file(md, ".md")
    assert r["text"] == "# Title\n\nbody\n\n## Sub\n" and r["headings"] == 2        # text is returned unchanged
    t = tmp_path / "a.txt"; t.write_bytes("café".encode("cp1252"))
    r = text_parser.parse_text_file(t, ".txt")
    assert r["text"] == "café" and r["encoding"] == "cp1252" and r["warnings"]
    u = tmp_path / "u.txt"; u.write_bytes("\ufeffhello".encode("utf-8"))
    assert text_parser.parse_text_file(u, ".txt")["text"] == "hello"

def test_plans_for_non_paginated_formats(tmp_path):
    p = tmp_path / "a.docx"; make_docx(p)
    plan = router.plan_document(p, ".docx")
    assert plan.pipeline == "A" and plan.page_count is None and not plan.needs_ocr

def test_router_never_modifies_original(tmp_path):
    p = tmp_path / "t.pdf"; make_pdf(p, ["digital", "scanned"])
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    router.plan_document(p, ".pdf"); pdf_parser.render_page(pdf_parser.open_pdf(p)[1], 100)
    assert hashlib.sha256(p.read_bytes()).hexdigest() == h
