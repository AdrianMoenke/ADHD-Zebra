"""Tune criterion-specific confidence thresholds on development data only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from app.core.labels import COMPETENCE_DEFINITIONS, SYMPTOM_DEFINITIONS
from evaluation.calculate_metrics import (
    COMPETENCE_CLASSES,
    SYMPTOM_CLASSES,
    atomic_csv,
    atomic_json,
    join_predictions,
    load_gold,
    load_results,
    metric_bundle,
    safe_div,
)
from evaluation.tune_confidence_thresholds import threshold_values


def positive_binary_metrics(rows: list[dict[str, Any]]) -> dict[str, float | int]:
    true_positive = sum(
        int(row["y_true"]) > 0 and int(row["y_pred"]) > 0 for row in rows
    )
    false_positive = sum(
        int(row["y_true"]) == 0 and int(row["y_pred"]) > 0 for row in rows
    )
    false_negative = sum(
        int(row["y_true"]) > 0 and int(row["y_pred"]) == 0 for row in rows
    )
    return {
        "positive_precision": safe_div(
            true_positive,
            true_positive + false_positive,
        ),
        "positive_recall": safe_div(
            true_positive,
            true_positive + false_negative,
        ),
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "actual_positive": true_positive + false_negative,
        "predicted_positive": true_positive + false_positive,
    }


def threshold_rows(
    rows: list[dict[str, Any]],
    threshold: float,
) -> list[dict[str, Any]]:
    output = []
    for row in rows:
        prediction = int(row["y_pred_raw"])
        confidence = float(row["model_confidence"])
        if prediction > 0 and confidence < threshold:
            prediction = 0
        output.append({**row, "y_pred": prediction})
    return output


def tune(args: argparse.Namespace) -> dict[str, Any]:
    if args.split != "development":
        raise ValueError("Criterion threshold tuning is restricted to development data.")
    for value, name in (
        (args.min_symptom_recall, "--min-symptom-recall"),
        (args.min_competence_recall, "--min-competence-recall"),
    ):
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name} must be between 0 and 1")

    gold = load_gold(args.labels)
    results = load_results(args.results, args.run_id)
    if not results:
        raise ValueError("No successful predictions found for this run id.")
    pipelines = {item.get("pipeline", "sentence-v1") for item in results.values()}
    if len(pipelines) != 1 or not next(iter(pipelines)).startswith("report-v2"):
        raise ValueError("Criterion confidence tuning requires one report-v2 run.")
    pipeline = next(iter(pipelines))
    prompt_versions = {
        item.get("prompt_version", pipeline) for item in results.values()
    }
    if len(prompt_versions) != 1:
        raise ValueError("Run mixes prompt versions; use a separate run id.")
    prompt_version = next(iter(prompt_versions))

    raw_rows, expected = join_predictions(
        gold,
        results,
        args.split,
        args.stage,
        {"symptom": 0.0, "competence": 0.0},
    )
    completed = {row["report_id"] for row in raw_rows}
    if expected - completed:
        raise ValueError(
            "Selected development scope is incomplete; finish all reports before tuning."
        )

    grid: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
    selected: dict[str, dict[str, float]] = {
        "symptom": {},
        "competence": {},
    }
    definitions_by_scale = {
        "symptom": SYMPTOM_DEFINITIONS,
        "competence": COMPETENCE_DEFINITIONS,
    }
    classes_by_scale = {
        "symptom": SYMPTOM_CLASSES,
        "competence": COMPETENCE_CLASSES,
    }
    minimum_recall = {
        "symptom": args.min_symptom_recall,
        "competence": args.min_competence_recall,
    }

    for scale, definitions in definitions_by_scale.items():
        for criterion in definitions:
            criterion_rows = [
                row for row in raw_rows
                if row["scale"] == scale and row["criterion"] == criterion
            ]
            candidates: list[dict[str, Any]] = []
            for threshold in threshold_values(args.step):
                adjusted = threshold_rows(criterion_rows, threshold)
                metrics = metric_bundle(adjusted, classes_by_scale[scale])
                binary = positive_binary_metrics(adjusted)
                candidate = {
                    "scale": scale,
                    "criterion": criterion,
                    "threshold": threshold,
                    "macro_f1": metrics["macro_f1"],
                    "balanced_accuracy": metrics["balanced_accuracy"],
                    "accuracy": metrics["accuracy"],
                    **binary,
                    "meets_min_positive_recall": (
                        binary["actual_positive"] > 0
                        and binary["positive_recall"] >= minimum_recall[scale]
                    ),
                }
                candidates.append(candidate)
                grid.append(candidate)

            actual_positive = int(candidates[0]["actual_positive"])
            eligible = [
                row for row in candidates if row["meets_min_positive_recall"]
            ]
            if actual_positive == 0:
                best = candidates[0]
                status = "no_positive_gold_keep_zero"
            elif not eligible:
                best = candidates[0]
                status = "baseline_below_min_recall_keep_zero"
            else:
                best = max(
                    eligible,
                    key=lambda row: (
                        row["macro_f1"],
                        row["balanced_accuracy"],
                        row["positive_precision"],
                        -row["threshold"],
                    ),
                )
                status = "selected"
            selected[scale][criterion] = float(best["threshold"])
            summary.append({**best, "selection_status": status})

    output_dir = args.output_dir.resolve()
    atomic_csv(output_dir / "criterion_threshold_grid.csv", grid)
    atomic_csv(output_dir / "criterion_threshold_summary.csv", summary)
    config = {
        "schema_version": 3,
        "run_id": args.run_id,
        "pipeline": pipeline,
        "prompt_version": prompt_version,
        "selected_on_split": args.split,
        "selected_on_stage": args.stage,
        "selection_objective": (
            "per-criterion macro_f1, constrained by minimum binary positive recall"
        ),
        "step": args.step,
        "minimum_positive_recall": {
            "symptom": args.min_symptom_recall,
            "competence": args.min_competence_recall,
        },
        "symptom_min_confidence": 0.0,
        "competence_min_confidence": 0.0,
        "criterion_min_confidence": selected,
        "development_selection_summary": summary,
    }
    atomic_json(output_dir / "threshold_config.json", config)
    return config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--labels",
        type=Path,
        default=Path("/code/evaluation_data/prepared/labels.csv"),
    )
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--split", choices=("development", "test"), default="development")
    parser.add_argument("--stage", required=True)
    parser.add_argument("--step", type=float, default=0.05)
    parser.add_argument("--min-symptom-recall", type=float, default=0.70)
    parser.add_argument("--min-competence-recall", type=float, default=0.70)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/code/evaluation_results/criterion_threshold_tuning"),
    )
    return parser


def main() -> None:
    print(json.dumps(tune(build_parser().parse_args()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
