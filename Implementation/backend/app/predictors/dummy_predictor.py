# backend/app/predictors/dummy_predictor.py
from typing import List

from app.schemas.items import ZebraItem
from app.schemas.prediction import PredictionReport, ReportPrediction, ItemResult
from app.predictors.base import ZebraPredictor


class DummyZebraPredictor(ZebraPredictor):
    """
    Trivial baseline predictor:
    - sets all item ratings to 0
    - leaves evidence empty
    """

    name = "dummy"

    def predict(
        self,
        reports: List[PredictionReport],
        items: List[ZebraItem],
    ) -> List[ReportPrediction]:
        item_ids = [it.id for it in items]
        out: List[ReportPrediction] = []

        for report in reports:
            items_result = {
                iid: ItemResult(rating=0, evidence=[])
                for iid in item_ids
            }
            out.append(
                ReportPrediction(
                    report_id=report.id,
                    items=items_result,
                )
            )

        return out
