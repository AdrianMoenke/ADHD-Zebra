"""Train and freeze the two-decision V3 ordinal model.

The training command joins only:

* V3 training cases and their symptom gold labels,
* frozen report-v2.5.3 predictions,
* rating-free V3 evidence maps and projected embeddings.

Model selection uses nested stratified group cross-validation with ``case_id``
as the grouping unit. The final artifact is portable JSON; runtime inference
does not import scikit-learn.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.labels import SYMPTOM_DEFINITIONS
from app.ml.report_v3 import (
    REPORT_V3_ARTIFACT_SCHEMA_VERSION,
    REPORT_V3_EVIDENCE_PROMPT_VERSION,
    REPORT_V3_PIPELINE,
    V3_EMBEDDING_DIM,
    V3_EMBEDDING_PROJECTION,
    build_v3_feature_vector,
    v3_feature_names,
)
from evaluation.calculate_metrics import metric_bundle


C_GRID = (0.03, 0.1, 0.3, 1.0, 3.0)
THRESHOLD_GRID = tuple(round(0.25 + index * 0.05, 2) for index in range(11))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def load_cases(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        cases = list(csv.DictReader(handle))
    if not cases:
        raise ValueError("V3 training cases file is empty")
    invalid = [
        case["report_id"]
        for case in cases
        if case.get("split") != "development"
        or case.get("stage") != "v3_training"
    ]
    if invalid:
        raise ValueError(
            "Ordinal training accepts only stage=v3_training development rows; "
            f"first invalid report: {invalid[0]}"
        )
    required_labels = {
        f"true_symptom__{criterion}" for criterion in SYMPTOM_DEFINITIONS
    }
    missing = required_labels - set(cases[0])
    if missing:
        raise ValueError("V3 training labels are missing: " + ", ".join(sorted(missing)))
    cases.sort(key=lambda case: case["report_id"])
    return cases


def load_jsonl_results(
    path: Path,
    run_id: str,
    expected_pipeline: str,
    expected_prompt_version: str | None = None,
) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {exc}") from exc
            if item.get("run_id") != run_id or item.get("status") != "success":
                continue
            if item.get("pipeline") != expected_pipeline:
                raise ValueError(
                    f"Run {run_id!r} contains pipeline {item.get('pipeline')!r}, "
                    f"expected {expected_pipeline!r}"
                )
            if (
                expected_prompt_version is not None
                and item.get("prompt_version") != expected_prompt_version
            ):
                raise ValueError(
                    f"Run {run_id!r} contains a different prompt version"
                )
            results[str(item["report_id"])] = item
    if not results:
        raise ValueError(f"No successful results found for run id {run_id!r}")
    return results


def _verify_complete(
    cases: list[dict[str, str]],
    baseline: dict[str, dict[str, Any]],
    evidence: dict[str, dict[str, Any]],
) -> None:
    expected = {case["report_id"] for case in cases}
    for name, results in (("baseline", baseline), ("evidence", evidence)):
        missing = sorted(expected - set(results))
        if missing:
            raise ValueError(
                f"V3 {name} results miss {len(missing)} training reports; "
                f"first missing: {missing[0]}"
            )
    for case in cases:
        report_id = case["report_id"]
        expected_hash = hashlib.sha256(case["text"].encode("utf-8")).hexdigest()
        for name, result in (
            ("baseline", baseline[report_id]),
            ("evidence", evidence[report_id]),
        ):
            if result.get("text_sha256") != expected_hash:
                raise ValueError(f"{name} text hash differs for {report_id}")
        if baseline[report_id].get("prompt_version") != "report-v2.5.3":
            raise ValueError(f"Training baseline is not frozen V2.5.3 for {report_id}")
        if evidence[report_id].get("embedding_projection") != V3_EMBEDDING_PROJECTION:
            raise ValueError(f"Unexpected embedding projection for {report_id}")
        if int(evidence[report_id].get("embedding_dim", -1)) != V3_EMBEDDING_DIM:
            raise ValueError(f"Unexpected embedding dimension for {report_id}")


def build_dataset(
    cases: list[dict[str, str]],
    baseline: dict[str, dict[str, Any]],
    evidence: dict[str, dict[str, Any]],
) -> tuple[list[list[float]], list[int], list[str], list[dict[str, str]]]:
    vectors: list[list[float]] = []
    labels: list[int] = []
    groups: list[str] = []
    metadata: list[dict[str, str]] = []
    for case in cases:
        report_id = case["report_id"]
        baseline_predictions = baseline[report_id]["symptom_predictions"]
        evidence_details = evidence[report_id]["evidence_details"]
        embeddings = evidence[report_id]["projected_embeddings"]
        for criterion in SYMPTOM_DEFINITIONS:
            vectors.append(
                build_v3_feature_vector(
                    criterion,
                    int(baseline_predictions[criterion]),
                    evidence_details[criterion],
                    embeddings[criterion],
                )
            )
            labels.append(int(case[f"true_symptom__{criterion}"]))
            groups.append(case["case_id"])
            metadata.append(
                {
                    "case_id": case["case_id"],
                    "report_id": report_id,
                    "criterion": criterion,
                }
            )
    return vectors, labels, groups, metadata


def _logit(probability: Any) -> Any:
    import numpy as np

    probability = np.clip(probability, 1e-8, 1 - 1e-8)
    return np.log(probability / (1 - probability))


def _new_estimator(c_value: float, seed: int):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return make_pipeline(
        StandardScaler(),
        LogisticRegression(
            C=c_value,
            class_weight="balanced",
            max_iter=1000,
            random_state=seed,
            solver="liblinear",
        ),
    )


def _fit_calibration(probabilities: Any, targets: Any) -> dict[str, float]:
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    targets = np.asarray(targets, dtype=int)
    if len(np.unique(targets)) < 2:
        return {"coefficient": 1.0, "intercept": 0.0}
    values = _logit(np.asarray(probabilities, dtype=float)).reshape(-1, 1)
    model = LogisticRegression(
        C=1000.0,
        class_weight=None,
        max_iter=1000,
        solver="lbfgs",
    )
    model.fit(values, targets)
    return {
        "coefficient": float(model.coef_[0, 0]),
        "intercept": float(model.intercept_[0]),
    }


def _apply_calibration(probabilities: Any, calibration: dict[str, float]) -> Any:
    import numpy as np

    logits = (
        float(calibration["coefficient"]) * _logit(probabilities)
        + float(calibration["intercept"])
    )
    return 1.0 / (1.0 + np.exp(-np.clip(logits, -40, 40)))


def _group_folds(
    y_present: Any,
    groups: Any,
    n_splits: int,
    seed: int,
) -> list[tuple[Any, Any]]:
    import numpy as np
    from sklearn.model_selection import StratifiedGroupKFold

    unique_groups = np.unique(groups)
    actual_splits = min(n_splits, len(unique_groups))
    if actual_splits < 3:
        raise ValueError("At least three case_id groups are required for Group-CV")
    splitter = StratifiedGroupKFold(
        n_splits=actual_splits,
        shuffle=True,
        random_state=seed,
    )
    placeholder = np.zeros(len(y_present), dtype=float)
    return list(splitter.split(placeholder, y_present, groups))


def _oof_probabilities(
    x: Any,
    labels: Any,
    groups: Any,
    c_value: float,
    folds: list[tuple[Any, Any]],
    decision: str,
    seed: int,
) -> Any:
    import numpy as np

    output = np.zeros(len(labels), dtype=float)
    for fold_index, (train_index, test_index) in enumerate(folds):
        if decision == "present":
            train_mask = train_index
            targets = (labels[train_mask] >= 1).astype(int)
        elif decision == "severe":
            train_mask = train_index[labels[train_index] >= 1]
            targets = (labels[train_mask] == 2).astype(int)
        else:
            raise ValueError(f"Unknown decision {decision!r}")
        if len(np.unique(targets)) < 2:
            raise ValueError(
                f"Decision {decision!r} has one class in Group-CV fold {fold_index}"
            )
        estimator = _new_estimator(c_value, seed + fold_index)
        estimator.fit(x[train_mask], targets)
        output[test_index] = estimator.predict_proba(x[test_index])[:, 1]
    return output


def _rating_rows(labels: Any, predictions: Any) -> list[dict[str, int]]:
    return [
        {"y_true": int(actual), "y_pred": int(predicted)}
        for actual, predicted in zip(labels, predictions)
    ]


def _derive_ratings(
    p_present: Any,
    p_severe: Any,
    threshold_present: float,
    threshold_severe: float,
) -> Any:
    import numpy as np

    predictions = np.zeros(len(p_present), dtype=int)
    present = p_present >= threshold_present
    predictions[present] = 1
    predictions[present & (p_severe >= threshold_severe)] = 2
    return predictions


def _select_thresholds(
    labels: Any,
    p_present: Any,
    p_severe: Any,
) -> tuple[float, float, dict[str, Any]]:
    best_feasible: (
        tuple[tuple[float, ...], float, float, dict[str, Any]] | None
    ) = None
    best_any: tuple[tuple[float, ...], float, float, dict[str, Any]] | None = None
    for threshold_present in THRESHOLD_GRID:
        for threshold_severe in THRESHOLD_GRID:
            predictions = _derive_ratings(
                p_present,
                p_severe,
                threshold_present,
                threshold_severe,
            )
            metrics = metric_bundle(_rating_rows(labels, predictions), (0, 1, 2))
            precision_2 = float(metrics["per_class"]["2"]["precision"])
            recall_2 = float(metrics["per_class"]["2"]["recall"])
            constraint_penalty = max(0.0, 0.60 - precision_2)
            unconstrained_score = (
                float(metrics["macro_f1"]) - 2.0 * constraint_penalty,
                float(metrics["cohen_kappa"]),
                recall_2,
                -abs(threshold_present - 0.5) - abs(threshold_severe - 0.5),
            )
            candidate = (
                unconstrained_score,
                threshold_present,
                threshold_severe,
                metrics,
            )
            if best_any is None or unconstrained_score > best_any[0]:
                best_any = candidate
            if precision_2 >= 0.60:
                feasible_score = (
                    float(metrics["macro_f1"]),
                    float(metrics["cohen_kappa"]),
                    recall_2,
                    -abs(threshold_present - 0.5)
                    - abs(threshold_severe - 0.5),
                )
                feasible_candidate = (
                    feasible_score,
                    threshold_present,
                    threshold_severe,
                    metrics,
                )
                if best_feasible is None or feasible_score > best_feasible[0]:
                    best_feasible = feasible_candidate
    best = best_feasible or best_any
    if best is None:
        raise AssertionError("No V3 threshold candidate was evaluated")
    return best[1], best[2], best[3]


def _select_configuration(
    x: Any,
    labels: Any,
    groups: Any,
    n_splits: int,
    seed: int,
) -> dict[str, Any]:
    folds = _group_folds((labels >= 1).astype(int), groups, n_splits, seed)
    present_candidates: dict[float, tuple[Any, dict[str, float]]] = {}
    severe_candidates: dict[float, tuple[Any, dict[str, float]]] = {}
    for c_value in C_GRID:
        raw_present = _oof_probabilities(
            x, labels, groups, c_value, folds, "present", seed
        )
        present_calibration = _fit_calibration(
            raw_present, (labels >= 1).astype(int)
        )
        present_candidates[c_value] = (
            _apply_calibration(raw_present, present_calibration),
            present_calibration,
        )

        raw_severe = _oof_probabilities(
            x, labels, groups, c_value, folds, "severe", seed + 100
        )
        positive = labels >= 1
        severe_calibration = _fit_calibration(
            raw_severe[positive], (labels[positive] == 2).astype(int)
        )
        severe_candidates[c_value] = (
            _apply_calibration(raw_severe, severe_calibration),
            severe_calibration,
        )

    best: tuple[tuple[float, ...], dict[str, Any]] | None = None
    for c_present, (p_present, calibration_present) in present_candidates.items():
        for c_severe, (p_severe, calibration_severe) in severe_candidates.items():
            threshold_present, threshold_severe, metrics = _select_thresholds(
                labels, p_present, p_severe
            )
            score = (
                float(metrics["macro_f1"]),
                float(metrics["cohen_kappa"]),
                float(metrics["per_class"]["2"]["recall"]),
                -c_present,
                -c_severe,
            )
            configuration = {
                "c_present": c_present,
                "c_severe": c_severe,
                "calibration_present": calibration_present,
                "calibration_severe": calibration_severe,
                "threshold_present": threshold_present,
                "threshold_severe": threshold_severe,
                "inner_oof_metrics": metrics,
            }
            if best is None or score > best[0]:
                best = (score, configuration)
    if best is None:
        raise AssertionError("No V3 configuration was selected")
    return best[1]


def _fit_predict_configuration(
    x_train: Any,
    labels_train: Any,
    x_test: Any,
    configuration: dict[str, Any],
    seed: int,
) -> tuple[Any, Any, Any]:
    present_estimator = _new_estimator(configuration["c_present"], seed)
    present_estimator.fit(x_train, (labels_train >= 1).astype(int))
    raw_present = present_estimator.predict_proba(x_test)[:, 1]
    p_present = _apply_calibration(
        raw_present, configuration["calibration_present"]
    )

    positive = labels_train >= 1
    severe_estimator = _new_estimator(configuration["c_severe"], seed + 1)
    severe_estimator.fit(
        x_train[positive], (labels_train[positive] == 2).astype(int)
    )
    raw_severe = severe_estimator.predict_proba(x_test)[:, 1]
    p_severe = _apply_calibration(
        raw_severe, configuration["calibration_severe"]
    )
    ratings = _derive_ratings(
        p_present,
        p_severe,
        configuration["threshold_present"],
        configuration["threshold_severe"],
    )
    return p_present, p_severe, ratings


def _nested_group_cv(
    x: Any,
    labels: Any,
    groups: Any,
    outer_splits: int,
    inner_splits: int,
    seed: int,
) -> dict[str, Any]:
    import numpy as np

    folds = _group_folds((labels >= 1).astype(int), groups, outer_splits, seed)
    predictions = np.full(len(labels), -1, dtype=int)
    p_present = np.zeros(len(labels), dtype=float)
    p_severe = np.zeros(len(labels), dtype=float)
    fold_summaries: list[dict[str, Any]] = []
    for fold_index, (train_index, test_index) in enumerate(folds):
        configuration = _select_configuration(
            x[train_index],
            labels[train_index],
            groups[train_index],
            inner_splits,
            seed + 1000 + fold_index,
        )
        fold_present, fold_severe, fold_predictions = _fit_predict_configuration(
            x[train_index],
            labels[train_index],
            x[test_index],
            configuration,
            seed + 2000 + fold_index,
        )
        p_present[test_index] = fold_present
        p_severe[test_index] = fold_severe
        predictions[test_index] = fold_predictions
        fold_metrics = metric_bundle(
            _rating_rows(labels[test_index], fold_predictions), (0, 1, 2)
        )
        fold_summaries.append(
            {
                "fold": fold_index + 1,
                "train_rows": len(train_index),
                "test_rows": len(test_index),
                "train_case_ids": len(set(groups[train_index])),
                "test_case_ids": len(set(groups[test_index])),
                "selected": configuration,
                "metrics": fold_metrics,
            }
        )
    if (predictions < 0).any():
        raise AssertionError("Nested Group-CV did not predict every training row")
    return {
        "metrics": metric_bundle(_rating_rows(labels, predictions), (0, 1, 2)),
        "folds": fold_summaries,
        "predictions": predictions,
        "p_present": p_present,
        "p_severe": p_severe,
    }


def _serialize_estimator(
    estimator: Any,
    calibration: dict[str, float],
) -> dict[str, Any]:
    scaler = estimator.named_steps["standardscaler"]
    classifier = estimator.named_steps["logisticregression"]
    return {
        "mean": [round(float(value), 12) for value in scaler.mean_],
        "scale": [round(float(value), 12) for value in scaler.scale_],
        "coefficients": [
            round(float(value), 12) for value in classifier.coef_[0]
        ],
        "intercept": round(float(classifier.intercept_[0]), 12),
        "calibration": {
            "coefficient": round(float(calibration["coefficient"]), 12),
            "intercept": round(float(calibration["intercept"]), 12),
        },
    }


def train(args: argparse.Namespace) -> dict[str, Any]:
    try:
        import numpy as np
        import sklearn
    except ImportError as exc:
        raise RuntimeError(
            "V3 training requires numpy and scikit-learn from requirements-prod.txt"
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
        args.seed + 10000,
    )
    present_estimator = _new_estimator(
        final_configuration["c_present"], args.seed + 20000
    )
    present_estimator.fit(x, (labels >= 1).astype(int))
    positive = labels >= 1
    severe_estimator = _new_estimator(
        final_configuration["c_severe"], args.seed + 20001
    )
    severe_estimator.fit(x[positive], (labels[positive] == 2).astype(int))

    baseline_predictions = []
    for case in cases:
        predictions = baseline[case["report_id"]]["symptom_predictions"]
        for criterion in SYMPTOM_DEFINITIONS:
            baseline_predictions.append(int(predictions[criterion]))
    baseline_metrics = metric_bundle(
        _rating_rows(labels, np.asarray(baseline_predictions, dtype=int)),
        (0, 1, 2),
    )

    nested.pop("predictions")
    nested.pop("p_present")
    nested.pop("p_severe")
    artifact = {
        "schema_version": REPORT_V3_ARTIFACT_SCHEMA_VERSION,
        "pipeline": REPORT_V3_PIPELINE,
        "artifact_status": "frozen_after_training",
        "created_at": utc_now(),
        "feature_names": v3_feature_names(),
        "embedding": {
            "model": next(iter(evidence.values()))["embedding_model"],
            "source_dim": next(iter(evidence.values()))["embedding_source_dim"],
            "projection": V3_EMBEDDING_PROJECTION,
            "projected_dim": V3_EMBEDDING_DIM,
        },
        "decision_models": {
            "present": _serialize_estimator(
                present_estimator,
                final_configuration["calibration_present"],
            ),
            "severe": _serialize_estimator(
                severe_estimator,
                final_configuration["calibration_severe"],
            ),
        },
        "thresholds": {
            "present": final_configuration["threshold_present"],
            "severe": final_configuration["threshold_severe"],
        },
        "adjudication_gate": {
            "threshold_margin": args.adjudication_margin,
            "triggers": [
                "baseline_ordinal_disagreement",
                "near_present_threshold",
                "near_severe_threshold",
                "class_2_conflict",
                "evidence_rescue_check",
            ],
        },
        "review_policy": {
            "review_uncertainty_threshold": args.review_uncertainty,
            "prioritization": (
                "descending uncertainty, then baseline/model disagreement, "
                "then class-2 conflict"
            ),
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
            "c_grid": list(C_GRID),
            "threshold_grid": list(THRESHOLD_GRID),
            "final_configuration": final_configuration,
            "sklearn_version": sklearn.__version__,
            "numpy_version": np.__version__,
            "diagnosis_is_feature": False,
            "case_id_is_feature": False,
            "gold_label_is_prompt_input": False,
            "final_test_used": False,
        },
        "cross_validation": {
            "baseline_v2_5_3_metrics": baseline_metrics,
            "nested_v3_metrics": nested["metrics"],
            "nested_relative_macro_f1_improvement": (
                (
                    float(nested["metrics"]["macro_f1"])
                    - float(baseline_metrics["macro_f1"])
                )
                / float(baseline_metrics["macro_f1"])
                if float(baseline_metrics["macro_f1"])
                else 0.0
            ),
            "folds": nested["folds"],
        },
        "success_criteria_for_lockbox_a": {
            "relative_macro_f1_improvement_min": 0.20,
            "cohen_kappa_min": 0.60,
            "class_2_precision_min": 0.60,
            "class_2_recall_min": 0.60,
            "competence_macro_f1_delta_min": -0.02,
            "errors_in_top_30_percent_uncertainty_min": 0.70,
        },
    }
    atomic_json(args.output, artifact)
    return artifact


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--baseline-results", type=Path, required=True)
    parser.add_argument("--baseline-run-id", required=True)
    parser.add_argument("--evidence-results", type=Path, required=True)
    parser.add_argument("--evidence-run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--outer-splits", type=int, default=5)
    parser.add_argument("--inner-splits", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20260723)
    parser.add_argument("--adjudication-margin", type=float, default=0.08)
    parser.add_argument("--review-uncertainty", type=float, default=0.33)
    return parser


def main() -> None:
    artifact = train(build_parser().parse_args())
    print(
        json.dumps(
            {
                "reports": artifact["training"]["reports"],
                "case_ids": artifact["training"]["case_ids"],
                "nested_v3_metrics": artifact["cross_validation"][
                    "nested_v3_metrics"
                ],
                "thresholds": artifact["thresholds"],
                "output_status": artifact["artifact_status"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
