# backend/app/schemas/models.py
from typing import List

from pydantic import BaseModel


class ModelCapabilities(BaseModel):
    prediction: bool = False
    summary: bool = False
    ocr: bool = False


class ModelInfo(BaseModel):
    id: str
    label: str
    capabilities: ModelCapabilities


class ModelCatalogResponse(BaseModel):
    models: List[str]
    model_infos: List[ModelInfo]
