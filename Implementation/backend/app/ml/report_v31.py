"""Portable runtime contracts for the report-v3.1 classifier stack.

V3.1 keeps the rating-free V3.0 evidence extraction unchanged.  It combines
three supervised components selected inside nested case-group CV:

* a direct three-class logistic model;
* a binary ``y >= 1`` model trained on every row;
* a binary ``y == 2`` model trained on every row.

The final JSON artifact contains only portable scaler and coefficient values.
Runtime inference therefore does not import numpy or scikit-learn.
"""

from __future__ import annotations

import json
import math
from typing import Any

from app.core.labels import SYMPTOM_DEFINITIONS
from app.ml.report_criteria import (
    SYMPTOM_V251_GUIDANCE,
    build_evidence_catalog,
)
from app.ml.report_v3 import (
    STRUCTURED_FEATURE_NAMES,
    build_v3_feature_vector,
    validate_report_v3_adjudication_response,
    v3_feature_names,
)


REPORT_V31_PIPELINE = "report-v3.1"
REPORT_V31_OOF_PIPELINE = "report-v3.1-oof"
REPORT_V31_OOF_ADJUDICATED_PIPELINE = "report-v3.1-oof-adjudicated"
REPORT_V31_ADJUDICATION_PROMPT_VERSION = "report-v3.1-adjudication-1"
REPORT_V31_ARTIFACT_SCHEMA_VERSION = 1
REPORT_V31_RESULT_SCHEMA_VERSION = 11

FEATURE_SET_NAMES = (
    "structured_baseline",
    "structured_embedding",
    "all",
)


def v31_feature_indices(feature_set: str) -> list[int]:
    """Return stable indices into the complete V3 feature contract."""
    if feature_set not in FEATURE_SET_NAMES:
        raise ValueError(f"Unknown V3.1 feature set: {feature_set}")
    names = v3_feature_names()
    selected: list[int] = []
    for index, name in enumerate(names):
        structured_or_criterion = (
            name in STRUCTURED_FEATURE_NAMES or name.startswith("criterion::")
        )
        if feature_set == "structured_baseline":
            keep = structured_or_criterion or name.startswith("baseline::")
        elif feature_set == "structured_embedding":
            keep = structured_or_criterion or name.startswith("embedding::")
        else:
            keep = True
        if keep:
            selected.append(index)
    if not selected:
        raise AssertionError("V3.1 feature selection produced no features")
    return selected


def select_v31_features(vector: list[float], feature_set: str) -> list[float]:
    expected = len(v3_feature_names())
    if len(vector) != expected:
        raise ValueError(
            f"V3.1 expected {expected} complete features, got {len(vector)}"
        )
    return [float(vector[index]) for index in v31_feature_indices(feature_set)]


def build_v31_feature_vector(
    criterion: str,
    baseline_rating: int,
    evidence_detail: dict[str, Any],
    embedding: list[float],
    feature_set: str,
) -> list[float]:
    complete = build_v3_feature_vector(
        criterion,
        baseline_rating,
        evidence_detail,
        embedding,
    )
    return select_v31_features(complete, feature_set)


def _sigmoid(value: float) -> float:
    if value >= 0:
        exp_value = math.exp(-value)
        return 1.0 / (1.0 + exp_value)
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


def _scaled_scores(model: dict[str, Any], vector: list[float]) -> list[float]:
    mean = model["mean"]
    scale = model["scale"]
    coefficients = model["coefficients"]
    intercepts = model["intercepts"]
    if not (
        len(vector) == len(mean) == len(scale)
        and len(coefficients) == len(intercepts)
        and coefficients
        and all(len(row) == len(vector) for row in coefficients)
    ):
        raise ValueError("V3.1 artifact model dimensions do not match")
    normalized = [
        (float(value) - float(center)) / max(float(spread), 1e-12)
        for value, center, spread in zip(vector, mean, scale)
    ]
    return [
        float(intercept)
        + sum(float(coefficient) * value for coefficient, value in zip(row, normalized))
        for row, intercept in zip(coefficients, intercepts)
    ]


def _softmax(scores: list[float]) -> list[float]:
    maximum = max(scores)
    exponentials = [math.exp(value - maximum) for value in scores]
    total = sum(exponentials)
    return [value / total for value in exponentials]


def _binary_probability(model: dict[str, Any], vector: list[float]) -> float:
    scores = _scaled_scores(model, vector)
    if len(scores) != 1:
        raise ValueError("V3.1 binary model must contain one coefficient row")
    return _sigmoid(scores[0])


def _direct_probabilities(model: dict[str, Any], vector: list[float]) -> list[float]:
    scores = _scaled_scores(model, vector)
    classes = [int(value) for value in model.get("classes", [])]
    if classes != [0, 1, 2] or len(scores) != 3:
        raise ValueError("V3.1 direct model must contain classes 0, 1, 2")
    return _softmax(scores)


def validate_v31_artifact(
    artifact: Any,
    *,
    allow_candidate: bool = False,
) -> dict[str, Any]:
    if not isinstance(artifact, dict):
        raise ValueError("V3.1 artifact must be a JSON object")
    if artifact.get("schema_version") != REPORT_V31_ARTIFACT_SCHEMA_VERSION:
        raise ValueError("Unsupported V3.1 artifact schema_version")
    if artifact.get("pipeline") != REPORT_V31_PIPELINE:
        raise ValueError("Artifact does not belong to report-v3.1")
    status = artifact.get("artifact_status")
    allowed = {"frozen_after_training_and_oof_ablation"}
    if allow_candidate:
        allowed.add("candidate_after_nested_cv")
    if status not in allowed:
        raise ValueError(f"V3.1 artifact has invalid status {status!r}")
    feature_set = str(artifact.get("feature_set", ""))
    expected_names = [
        v3_feature_names()[index] for index in v31_feature_indices(feature_set)
    ]
    if artifact.get("feature_names") != expected_names:
        raise ValueError("V3.1 artifact feature contract differs from this code")
    count = len(expected_names)
    for name, rows in (("direct", 3), ("present", 1), ("severe_all", 1)):
        model = artifact.get("models", {}).get(name)
        if not isinstance(model, dict):
            raise ValueError(f"V3.1 artifact is missing model {name!r}")
        if len(model.get("mean", [])) != count:
            raise ValueError(f"V3.1 artifact {name}/mean has wrong dimension")
        if len(model.get("scale", [])) != count:
            raise ValueError(f"V3.1 artifact {name}/scale has wrong dimension")
        coefficients = model.get("coefficients", [])
        if len(coefficients) != rows or any(len(row) != count for row in coefficients):
            raise ValueError(
                f"V3.1 artifact {name}/coefficients has wrong dimension"
            )
        if len(model.get("intercepts", [])) != rows:
            raise ValueError(f"V3.1 artifact {name}/intercepts has wrong dimension")
    rule = artifact.get("decision_rule", {})
    alpha = float(rule.get("direct_weight", -1))
    if not 0 <= alpha <= 1:
        raise ValueError("Invalid V3.1 direct_weight")
    multipliers = rule.get("class_multipliers", [])
    if len(multipliers) != 3 or any(float(value) <= 0 for value in multipliers):
        raise ValueError("Invalid V3.1 class multipliers")
    policy = artifact.get("adjudication_policy", {})
    if status == "frozen_after_training_and_oof_ablation":
        if policy.get("mode") not in {"enabled", "disabled"}:
            raise ValueError("Frozen V3.1 artifact lacks an adjudication decision")
    return artifact


def predict_v31(
    artifact: dict[str, Any],
    complete_vector: list[float],
) -> dict[str, Any]:
    artifact = validate_v31_artifact(artifact, allow_candidate=True)
    vector = select_v31_features(complete_vector, artifact["feature_set"])
    direct = _direct_probabilities(artifact["models"]["direct"], vector)
    p_present = _binary_probability(artifact["models"]["present"], vector)
    p_severe = _binary_probability(artifact["models"]["severe_all"], vector)

    # Enforce the ordinal relationship P(y=2) <= P(y>=1) without fitting on
    # held-out values.  Both binary models were trained on all training rows.
    p_severe_bounded = min(p_present, p_severe)
    ordinal = [
        1.0 - p_present,
        p_present - p_severe_bounded,
        p_severe_bounded,
    ]
    alpha = float(artifact["decision_rule"]["direct_weight"])
    multipliers = [
        float(value) for value in artifact["decision_rule"]["class_multipliers"]
    ]
    combined = [
        (alpha * direct[index] + (1.0 - alpha) * ordinal[index])
        * multipliers[index]
        for index in range(3)
    ]
    total = sum(combined)
    probabilities = [value / total for value in combined]
    order = sorted(range(3), key=lambda index: probabilities[index], reverse=True)
    rating = order[0]
    uncertainty = 1.0 - probabilities[rating]
    return {
        "rating": rating,
        "probabilities": {
            str(index): probabilities[index] for index in range(3)
        },
        "direct_probabilities": {
            str(index): direct[index] for index in range(3)
        },
        "ordinal_probabilities": {
            str(index): ordinal[index] for index in range(3)
        },
        "p_present": p_present,
        "p_severe_all": p_severe,
        "uncertainty": uncertainty,
        "decision_margin": probabilities[order[0]] - probabilities[order[1]],
    }


def should_adjudicate_v31(
    baseline_rating: int,
    prediction: dict[str, Any],
    evidence_detail: dict[str, Any],
    artifact: dict[str, Any],
) -> tuple[bool, list[str]]:
    gate = artifact.get("adjudication_gate", {})
    reasons: list[str] = []
    rating = int(prediction["rating"])
    uncertainty = float(prediction["uncertainty"])
    margin = float(prediction["decision_margin"])
    if baseline_rating != rating:
        reasons.append("baseline_model_disagreement")
    if uncertainty >= float(gate.get("uncertainty_threshold", 0.35)):
        reasons.append("high_uncertainty")
    if margin <= float(gate.get("class_boundary_margin", 0.12)):
        reasons.append("near_class_boundary")
    if (baseline_rating == 2) != (rating == 2):
        reasons.append("class_2_conflict")
    summary = evidence_detail.get("summary", {})
    if rating > 0 and int(summary.get("evidence_total", 0)) == 0:
        reasons.append("positive_without_evidence")
    if (
        baseline_rating == 0
        and rating == 0
        and int(summary.get("positive_signal_count", 0)) > 0
        and (
            bool(summary.get("has_any_severity_signal"))
            or int(summary.get("specificity_high", 0)) > 0
        )
    ):
        reasons.append("evidence_rescue_check")
    return bool(reasons), reasons


def build_report_v31_adjudication_messages(
    report_text: str,
    conflicts: list[dict[str, Any]],
) -> list[dict[str, str]]:
    if not conflicts:
        raise ValueError("At least one V3.1 conflict is required")
    criteria = [str(item["criterion"]) for item in conflicts]
    if len(criteria) != len(set(criteria)) or any(
        criterion not in SYMPTOM_DEFINITIONS for criterion in criteria
    ):
        raise ValueError("V3.1 conflicts contain duplicate or unknown criteria")
    catalog = build_evidence_catalog(report_text)
    system = (
        "Du entscheidest ausschließlich vorab ausgewählte Konfliktfälle nach "
        "dem ADHS-ZEBRA-Kodierschema. Prüfe jedes Kriterium unabhängig zuerst "
        "auf Vorliegen und danach auf deutliche Ausprägung. Kandidaten und "
        "Wahrscheinlichkeiten sind unsichere Hinweise, keine Vorgabe. Nutze "
        "nur Bericht und Markerleitfaden. Gib nur valides JSON aus. /no_think"
    )
    payload = {
        "prompt_version": REPORT_V31_ADJUDICATION_PROMPT_VERSION,
        "aufgabe": (
            "Entscheide nur die aufgeführten Kriterien. Ein positives Ergebnis "
            "benötigt mindestens eine passende evidence_id. clearly_pronounced "
            "setzt symptom_present voraus und benötigt Stärke, Häufigkeit, "
            "Persistenz, Hilfebedarf, funktionale Auswirkung oder eine "
            "konsistente Kumulation mehrerer Belege."
        ),
        "regeln": [
            "Allgemeine Verbesserungsempfehlungen ohne beschriebenes Problemverhalten reichen nicht aus.",
            "Negierte oder ausdrücklich widerlegte Marker sind keine positive Evidenz.",
            "Mindestens zwei unabhängige konsistente Belege dürfen gemeinsam eine deutliche Ausprägung tragen.",
            "Nutze keine Diagnose, Metadaten oder Informationen außerhalb des Textes.",
            "Gib jedes angeforderte Kriterium genau einmal zurück.",
        ],
        "konflikte": conflicts,
        "markerleitfaden": {
            criterion: SYMPTOM_V251_GUIDANCE[criterion] for criterion in criteria
        },
        "zeugnistext_segmente": [
            segment.prompt_payload() for segment in catalog
        ],
        "ausgabeformat": {
            "decisions": [
                {
                    "criterion": "exakter Kriterienname",
                    "symptom_present": "true|false",
                    "clearly_pronounced": "true|false",
                    "evidence_ids": ["E001"],
                }
            ]
        },
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


__all__ = [
    "FEATURE_SET_NAMES",
    "REPORT_V31_ADJUDICATION_PROMPT_VERSION",
    "REPORT_V31_ARTIFACT_SCHEMA_VERSION",
    "REPORT_V31_OOF_ADJUDICATED_PIPELINE",
    "REPORT_V31_OOF_PIPELINE",
    "REPORT_V31_PIPELINE",
    "REPORT_V31_RESULT_SCHEMA_VERSION",
    "build_report_v31_adjudication_messages",
    "build_v31_feature_vector",
    "predict_v31",
    "select_v31_features",
    "should_adjudicate_v31",
    "v31_feature_indices",
    "validate_report_v3_adjudication_response",
    "validate_v31_artifact",
]
