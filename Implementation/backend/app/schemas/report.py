from enum import Enum
from typing import Any, Dict, List, Optional, Literal
from uuid import UUID
from pydantic import BaseModel, Field, model_validator



class Status(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class FileFormat(BaseModel):
    session_id: UUID
    filename: str
    text_content: str = ""
    status: Status
    progress: int
    result: Optional[dict] = None
    meta_year: int  
    meta_is_half_year: bool
    model_type: str = "llm"
    # Raw-Daten für die Text-Extraktion im Background-Task (OCR etc.)
    raw_bytes: Optional[bytes] = None
    content_type: Optional[str] = None
    # Fehlermeldung, falls die Verarbeitung fehlschlägt (z. B. unlesbares PDF)
    error_message: Optional[str] = None



# --- 1. Domain Enums (Studien-Konformität) ---



class AnalysisCategory(str, Enum):
    # Hauptkategorien nach Studie
    SYMPTOM = "Symptom"
    COMPETENCE = "Competence"
    IRRELEVANT = "Irrelevant"
    
    # Deprecated / Legacy (Frontend Mapping required) fixed later!
    INATTENTION = "Inattention" 
    HYPERACTIVITY = "Hyperactivity"
    IMPULSIVITY = "Impulsivity"


class SymptomSubtype(str, Enum):
    """
    Subkriterien für Symptome (Unaufmerksamkeit + H/I) nach ICD-10/DSM-5.
    Referenz: Waltereit 2024
    """
    # Unaufmerksamkeit (Inattention)
    A1A_CARELESS = "A1a"
    A1B_SUSTAINED = "A1b"
    A1C_LISTENING = "A1c"
    A1D_INSTRUCTIONS = "A1d"
    A1E_ORGANIZATION = "A1e"
    A1F_MENTAL_EFFORT = "A1f"
    A1G_LOSING_THINGS = "A1g"
    A1H_DISTRACTED = "A1h"
    A1I_FORGETFUL = "A1i"
    
    # Hyperaktivität / Impulsivität (H/I) - Bisher Top-Level, jetzt Subtype
    HYPERACTIVITY = "Hyperactivity"
    IMPULSIVITY = "Impulsivity"

    # Fallback
    GENERAL = "General"

class ValenceType(str, Enum):
    SYMPTOM = "symptom"       # Defizitorientiert (0-2)
    COMPETENCE = "competence" # Ressourcenorientiert (0-1)
    IRRELEVANT = "irrelevant"

# --- 2. Sub-Models ---




class Annotation(BaseModel):
    id: UUID
    start_offset: int
    end_offset: int
    text_segment: str

    category: AnalysisCategory
    subcategory: str = Field(default="-", description="-")
    subtype_candidates: List[str] = Field(default_factory=list, description="List of top-k candidates")

    type: ValenceType
    severity: int = Field(..., ge=0, le=2)
    confidence: float
    # Uncertainty Sampling: confidence = self_confidence (Selbsteinschätzung der Mehrheit),
    # abgeschwächt um die Uneinigkeit, siehe inference_llm.UNCERTAINTY_PENALTY
    self_confidence: Optional[float] = None
    consistency: Optional[float] = None
    parse_failures: Optional[int] = None
    n_samples: Optional[int] = None
    is_manual_correction: bool = False

    # Original fields to preserve model prediction on first manual correction
    original_category: Optional[AnalysisCategory] = None
    original_subcategory: Optional[str] = None
    original_severity: Optional[int] = None
    original_type: Optional[ValenceType] = None

    @model_validator(mode='after')
    def validate_score_range(self):
        """
        Setzt die Bewertungsregeln der Studie durch:
        - Symptome: 0 (nicht erwähnt), 1 (subklinisch), 2 (klinisch)
        - Kompetenzen: 0 (nicht erwähnt), 1 (vorhanden)
        Referenz: Waltereit 2024, Seite 5 'Calculation of scores'
        """
        if self.type == ValenceType.COMPETENCE and self.severity > 1:
            raise ValueError(
                f"Competence scores must be 0 or 1. Got {self.severity}. "
                "See Study Waltereit 2024, Page 6."
            )
        return self

class AnnotationUpdate(BaseModel):
    category: Optional[str] = None
    subcategory: Optional[str] = None
    severity: Optional[int] = None
    type: Optional[str] = None
    # Add other fields as necessary

class AnnotationCreate(BaseModel):
    start_offset: int = Field(..., ge=0)
    end_offset: int = Field(..., gt=0)
    text_segment: str
    category: AnalysisCategory
    subcategory: str = "-"
    type: ValenceType
    severity: int = Field(..., ge=0, le=2)

class YearMetric(BaseModel):
    year: int = Field(..., ge=0, le=4)
    # Scores können Float sein (Mittelwerte über mehrere Zeugnisse eines Jahres)
    symptom_score: float = 0.0
    competence_score: float = 0.0
    integrated_index: float = 0.0

class AnalysisContent(BaseModel):
    full_text: str
    annotations: List[Annotation]

class AnalysisMetrics(BaseModel):
    # WICHTIG: Berechnung im Service muss (Symptom - Competence) sein!
    integrated_index: float 
    dominant_subtype: str
    timeline: List[YearMetric]

    avg_symptom_score: float = 0.0
    avg_competence_score: float = 0.0
# --- 3. API Response Models ---

class SingleFileStatus(BaseModel):
    file_id: UUID
    filename: str
    status: Literal["pending", "running", "done", "failed"]
    progress: int
    error_message: Optional[str] = None

class SingleFileResult(BaseModel):
    file_id: UUID
    filename: str
    content: AnalysisContent
    file_metrics: YearMetric
    pipeline_version: str = "sentence-v1"
    model_metadata: Dict[str, Any] = Field(default_factory=dict)

class UploadResponse(BaseModel):
    upload_session_id: UUID
    message: str
    file_ids: List[UUID]

class BatchStatusResponse(BaseModel):
    upload_session_id: UUID
    overall_status: Literal["processing", "completed"]
    overall_progress: int
    files: List[SingleFileStatus]

class BatchResultResponse(BaseModel):
    upload_session_id: UUID
    aggregated_metrics: AnalysisMetrics
    file_results: List[SingleFileResult]
