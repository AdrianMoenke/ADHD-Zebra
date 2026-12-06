# backend/app/schemas/prediction.py
from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class PredictionReport(BaseModel):
    """
    Input format for the prediction endpoint.
    Represents a single school report that should be processed.
    """

    id: str = Field(..., description="Unique identifier for the report.")
    text: str = Field(..., description="Raw school report text.")


class ItemEvidence(BaseModel):
    """
    Internal structure for LLM reasoning:
    rating + supporting evidence lines.
    """

    rating: int = Field(..., description="Discrete rating for this item.")
    evidence: List[str] = Field(
        default_factory=list,
        description="List of supporting snippets taken verbatim from the report.",
    )


class LLMReportResult(BaseModel):
    """
    Optional debug container that mirrors the raw LLM reasoning output:
    per report, per item, rating + evidence.
    """

    report_id: str
    items: Dict[str, ItemEvidence]


class ItemResult(ItemEvidence):
    """
    Public facing item result used in the /predict response.
    Extends ItemEvidence with optional confidence score.
    """

    confidence: Optional[float] = Field(
        default=None,
        description="Confidence score (0.0-1.0). Only populated by predictors that support it (e.g., Qwen).",
        ge=0.0,
        le=1.0,
    )


class ReportPrediction(BaseModel):
    """
    Final prediction output for one report.

    For each report id, we return a mapping from ZEBRA item id
    to rating + evidence.
    """

    report_id: str = Field(..., description="ID of the report this prediction belongs to.")
    items: Dict[str, ItemResult] = Field(
        default_factory=dict,
        description="Mapping from item id to rating + evidence.",
    )


class PredictionRequest(BaseModel):
    """
    Request payload for /predict.
    """

    reports: List[PredictionReport]


class PredictionResponse(BaseModel):
    """
    Full /predict response payload.
    """

    reports: List[ReportPrediction]
