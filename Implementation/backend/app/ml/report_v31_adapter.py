"""Live web adapter for the experimental report-v3.1 candidate.

The offline V3.1 pipeline predicts one rating per ADHS-ZEBRA criterion.  The
interactive web application, however, consumes evidence-bound ``Annotation``
objects.  This module bridges both contracts without changing PDF/OCR handling:

1. run the frozen V2.5.3 report baseline;
2. extract rating-free V3 evidence and one embedding batch;
3. apply the portable V3.1 classifier artifact;
4. optionally honor a frozen artifact's adjudication policy;
5. map every positive criterion to one exact source span for the existing UI.

Candidate artifacts are accepted only after the operator explicitly enables
them.  This is a presentation/demo path, not a formal lockbox runner.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from app.core.labels import COMPETENCE_DEFINITIONS, SYMPTOM_DEFINITIONS
from app.ml.report_v3 import (
    V3_EMBEDDING_DIM,
    V3_EMBEDDING_PROJECTION,
    build_report_v3_evidence_messages,
    build_v3_embedding_text,
    build_v3_feature_vector,
    project_embedding,
    validate_report_v3_adjudication_response,
    validate_report_v3_evidence_response,
)
from app.ml.report_v31 import (
    REPORT_V31_PIPELINE,
    build_report_v31_adjudication_messages,
    predict_v31,
    should_adjudicate_v31,
    validate_v31_artifact,
)
from app.schemas.report import AnalysisCategory, Annotation, ValenceType


REPORT_PIPELINE_LEGACY = "legacy"
REPORT_PIPELINE_V31_DEMO = "v31_demo"
REPORT_V31_DEMO_ADAPTER_VERSION = "report-v3.1-demo-adapter-1"
DEFAULT_V31_ARTIFACT_PATH = (
    "/code/evaluation_results/report_v3_1_candidate_20260726a.json"
)


def _environment_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be true or false, got {value!r}")


def configured_report_pipeline() -> str:
    """Return the explicitly configured live inference path."""
    value = os.getenv("REPORT_PIPELINE", REPORT_PIPELINE_LEGACY).strip().lower()
    aliases = {
        "sentence_v1": REPORT_PIPELINE_LEGACY,
        "v31": REPORT_PIPELINE_V31_DEMO,
        "report-v3.1": REPORT_PIPELINE_V31_DEMO,
    }
    value = aliases.get(value, value)
    if value not in {REPORT_PIPELINE_LEGACY, REPORT_PIPELINE_V31_DEMO}:
        raise ValueError(
            "REPORT_PIPELINE must be 'legacy' or 'v31_demo', "
            f"got {value!r}"
        )
    return value


@dataclass(frozen=True)
class V31DemoPrediction:
    annotations: list[Annotation]
    symptom_predictions: dict[str, int]
    competence_predictions: dict[str, int]
    criterion_details: dict[str, dict[str, dict[str, Any]]]
    pipeline_version: str
    model_metadata: dict[str, Any]


class V31DemoAdapter:
    """Apply a portable V3.1 artifact to one uploaded report."""

    def __init__(
        self,
        artifact_path: str | Path | None = None,
        *,
        engine: Any | None = None,
        allow_candidate: bool | None = None,
    ) -> None:
        self.artifact_path = Path(
            artifact_path
            or os.getenv("REPORT_V31_ARTIFACT_PATH", DEFAULT_V31_ARTIFACT_PATH)
        )
        self._engine = engine
        self.allow_candidate = (
            _environment_flag("REPORT_V31_ALLOW_CANDIDATE", False)
            if allow_candidate is None
            else bool(allow_candidate)
        )
        self._artifact: dict[str, Any] | None = None
        self._artifact_sha256: str | None = None
        self._load_lock = threading.Lock()

    @property
    def engine(self) -> Any:
        if self._engine is None:
            from app.ml.inference_llm import adhd_engine

            self._engine = adhd_engine
        return self._engine

    def _load_artifact(self) -> dict[str, Any]:
        if self._artifact is not None:
            return self._artifact
        with self._load_lock:
            if self._artifact is not None:
                return self._artifact
            try:
                raw_bytes = self.artifact_path.read_bytes()
            except FileNotFoundError as exc:
                raise RuntimeError(
                    "V3.1 artifact not found at "
                    f"{self.artifact_path}. Set REPORT_V31_ARTIFACT_PATH."
                ) from exc
            try:
                parsed = json.loads(raw_bytes.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RuntimeError(
                    f"V3.1 artifact is not valid UTF-8 JSON: {self.artifact_path}"
                ) from exc
            artifact = validate_v31_artifact(
                parsed,
                allow_candidate=self.allow_candidate,
            )
            if (
                artifact.get("artifact_status") == "candidate_after_nested_cv"
                and not self.allow_candidate
            ):
                raise RuntimeError(
                    "The configured V3.1 artifact is an experimental candidate. "
                    "Set REPORT_V31_ALLOW_CANDIDATE=true only for the Midterm demo."
                )
            embedding = artifact.get("embedding", {})
            if embedding.get("projection") != V3_EMBEDDING_PROJECTION:
                raise ValueError("V3.1 artifact uses an unsupported embedding projection")
            if int(embedding.get("projected_dim", -1)) != V3_EMBEDDING_DIM:
                raise ValueError("V3.1 artifact uses an unsupported projected dimension")
            embedding_model = str(embedding.get("model", "")).strip()
            if not embedding_model:
                raise ValueError("V3.1 artifact does not identify its embedding model")
            configured_model = os.getenv("KI_TOOLBOX_EMBEDDING_MODEL", "").strip()
            if configured_model and configured_model != embedding_model:
                raise ValueError(
                    "KI_TOOLBOX_EMBEDDING_MODEL differs from the model stored "
                    "in the V3.1 artifact"
                )
            self._artifact = artifact
            self._artifact_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        return self._artifact

    def validate_configuration(self) -> dict[str, Any]:
        """Validate local runtime inputs without making a remote model call."""
        artifact = self._load_artifact()
        # Older V3.1 artifacts were fitted with Qwen upstream responses.
        training_models = artifact.get("upstream_models") or {
            "baseline": "kit.qwen3.5-397b-A17b",
            "evidence": "kit.qwen3.5-397b-A17b",
        }
        active_model = self.engine.client.model
        upstream_matches = all(training_models.get(role) == active_model for role in ("baseline", "evidence"))
        return {
            "upstream_compatibility": {
                "current_model": active_model,
                "training_models": training_models,
                "status": "training_identifiers_match" if upstream_matches else "unvalidated_model_change",
                "underlying_alias_version_verified": False,
                "note": "Prior CV metrics do not validate a different upstream model. Aliases can change their backend.",
            },
            "pipeline": REPORT_V31_DEMO_ADAPTER_VERSION,
            "model_pipeline": REPORT_V31_PIPELINE,
            "artifact_status": artifact["artifact_status"],
            "artifact_sha256": self._artifact_sha256,
            "feature_set": artifact["feature_set"],
            "embedding_model": artifact["embedding"]["model"],
            "adjudication_policy": self._adjudication_policy(artifact),
        }

    @staticmethod
    def _adjudication_policy(artifact: dict[str, Any]) -> str:
        if artifact.get("artifact_status") == "candidate_after_nested_cv":
            # The reported nested-CV metrics are the non-adjudicated stack.
            return "disabled_candidate_demo"
        return str(artifact.get("adjudication_policy", {}).get("mode", "disabled"))

    @staticmethod
    def _notify(
        callback: Callable[[float], None] | None,
        fraction: float,
    ) -> None:
        if callback is not None:
            callback(max(0.0, min(1.0, fraction)))

    @staticmethod
    def _valid_span(
        full_text: str,
        spans: Any,
    ) -> dict[str, Any] | None:
        if not isinstance(spans, list):
            return None
        for span in spans:
            if not isinstance(span, dict):
                continue
            try:
                start = int(span["start_offset"])
                end = int(span["end_offset"])
            except (KeyError, TypeError, ValueError):
                continue
            if not 0 <= start < end <= len(full_text):
                continue
            if full_text[start:end] != str(span.get("text", "")):
                continue
            return {
                **span,
                "start_offset": start,
                "end_offset": end,
                "text": full_text[start:end],
            }
        return None

    def _annotation(
        self,
        *,
        full_text: str,
        criterion: str,
        rating: int,
        confidence: float,
        spans: Any,
        valence: ValenceType,
    ) -> Annotation:
        span = self._valid_span(full_text, spans)
        if span is None:
            raise ValueError(
                f"Positive {valence.value} criterion {criterion!r} has no "
                "valid exact-text evidence span"
            )
        category = (
            AnalysisCategory.SYMPTOM
            if valence == ValenceType.SYMPTOM
            else AnalysisCategory.COMPETENCE
        )
        return Annotation(
            id=uuid4(),
            start_offset=span["start_offset"],
            end_offset=span["end_offset"],
            text_segment=span["text"],
            category=category,
            subcategory=criterion,
            subtype_candidates=[criterion],
            type=valence,
            severity=rating,
            confidence=max(0.0, min(1.0, float(confidence))),
        )

    def _annotations_from_predictions(
        self,
        full_text: str,
        symptom_details: dict[str, dict[str, Any]],
        competence_details: dict[str, dict[str, Any]],
        baseline_symptom_details: dict[str, dict[str, Any]],
    ) -> list[Annotation]:
        annotations: list[Annotation] = []
        for criterion in SYMPTOM_DEFINITIONS:
            detail = symptom_details[criterion]
            rating = int(detail["rating"])
            if rating == 0:
                continue
            spans = detail.get("evidence_spans", [])
            if self._valid_span(full_text, spans) is None:
                # A V3 model disagreement can occasionally retain a positive
                # baseline rating whose exact baseline evidence was not selected
                # by the V3 extractor.  Reuse only that already-validated span.
                spans = baseline_symptom_details.get(criterion, {}).get(
                    "evidence_spans", []
                )
            annotations.append(
                self._annotation(
                    full_text=full_text,
                    criterion=criterion,
                    rating=rating,
                    confidence=float(detail["confidence"]),
                    spans=spans,
                    valence=ValenceType.SYMPTOM,
                )
            )
        for criterion in COMPETENCE_DEFINITIONS:
            detail = competence_details[criterion]
            rating = int(detail["rating"])
            if rating == 0:
                continue
            annotations.append(
                self._annotation(
                    full_text=full_text,
                    criterion=criterion,
                    rating=rating,
                    confidence=float(detail["confidence"]),
                    spans=detail.get("evidence_spans", []),
                    valence=ValenceType.COMPETENCE,
                )
            )
        return sorted(
            annotations,
            key=lambda item: (
                item.start_offset,
                item.end_offset,
                item.type.value,
                item.subcategory,
            ),
        )

    def predict(
        self,
        full_text: str,
        on_progress: Callable[[float], None] | None = None,
    ) -> V31DemoPrediction:
        if not full_text or not full_text.strip():
            raise ValueError("report-v3.1 demo requires a non-empty report text")
        artifact = self._load_artifact()
        engine = self.engine
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
        embedding_model = str(artifact["embedding"]["model"])
        self._notify(on_progress, 0.02)

        baseline = engine.predict_report_criteria_v253(full_text)
        self._notify(on_progress, 0.34)

        raw_evidence = engine.client.chat(
            build_report_v3_evidence_messages(full_text),
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        parsed_evidence = engine._parse_response(raw_evidence)
        evidence = validate_report_v3_evidence_response(
            parsed_evidence,
            full_text,
            raw_evidence,
        )
        self._notify(on_progress, 0.62)

        embedding_inputs = [
            build_v3_embedding_text(criterion, evidence.evidence_details[criterion])
            for criterion in SYMPTOM_DEFINITIONS
        ]
        raw_embeddings = engine.client.embed(
            embedding_inputs,
            model=embedding_model,
        )
        if len(raw_embeddings) != len(SYMPTOM_DEFINITIONS):
            raise ValueError("V3.1 embedding response count differs from criteria")
        source_dims = {len(values) for values in raw_embeddings}
        if len(source_dims) != 1:
            raise ValueError("V3.1 embedding dimensions differ within one report")
        expected_source_dim = int(artifact["embedding"].get("source_dim", -1))
        if expected_source_dim > 0 and source_dims != {expected_source_dim}:
            raise ValueError(
                "V3.1 embedding source dimension differs from the artifact"
            )
        projected = {
            criterion: project_embedding(values)
            for criterion, values in zip(SYMPTOM_DEFINITIONS, raw_embeddings)
        }
        self._notify(on_progress, 0.78)

        model_details: dict[str, dict[str, Any]] = {}
        conflicts: list[dict[str, Any]] = []
        for criterion in SYMPTOM_DEFINITIONS:
            baseline_rating = int(baseline.symptom_predictions[criterion])
            complete_vector = build_v3_feature_vector(
                criterion,
                baseline_rating,
                evidence.evidence_details[criterion],
                projected[criterion],
            )
            prediction = predict_v31(artifact, complete_vector)
            gated, reasons = should_adjudicate_v31(
                baseline_rating,
                prediction,
                evidence.evidence_details[criterion],
                artifact,
            )
            model_details[criterion] = {
                **prediction,
                "baseline_rating": baseline_rating,
                "adjudication_required": gated,
                "gate_reasons": reasons,
            }
            if gated:
                conflicts.append(
                    {
                        "criterion": criterion,
                        "baseline_candidate": baseline_rating,
                        "v31_candidate": int(prediction["rating"]),
                        "v31_probabilities": {
                            key: round(float(value), 6)
                            for key, value in prediction["probabilities"].items()
                        },
                        "gate_reasons": reasons,
                        "extracted_evidence": evidence.evidence_details[criterion],
                    }
                )

        adjudication_policy = self._adjudication_policy(artifact)
        adjudicated: dict[str, dict[str, Any]] = {}
        if conflicts and adjudication_policy == "enabled":
            raw_adjudication = engine.client.chat(
                build_report_v31_adjudication_messages(full_text, conflicts),
                temperature=0.0,
                max_tokens=max_tokens,
                json_mode=True,
                enable_thinking=False,
            )
            parsed_adjudication = engine._parse_response(raw_adjudication)
            adjudicated = validate_report_v3_adjudication_response(
                parsed_adjudication,
                full_text,
                [item["criterion"] for item in conflicts],
            )
        self._notify(on_progress, 0.90)

        symptom_predictions: dict[str, int] = {}
        symptom_details: dict[str, dict[str, Any]] = {}
        uncertainty_threshold = float(
            artifact.get("adjudication_gate", {}).get(
                "uncertainty_threshold", 0.35
            )
        )
        for criterion in SYMPTOM_DEFINITIONS:
            model = model_details[criterion]
            extracted = evidence.evidence_details[criterion]
            if criterion in adjudicated:
                final_rating = int(adjudicated[criterion]["rating"])
                evidence_ids = list(adjudicated[criterion]["evidence_ids"])
                evidence_quotes = list(adjudicated[criterion]["evidence"])
                evidence_spans = list(adjudicated[criterion]["evidence_spans"])
                source = "qwen_adjudicated"
            else:
                final_rating = int(model["rating"])
                evidence_ids = (
                    list(extracted["evidence_ids"]) if final_rating > 0 else []
                )
                evidence_quotes = (
                    list(extracted["evidence"]) if final_rating > 0 else []
                )
                evidence_spans = (
                    list(extracted["evidence_spans"]) if final_rating > 0 else []
                )
                source = "v31_candidate_demo"
            confidence = max(
                float(value) for value in model["probabilities"].values()
            )
            symptom_predictions[criterion] = final_rating
            symptom_details[criterion] = {
                **model,
                "rating": final_rating,
                "pre_adjudication_rating": int(model["rating"]),
                "confidence": confidence,
                "decision_source": source,
                "review_required": bool(
                    model["adjudication_required"]
                    or float(model["uncertainty"]) >= uncertainty_threshold
                ),
                "evidence_ids": evidence_ids,
                "evidence": evidence_quotes,
                "evidence_spans": evidence_spans,
            }

        competence_details = baseline.criterion_details["competencies"]
        annotations = self._annotations_from_predictions(
            full_text,
            symptom_details,
            competence_details,
            baseline.criterion_details["symptoms"],
        )
        self._notify(on_progress, 1.0)
        metadata = {
            **self.validate_configuration(),
            "baseline_pipeline": baseline.prompt_version,
            "gated_criteria": [item["criterion"] for item in conflicts],
            "adjudicated_criteria": list(adjudicated),
            "review_required_count": sum(
                bool(detail["review_required"])
                for detail in symptom_details.values()
            ),
            "symptom_predictions": symptom_predictions,
            "competence_predictions": dict(baseline.competence_predictions),
        }
        return V31DemoPrediction(
            annotations=annotations,
            symptom_predictions=symptom_predictions,
            competence_predictions=dict(baseline.competence_predictions),
            criterion_details={
                "symptoms": symptom_details,
                "competencies": competence_details,
            },
            pipeline_version=REPORT_V31_DEMO_ADAPTER_VERSION,
            model_metadata=metadata,
        )


_adapter: V31DemoAdapter | None = None
_adapter_lock = threading.Lock()


def get_v31_demo_adapter() -> V31DemoAdapter:
    global _adapter
    if _adapter is None:
        with _adapter_lock:
            if _adapter is None:
                _adapter = V31DemoAdapter()
    return _adapter


__all__ = [
    "DEFAULT_V31_ARTIFACT_PATH",
    "REPORT_PIPELINE_LEGACY",
    "REPORT_PIPELINE_V31_DEMO",
    "REPORT_V31_DEMO_ADAPTER_VERSION",
    "V31DemoAdapter",
    "V31DemoPrediction",
    "configured_report_pipeline",
    "get_v31_demo_adapter",
]
