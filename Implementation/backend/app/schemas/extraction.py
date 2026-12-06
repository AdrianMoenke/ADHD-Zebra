# backend/app/schemas/extraction.py
from typing import List, Optional

from pydantic import BaseModel, Field


class ExtractionResponse(BaseModel):
    text: str
    source: str
    pages: Optional[int] = None
    warnings: List[str] = Field(default_factory=list)
    filename: Optional[str] = None
    mime_type: Optional[str] = None


class CapabilitiesResponse(BaseModel):
    image_ocr_available: bool
    pdf_ocr_available: bool
    pdf_text_available: bool
    max_file_size_mb: int
