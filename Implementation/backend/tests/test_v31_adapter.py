import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app.core import services
from app.core.labels import COMPETENCE_DEFINITIONS, SYMPTOM_DEFINITIONS
from app.core.max_pool_scoring import calculate_study_score_mvp
from app.ml.report_criteria import REPORT_V253_PROMPT_VERSION, ReportCriteriaResult
from app.ml.report_v3 import V3_EMBEDDING_DIM, v3_feature_names
from app.ml.report_v31 import (
    REPORT_V31_ARTIFACT_SCHEMA_VERSION,
    REPORT_V31_PIPELINE,
    v31_feature_indices,
)
from app.ml.report_v31_adapter import (
    REPORT_PIPELINE_LEGACY,
    REPORT_PIPELINE_V31_DEMO,
    REPORT_V31_DEMO_ADAPTER_VERSION,
    V31DemoAdapter,
    V31DemoPrediction,
    configured_report_pipeline,
)
from app.schemas.report import (
    AnalysisCategory,
    Annotation,
    FileFormat,
    ValenceType,
)


class FakeClient:
    model = "kit.qwen3.5-397b-A17b"

    def __init__(self, evidence_response):
        self.evidence_response = evidence_response
        self.chat_calls = []
        self.embed_calls = []

    def chat(self, messages, **kwargs):
        self.chat_calls.append((messages, kwargs))
        return json.dumps(self.evidence_response, ensure_ascii=False)

    def embed(self, texts, model=None):
        self.embed_calls.append((texts, model))
        return [
            [float(index + 1) for index in range(V3_EMBEDDING_DIM)]
            for _ in texts
        ]


class FakeEngine:
    def __init__(self, baseline, evidence_response):
        self.baseline = baseline
        self.client = FakeClient(evidence_response)
        self.baseline_calls = []

    def predict_report_criteria_v253(self, full_text):
        self.baseline_calls.append(full_text)
        return self.baseline

    @staticmethod
    def _parse_response(content):
        return json.loads(content)


def artifact():
    feature_set = "structured_baseline"
    selected = v31_feature_indices(feature_set)
    count = len(selected)

    def binary(intercept):
        return {
            "mean": [0.0] * count,
            "scale": [1.0] * count,
            "coefficients": [[0.0] * count],
            "intercepts": [intercept],
            "classes": [0, 1],
        }

    return {
        "schema_version": REPORT_V31_ARTIFACT_SCHEMA_VERSION,
        "pipeline": REPORT_V31_PIPELINE,
        "artifact_status": "candidate_after_nested_cv",
        "feature_set": feature_set,
        "feature_names": [v3_feature_names()[index] for index in selected],
        "embedding": {
            "model": "kit.qwen3-embedding-8b",
            "source_dim": V3_EMBEDDING_DIM,
            "projection": "signed-feature-hash-v1",
            "projected_dim": V3_EMBEDDING_DIM,
        },
        "models": {
            "direct": {
                "mean": [0.0] * count,
                "scale": [1.0] * count,
                "coefficients": [[0.0] * count for _ in range(3)],
                "intercepts": [2.0, 0.0, 0.0],
                "classes": [0, 1, 2],
            },
            "present": binary(math.log(0.2 / 0.8)),
            "severe_all": binary(math.log(0.1 / 0.9)),
        },
        "decision_rule": {
            "direct_weight": 1.0,
            "class_multipliers": [1.0, 1.0, 1.0],
        },
        "adjudication_gate": {
            "uncertainty_threshold": 0.35,
            "class_boundary_margin": 0.12,
        },
        "adjudication_policy": {"mode": "pending_oof_ablation"},
    }


def baseline_result(report):
    span = {
        "evidence_id": "E001",
        "text": report,
        "start_offset": 0,
        "end_offset": len(report),
    }
    symptoms = {}
    symptom_predictions = {}
    for index, criterion in enumerate(SYMPTOM_DEFINITIONS):
        rating = 2 if index == 0 else 0
        symptom_predictions[criterion] = rating
        symptoms[criterion] = {
            "rating": rating,
            "confidence": 0.91,
            "evidence_ids": ["E001"] if rating else [],
            "evidence": [report] if rating else [],
            "evidence_spans": [span] if rating else [],
        }
    competencies = {}
    competence_predictions = {}
    for index, criterion in enumerate(COMPETENCE_DEFINITIONS):
        rating = 1 if index == 0 else 0
        competence_predictions[criterion] = rating
        competencies[criterion] = {
            "rating": rating,
            "confidence": 0.88,
            "evidence_ids": ["E001"] if rating else [],
            "evidence": [report] if rating else [],
            "evidence_spans": [span] if rating else [],
        }
    return ReportCriteriaResult(
        symptom_predictions=symptom_predictions,
        competence_predictions=competence_predictions,
        criterion_details={
            "symptoms": symptoms,
            "competencies": competencies,
        },
        raw_model_response="baseline",
        prompt_version=REPORT_V253_PROMPT_VERSION,
    )


def evidence_response():
    return {
        "symptoms": [
            {
                "criterion": criterion,
                "evidence": (
                    [
                        {
                            "evidence_id": "E001",
                            "marker_type": "direct",
                            "signal_types": ["frequency", "functional_impact"],
                            "criterion_specificity": "high",
                        }
                    ]
                    if index == 0
                    else []
                ),
            }
            for index, criterion in enumerate(SYMPTOM_DEFINITIONS)
        ]
    }


class V31DemoAdapterTests(unittest.TestCase):
    def test_pipeline_flag_defaults_to_legacy_and_accepts_demo(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(configured_report_pipeline(), REPORT_PIPELINE_LEGACY)
        with patch.dict(
            os.environ,
            {"REPORT_PIPELINE": "v31_demo"},
            clear=True,
        ):
            self.assertEqual(configured_report_pipeline(), REPORT_PIPELINE_V31_DEMO)
        with patch.dict(
            os.environ,
            {"REPORT_PIPELINE": "unknown"},
            clear=True,
        ):
            with self.assertRaisesRegex(ValueError, "REPORT_PIPELINE"):
                configured_report_pipeline()

    def test_candidate_requires_explicit_demo_opt_in(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            path.write_text(json.dumps(artifact()), encoding="utf-8")
            with self.assertRaises(ValueError):
                V31DemoAdapter(
                    path,
                    allow_candidate=False,
                ).validate_configuration()
            status = V31DemoAdapter(
                path,
                allow_candidate=True,
            ).validate_configuration()
        self.assertEqual(status["artifact_status"], "candidate_after_nested_cv")
        self.assertEqual(status["adjudication_policy"], "disabled_candidate_demo")

    def test_live_prediction_runs_baseline_evidence_embedding_and_mapping(self):
        report = "Sie arbeitete häufig ungenau, aber kontrollierte ihre Aufgaben."
        engine = FakeEngine(baseline_result(report), evidence_response())
        progress = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            path.write_text(json.dumps(artifact()), encoding="utf-8")
            adapter = V31DemoAdapter(
                path,
                engine=engine,
                allow_candidate=True,
            )
            predicted = [
                {
                    "rating": 2 if index == 0 else 0,
                    "probabilities": (
                        {"0": 0.05, "1": 0.10, "2": 0.85}
                        if index == 0
                        else {"0": 0.90, "1": 0.07, "2": 0.03}
                    ),
                    "direct_probabilities": {"0": 0.8, "1": 0.1, "2": 0.1},
                    "ordinal_probabilities": {"0": 0.8, "1": 0.1, "2": 0.1},
                    "p_present": 0.2,
                    "p_severe_all": 0.1,
                    "uncertainty": 0.15 if index == 0 else 0.10,
                    "decision_margin": 0.75 if index == 0 else 0.83,
                }
                for index, _ in enumerate(SYMPTOM_DEFINITIONS)
            ]
            with patch(
                "app.ml.report_v31_adapter.predict_v31",
                side_effect=predicted,
            ):
                result = adapter.predict(report, on_progress=progress.append)

        self.assertEqual(engine.baseline_calls, [report])
        self.assertEqual(len(engine.client.chat_calls), 1)
        self.assertEqual(len(engine.client.embed_calls), 1)
        self.assertEqual(
            engine.client.embed_calls[0][1],
            "kit.qwen3-embedding-8b",
        )
        self.assertEqual(len(engine.client.embed_calls[0][0]), 11)
        self.assertEqual(result.pipeline_version, REPORT_V31_DEMO_ADAPTER_VERSION)
        self.assertEqual(result.model_metadata["adjudicated_criteria"], [])
        self.assertEqual(len(result.annotations), 2)
        self.assertEqual(
            {annotation.type for annotation in result.annotations},
            {ValenceType.SYMPTOM, ValenceType.COMPETENCE},
        )
        self.assertEqual(
            calculate_study_score_mvp(result.annotations),
            (2.0, 1.0),
        )
        self.assertEqual(progress[-1], 1.0)

    def test_positive_prediction_without_exact_evidence_is_rejected(self):
        report = "Unauffälliger Bericht."
        baseline = baseline_result(report)
        baseline_symptom = next(iter(SYMPTOM_DEFINITIONS))
        baseline.criterion_details["symptoms"][baseline_symptom][
            "evidence_spans"
        ].clear()
        engine = FakeEngine(baseline, evidence_response())
        response = evidence_response()
        response["symptoms"][0]["evidence"] = []
        engine.client.evidence_response = response
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            path.write_text(json.dumps(artifact()), encoding="utf-8")
            adapter = V31DemoAdapter(
                path,
                engine=engine,
                allow_candidate=True,
            )
            predicted = [
                {
                    "rating": 2 if index == 0 else 0,
                    "probabilities": (
                        {"0": 0.05, "1": 0.10, "2": 0.85}
                        if index == 0
                        else {"0": 0.90, "1": 0.07, "2": 0.03}
                    ),
                    "direct_probabilities": {"0": 0.8, "1": 0.1, "2": 0.1},
                    "ordinal_probabilities": {"0": 0.8, "1": 0.1, "2": 0.1},
                    "p_present": 0.2,
                    "p_severe_all": 0.1,
                    "uncertainty": 0.1,
                    "decision_margin": 0.8,
                }
                for index, _ in enumerate(SYMPTOM_DEFINITIONS)
            ]
            with (
                patch(
                    "app.ml.report_v31_adapter.predict_v31",
                    side_effect=predicted,
                ),
                self.assertRaisesRegex(ValueError, "exact-text evidence"),
            ):
                adapter.predict(report)

    def test_upload_service_uses_v31_scores_and_preserves_result_contract(self):
        report = "Sie arbeitete häufig ungenau."
        file_id = uuid4()
        session_id = uuid4()
        annotation = Annotation(
            id=uuid4(),
            start_offset=0,
            end_offset=len(report),
            text_segment=report,
            category=AnalysisCategory.SYMPTOM,
            subcategory=next(iter(SYMPTOM_DEFINITIONS)),
            type=ValenceType.SYMPTOM,
            severity=2,
            confidence=0.85,
        )
        symptoms = {criterion: 0 for criterion in SYMPTOM_DEFINITIONS}
        symptoms[next(iter(SYMPTOM_DEFINITIONS))] = 2
        competencies = {criterion: 0 for criterion in COMPETENCE_DEFINITIONS}
        prediction = V31DemoPrediction(
            annotations=[annotation],
            symptom_predictions=symptoms,
            competence_predictions=competencies,
            criterion_details={"symptoms": {}, "competencies": {}},
            pipeline_version=REPORT_V31_DEMO_ADAPTER_VERSION,
            model_metadata={"artifact_status": "candidate_after_nested_cv"},
        )

        class Adapter:
            @staticmethod
            def predict(full_text, on_progress=None):
                self.assertEqual(full_text, report)
                if on_progress:
                    on_progress(1.0)
                return prediction

        services.file_store[file_id] = FileFormat(
            session_id=session_id,
            filename="report.txt",
            text_content=report,
            status="pending",
            progress=0,
            meta_year=2,
            meta_is_half_year=False,
            model_type="llm",
        )
        try:
            with (
                patch.dict(
                    os.environ,
                    {"REPORT_PIPELINE": "v31_demo"},
                    clear=False,
                ),
                patch(
                    "app.ml.report_v31_adapter.get_v31_demo_adapter",
                    return_value=Adapter(),
                ),
            ):
                services.process_file(file_id)
            stored = services.file_store[file_id]
            self.assertEqual(stored.status, "done")
            self.assertEqual(
                stored.result.pipeline_version,
                REPORT_V31_DEMO_ADAPTER_VERSION,
            )
            self.assertEqual(stored.result.file_metrics.symptom_score, 2.0)
            self.assertEqual(stored.result.file_metrics.competence_score, 0.0)
            self.assertEqual(
                stored.result.model_metadata["artifact_status"],
                "candidate_after_nested_cv",
            )
        finally:
            services.file_store.pop(file_id, None)


if __name__ == "__main__":
    unittest.main()
