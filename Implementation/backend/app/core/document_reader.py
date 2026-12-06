from __future__ import annotations

import json
import os
import re
import tempfile
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

TEXT_LAYER_MIN_CHARS_PER_PAGE = 20
DEFAULT_OCR_LANG = "deu+eng"
DEFAULT_OCR_DPI = 150
DEFAULT_MAX_IMAGE_PIXELS = 20_000_000
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def normalize_extracted_text(text: str) -> str:
    """
    Normalisiert Text aus PDF-Extraktion oder OCR.

    Problem: pypdf (und teils OCR) liefern bei manchen PDFs jedes Wort auf einer
    eigenen Zeile ('Klassengemeinschaft\\n \\neingelebt\\n \\nsollte...'). Das führt
    dazu, dass der Text im Frontend Wort-für-Wort umgebrochen dargestellt wird und
    das LLM unnötig viele Newline-Tokens verarbeiten muss.

    Strategie:
    - Wenn der Text überwiegend aus sehr kurzen "Zeilen" besteht (typisch für das
      Wort-pro-Zeile-Problem), werden ALLE Zeilenumbrüche zu Leerzeichen.
    - Andernfalls bleiben echte Absatzgrenzen (>=2 Zeilenumbrüche) als '\\n\\n'
      erhalten und nur einfache Umbrüche innerhalb eines Absatzes werden
      zusammengefügt.
    - Mehrfache Leerzeichen werden immer auf eines reduziert.
    """
    if not text:
        return text

    # Zeilenenden vereinheitlichen
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # --- Heuristik: Wort-pro-Zeile-Problem erkennen ---
    # Wir betrachten alle nicht-leeren Zeilen. Wenn der Großteil davon nur ein
    # einziges "Wort" enthält, ist das PDF fehlerhaft segmentiert.
    raw_lines = [ln.strip() for ln in text.split("\n")]
    non_empty = [ln for ln in raw_lines if ln]
    if non_empty:
        single_word_lines = sum(1 for ln in non_empty if len(ln.split()) <= 1)
        single_word_ratio = single_word_lines / len(non_empty)
    else:
        single_word_ratio = 0.0

    if single_word_ratio > 0.5:
        # Fehlerhaftes PDF: alle Zeilenumbrüche sind Wort-Trenner -> zu Space
        joined = re.sub(r"\s*\n\s*", " ", text)
        return re.sub(r" {2,}", " ", joined).strip()

    # --- Normalfall: Absatzstruktur erhalten ---
    paragraphs = re.split(r"\n[ \t]*\n+", text)

    cleaned_paragraphs = []
    for para in paragraphs:
        # Einzelne Zeilenumbrüche innerhalb eines Absatzes -> Leerzeichen
        joined = re.sub(r"[ \t]*\n[ \t]*", " ", para)
        # Mehrfache Leerzeichen -> ein Leerzeichen
        joined = re.sub(r"[ \t]{2,}", " ", joined).strip()
        if joined:
            cleaned_paragraphs.append(joined)

    return "\n\n".join(cleaned_paragraphs).strip()



def _decode_text_bytes(data: bytes) -> str:
    """Decode uploaded text-like files robustly."""
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def _configure_tesseract() -> None:
    """Use optional TESSERACT_CMD from .env, mainly useful on Windows."""
    tesseract_cmd = os.getenv("TESSERACT_CMD", "").strip()
    if not tesseract_cmd:
        return

    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    except Exception:
        # The real error will be raised when OCR is called.
        return


def _ocr_image(image, *, lang: str | None = None) -> str:
    """Run OCR on a PIL image with a German/English fallback strategy."""
    _configure_tesseract()

    try:
        import pytesseract
    except ImportError as exc:
        raise ValueError(
            "OCR ist nicht verfügbar, weil 'pytesseract' nicht installiert ist. "
            "Bitte 'pip install -r requirements.txt' ausführen."
        ) from exc

    lang_candidates = []
    requested_lang = (lang or os.getenv("OCR_LANG") or DEFAULT_OCR_LANG).strip()
    if requested_lang:
        lang_candidates.append(requested_lang)
    # Fallbacks for systems without German language data.
    lang_candidates.extend(["deu", "eng", ""])

    last_error: Exception | None = None
    for candidate in dict.fromkeys(lang_candidates):
        try:
            kwargs = {"config": "--psm 6"}
            if candidate:
                kwargs["lang"] = candidate
            return pytesseract.image_to_string(image, **kwargs).strip()
        except Exception as exc:  # pragma: no cover - depends on local tesseract install
            last_error = exc
            continue

    raise ValueError(
        "OCR konnte nicht ausgeführt werden. Bitte Tesseract installieren "
        "und sicherstellen, dass die Sprachdaten 'deu' und/oder 'eng' vorhanden sind. "
        f"Letzter Fehler: {last_error}"
    )


def _render_pdf_page_to_image(pdf_document, page_index: int):
    """Render one PDF page to a PIL image for OCR."""
    try:
        import fitz  # PyMuPDF
        from PIL import Image
    except ImportError as exc:
        raise ValueError(
            "OCR für Bild-PDFs ist nicht verfügbar. Bitte 'pymupdf' und 'pillow' "
            "über 'pip install -r requirements.txt' installieren."
        ) from exc

    dpi = int(os.getenv("OCR_DPI", str(DEFAULT_OCR_DPI)))
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    page = pdf_document.load_page(page_index)
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    return Image.open(BytesIO(pix.tobytes("png")))


def _extract_text_layer_by_page(data: bytes) -> list[str]:
    """Extract text-layer content page by page using pypdf."""
    try:
        reader = PdfReader(BytesIO(data))
    except Exception as exc:
        raise ValueError(f"PDF konnte nicht gelesen werden: {exc}") from exc

    page_texts: list[str] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        page_texts.append(text.strip())
    return page_texts


def _extract_pdf_text(data: bytes) -> str:
    """
    Extract text from PDFs and automatically fall back to OCR for image pages.

    Logic:
    - If a page has enough text-layer content, use that text.
    - If a page has no/too little text-layer content, render it and run OCR.
    - This supports pure text PDFs, pure scanned image PDFs, and mixed PDFs.
    """
    page_texts = _extract_text_layer_by_page(data)

    # Fast path: every page has a usable text layer.
    if page_texts and all(len(t) >= TEXT_LAYER_MIN_CHARS_PER_PAGE for t in page_texts):
        return normalize_extracted_text("\n\n".join(t for t in page_texts if t).strip())

    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise ValueError(
            "Aus dem PDF konnte kein ausreichender Textlayer extrahiert werden. "
            "Für Bild-PDFs wird OCR benötigt. Bitte 'pymupdf', 'pillow' und "
            "'pytesseract' installieren."
        ) from exc

    try:
        pdf_document = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"PDF konnte für OCR nicht geöffnet werden: {exc}") from exc

    extracted_pages: list[str] = []
    try:
        for page_index in range(len(pdf_document)):
            text_layer = page_texts[page_index] if page_index < len(page_texts) else ""

            if len(text_layer) >= TEXT_LAYER_MIN_CHARS_PER_PAGE:
                extracted_pages.append(text_layer.strip())
                continue

            image = _render_pdf_page_to_image(pdf_document, page_index)
            try:
                ocr_text = _ocr_image(image)
            finally:
                image.close()
            if ocr_text.strip():
                extracted_pages.append(ocr_text.strip())
    finally:
        pdf_document.close()

    full_text = "\n\n".join(page for page in extracted_pages if page.strip()).strip()
    if not full_text:
        raise ValueError(
            "Aus dem PDF konnte weder ein Textlayer noch OCR-Text extrahiert werden. "
            "Bitte prüfen, ob Tesseract installiert ist und das PDF lesbare Seiten enthält."
        )

    return normalize_extracted_text(full_text)


def _extract_image_text(data: bytes) -> str:
    """Extract text from a standalone image upload via OCR."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError(
            "OCR für Bilddateien ist nicht verfügbar. Bitte 'pillow' installieren."
        ) from exc

    try:
        source_image = Image.open(BytesIO(data))
        max_pixels = int(os.getenv("MAX_IMAGE_PIXELS", str(DEFAULT_MAX_IMAGE_PIXELS)))
        width, height = source_image.size
        if width * height > max_pixels:
            raise ValueError(
                f"Bildauflösung ist zu groß ({width} x {height} Pixel)."
            )
        image = source_image.convert("RGB")
        source_image.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Bilddatei konnte nicht gelesen werden: {exc}") from exc

    text = _ocr_image(image)
    if not text.strip():
        raise ValueError("Aus der Bilddatei konnte kein OCR-Text extrahiert werden.")
    return normalize_extracted_text(text.strip())


def extract_uploaded_file_text(
    data: bytes,
    filename: str,
    content_type: str | None = None,
) -> str:
    """Return plain text from an uploaded .txt/.pdf/.json/image file."""
    suffix = Path(filename or "").suffix.lower()
    content_type = (content_type or "").lower()

    if suffix == ".pdf" or content_type == "application/pdf":
        return _extract_pdf_text(data)

    if suffix in IMAGE_SUFFIXES or content_type.startswith("image/"):
        return _extract_image_text(data)

    text = _decode_text_bytes(data)

    if suffix == ".json" or "json" in content_type:
        try:
            obj = json.loads(text)

            if isinstance(obj, dict):
                for key in ("text", "full_text", "text_content", "content"):
                    value = obj.get(key)
                    if isinstance(value, str) and value.strip():
                        return value

            return json.dumps(obj, ensure_ascii=False, indent=2)

        except Exception:
            return text

    return text
