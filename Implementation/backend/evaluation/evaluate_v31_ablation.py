"""Compare V3.1 OOF predictions with and without Qwen adjudication.

The ablation uses only V3 training labels and case-clustered bootstrap
intervals.  A fixed non-degradation rule decides whether the frozen V3.1
artifact enables or disables selective Qwen adjudication.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from app.core.labels import SYMPTOM_DEFINITIONS
from app.ml.report_v31 import (
    REPORT_V31_OOF_ADJUDICATED_PIPELINE,
    REPORT_V31_OOF_PIPELINE,
    validate_v31_artifact,
)
from evaluation.compare_v3_lockbox import _bootstrap_differences
from evaluation.calculate_metrics import metric_bundle
from evaluation.train_v31 import atomic_json
from evaluation.train_v3_ordinal import file_sha256, load_cases


ADJUDICATION_SELECTION_RULE = {
    "macro_f1_delta_min": 0.005,
    "cohen_kappa_delta_min": -0.005,
    "class_1_f1_delta_min": -0.01,
    "class_2_precision_delta_min": -0.01,
    "class_2_recall_delta_min": -0.01,
}


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain one JSON object")
    return payload


def _load_jsonl(
    path: Path,
    expected_pipeline: str,
    *,
    run_id: str | None = None,
) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at line {line_number}") from exc
            if run_id is not None and item.get("run_id") != run_id:
                continue
            if item.get("pipeline") != expected_pipeline:
                raise ValueError(f"{path} contains an unexpected pipeline")
            if item.get("status") == "success":
                results[str(item["report_id"])] = item
    if not results:
        raise ValueError(f"No successful {expected_pipeline} results found")
    return results


def _rows(
    cases: list[dict[str, str]],
    results: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for case in cases:
        report_id = case["report_id"]
        if report_id not in results:
            raise ValueError(f"Ablation is incomplete; missing {report_id}")
        expected_hash = hashlib.sha256(case["text"].encode("utf-8")).hexdigest()
        if results[report_id].get("text_sha256") != expected_hash:
            raise ValueError(f"Ablation text hash differs for {report_id}")
        for criterion in SYMPTOM_DEFINITIONS:
            rows.append(
                {
                    "case_id": case["case_id"],
                    "report_id": report_id,
                    "scale": "symptom",
                    "criterion": criterion,
                    "y_true": int(case[f"true_symptom__{criterion}"]),
                    "y_pred": int(
                        results[report_id]["symptom_predictions"][criterion]
                    ),
                }
            )
    return rows


def _aligned_pairs(
    no_qwen: list[dict[str, Any]],
    qwen: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    def key(row: dict[str, Any]) -> tuple[str, str]:
        return str(row["report_id"]), str(row["criterion"])

    first = {key(row): row for row in no_qwen}
    second = {key(row): row for row in qwen}
    if set(first) != set(second):
        raise ValueError("V3.1 ablation predictions are not exactly paired")
    return [(first[item], second[item]) for item in sorted(first)]


def _deltas(
    no_qwen: dict[str, Any],
    qwen: dict[str, Any],
) -> dict[str, float]:
    return {
        "macro_f1": float(qwen["macro_f1"]) - float(no_qwen["macro_f1"]),
        "cohen_kappa": (
            float(qwen["cohen_kappa"]) - float(no_qwen["cohen_kappa"])
        ),
        "class_1_f1": (
            float(qwen["per_class"]["1"]["f1"])
            - float(no_qwen["per_class"]["1"]["f1"])
        ),
        "class_2_precision": (
            float(qwen["per_class"]["2"]["precision"])
            - float(no_qwen["per_class"]["2"]["precision"])
        ),
        "class_2_recall": (
            float(qwen["per_class"]["2"]["recall"])
            - float(no_qwen["per_class"]["2"]["recall"])
        ),
    }


def choose_adjudication_policy(
    no_qwen: dict[str, Any],
    qwen: dict[str, Any],
) -> tuple[str, dict[str, bool], dict[str, float]]:
    delta = _deltas(no_qwen, qwen)
    checks = {
        "macro_f1_gain_at_least_0_005": (
            delta["macro_f1"]
            >= ADJUDICATION_SELECTION_RULE["macro_f1_delta_min"]
        ),
        "cohen_kappa_delta_not_below_minus_0_005": (
            delta["cohen_kappa"]
            >= ADJUDICATION_SELECTION_RULE["cohen_kappa_delta_min"]
        ),
        "class_1_f1_delta_not_below_minus_0_01": (
            delta["class_1_f1"]
            >= ADJUDICATION_SELECTION_RULE["class_1_f1_delta_min"]
        ),
        "class_2_precision_delta_not_below_minus_0_01": (
            delta["class_2_precision"]
            >= ADJUDICATION_SELECTION_RULE["class_2_precision_delta_min"]
        ),
        "class_2_recall_delta_not_below_minus_0_01": (
            delta["class_2_recall"]
            >= ADJUDICATION_SELECTION_RULE["class_2_recall_delta_min"]
        ),
    }
    return ("enabled" if all(checks.values()) else "disabled"), checks, delta


def _uncertainty_concentration(
    rows: list[dict[str, Any]],
    oof: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    scored: list[tuple[float, bool]] = []
    for row in rows:
        detail = oof[row["report_id"]]["criterion_details"]["symptoms"][
            row["criterion"]
        ]
        scored.append(
            (
                float(detail["uncertainty"]),
                int(row["y_true"]) != int(row["y_pred"]),
            )
        )
    scored.sort(key=lambda item: item[0], reverse=True)
    selected_count = max(1, math.ceil(0.30 * len(scored)))
    total_errors = sum(error for _, error in scored)
    selected_errors = sum(error for _, error in scored[:selected_count])
    return {
        "decision_fraction": 0.30,
        "selected_decisions": selected_count,
        "selected_errors": selected_errors,
        "total_decisions": len(scored),
        "total_errors": total_errors,
        "error_capture_rate": (
            selected_errors / total_errors if total_errors else 1.0
        ),
    }


def evaluate(args: argparse.Namespace) -> dict[str, Any]:
    candidate = validate_v31_artifact(
        _load_json(args.candidate), allow_candidate=True
    )
    if candidate.get("artifact_status") != "candidate_after_nested_cv":
        raise ValueError("V3.1 ablation requires an unfrozen candidate")
    candidate_hash = file_sha256(args.candidate)
    cv = _load_json(args.cv_report)
    cv_hash = file_sha256(args.cv_report)
    oof_hash = file_sha256(args.oof_results)
    adjudicated_hash = file_sha256(args.adjudicated_results)
    if cv.get("candidate_artifact_sha256") != candidate_hash:
        raise ValueError("CV report belongs to another V3.1 candidate")
    if cv.get("oof_results_sha256") != oof_hash:
        raise ValueError("OOF predictions differ from the CV report")
    if not cv.get("all_model_checks_passed"):
        raise ValueError("V3.1 CV checks failed; ablation must not be evaluated")

    cases = load_cases(args.cases)
    oof = _load_jsonl(args.oof_results, REPORT_V31_OOF_PIPELINE)
    adjudicated = _load_jsonl(
        args.adjudicated_results,
        REPORT_V31_OOF_ADJUDICATED_PIPELINE,
        run_id=args.adjudicated_run_id,
    )
    if any(
        item.get("candidate_artifact_sha256") != candidate_hash
        or item.get("cv_report_sha256") != cv_hash
        or item.get("oof_results_sha256") != oof_hash
        for item in adjudicated.values()
    ):
        raise ValueError("Adjudication rows mix V3.1 source files")
    no_qwen_rows = _rows(cases, oof)
    qwen_rows = _rows(cases, adjudicated)
    no_qwen_metrics = metric_bundle(no_qwen_rows, (0, 1, 2))
    qwen_metrics = metric_bundle(qwen_rows, (0, 1, 2))
    policy, checks, deltas = choose_adjudication_policy(
        no_qwen_metrics, qwen_metrics
    )
    baseline_macro = float(cv["baseline_v2_5_3_metrics"]["macro_f1"])
    qwen_relative = (
        (float(qwen_metrics["macro_f1"]) - baseline_macro) / baseline_macro
        if baseline_macro
        else 0.0
    )
    no_qwen_uncertainty = _uncertainty_concentration(no_qwen_rows, oof)
    qwen_uncertainty = _uncertainty_concentration(qwen_rows, oof)
    checks.update(
        {
            "qwen_relative_macro_f1_improvement_at_least_20_percent": (
                qwen_relative >= 0.20
            ),
            "qwen_cohen_kappa_at_least_0_60": (
                float(qwen_metrics["cohen_kappa"]) >= 0.60
            ),
            "qwen_class_2_precision_at_least_0_60": (
                float(qwen_metrics["per_class"]["2"]["precision"]) >= 0.60
            ),
            "qwen_class_2_recall_at_least_0_60": (
                float(qwen_metrics["per_class"]["2"]["recall"]) >= 0.60
            ),
            "qwen_top_30_percent_uncertainty_capture_at_least_70_percent_errors": (
                float(qwen_uncertainty["error_capture_rate"]) >= 0.70
            ),
        }
    )
    policy = "enabled" if all(checks.values()) else "disabled"
    pairs = _aligned_pairs(no_qwen_rows, qwen_rows)
    bootstrap = _bootstrap_differences(
        pairs,
        "symptom",
        args.bootstrap_replicates,
        args.bootstrap_seed,
    )
    selected_metrics = (
        qwen_metrics if policy == "enabled" else no_qwen_metrics
    )
    result = {
        "schema_version": 1,
        "pipeline": "report-v3.1-adjudication-ablation",
        "stage": "training_oof_only",
        "candidate_artifact_sha256": candidate_hash,
        "cv_report_sha256": cv_hash,
        "oof_results_sha256": oof_hash,
        "adjudicated_results_sha256": adjudicated_hash,
        "adjudicated_run_id": args.adjudicated_run_id,
        "reports": len(cases),
        "case_ids": len({case["case_id"] for case in cases}),
        "criterion_rows": len(no_qwen_rows),
        "metrics": {
            "without_qwen": no_qwen_metrics,
            "with_qwen": qwen_metrics,
            "selected": selected_metrics,
        },
        "uncertainty_concentration": {
            "without_qwen": no_qwen_uncertainty,
            "with_qwen": qwen_uncertainty,
            "selected": (
                qwen_uncertainty
                if policy == "enabled"
                else no_qwen_uncertainty
            ),
        },
        "deltas_with_minus_without": deltas,
        "paired_case_bootstrap": {
            "replicates": args.bootstrap_replicates,
            "seed": args.bootstrap_seed,
            "cluster_unit": "case_id",
            "differences": bootstrap,
        },
        "selection_rule": ADJUDICATION_SELECTION_RULE,
        "selection_checks": checks,
        "selected_adjudication_policy": policy,
        "gold_labels_sent_to_qwen": False,
        "lockbox_a_used": False,
        "lockbox_b_used": False,
        "final_test_used": False,
    }
    atomic_json(args.output, result)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--cv-report", type=Path, required=True)
    parser.add_argument("--oof-results", type=Path, required=True)
    parser.add_argument("--adjudicated-results", type=Path, required=True)
    parser.add_argument("--adjudicated-run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bootstrap-replicates", type=int, default=2000)
    parser.add_argument("--bootstrap-seed", type=int, default=20260726)
    return parser


def main() -> None:
    result = evaluate(build_parser().parse_args())
    print(
        json.dumps(
            {
                "without_qwen": result["metrics"]["without_qwen"],
                "with_qwen": result["metrics"]["with_qwen"],
                "deltas_with_minus_without": result[
                    "deltas_with_minus_without"
                ],
                "selection_checks": result["selection_checks"],
                "selected_adjudication_policy": result[
                    "selected_adjudication_policy"
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
