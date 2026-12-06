"""Compare frozen V3 against V2.5.3 on the same sealed lockbox."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from evaluation.calculate_metrics import (
    join_predictions,
    load_gold,
    load_results,
    metric_bundle,
    percentile,
)


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    fieldnames = list(rows[0]) if rows else []
    with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if fieldnames:
            writer.writeheader()
            writer.writerows(rows)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _aligned(
    baseline_rows: list[dict[str, Any]],
    v3_rows: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    def key(row: dict[str, Any]) -> tuple[str, str, str]:
        return row["report_id"], row["scale"], row["criterion"]

    baseline = {key(row): row for row in baseline_rows}
    v3 = {key(row): row for row in v3_rows}
    if set(baseline) != set(v3):
        missing_v3 = sorted(set(baseline) - set(v3))
        missing_baseline = sorted(set(v3) - set(baseline))
        raise ValueError(
            "Lockbox predictions are not paired exactly; "
            f"missing_v3={len(missing_v3)}, missing_baseline={len(missing_baseline)}"
        )
    return [(baseline[item], v3[item]) for item in sorted(baseline)]


def _bootstrap_differences(
    pairs: list[tuple[dict[str, Any], dict[str, Any]]],
    scale: str,
    replicates: int,
    seed: int,
) -> list[dict[str, Any]]:
    classes = (0, 1, 2) if scale == "symptom" else (0, 1)
    scale_pairs = [pair for pair in pairs if pair[0]["scale"] == scale]
    by_case: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for pair in scale_pairs:
        by_case[pair[0]["case_id"]].append(pair)
    case_ids = sorted(by_case)
    generator = random.Random(seed)
    metric_names = (
        "macro_f1",
        "cohen_kappa",
        "class_2_precision",
        "class_2_recall",
    ) if scale == "symptom" else (
        "macro_f1",
        "cohen_kappa",
    )
    samples = {name: [] for name in metric_names}

    def values(rows: list[dict[str, Any]]) -> dict[str, float]:
        metrics = metric_bundle(rows, classes)
        output = {
            "macro_f1": float(metrics["macro_f1"]),
            "cohen_kappa": float(metrics["cohen_kappa"]),
        }
        if scale == "symptom":
            output.update(
                {
                    "class_2_precision": float(
                        metrics["per_class"]["2"]["precision"]
                    ),
                    "class_2_recall": float(
                        metrics["per_class"]["2"]["recall"]
                    ),
                }
            )
        return output

    baseline_full = [pair[0] for pair in scale_pairs]
    v3_full = [pair[1] for pair in scale_pairs]
    baseline_estimate = values(baseline_full)
    v3_estimate = values(v3_full)
    for _ in range(replicates):
        baseline_sample: list[dict[str, Any]] = []
        v3_sample: list[dict[str, Any]] = []
        for _index in case_ids:
            selected = generator.choice(case_ids)
            baseline_sample.extend(pair[0] for pair in by_case[selected])
            v3_sample.extend(pair[1] for pair in by_case[selected])
        baseline_values = values(baseline_sample)
        v3_values = values(v3_sample)
        for name in metric_names:
            samples[name].append(v3_values[name] - baseline_values[name])
    return [
        {
            "scale": scale,
            "metric": name,
            "baseline": baseline_estimate[name],
            "v3": v3_estimate[name],
            "difference": v3_estimate[name] - baseline_estimate[name],
            "ci_95_lower": percentile(samples[name], 0.025),
            "ci_95_upper": percentile(samples[name], 0.975),
            "probability_difference_above_zero": sum(
                value > 0 for value in samples[name]
            )
            / len(samples[name])
            if samples[name]
            else 0.0,
            "bootstrap_replicates": replicates,
            "cluster_unit": "case_id",
            "n_case_ids": len(case_ids),
        }
        for name in metric_names
    ]


def _uncertainty_concentration(
    v3_results: dict[str, dict[str, Any]],
    v3_rows: list[dict[str, Any]],
    fraction: float = 0.30,
) -> dict[str, Any]:
    symptom_rows = [row for row in v3_rows if row["scale"] == "symptom"]
    scored: list[tuple[float, bool]] = []
    for row in symptom_rows:
        result = v3_results[row["report_id"]]
        detail = result["criterion_details"]["symptoms"][row["criterion"]]
        scored.append(
            (
                float(detail["uncertainty"]),
                int(row["y_true"]) != int(row["y_pred"]),
            )
        )
    scored.sort(key=lambda item: item[0], reverse=True)
    selected_count = max(1, math.ceil(len(scored) * fraction))
    total_errors = sum(error for _, error in scored)
    selected_errors = sum(error for _, error in scored[:selected_count])
    return {
        "decision_fraction": fraction,
        "selected_decisions": selected_count,
        "total_decisions": len(scored),
        "selected_errors": selected_errors,
        "total_errors": total_errors,
        "error_capture_rate": selected_errors / total_errors if total_errors else 1.0,
    }


def compare(args: argparse.Namespace) -> dict[str, Any]:
    gold = load_gold(args.labels)
    baseline_results = load_results(args.baseline_results, args.baseline_run_id)
    v3_results = load_results(args.v3_results, args.v3_run_id)
    if any(item.get("local_only") for item in v3_results.values()):
        raise ValueError("Formal lockbox comparison rejects local-only V3 results")
    baseline_rows, baseline_expected = join_predictions(
        gold,
        baseline_results,
        "development",
        args.stage,
    )
    v3_rows, v3_expected = join_predictions(
        gold,
        v3_results,
        "development",
        args.stage,
    )
    if baseline_expected != v3_expected:
        raise ValueError("Baseline and V3 lockbox scopes differ")
    completed_baseline = {row["report_id"] for row in baseline_rows}
    completed_v3 = {row["report_id"] for row in v3_rows}
    missing = sorted(baseline_expected - completed_baseline | v3_expected - completed_v3)
    if missing:
        raise ValueError(
            f"Lockbox comparison is incomplete; first missing report: {missing[0]}"
        )
    pairs = _aligned(baseline_rows, v3_rows)
    metrics: dict[str, dict[str, Any]] = {}
    for scale, classes in (("symptom", (0, 1, 2)), ("competence", (0, 1))):
        metrics[scale] = {
            "baseline": metric_bundle(
                [pair[0] for pair in pairs if pair[0]["scale"] == scale],
                classes,
            ),
            "v3": metric_bundle(
                [pair[1] for pair in pairs if pair[1]["scale"] == scale],
                classes,
            ),
        }
    bootstrap_rows = [
        *_bootstrap_differences(
            pairs, "symptom", args.bootstrap_replicates, args.bootstrap_seed
        ),
        *_bootstrap_differences(
            pairs, "competence", args.bootstrap_replicates, args.bootstrap_seed + 1
        ),
    ]
    uncertainty = _uncertainty_concentration(v3_results, v3_rows)
    symptom_baseline = metrics["symptom"]["baseline"]
    symptom_v3 = metrics["symptom"]["v3"]
    competence_baseline = metrics["competence"]["baseline"]
    competence_v3 = metrics["competence"]["v3"]
    relative_f1 = (
        (
            float(symptom_v3["macro_f1"])
            - float(symptom_baseline["macro_f1"])
        )
        / float(symptom_baseline["macro_f1"])
        if float(symptom_baseline["macro_f1"])
        else 0.0
    )
    checks = {
        "relative_macro_f1_improvement_at_least_20_percent": relative_f1 >= 0.20,
        "cohen_kappa_at_least_0_60": float(symptom_v3["cohen_kappa"]) >= 0.60,
        "class_2_precision_at_least_0_60": float(
            symptom_v3["per_class"]["2"]["precision"]
        )
        >= 0.60,
        "class_2_recall_at_least_0_60": float(
            symptom_v3["per_class"]["2"]["recall"]
        )
        >= 0.60,
        "competence_macro_f1_delta_not_below_minus_0_02": (
            float(competence_v3["macro_f1"])
            - float(competence_baseline["macro_f1"])
        )
        >= -0.02,
        "top_30_percent_uncertainty_capture_at_least_70_percent_errors": (
            float(uncertainty["error_capture_rate"]) >= 0.70
        ),
    }
    summary = {
        "stage": args.stage,
        "expected_reports": len(baseline_expected),
        "case_ids": len(
            {
                row["case_id"]
                for row in baseline_rows
                if row["scale"] == "symptom"
            }
        ),
        "baseline_run_id": args.baseline_run_id,
        "v3_run_id": args.v3_run_id,
        "metrics": metrics,
        "relative_symptom_macro_f1_improvement": relative_f1,
        "uncertainty_concentration": uncertainty,
        "success_checks": checks,
        "go_for_final_test": all(checks.values()),
        "bootstrap": {
            "replicates": args.bootstrap_replicates,
            "seed": args.bootstrap_seed,
            "cluster_unit": "case_id",
        },
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    atomic_json(args.output_dir / "v3_lockbox_comparison.json", summary)
    atomic_csv(args.output_dir / "v3_paired_bootstrap.csv", bootstrap_rows)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--baseline-results", type=Path, required=True)
    parser.add_argument("--baseline-run-id", required=True)
    parser.add_argument("--v3-results", type=Path, required=True)
    parser.add_argument("--v3-run-id", required=True)
    parser.add_argument("--stage", default="v3_lockbox_a")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--bootstrap-replicates", type=int, default=2000)
    parser.add_argument("--bootstrap-seed", type=int, default=20260723)
    return parser


def main() -> None:
    summary = compare(build_parser().parse_args())
    print(
        json.dumps(
            {
                "expected_reports": summary["expected_reports"],
                "relative_macro_f1_improvement": summary[
                    "relative_symptom_macro_f1_improvement"
                ],
                "success_checks": summary["success_checks"],
                "go_for_final_test": summary["go_for_final_test"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
