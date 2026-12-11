import logging
import shutil
from io import BytesIO

import pytest

from app import corpus, main, ocr
from conftest import make_pdf

REAL = shutil.which("tesseract") is not None
try:
    import pypdfium2  # noqa: F401
    import pytesseract  # noqa: F401
    from PIL import Image, ImageDraw, ImageFont
    REAL = REAL and True
except ImportError:
    REAL = False

needs_ocr = pytest.mark.skipif(not REAL, reason="tesseract or the OCR python packages are not installed")


@pytest.fixture(autouse=True)
def fresh_log_state():
    ocr._logged.clear()
    yield
    ocr._logged.clear()


def scanned_image() -> "Image.Image":
    image = Image.new("RGB", (900, 200), "white")
    ImageDraw.Draw(image).text((20, 60), "Consumer refund notice", fill="black", font=ImageFont.load_default(size=48))
    return image


def scanned_pdf() -> bytes:
    buffer = BytesIO()
    scanned_image().save(buffer, "PDF")
    return buffer.getvalue()


def test_missing_tesseract_is_skipped_with_one_log_line(monkeypatch, caplog):
    monkeypatch.setattr(ocr.shutil, "which", lambda name: None)
    with caplog.at_level(logging.WARNING, logger="app.ocr"):
        assert ocr.available() is False
        assert ocr.ocr_pdf_pages(b"%PDF-1.4") == []
        assert ocr.ocr_image(b"not an image") is None
    assert [r.getMessage() for r in caplog.records].count("OCR skipped: the tesseract program is not installed or not on PATH.") == 1


def test_image_only_pdf_without_ocr_is_a_clean_error(monkeypatch):
    monkeypatch.setattr(ocr.shutil, "which", lambda name: None)
    with pytest.raises(ValueError):
        corpus.extract_pages_info(b"%PDF-1.4 not a real scan")


def test_text_pdf_never_needs_ocr(monkeypatch):
    monkeypatch.setattr(ocr.shutil, "which", lambda name: None)
    count, pages, used = corpus.extract_pages_info(make_pdf("Section 35 complaint"))
    assert count == 1 and used is False and "complaint" in pages[0][1]


def test_upload_png_without_ocr_still_works(client, monkeypatch):
    monkeypatch.setattr(ocr.shutil, "which", lambda name: None)
    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
        b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    r = client.post("/api/documents", files={"file": ("scan.png", tiny_png, "image/png")})
    assert r.status_code == 201
    assert r.json()["ocr"] is False and r.json()["preview"] in (None, "")


@needs_ocr
def test_real_ocr_reads_image_and_scanned_pdf():
    buffer = BytesIO()
    scanned_image().save(buffer, "PNG")
    assert "refund" in ocr.ocr_image(buffer.getvalue()).lower()
    pages = ocr.ocr_pdf_pages(scanned_pdf())
    assert pages and "refund" in pages[0][1].lower()


@needs_ocr
def test_corpus_import_uses_ocr_for_scans(client):
    r = client.post("/api/corpus/import", data={
        "kind": "statute", "title": "Scanned notice", "court": "Government", "citation": "Scan 1",
        "url": "https://consumeraffairs.gov.in/scan.pdf"}, files={"file": ("scan.pdf", scanned_pdf(), "application/pdf")})
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert body["ocr"] is True and "OCR" in body["ocrNote"] and body["indexed_pages"] == 1
