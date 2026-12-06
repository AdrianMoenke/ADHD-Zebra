# backend/app/schemas/report_pdf.py
from typing import Dict, List, Optional
from pydantic import BaseModel
from app.schemas.prediction import ItemResult


class PersonalData(BaseModel):
    """Personal information about the student."""

    patient_id: str = ""
    vorname: str = ""
    nachname: str = ""
    klasse: str = ""
    schule: str = ""
    foerderschwerpunkt: str = ""
    geschlecht: str = ""
    klasse_wiederholt: bool = False


class ReportMeta(BaseModel):
    """Meta information about a single school report."""

    zeugnisart: str = ""
    zeugnisart_custom: Optional[str] = ""
    halbjahr: str = ""
    schuljahr: str = ""
    schuljahr_custom: Optional[str] = ""


class PDFReportItem(BaseModel):
    """
    Single report that goes into the PDF.

    Each report contains:
      - the original text
      - meta information (type, semester, year)
      - all item results (rating + evidence)
    """

    report_id: str
    name: str = ""
    text: str
    meta: Optional[ReportMeta] = None
    items: Dict[str, ItemResult]


class PDFReportSummary(BaseModel):
    """
    Aggregated scoring information for the PDF header
    and the Auswertung section.
    """

    diagnosis: str

    # ZEBRA scores
    symptom_score: float
    competence_score: float
    combination_score: float

    # Raw counts used to build the scores
    num_reports: int
    clinical_count: int
    subclinical_count: int
    neurotypical_count: int

    # Cutoff values used for interpretation
    symptom_cutoff: float
    competence_cutoff: float
    combination_cutoff: float
    notes: str | None = ""
    
    # Model used for prediction
    model_used: str | None = ""
    
    # LLM-generated summary
    llm_summary: str | None = ""


class PDFReportRequest(BaseModel):
    """
    Full payload for the /export-pdf endpoint:
    the edited reports plus the already computed summary.
    """

    reports: List[PDFReportItem]
    summary: PDFReportSummary
    personal_data: Optional[PersonalData] = None
    language: str = "de"  # "de" or "en" - controls PDF language


# ---------------------------------------------------------------------
# Summary generation request
# ---------------------------------------------------------------------

class SummaryItemInput(BaseModel):
    """A single rated item for summary generation."""
    item_id: str
    label: str
    rating: int
    evidence: List[str]


class SummaryPersonalData(BaseModel):
    """Minimal personal data for summary generation."""
    patient_id: Optional[str] = ""
    vorname: Optional[str] = ""
    nachname: Optional[str] = ""


class SummaryRequest(BaseModel):
    """Request body for /generate-summary endpoint."""
    items: List[SummaryItemInput]
    personal_data: Optional[SummaryPersonalData] = None
    diagnosis: Optional[str] = ""
