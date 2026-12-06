# backend/app/services/document_extraction.py
from __future__ import annotations

import base64
import io
import mimetypes
import os
from dataclasses import dataclass
from typing import List, Optional

from app.llm_client import KIT_MODEL_ENDPOINTS, KitVisionClient, OpenAIVisionClient

try:
    import fitz  # PyMuPDF
except Exception:  # pragma: no cover - optional dependency
    fitz = None

# Optional OCR dependencies - lazy loaded
try:
    import pytesseract
    from PIL import Image
    _TESSERACT_AVAILABLE = True
except ImportError:
    pytesseract = None
    Image = None
    _TESSERACT_AVAILABLE = False

try:
    import torch
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel
    _TROCR_AVAILABLE = True
except ImportError:
    torch = None
    TrOCRProcessor = None
    VisionEncoderDecoderModel = None
    _TROCR_AVAILABLE = False

try:
    from transformers import Qwen2VLForConditionalGeneration, AutoProcessor
    _QWEN_VL_AVAILABLE = True
except ImportError:
    Qwen2VLForConditionalGeneration = None
    AutoProcessor = None
    _QWEN_VL_AVAILABLE = False


MAX_UPLOAD_MB = 20
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_OCR_PAGES = 8
MIN_PDF_TEXT_CHARS = 20

SUPPORTED_IMAGE_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
}

OCR_PROMPT = (
    "Extract all readable text from the image. Preserve line breaks where "
    "they appear. Return plain text only, without commentary or formatting. "
    "Transcribe exactly as written - preserve any spelling errors, incomplete words, or unusual formatting from the original document. Only linebrakes and whitespaces you can set as you see fit."
)

# KIT/Azure models with verified vision capabilities (model key -> label).
# GPT-OSS-120b and Mixtral do NOT support vision and are excluded.
KIT_VISION_MODELS = {
    "KIT-QWEN3-235b": "KIT Qwen3-VL 235B",
    "AZURE-GPT-5": "Azure GPT-5",
    "AZURE-GPT-5-MINI": "Azure GPT-5 Mini",
    "AZURE-GPT-5-NANO": "Azure GPT-5 Nano",
    "AZURE-GPT-5.1": "Azure GPT-5.1",
}

OPENAI_OCR_PREFIX = "openai:"

# New OCR model IDs
TESSERACT_OCR_MODEL_ID = "tesseract"
TROCR_GERMAN_MODEL_ID = "trocr-german"
QWEN_VL_MODEL_ID = "qwen-vl"
HYBRID_OCR_MODEL_ID = "hybrid"


@dataclass
class ExtractedDocument:
    text: str
    source: str
    pages: Optional[int]
    warnings: List[str]
    mime_type: Optional[str]


class DocumentExtractionError(RuntimeError):
    pass


class OcrProvider:
    name: str

    def is_available(self) -> bool:
        raise NotImplementedError

    def ocr_image(self, image_bytes: bytes, mime_type: str) -> str:
        raise NotImplementedError


class GptOssVisionOcrProvider(OcrProvider):
    name = "kit-gpt-oss-120b"

    def __init__(self, client: KitVisionClient) -> None:
        self.client = client

    def is_available(self) -> bool:
        return True

    def ocr_image(self, image_bytes: bytes, mime_type: str) -> str:
        data_url = _build_data_url(image_bytes, mime_type)
        return self.client.extract_text_from_image(
            image_data_url=data_url,
            prompt=OCR_PROMPT,
        )


class OpenAIVisionOcrProvider(OcrProvider):
    name = "openai-vision"

    def __init__(self, client: OpenAIVisionClient) -> None:
        self.client = client

    def is_available(self) -> bool:
        return True

    def ocr_image(self, image_bytes: bytes, mime_type: str) -> str:
        data_url = _build_data_url(image_bytes, mime_type)
        return self.client.extract_text_from_image(
            image_data_url=data_url,
            prompt=OCR_PROMPT,
        )


class TesseractOcrProvider(OcrProvider):
    """
    OCR using Tesseract 5.x with German language pack.
    Best for: Clean scans of printed text.
    Speed: ~1 second per page.
    """
    name = "tesseract"

    def __init__(self, lang: str = "deu") -> None:
        self.lang = lang
        self._config = "--oem 1 --psm 1"  # LSTM engine, auto page segmentation

    def is_available(self) -> bool:
        return _TESSERACT_AVAILABLE

    def ocr_image(self, image_bytes: bytes, mime_type: str) -> str:
        if not _TESSERACT_AVAILABLE:
            raise DocumentExtractionError("Tesseract is not installed.")

        image = Image.open(io.BytesIO(image_bytes))
        if image.mode != "RGB":
            image = image.convert("RGB")

        text = pytesseract.image_to_string(
            image,
            lang=self.lang,
            config=self._config
        )
        return text.strip()


class TrOCRGermanOcrProvider(OcrProvider):
    """
    OCR using TrOCR fine-tuned for German handwriting.
    Best for: Handwritten teacher comments, notes, signatures.
    Speed: ~3-5 seconds per text line.
    """
    name = "trocr-german"
    _model = None
    _processor = None
    _device = None

    def __init__(self) -> None:
        pass

    def is_available(self) -> bool:
        return _TROCR_AVAILABLE and _TESSERACT_AVAILABLE

    def _load_model(self) -> None:
        if TrOCRGermanOcrProvider._model is not None:
            return

        print("[TrOCR] Loading German handwriting model...")
        TrOCRGermanOcrProvider._processor = TrOCRProcessor.from_pretrained(
            "fhswf/TrOCR_german_handwritten"
        )
        TrOCRGermanOcrProvider._model = VisionEncoderDecoderModel.from_pretrained(
            "fhswf/TrOCR_german_handwritten"
        )
        TrOCRGermanOcrProvider._device = "cuda" if torch.cuda.is_available() else "cpu"
        TrOCRGermanOcrProvider._model.to(TrOCRGermanOcrProvider._device)
        TrOCRGermanOcrProvider._model.eval()
        print(f"[TrOCR] Model loaded on {TrOCRGermanOcrProvider._device}")

    def ocr_image(self, image_bytes: bytes, mime_type: str) -> str:
        if not self.is_available():
            raise DocumentExtractionError("TrOCR dependencies not installed.")

        self._load_model()

        image = Image.open(io.BytesIO(image_bytes))
        if image.mode != "RGB":
            image = image.convert("RGB")

        # Use Tesseract to detect text lines, then TrOCR for recognition
        boxes = pytesseract.image_to_data(
            image, lang="deu", output_type=pytesseract.Output.DICT
        )

        # Group words into lines
        lines = []
        current_line = []
        current_line_num = -1

        for i, word in enumerate(boxes["text"]):
            if not word.strip():
                continue
            line_num = boxes["line_num"][i]
            if line_num != current_line_num:
                if current_line:
                    lines.append(current_line)
                current_line = []
                current_line_num = line_num
            current_line.append({
                "left": boxes["left"][i],
                "top": boxes["top"][i],
                "width": boxes["width"][i],
                "height": boxes["height"][i],
            })
        if current_line:
            lines.append(current_line)

        # Process each line with TrOCR
        page_text = []
        for line_boxes in lines:
            if not line_boxes:
                continue

            x1 = min(b["left"] for b in line_boxes) - 10
            y1 = min(b["top"] for b in line_boxes) - 10
            x2 = max(b["left"] + b["width"] for b in line_boxes) + 10
            y2 = max(b["top"] + b["height"] for b in line_boxes) + 10

            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(image.width, x2), min(image.height, y2)

            if x2 <= x1 or y2 <= y1:
                continue

            line_image = image.crop((x1, y1, x2, y2))

            pixel_values = self._processor(
                line_image, return_tensors="pt"
            ).pixel_values.to(self._device)

            with torch.no_grad():
                generated_ids = self._model.generate(pixel_values, max_length=128)

            text = self._processor.batch_decode(
                generated_ids, skip_special_tokens=True
            )[0]
            page_text.append(text)

        return "\n".join(page_text)


class QwenVLOcrProvider(OcrProvider):
    """
    OCR using Qwen2.5-VL Vision-Language Model.
    Best for: Mixed printed/handwritten, photos, poor quality scans.
    Speed: ~10-15 seconds per page.
    """
    name = "qwen-vl"
    _model = None
    _processor = None

    def __init__(self, use_quantization: bool = True) -> None:
        self.use_quantization = use_quantization

    def is_available(self) -> bool:
        return _QWEN_VL_AVAILABLE and _TROCR_AVAILABLE  # needs torch

    def _load_model(self) -> None:
        if QwenVLOcrProvider._model is not None:
            return

        print("[Qwen2.5-VL] Loading model...")
        model_name = "Qwen/Qwen2-VL-2B-Instruct"

        if self.use_quantization:
            try:
                from transformers import BitsAndBytesConfig
                quantization_config = BitsAndBytesConfig(load_in_8bit=True)
                QwenVLOcrProvider._model = Qwen2VLForConditionalGeneration.from_pretrained(
                    model_name,
                    quantization_config=quantization_config,
                    device_map="auto",
                    trust_remote_code=True,
                )
            except ImportError:
                print("[Qwen2.5-VL] bitsandbytes not available, using fp16...")
                QwenVLOcrProvider._model = Qwen2VLForConditionalGeneration.from_pretrained(
                    model_name,
                    torch_dtype=torch.float16,
                    device_map="auto",
                    trust_remote_code=True,
                )
        else:
            QwenVLOcrProvider._model = Qwen2VLForConditionalGeneration.from_pretrained(
                model_name,
                torch_dtype=torch.float16,
                device_map="auto",
                trust_remote_code=True,
            )

        QwenVLOcrProvider._processor = AutoProcessor.from_pretrained(
            model_name, trust_remote_code=True
        )
        print("[Qwen2.5-VL] Model loaded")

    def ocr_image(self, image_bytes: bytes, mime_type: str) -> str:
        if not self.is_available():
            raise DocumentExtractionError("Qwen-VL dependencies not installed.")

        self._load_model()

        image = Image.open(io.BytesIO(image_bytes))
        if image.mode != "RGB":
            image = image.convert("RGB")

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": image},
                    {"type": "text", "text": (
                        "Transcribe all text from this German document exactly as written. "
                        "Include all text, maintaining the original structure. "
                        "Pay attention to German umlauts (ä, ö, ü) and ß. "
                        "Output only the transcribed text."
                    )},
                ],
            }
        ]

        text_prompt = self._processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )

        inputs = self._processor(
            text=[text_prompt],
            images=[image],
            padding=True,
            return_tensors="pt",
        )
        inputs = inputs.to(self._model.device)

        with torch.no_grad():
            output_ids = self._model.generate(**inputs, max_new_tokens=2048, do_sample=False)

        generated_ids = output_ids[:, inputs.input_ids.shape[1]:]
        text = self._processor.batch_decode(
            generated_ids, skip_special_tokens=True, clean_up_tokenization_spaces=False
        )[0]

        return text.strip()


class HybridOcrProvider(OcrProvider):
    """
    Hybrid OCR: Tesseract for high-confidence text, TrOCR for the rest.
    Best for: Documents with mixed printed and handwritten content.
    """
    name = "hybrid"
    _trocr_model = None
    _trocr_processor = None
    _device = None

    def __init__(self, confidence_threshold: int = 60) -> None:
        self.confidence_threshold = confidence_threshold

    def is_available(self) -> bool:
        return _TROCR_AVAILABLE and _TESSERACT_AVAILABLE

    def _load_trocr_model(self) -> None:
        if HybridOcrProvider._trocr_model is not None:
            return

        print("[Hybrid] Loading TrOCR model...")
        HybridOcrProvider._trocr_processor = TrOCRProcessor.from_pretrained(
            "fhswf/TrOCR_german_handwritten"
        )
        HybridOcrProvider._trocr_model = VisionEncoderDecoderModel.from_pretrained(
            "fhswf/TrOCR_german_handwritten"
        )
        HybridOcrProvider._device = "cuda" if torch.cuda.is_available() else "cpu"
        HybridOcrProvider._trocr_model.to(HybridOcrProvider._device)
        HybridOcrProvider._trocr_model.eval()
        print(f"[Hybrid] TrOCR model loaded on {HybridOcrProvider._device}")

    def ocr_image(self, image_bytes: bytes, mime_type: str) -> str:
        if not self.is_available():
            raise DocumentExtractionError("Hybrid OCR dependencies not installed.")

        self._load_trocr_model()

        image = Image.open(io.BytesIO(image_bytes))
        if image.mode != "RGB":
            image = image.convert("RGB")

        data = pytesseract.image_to_data(
            image, lang="deu", output_type=pytesseract.Output.DICT
        )

        page_text = []
        current_line = []
        current_line_num = -1

        for i, word in enumerate(data["text"]):
            if not word.strip():
                continue

            line_num = data["line_num"][i]
            conf = int(data["conf"][i])

            if line_num != current_line_num:
                if current_line:
                    page_text.append(" ".join(current_line))
                current_line = []
                current_line_num = line_num

            if conf >= self.confidence_threshold:
                current_line.append(word)
            else:
                # Low confidence: use TrOCR
                x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
                pad = 5
                x1, y1 = max(0, x - pad), max(0, y - pad)
                x2, y2 = min(image.width, x + w + pad), min(image.height, y + h + pad)

                if x2 <= x1 or y2 <= y1:
                    current_line.append(word)
                    continue

                word_image = image.crop((x1, y1, x2, y2))
                pixel_values = self._trocr_processor(
                    word_image, return_tensors="pt"
                ).pixel_values.to(self._device)

                with torch.no_grad():
                    gen_ids = self._trocr_model.generate(pixel_values, max_length=32)

                trocr_word = self._trocr_processor.batch_decode(
                    gen_ids, skip_special_tokens=True
                )[0]
                current_line.append(trocr_word.strip() or word)

        if current_line:
            page_text.append(" ".join(current_line))

        return "\n".join(page_text)


@dataclass(frozen=True)
class OcrModelInfo:
    id: str
    label: str


_OCR_PROVIDERS: dict[str, OcrProvider] = {}


def _openai_model_name() -> str:
    model = (
        os.getenv("OPENAI_OCR_MODEL")
        or os.getenv("OPENAI_MINI_MODEL")
        or "gpt-5-mini"
    ).strip()
    return model or "gpt-5-mini"


def _openai_model_id() -> str:
    return f"{OPENAI_OCR_PREFIX}{_openai_model_name()}"


def _kit_vision_available(model_key: str) -> bool:
    """Check if a specific KIT/Azure vision model is configured and reachable."""
    return bool(os.getenv("KIT-AI-KEY") and KIT_MODEL_ENDPOINTS.get(model_key))


def _openai_ocr_available() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def _tesseract_ocr_available() -> bool:
    """Check if Tesseract is available (pytesseract installed and tesseract binary accessible)."""
    if not _TESSERACT_AVAILABLE:
        return False
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _trocr_german_available() -> bool:
    """Check if TrOCR German is available (requires transformers, torch, and tesseract)."""
    return _TROCR_AVAILABLE and _tesseract_ocr_available()


def _qwen_vl_available() -> bool:
    """Check if Qwen-VL is available (requires transformers and torch)."""
    return _QWEN_VL_AVAILABLE and _TROCR_AVAILABLE  # needs torch from _TROCR_AVAILABLE


def _hybrid_ocr_available() -> bool:
    """Check if Hybrid OCR is available (requires TrOCR and Tesseract)."""
    return _trocr_german_available()


def list_ocr_models() -> List[OcrModelInfo]:
    models: List[OcrModelInfo] = []
    # Local models first (Hybrid is default)
    if _hybrid_ocr_available():
        models.append(OcrModelInfo(id=HYBRID_OCR_MODEL_ID, label="Hybrid (Tesseract + TrOCR)"))
    if _tesseract_ocr_available():
        models.append(OcrModelInfo(id=TESSERACT_OCR_MODEL_ID, label="Tesseract (Printed)"))
    if _trocr_german_available():
        models.append(OcrModelInfo(id=TROCR_GERMAN_MODEL_ID, label="TrOCR German (Handwritten)"))
    if _qwen_vl_available():
        models.append(OcrModelInfo(id=QWEN_VL_MODEL_ID, label="Qwen-VL (Universal)"))
    # Cloud-based KIT/Azure vision models
    for model_key, label in KIT_VISION_MODELS.items():
        if _kit_vision_available(model_key):
            models.append(OcrModelInfo(id=model_key, label=label))
    if _openai_ocr_available():
        model_name = _openai_model_name()
        models.append(OcrModelInfo(id=_openai_model_id(), label=f"OpenAI {model_name}"))
    return models


def _resolve_ocr_model_id(model_id: Optional[str]) -> Optional[str]:
    if not model_id:
        # Default fallback order: Hybrid (local) > Tesseract > TrOCR > KIT vision > OpenAI
        if _hybrid_ocr_available():
            return HYBRID_OCR_MODEL_ID
        if _tesseract_ocr_available():
            return TESSERACT_OCR_MODEL_ID
        if _trocr_german_available():
            return TROCR_GERMAN_MODEL_ID
        for vk in KIT_VISION_MODELS:
            if _kit_vision_available(vk):
                return vk
        if _openai_ocr_available():
            return _openai_model_id()
        if _qwen_vl_available():
            return QWEN_VL_MODEL_ID
        return None

    if model_id in KIT_VISION_MODELS:
        if not _kit_vision_available(model_id):
            raise DocumentExtractionError("Requested OCR model is not available.")
        return model_id

    if model_id.startswith(OPENAI_OCR_PREFIX):
        if not _openai_ocr_available():
            raise DocumentExtractionError("Requested OCR model is not available.")
        return model_id

    if model_id == TESSERACT_OCR_MODEL_ID:
        if not _tesseract_ocr_available():
            raise DocumentExtractionError("Tesseract OCR is not available. Install pytesseract and tesseract-ocr.")
        return model_id

    if model_id == TROCR_GERMAN_MODEL_ID:
        if not _trocr_german_available():
            raise DocumentExtractionError("TrOCR German is not available. Install transformers, torch, and tesseract.")
        return model_id

    if model_id == QWEN_VL_MODEL_ID:
        if not _qwen_vl_available():
            raise DocumentExtractionError("Qwen-VL is not available. Install transformers and torch.")
        return model_id

    if model_id == HYBRID_OCR_MODEL_ID:
        if not _hybrid_ocr_available():
            raise DocumentExtractionError("Hybrid OCR is not available. Install transformers, torch, and tesseract.")
        return model_id

    raise DocumentExtractionError(f"Unknown OCR model '{model_id}'.")


def _create_ocr_provider(model_id: str) -> Optional[OcrProvider]:
    # Cloud-based KIT/Azure vision providers
    if model_id in KIT_VISION_MODELS:
        model_name = KIT_MODEL_ENDPOINTS.get(model_id)
        if not model_name:
            return None
        client = KitVisionClient(model=model_name)
        return GptOssVisionOcrProvider(client)

    if model_id.startswith(OPENAI_OCR_PREFIX):
        model_name = model_id.split(OPENAI_OCR_PREFIX, 1)[1] or _openai_model_name()
        client = OpenAIVisionClient(model=model_name)
        return OpenAIVisionOcrProvider(client)

    # Local providers
    if model_id == TESSERACT_OCR_MODEL_ID:
        return TesseractOcrProvider(lang="deu")

    if model_id == TROCR_GERMAN_MODEL_ID:
        return TrOCRGermanOcrProvider()

    if model_id == QWEN_VL_MODEL_ID:
        return QwenVLOcrProvider(use_quantization=True)

    if model_id == HYBRID_OCR_MODEL_ID:
        return HybridOcrProvider(confidence_threshold=60)

    return None


def get_ocr_provider(model_id: Optional[str] = None) -> Optional[OcrProvider]:
    resolved_id = _resolve_ocr_model_id(model_id)
    if not resolved_id:
        return None

    if resolved_id in _OCR_PROVIDERS:
        return _OCR_PROVIDERS[resolved_id]

    try:
        provider = _create_ocr_provider(resolved_id)
    except Exception:
        return None

    if provider is None:
        return None

    _OCR_PROVIDERS[resolved_id] = provider
    return provider


def get_capabilities() -> dict:
    ocr_available = bool(list_ocr_models())
    pdf_available = fitz is not None
    return {
        "image_ocr_available": ocr_available,
        "pdf_ocr_available": ocr_available and pdf_available,
        "pdf_text_available": pdf_available,
        "max_file_size_mb": MAX_UPLOAD_MB,
    }


def extract_document_bytes(
    data: bytes,
    filename: Optional[str],
    mime_type: Optional[str],
    ocr_model: Optional[str] = None,
) -> ExtractedDocument:
    if not data:
        raise DocumentExtractionError("Empty file.")

    normalized_mime = _normalize_mime_type(mime_type, filename)
    if _is_pdf(normalized_mime, filename):
        return _extract_pdf(data, normalized_mime, ocr_model)
    if _is_supported_image(normalized_mime, filename):
        return _extract_image(data, normalized_mime, ocr_model)

    raise DocumentExtractionError("Unsupported file type.")


def _extract_pdf(
    data: bytes,
    mime_type: Optional[str],
    ocr_model: Optional[str],
) -> ExtractedDocument:
    warnings: List[str] = []

    if fitz is None:
        raise DocumentExtractionError("PDF extraction unavailable (PyMuPDF not installed).")

    doc = fitz.open(stream=data, filetype="pdf")
    page_count = doc.page_count

    text = _extract_pdf_text(doc)
    if len(text.strip()) >= MIN_PDF_TEXT_CHARS:
        return ExtractedDocument(
            text=text,
            source="pdf-text",
            pages=page_count,
            warnings=warnings,
            mime_type=mime_type,
        )

    ocr_provider = get_ocr_provider(ocr_model)
    if ocr_provider is None:
        warnings.append("OCR unavailable; returning empty PDF text.")
        return ExtractedDocument(
            text=text,
            source="pdf-text",
            pages=page_count,
            warnings=warnings,
            mime_type=mime_type,
        )

    ocr_text = _ocr_pdf_pages(doc, ocr_provider, warnings)
    return ExtractedDocument(
        text=ocr_text,
        source="pdf-ocr",
        pages=page_count,
        warnings=warnings,
        mime_type=mime_type,
    )


def _extract_pdf_text(doc) -> str:
    parts: List[str] = []
    for page in doc:
        page_text = page.get_text("text") or ""
        if page_text.strip():
            parts.append(page_text.strip())
    return "\n\n".join(parts)


def _ocr_pdf_pages(doc, ocr_provider: OcrProvider, warnings: List[str]) -> str:
    page_count = doc.page_count
    pages_to_ocr = min(page_count, MAX_OCR_PAGES)

    if page_count > pages_to_ocr:
        warnings.append(
            f"OCR limited to first {pages_to_ocr} pages out of {page_count}."
        )

    parts: List[str] = []
    for page_index in range(pages_to_ocr):
        page = doc.load_page(page_index)
        pix = page.get_pixmap(dpi=200)
        image_bytes = pix.tobytes("png")
        text = ocr_provider.ocr_image(image_bytes, "image/png")
        if text.strip():
            parts.append(text.strip())

    return "\n\n".join(parts)


def _extract_image(
    data: bytes,
    mime_type: Optional[str],
    ocr_model: Optional[str],
) -> ExtractedDocument:
    ocr_provider = get_ocr_provider(ocr_model)
    if ocr_provider is None:
        raise DocumentExtractionError("Image OCR is not available.")

    normalized = mime_type or "image/png"
    text = ocr_provider.ocr_image(data, normalized)
    return ExtractedDocument(
        text=text,
        source="image-ocr",
        pages=None,
        warnings=[],
        mime_type=normalized,
    )


def _is_pdf(mime_type: Optional[str], filename: Optional[str]) -> bool:
    if mime_type and mime_type.lower() == "application/pdf":
        return True
    if filename and filename.lower().endswith(".pdf"):
        return True
    return False


def _is_supported_image(mime_type: Optional[str], filename: Optional[str]) -> bool:
    if mime_type and mime_type.lower() in SUPPORTED_IMAGE_MIME_TYPES:
        return True
    if filename:
        ext = filename.lower().split(".")[-1]
        return ext in {"png", "jpg", "jpeg", "webp"}
    return False


def _normalize_mime_type(
    mime_type: Optional[str], filename: Optional[str]
) -> Optional[str]:
    if mime_type:
        return mime_type.lower()
    if filename:
        guessed, _ = mimetypes.guess_type(filename)
        if guessed:
            return guessed.lower()
    return None


def _build_data_url(image_bytes: bytes, mime_type: str) -> str:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"
