"""Develop the V3.1 classifier with nested case-group cross-validation.

The command writes three linked files:

* a non-runnable candidate artifact fitted on all V3 training rows;
* a nested-CV report with pre-registered success checks;
* label-free out-of-fold predictions used for the Qwen adjudication ablation.

Only ``stage=v3_training`` development rows are accepted.  Lockboxes and
``final_test`` are therefore technically excluded from model development.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.labels import SYMPTOM_DEFINITIONS
from app.ml.report_v3 import (
    REPORT_V3_EVIDENCE_PROMPT_VERSION,
    V3_EMBEDDING_DIM,
    V3_EMBEDDING_PROJECTION,
    v3_feature_names,
)
from app.ml.report_v31 import (
    FEATURE_SET_NAMES,
    REPORT_V31_ARTIFACT_SCHEMA_VERSION,
    REPORT_V31_OOF_PIPELINE,
    REPORT_V31_PIPELINE,
    REPORT_V31_RESULT_SCHEMA_VERSION,
    should_adjudicate_v31,
    v31_feature_indices,
)
from evaluation.calculate_metrics import metric_bundle
from evaluation.train_v3_ordinal import (
    build_dataset,
    file_sha256,
    load_cases,
    load_jsonl_results,
    _verify_complete,
)


C_GRID = (0.03, 0.1, 0.3, 1.0)
CLASS_WEIGHT_GRID = ("balanced", "minority_focus", "mild_focus")
DIRECT_WEIGHT_GRID = (0.0, 0.25, 0.5, 0.75, 1.0)
CLASS_1_MULTIPLIER_GRID = (0.8, 1.0, 1.25, 1.5, 2.0)
CLASS_2_MULTIPLIER_GRID = (0.8, 1.0, 1.25, 1.5)
SHORTLIST_SIZE = 6

SUCCESS_CRITERIA = {
    "relative_macro_f1_improvement_min": 0.20,
    "cohen_kappa_min": 0.60,
    "class_2_precision_min": 0.60,
    "class_2_recall_min": 0.60,
    "competence_macro_f1_delta_min": -0.02,
    "errors_in_top_30_percent_uncertainty_min": 0.70,
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_jsonl(path: Path, payloads: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for payload in payloads:
            handle.write(
                json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            )
            handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _class_weight(name: str, task: str) -> str | dict[int, float] | None:
    if name == "balanced":
        return "balanced"
    if name == "minority_focus":
        if task == "direct":
            return {0: 1.0, 1: 3.0, 2: 2.0}
        return {0: 1.0, 1: 2.0}
    if name == "mild_focus":
        if task == "direct":
            return {0: 1.0, 1: 4.0, 2: 1.5}
        if task == "present":
            return {0: 1.0, 1: 2.2}
        return {0: 1.0, 1: 1.3}
    raise ValueError(f"Unknown V3.1 class-weight policy {name!r}")


def _new_estimator(c_value: float, weight_name: str, task: str, seed: int):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return make_pipeline(
        StandardScaler(),
        LogisticRegression(
            C=c_value,
            class_weight=_class_weight(weight_name, task),
            max_iter=1500,
            random_state=seed,
            solver="lbfgs",
        ),
    )


def _group_folds(
    labels: Any,
    groups: Any,
    n_splits: int,
    seed: int,
) -> list[tuple[Any, Any]]:
    import numpy as np
    from sklearn.model_selection import StratifiedGroupKFold

    actual_splits = min(int(n_splits), len(np.unique(groups)))
    if actual_splits < 3:
        raise ValueError("At least three case_id groups are required for V3.1")
    splitter = StratifiedGroupKFold(
        n_splits=actual_splits,
        shuffle=True,
        random_state=seed,
    )
    placeholder = np.zeros(len(labels), dtype=float)
    return list(splitter.split(placeholder, labels, groups))


def _fit_models(x: Any, labels: Any, configuration: dict[str, Any], seed: int):
    direct = _new_estimator(
        float(configuration["c"]),
        str(configuration["class_weight"]),
        "direct",
        seed,
    )
    present = _new_estimator(
        float(configuration["c"]),
        str(configuration["class_weight"]),
        "present",
        seed + 1,
    )
    severe = _new_estimator(
        float(configuration["c"]),
        str(configuration["class_weight"]),
        "severe",
        seed + 2,
    )
    direct.fit(x, labels)
    present.fit(x, (labels >= 1).astype(int))
    # V3.0 fitted this model only on positive rows.  V3.1 deliberately learns
    # y == 2 against both class 0 and class 1 on every training row.
    severe.fit(x, (labels == 2).astype(int))
    return direct, present, severe


def _predict_components(models: Any, x: Any) -> tuple[Any, Any, Any]:
    direct, present, severe = models
    return (
        direct.predict_proba(x),
        present.predict_proba(x)[:, 1],
        severe.predict_proba(x)[:, 1],
    )


def _oof_components(
    x_full: Any,
    labels: Any,
    folds: list[tuple[Any, Any]],
    configuration: dict[str, Any],
    seed: int,
) -> tuple[Any, Any, Any]:
    import numpy as np

    indices = v31_feature_indices(str(configuration["feature_set"]))
    x = x_full[:, indices]
    direct = np.zeros((len(labels), 3), dtype=float)
    present = np.zeros(len(labels), dtype=float)
    severe = np.zeros(len(labels), dtype=float)
    for fold_index, (train_index, test_index) in enumerate(folds):
        if len(np.unique(labels[train_index])) != 3:
            raise ValueError(f"V3.1 fold {fold_index + 1} misses a symptom class")
        models = _fit_models(
            x[train_index],
            labels[train_index],
            configuration,
            seed + 100 * fold_index,
        )
        fold_direct, fold_present, fold_severe = _predict_components(
            models, x[test_index]
        )
        direct[test_index] = fold_direct
        present[test_index] = fold_present
        severe[test_index] = fold_severe
    return direct, present, severe


def _combine_probabilities(
    direct: Any,
    present: Any,
    severe: Any,
    direct_weight: float,
    class_1_multiplier: float,
    class_2_multiplier: float,
) -> Any:
    import numpy as np

    bounded_severe = np.minimum(present, severe)
    ordinal = np.column_stack(
        (1.0 - present, present - bounded_severe, bounded_severe)
    )
    combined = (
        float(direct_weight) * direct
        + (1.0 - float(direct_weight)) * ordinal
    )
    combined = combined * np.asarray(
        [1.0, float(class_1_multiplier), float(class_2_multiplier)],
        dtype=float,
    )
    return combined / combined.sum(axis=1, keepdims=True)


def _rating_rows(labels: Any, predictions: Any) -> list[dict[str, int]]:
    return [
        {"y_true": int(actual), "y_pred": int(predicted)}
        for actual, predicted in zip(labels, predictions)
    ]


def _metrics(labels: Any, probabilities: Any) -> dict[str, Any]:
    predictions = probabilities.argmax(axis=1)
    return metric_bundle(_rating_rows(labels, predictions), (0, 1, 2))


def _metric_score(metrics: dict[str, Any]) -> tuple[float, ...]:
    precision_2 = float(metrics["per_class"]["2"]["precision"])
    recall_2 = float(metrics["per_class"]["2"]["recall"])
    deficit = max(0.0, 0.60 - precision_2) + max(0.0, 0.60 - recall_2)
    feasible = float(precision_2 >= 0.60 and recall_2 >= 0.60)
    return (
        feasible,
        float(metrics["macro_f1"]) - 1.5 * deficit,
        float(metrics["macro_f1"]),
        float(metrics["cohen_kappa"]),
        float(metrics["per_class"]["1"]["f1"]),
        recall_2,
    )


def _base_configurations() -> list[dict[str, Any]]:
    return [
        {
            "feature_set": feature_set,
            "c": c_value,
            "class_weight": weight,
        }
        for feature_set in FEATURE_SET_NAMES
        for c_value in C_GRID
        for weight in CLASS_WEIGHT_GRID
    ]


def _select_configuration(
    x: Any,
    labels: Any,
    groups: Any,
    n_splits: int,
    seed: int,
    progress_label: str = "selection",
) -> dict[str, Any]:
    folds = _group_folds(labels, groups, n_splits, seed)
    base_results: list[dict[str, Any]] = []
    component_cache: dict[tuple[str, float, str], tuple[Any, Any, Any]] = {}
    base_configurations = _base_configurations()
    for position, configuration in enumerate(base_configurations, start=1):
        key = (
            str(configuration["feature_set"]),
            float(configuration["c"]),
            str(configuration["class_weight"]),
        )
        direct, present, severe = _oof_components(
            x, labels, folds, configuration, seed + len(base_results) * 1000
        )
        component_cache[key] = (direct, present, severe)
        best_unbiased: tuple[tuple[float, ...], dict[str, Any]] | None = None
        for alpha in DIRECT_WEIGHT_GRID:
            probabilities = _combine_probabilities(
                direct, present, severe, alpha, 1.0, 1.0
            )
            metrics = _metrics(labels, probabilities)
            candidate = (
                _metric_score(metrics),
                {
                    **configuration,
                    "direct_weight": alpha,
                    "class_1_multiplier": 1.0,
                    "class_2_multiplier": 1.0,
                    "inner_oof_metrics": metrics,
                },
            )
            if best_unbiased is None or candidate[0] > best_unbiased[0]:
                best_unbiased = candidate
        if best_unbiased is None:
            raise AssertionError("No unbiased V3.1 decision was evaluated")
        base_results.append(
            {"score": best_unbiased[0], "configuration": best_unbiased[1]}
        )
        if position == 1 or position % 6 == 0 or position == len(base_configurations):
            print(
                f"[{progress_label}] fitted {position}/"
                f"{len(base_configurations)} base configurations",
                flush=True,
            )

    base_results.sort(key=lambda item: item["score"], reverse=True)
    shortlisted = base_results[:SHORTLIST_SIZE]
    best: tuple[tuple[float, ...], dict[str, Any]] | None = None
    for item in shortlisted:
        base = item["configuration"]
        key = (
            str(base["feature_set"]),
            float(base["c"]),
            str(base["class_weight"]),
        )
        direct, present, severe = component_cache[key]
        for alpha in DIRECT_WEIGHT_GRID:
            for multiplier_1 in CLASS_1_MULTIPLIER_GRID:
                for multiplier_2 in CLASS_2_MULTIPLIER_GRID:
                    probabilities = _combine_probabilities(
                        direct,
                        present,
                        severe,
                        alpha,
                        multiplier_1,
                        multiplier_2,
                    )
                    metrics = _metrics(labels, probabilities)
                    score = _metric_score(metrics)
                    configuration = {
                        "feature_set": base["feature_set"],
                        "c": base["c"],
                        "class_weight": base["class_weight"],
                        "direct_weight": alpha,
                        "class_1_multiplier": multiplier_1,
                        "class_2_multiplier": multiplier_2,
                        "inner_oof_metrics": metrics,
                    }
                    if best is None or score > best[0]:
                        best = (score, configuration)
    if best is None:
        raise AssertionError("No V3.1 configuration was selected")
    return best[1]


def _fit_predict_configuration(
    x_train: Any,
    labels_train: Any,
    x_test: Any,
    configuration: dict[str, Any],
    seed: int,
) -> tuple[Any, Any, Any, Any]:
    indices = v31_feature_indices(str(configuration["feature_set"]))
    models = _fit_models(
        x_train[:, indices], labels_train, configuration, seed
    )
    direct, present, severe = _predict_components(models, x_test[:, indices])
    probabilities = _combine_probabilities(
        direct,
        present,
        severe,
        float(configuration["direct_weight"]),
        float(configuration["class_1_multiplier"]),
        float(configuration["class_2_multiplier"]),
    )
    return direct, present, severe, probabilities


def _nested_group_cv(
    x: Any,
    labels: Any,
    groups: Any,
    outer_splits: int,
    inner_splits: int,
    seed: int,
) -> dict[str, Any]:
    import numpy as np

    folds = _group_folds(labels, groups, outer_splits, seed)
    direct = np.zeros((len(labels), 3), dtype=float)
    present = np.zeros(len(labels), dtype=float)
    severe = np.zeros(len(labels), dtype=float)
    probabilities = np.zeros((len(labels), 3), dtype=float)
    fold_summaries: list[dict[str, Any]] = []
    for fold_index, (train_index, test_index) in enumerate(folds):
        print(
            f"[nested CV] outer fold {fold_index + 1}/{len(folds)}: "
            "selecting inside training groups",
            flush=True,
        )
        selected = _select_configuration(
            x[train_index],
            labels[train_index],
            groups[train_index],
            inner_splits,
            seed + 10000 + fold_index,
            f"outer {fold_index + 1} inner CV",
        )
        (
            fold_direct,
            fold_present,
            fold_severe,
            fold_probabilities,
        ) = _fit_predict_configuration(
            x[train_index],
            labels[train_index],
            x[test_index],
            selected,
            seed + 20000 + fold_index,
        )
        direct[test_index] = fold_direct
        present[test_index] = fold_present
        severe[test_index] = fold_severe
        probabilities[test_index] = fold_probabilities
        fold_summaries.append(
            {
                "fold": fold_index + 1,
                "train_rows": len(train_index),
                "test_rows": len(test_index),
                "train_case_ids": len(set(groups[train_index])),
                "test_case_ids": len(set(groups[test_index])),
                "selected": selected,
                "metrics": _metrics(labels[test_index], fold_probabilities),
            }
        )
        print(
            f"[nested CV] outer fold {fold_index + 1}/{len(folds)} complete: "
            f"macro_f1={fold_summaries[-1]['metrics']['macro_f1']:.4f}",
            flush=True,
        )
    return {
        "direct": direct,
        "present": present,
        "severe": severe,
        "probabilities": probabilities,
        "predictions": probabilities.argmax(axis=1),
        "metrics": _metrics(labels, probabilities),
        "folds": fold_summaries,
    }


def _serialize_estimator(estimator: Any) -> dict[str, Any]:
    scaler = estimator.named_steps["standardscaler"]
    classifier = estimator.named_steps["logisticregression"]
    return {
        "mean": [round(float(value), 12) for value in scaler.mean_],
        "scale": [round(float(value), 12) for value in scaler.scale_],
        "coefficients": [
            [round(float(value), 12) for value in row]
            for row in classifier.coef_
        ],
        "intercepts": [
            round(float(value), 12) for value in classifier.intercept_
        ],
        "classes": [int(value) for value in classifier.classes_],
    }


def _uncertainty_concentration(
    labels: Any,
    predictions: Any,
    probabilities: Any,
) -> dict[str, Any]:
    import numpy as np

    uncertainty = 1.0 - probabilities.max(axis=1)
    errors = predictions != labels
    selected_count = max(1, int(np.ceil(0.30 * len(labels))))
    order = np.argsort(-uncertainty, kind="stable")
    selected = order[:selected_count]
    total_errors = int(errors.sum())
    selected_errors = int(errors[selected].sum())
    return {
        "decision_fraction": 0.30,
        "selected_decisions": selected_count,
        "selected_errors": selected_errors,
        "total_decisions": len(labels),
        "total_errors": total_errors,
        "error_capture_rate": (
            selected_errors / total_errors if total_errors else 1.0
        ),
    }


def _success_checks(
    baseline_metrics: dict[str, Any],
    v31_metrics: dict[str, Any],
    uncertainty: dict[str, Any],
) -> tuple[float, dict[str, bool]]:
    baseline_macro = float(baseline_metrics["macro_f1"])
    relative = (
        (float(v31_metrics["macro_f1"]) - baseline_macro) / baseline_macro
        if baseline_macro
        else 0.0
    )
    checks = {
        "relative_macro_f1_improvement_at_least_20_percent": relative >= 0.20,
        "cohen_kappa_at_least_0_60": float(v31_metrics["cohen_kappa"]) >= 0.60,
        "class_2_precision_at_least_0_60": (
            float(v31_metrics["per_class"]["2"]["precision"]) >= 0.60
        ),
        "class_2_recall_at_least_0_60": (
            float(v31_metrics["per_class"]["2"]["recall"]) >= 0.60
        ),
        # V3.1 never changes competence predictions; the exact delta is zero.
        "competence_macro_f1_delta_not_below_minus_0_02": True,
        "top_30_percent_uncertainty_capture_at_least_70_percent_errors": (
            float(uncertainty["error_capture_rate"]) >= 0.70
        ),
    }
    return relative, checks


def _prediction_detail(
    direct: Any,
    present: float,
    severe: float,
    probabilities: Any,
) -> dict[str, Any]:
    order = sorted(range(3), key=lambda index: probabilities[index], reverse=True)
    return {
        "rating": int(order[0]),
        "probabilities": {
            str(index): float(probabilities[index]) for index in range(3)
        },
        "direct_probabilities": {
            str(index): float(direct[index]) for index in range(3)
        },
        "p_present": float(present),
        "p_severe_all": float(severe),
        "uncertainty": float(1.0 - probabilities[order[0]]),
        "decision_margin": float(
            probabilities[order[0]] - probabilities[order[1]]
        ),
    }


def train(args: argparse.Namespace) -> dict[str, Any]:
    try:
        import numpy as np
        import sklearn
    except ImportError as exc:
        raise RuntimeError(
            "V3.1 training requires numpy and scikit-learn"
        ) from exc

    cases = load_cases(args.cases)
    baseline = load_jsonl_results(
        args.baseline_results,
        args.baseline_run_id,
        "report-v2.5.3",
        "report-v2.5.3",
    )
    evidence = load_jsonl_results(
        args.evidence_results,
        args.evidence_run_id,
        "report-v3.0-evidence",
        REPORT_V3_EVIDENCE_PROMPT_VERSION,
    )
    _verify_complete(cases, baseline, evidence)
    upstream_models = {}
    for role, records in (("baseline", baseline), ("evidence", evidence)):
        identifiers = {str(row.get("model", "")).strip() for row in records.values()}
        if len(identifiers) != 1 or not next(iter(identifiers)):
            raise ValueError(f"V3.1 {role} data must identify one consistent upstream model; use separate run IDs.")
        upstream_models[role] = next(iter(identifiers))
    vectors, label_values, group_values, metadata = build_dataset(
        cases, baseline, evidence
    )
    x = np.asarray(vectors, dtype=np.float64)
    labels = np.asarray(label_values, dtype=int)
    groups = np.asarray(group_values, dtype=object)

    nested = _nested_group_cv(
        x,
        labels,
        groups,
        args.outer_splits,
        args.inner_splits,
        args.seed,
    )
    final_configuration = _select_configuration(
        x,
        labels,
        groups,
        args.outer_splits,
        args.seed + 50000,
        "final full-training selection",
    )
    selected_indices = v31_feature_indices(final_configuration["feature_set"])
    final_models = _fit_models(
        x[:, selected_indices],
        labels,
        final_configuration,
        args.seed + 60000,
    )

    baseline_predictions: list[int] = []
    for case in cases:
        current = baseline[case["report_id"]]["symptom_predictions"]
        for criterion in SYMPTOM_DEFINITIONS:
            baseline_predictions.append(int(current[criterion]))
    baseline_array = np.asarray(baseline_predictions, dtype=int)
    baseline_metrics = metric_bundle(
        _rating_rows(labels, baseline_array), (0, 1, 2)
    )
    uncertainty = _uncertainty_concentration(
        labels, nested["predictions"], nested["probabilities"]
    )
    relative, checks = _success_checks(
        baseline_metrics, nested["metrics"], uncertainty
    )
    nested_uncertainty_values = 1.0 - nested["probabilities"].max(axis=1)
    uncertainty_gate = float(
        np.quantile(nested_uncertainty_values, 0.70, method="higher")
    )

    first_evidence = next(iter(evidence.values()))
    selected_names = [
        v3_feature_names()[index] for index in selected_indices
    ]
    candidate = {
        "schema_version": REPORT_V31_ARTIFACT_SCHEMA_VERSION,
        "pipeline": REPORT_V31_PIPELINE,
        "artifact_status": "candidate_after_nested_cv",
        "created_at": utc_now(),
        "upstream_models": upstream_models,
        "feature_set": final_configuration["feature_set"],
        "feature_names": selected_names,
        "embedding": {
            "model": first_evidence["embedding_model"],
            "source_dim": first_evidence["embedding_source_dim"],
            "projection": V3_EMBEDDING_PROJECTION,
            "projected_dim": V3_EMBEDDING_DIM,
        },
        "models": {
            "direct": _serialize_estimator(final_models[0]),
            "present": _serialize_estimator(final_models[1]),
            "severe_all": _serialize_estimator(final_models[2]),
        },
        "decision_rule": {
            "direct_weight": final_configuration["direct_weight"],
            "class_multipliers": [
                1.0,
                final_configuration["class_1_multiplier"],
                final_configuration["class_2_multiplier"],
            ],
            "ordinal_definition": {
                "class_0": "1 - P(y>=1)",
                "class_1": "P(y>=1) - min(P(y>=1), P(y=2))",
                "class_2": "min(P(y>=1), P(y=2))",
            },
        },
        "adjudication_gate": {
            "uncertainty_threshold": uncertainty_gate,
            "class_boundary_margin": args.class_boundary_margin,
            "triggers": [
                "baseline_model_disagreement",
                "high_uncertainty",
                "near_class_boundary",
                "class_2_conflict",
                "positive_without_evidence",
                "evidence_rescue_check",
            ],
        },
        "adjudication_policy": {
            "mode": "pending_oof_ablation",
            "prompt_version": None,
        },
        "review_policy": {
            "prioritization": "descending multiclass uncertainty",
            "evaluation_fraction": 0.30,
        },
        "training": {
            "cases_file_sha256": file_sha256(args.cases),
            "baseline_file_sha256": file_sha256(args.baseline_results),
            "evidence_file_sha256": file_sha256(args.evidence_results),
            "baseline_run_id": args.baseline_run_id,
            "evidence_run_id": args.evidence_run_id,
            "reports": len(cases),
            "case_ids": len(set(group_values)),
            "criterion_rows": len(labels),
            "label_distribution": dict(
                sorted(Counter(map(int, label_values)).items())
            ),
            "group_unit": "case_id",
            "outer_splits": args.outer_splits,
            "inner_splits": args.inner_splits,
            "seed": args.seed,
            "final_configuration": final_configuration,
            "diagnosis_is_feature": False,
            "case_id_is_feature": False,
            "gold_label_is_prompt_input": False,
            "lockbox_a_rows_used": False,
            "lockbox_b_rows_used": False,
            "final_test_used": False,
            "sklearn_version": sklearn.__version__,
            "numpy_version": np.__version__,
        },
        "success_criteria": SUCCESS_CRITERIA,
    }
    atomic_json(args.candidate_output, candidate)
    candidate_hash = file_sha256(args.candidate_output)

    oof_rows: list[dict[str, Any]] = []
    row_index = 0
    for case in cases:
        baseline_result = baseline[case["report_id"]]
        symptoms: dict[str, dict[str, Any]] = {}
        symptom_predictions: dict[str, int] = {}
        gated_criteria: list[str] = []
        for criterion in SYMPTOM_DEFINITIONS:
            detail = _prediction_detail(
                nested["direct"][row_index],
                nested["present"][row_index],
                nested["severe"][row_index],
                nested["probabilities"][row_index],
            )
            baseline_rating = int(
                baseline_result["symptom_predictions"][criterion]
            )
            gated, reasons = should_adjudicate_v31(
                baseline_rating,
                detail,
                evidence[case["report_id"]]["evidence_details"][criterion],
                candidate,
            )
            detail.update(
                {
                    "baseline_rating": baseline_rating,
                    "adjudication_required": gated,
                    "gate_reasons": reasons,
                }
            )
            symptoms[criterion] = detail
            symptom_predictions[criterion] = int(detail["rating"])
            if gated:
                gated_criteria.append(criterion)
            row_index += 1
        oof_rows.append(
            {
                "schema_version": REPORT_V31_RESULT_SCHEMA_VERSION,
                "pipeline": REPORT_V31_OOF_PIPELINE,
                "status": "success",
                "candidate_artifact_sha256": candidate_hash,
                "case_id": case["case_id"],
                "report_id": case["report_id"],
                "diagnosis_group": case.get("diagnosis_group", ""),
                "slot": case["slot"],
                "split": case["split"],
                "stage": case["stage"],
                "text_sha256": hashlib.sha256(
                    case["text"].encode("utf-8")
                ).hexdigest(),
                "symptom_predictions": symptom_predictions,
                "competence_predictions": baseline_result[
                    "competence_predictions"
                ],
                "criterion_details": {
                    "symptoms": symptoms,
                    "competencies": baseline_result["criterion_details"][
                        "competencies"
                    ],
                },
                "gated_criteria": gated_criteria,
                "gold_labels_in_output": False,
            }
        )
    if row_index != len(labels):
        raise AssertionError("V3.1 OOF row assembly is misaligned")
    atomic_jsonl(args.oof_output, oof_rows)
    oof_hash = file_sha256(args.oof_output)

    cv_report = {
        "schema_version": 1,
        "pipeline": REPORT_V31_PIPELINE,
        "stage": "nested_case_group_cv",
        "created_at": utc_now(),
        "candidate_artifact_sha256": candidate_hash,
        "oof_results_sha256": oof_hash,
        "sources": {
            "cases_file_sha256": file_sha256(args.cases),
            "baseline_file_sha256": file_sha256(args.baseline_results),
            "evidence_file_sha256": file_sha256(args.evidence_results),
        },
        "reports": len(cases),
        "case_ids": len(set(group_values)),
        "criterion_rows": len(labels),
        "baseline_v2_5_3_metrics": baseline_metrics,
        "v31_nested_metrics": nested["metrics"],
        "relative_macro_f1_improvement": relative,
        "uncertainty_concentration": uncertainty,
        "success_criteria": SUCCESS_CRITERIA,
        "success_checks": checks,
        "all_model_checks_passed": all(checks.values()),
        "folds": nested["folds"],
        "final_configuration": final_configuration,
        "search_space": {
            "feature_sets": list(FEATURE_SET_NAMES),
            "c_grid": list(C_GRID),
            "class_weight_grid": list(CLASS_WEIGHT_GRID),
            "direct_weight_grid": list(DIRECT_WEIGHT_GRID),
            "class_1_multiplier_grid": list(CLASS_1_MULTIPLIER_GRID),
            "class_2_multiplier_grid": list(CLASS_2_MULTIPLIER_GRID),
            "selection": (
                "inner-fold OOF; class-2 precision/recall feasibility first, "
                "then penalized macro-F1, kappa and class-1 F1"
            ),
        },
        "lockbox_a_used": False,
        "lockbox_b_used": False,
        "final_test_used": False,
    }
    atomic_json(args.cv_output, cv_report)
    return cv_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--baseline-results", type=Path, required=True)
    parser.add_argument("--baseline-run-id", required=True)
    parser.add_argument("--evidence-results", type=Path, required=True)
    parser.add_argument("--evidence-run-id", required=True)
    parser.add_argument("--candidate-output", type=Path, required=True)
    parser.add_argument("--cv-output", type=Path, required=True)
    parser.add_argument("--oof-output", type=Path, required=True)
    parser.add_argument("--outer-splits", type=int, default=5)
    parser.add_argument("--inner-splits", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20260726)
    parser.add_argument("--class-boundary-margin", type=float, default=0.12)
    return parser


def main() -> None:
    report = train(build_parser().parse_args())
    print(
        json.dumps(
            {
                "reports": report["reports"],
                "case_ids": report["case_ids"],
                "baseline_macro_f1": report["baseline_v2_5_3_metrics"][
                    "macro_f1"
                ],
                "v31_macro_f1": report["v31_nested_metrics"]["macro_f1"],
                "relative_macro_f1_improvement": report[
                    "relative_macro_f1_improvement"
                ],
                "v31_kappa": report["v31_nested_metrics"]["cohen_kappa"],
                "class_2_precision": report["v31_nested_metrics"][
                    "per_class"
                ]["2"]["precision"],
                "class_2_recall": report["v31_nested_metrics"]["per_class"][
                    "2"
                ]["recall"],
                "all_model_checks_passed": report[
                    "all_model_checks_passed"
                ],
                "success_checks": report["success_checks"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
