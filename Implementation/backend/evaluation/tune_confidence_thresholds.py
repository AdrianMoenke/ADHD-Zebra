"""Select separate report-v2 confidence thresholds on development data only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from evaluation.calculate_metrics import (
    COMPETENCE_CLASSES,
    SYMPTOM_CLASSES,
    atomic_csv,
    atomic_json,
    join_predictions,
    load_gold,
    load_results,
    metric_bundle,
)


def threshold_values(step: float) -> list[float]:
    if not 0 < step <= 1:
        raise ValueError("--step must be greater than 0 and at most 1")
    count = int(round(1.0 / step))
    values = [round(index * step, 10) for index in range(count + 1)] + [1.0]
    return sorted({min(value, 1.0) for value in values if value <= 1.0})


def tune(args: argparse.Namespace) -> dict[str, Any]:
    if args.split != "development":
        raise ValueError("Threshold tuning is restricted to split=development.")
    gold = load_gold(args.labels)
    results = load_results(args.results, args.run_id)
    if not results:
        raise ValueError("No successful predictions found for this run id.")
    pipelines = {item.get("pipeline", "sentence-v1") for item in results.values()}
    if len(pipelines) != 1 or not next(iter(pipelines)).startswith("report-v2"):
        raise ValueError("Confidence tuning requires one report-v2 pipeline only.")
    pipeline = next(iter(pipelines))
    prompt_versions = {
        item.get("prompt_version", pipeline) for item in results.values()
    }
    if len(prompt_versions) != 1:
        raise ValueError("Run mixes prompt versions; use a separate run id.")
    prompt_version = next(iter(prompt_versions))
    if not 0.0 <= args.min_competence_recall <= 1.0:
        raise ValueError("--min-competence-recall must be between 0 and 1")

    grid_rows: list[dict[str, Any]] = []
    for symptom_threshold in threshold_values(args.step):
        for competence_threshold in threshold_values(args.step):
            rows, expected = join_predictions(
                gold,
                results,
                args.split,
                args.stage,
                {
                    "symptom": symptom_threshold,
                    "competence": competence_threshold,
                },
            )
            completed = {row["report_id"] for row in rows}
            if expected - completed:
                raise ValueError(
                    "Selected development scope is incomplete; finish all reports before tuning."
                )
            symptom_metrics = metric_bundle(
                [row for row in rows if row["scale"] == "symptom"],
                SYMPTOM_CLASSES,
            )
            competence_metrics = metric_bundle(
                [row for row in rows if row["scale"] == "competence"],
                COMPETENCE_CLASSES,
            )
            objective = (
                symptom_metrics["macro_f1"] + competence_metrics["macro_f1"]
            ) / 2
            competence_matrix = competence_metrics["confusion_matrix"]
            grid_rows.append(
                {
                    "symptom_min_confidence": symptom_threshold,
                    "competence_min_confidence": competence_threshold,
                    "objective_mean_macro_f1": objective,
                    "symptom_macro_f1": symptom_metrics["macro_f1"],
                    "symptom_balanced_accuracy": symptom_metrics["balanced_accuracy"],
                    "competence_macro_f1": competence_metrics["macro_f1"],
                    "competence_balanced_accuracy": competence_metrics[
                        "balanced_accuracy"
                    ],
                    "competence_positive_precision": competence_metrics["per_class"][
                        "1"
                    ]["precision"],
                    "competence_positive_recall": competence_metrics["per_class"]["1"][
                        "recall"
                    ],
                    "competence_false_positives": competence_matrix["0"]["1"],
                    "competence_false_negatives": competence_matrix["1"]["0"],
                    "meets_min_competence_recall": competence_metrics["per_class"]["1"][
                        "recall"
                    ]
                    >= args.min_competence_recall,
                    "n_reports": len(completed),
                    "n_case_ids": len({row["case_id"] for row in rows}),
                }
            )

    eligible_rows = [row for row in grid_rows if row["meets_min_competence_recall"]]
    if not eligible_rows:
        raise ValueError(
            "No threshold combination meets --min-competence-recall; lower the "
            "constraint explicitly if that trade-off is acceptable."
        )
    # Prefer the less interventionist (lower) thresholds when scores tie.
    best = max(
        eligible_rows,
        key=lambda row: (
            row["objective_mean_macro_f1"],
            -(row["symptom_min_confidence"] + row["competence_min_confidence"]),
        ),
    )
    output_dir = args.output_dir.resolve()
    atomic_csv(output_dir / "threshold_grid.csv", grid_rows)
    atomic_csv(
        output_dir / "competence_threshold_tradeoff.csv",
        [row for row in grid_rows if row["symptom_min_confidence"] == 0.0],
    )
    config = {
        "schema_version": 2,
        "run_id": args.run_id,
        "pipeline": pipeline,
        "prompt_version": prompt_version,
        "selected_on_split": args.split,
        "selected_on_stage": args.stage,
        "selection_objective": (
            "mean(symptom_macro_f1, competence_macro_f1), constrained by "
            "minimum competence recall"
        ),
        "min_competence_recall": args.min_competence_recall,
        "step": args.step,
        "symptom_min_confidence": best["symptom_min_confidence"],
        "competence_min_confidence": best["competence_min_confidence"],
        "development_metrics_at_selection": best,
    }
    atomic_json(output_dir / "threshold_config.json", config)
    return config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--labels", type=Path, default=Path("/code/evaluation_data/prepared/labels.csv")
    )
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--split", choices=("development", "test"), default="development")
    parser.add_argument("--stage")
    parser.add_argument("--step", type=float, default=0.1)
    parser.add_argument(
        "--min-competence-recall",
        type=float,
        default=0.70,
        help=(
            "Do not select a threshold that lowers positive competence recall "
            "below this value (default: 0.70)."
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/code/evaluation_results/threshold_tuning"),
    )
    return parser


def main() -> None:
    print(json.dumps(tune(build_parser().parse_args()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
