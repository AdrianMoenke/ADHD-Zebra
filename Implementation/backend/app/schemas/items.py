# app/schemas/items.py
from typing import Dict, List
from pydantic import BaseModel



class ZebraItem(BaseModel):
    id: str
    label: str
    description: str
    group: str
    polarity: str  # "N" or "P"
    allowed_values: List[int]
    examples: list[str] | None = None  # new, optional
    rating_guidance: Dict[str, str] | None = None  # optional, per-item rubric


class ZebraItemResponse(BaseModel):
    items: List[ZebraItem]


# -------- Prediction (ML) --------

class ZeugnisInput(BaseModel):
    id: str
    text: str


class ReportPrediction(BaseModel):
    report_id: str
    item_values: Dict[str, int]


class PredictionRequest(BaseModel):
    reports: List[ZeugnisInput]


class PredictionResponse(BaseModel):
    reports: List[ReportPrediction]


# -------- Scoring --------

class ReportScores(BaseModel):
    report_id: str
    item_values: Dict[str, int]


class ScoreRequest(BaseModel):
    reports: List[ReportScores]


class ScoreSummary(BaseModel):
    symptom_score: float
    competence_score: float
    combination_score: float
    thresholds: Dict[str, float]
    flags: Dict[str, bool]
    diagnosis: str
    num_reports: int
    counts: Dict[str, int]


class ScoreResponse(BaseModel):
    summary: ScoreSummary
