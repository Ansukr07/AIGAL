"""Optional OCR for scanned PDFs and images.

Needs the Tesseract program plus `pip install -r requirements-ocr.txt`. When either is missing every
function here returns an empty result and logs one clear line, so uploads and imports keep working
exactly as before. OCR text can contain mistakes: it is for reading and search, not a verified copy.
"""
import logging
import os
import shutil
from io import BytesIO

logger = logging.getLogger(__name__)
MAX_OCR_PAGES = int(os.getenv('AIGAL_OCR_MAX_PAGES', '20'))
OCR_TIMEOUT_SECONDS = 60
_logged: set[str] = set()


def _log_once(key: str, message: str) -> None:
    if key not in _logged:
        _logged.add(key)
        logger.warning(message)


def _load():
    """Return (pytesseract, pypdfium2, PIL.Image) or None when OCR cannot run."""
    if shutil.which('tesseract') is None:
        _log_once('binary', 'OCR skipped: the tesseract program is not installed or not on PATH.')
        return None
    try:
        import pypdfium2
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        _log_once('python', f'OCR skipped: install requirements-ocr.txt ({exc.name} is missing).')
        return None
    return pytesseract, pypdfium2, Image


def available() -> bool:
    return _load() is not None


def languages(pytesseract) -> str:
    """AIGAL_OCR_LANGS (default eng+hin+kan), limited to the language packs that are installed."""
    wanted = os.getenv('AIGAL_OCR_LANGS', 'eng+hin+kan').split('+')
    try:
        installed = set(pytesseract.get_languages(config=''))
    except Exception:  # noqa: BLE001 - fall back to English
        installed = {'eng'}
    chosen = [lang for lang in wanted if lang in installed]
    return '+'.join(chosen) if chosen else 'eng'


def _recognize(modules, image) -> str:
    pytesseract = modules[0]
    return pytesseract.image_to_string(image, lang=languages(pytesseract), timeout=OCR_TIMEOUT_SECONDS).strip()


def ocr_image(content: bytes) -> str | None:
    """Text from a PNG/JPG, or None when OCR is unavailable or finds nothing."""
    modules = _load()
    if modules is None:
        return None
    try:
        with modules[2].open(BytesIO(content)) as image:
            text = _recognize(modules, image.convert('RGB'))
    except Exception as exc:  # noqa: BLE001 - never break an upload because OCR failed
        _log_once('image-error', f'OCR failed on an image and was skipped: {type(exc).__name__}')
        return None
    return text or None


def ocr_pdf_pages(content: bytes, max_pages: int = MAX_OCR_PAGES) -> list[tuple[int, str]]:
    """OCR the first pages of an image-only PDF as (page_number, text); empty when unavailable."""
    modules = _load()
    if modules is None:
        return []
    pages: list[tuple[int, str]] = []
    try:
        document = modules[1].PdfDocument(content)
        for index in range(min(len(document), max_pages)):
            image = document[index].render(scale=2).to_pil().convert('RGB')
            text = ' '.join(_recognize(modules, image).split())[:5000]
            if text:
                pages.append((index + 1, text))
    except Exception as exc:  # noqa: BLE001 - keep whatever pages were read
        _log_once('pdf-error', f'OCR failed on a PDF and was skipped: {type(exc).__name__}')
    return pages
