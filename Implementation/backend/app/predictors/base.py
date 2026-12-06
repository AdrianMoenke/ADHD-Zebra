# backend/app/predictors/base.py
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

from app.schemas.items import ZebraItem
from app.schemas.prediction import PredictionReport, ReportPrediction


class ZebraPredictor(ABC):
    """
    Abstract base class for every ZEBRA prediction backend.

    A predictor receives:
      - a list of raw reports (PredictionReport)
      - the full list of ZEBRA items

    It must output:
      - a list of ReportPrediction objects (per-item rating + evidence).
    """

    name: str

    @abstractmethod
    def predict(
        self,
        reports: List[PredictionReport],
        items: List[ZebraItem],
    ) -> List[ReportPrediction]:
        """
        Produce item ratings (and optionally evidence) for each report.

        Parameters:
            reports: Incoming raw school reports (id + text).
            items: List of ZEBRA item definitions.

        Returns:
            A list of ReportPrediction objects, one per report.
        """
        raise NotImplementedError
