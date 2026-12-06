"""Calculate criterion metrics, clinical error transitions and cluster bootstrap CIs."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Iterable

from app.core.labels import COMPETENCE_DEFINITIONS, SYMPTOM_DEFINITIONS


SYMPTOM_CLASSES = (0, 1, 2)
COMPETENCE_CLASSES = (0, 1)


def is_report_pipeline(value: Any) -> bool:
    return isinstance(value, str) and (
        value.startswith("report-v2") or value.startswith("report-v3")
    )


def safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def metric_bundle(rows: list[dict[str, Any]], classes: tuple[int, ...]) -> dict[str, Any]:
    matrix = {actual: {predicted: 0 for predicted in classes} for actual in classes}
    for row in rows:
        actual = int(row["y_true"])
        predicted = int(row["y_pred"])
        if actual in matrix and predicted in matrix[actual]:
            matrix[actual][predicted] += 1

    total = sum(sum(values.values()) for values in matrix.values())
    correct = sum(matrix[label][label] for label in classes)
    per_class: dict[str, dict[str, float | int]] = {}
    recalls_with_support = []
    f1_values = []
    true_margins: dict[int, int] = {}
    predicted_margins: dict[int, int] = {}
    for label in classes:
        tp = matrix[label][label]
        support = sum(matrix[label].values())
        predicted_count = sum(matrix[actual][label] for actual in classes)
        precision = safe_div(tp, predicted_count)
        recall = safe_div(tp, support)
        f1 = safe_div(2 * precision * recall, precision + recall)
        true_margins[label] = support
        predicted_margins[label] = predicted_count
        if support:
            recalls_with_support.append(recall)
        f1_values.append(f1)
        per_class[str(label)] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
            "predicted": predicted_count,
        }

    accuracy = safe_div(correct, total)
    expected = (
        sum(true_margins[label] * predicted_margins[label] for label in classes)
        / (total * total)
        if total
        else 0.0
    )
    kappa = safe_div(accuracy - expected, 1 - expected) if total else 0.0
    return {
        "n": total,
        "accuracy": accuracy,
        "balanced_accuracy": (
            sum(recalls_with_support) / len(recalls_with_support)
            if recalls_with_support
            else 0.0
        ),
        "macro_f1": sum(f1_values) / len(f1_values) if f1_values else 0.0,
        "cohen_kappa": kappa,
        "per_class": per_class,
        "confusion_matrix": {
            str(actual): {str(predicted): matrix[actual][predicted] for predicted in classes}
            for actual in classes
        },
    }


def flatten_metrics(prefix: dict[str, Any], metrics: dict[str, Any], classes: tuple[int, ...]) -> dict[str, Any]:
    row = dict(prefix)
    for key in ("n", "accuracy", "balanced_accuracy", "macro_f1", "cohen_kappa"):
        row[key] = metrics[key]
    for label in classes:
        values = metrics["per_class"][str(label)]
        for key in ("precision", "recall", "f1", "support", "predicted"):
            row[f"class_{label}_{key}"] = values[key]
    row["confusion_matrix_json"] = json.dumps(metrics["confusion_matrix"], separators=(",", ":"))
    return row


def atomic_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        if fieldnames:
            writer.writeheader()
            writer.writerows(rows)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def load_gold(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["y_true"] = int(row["y_true"])
    return rows


def load_results(path: Path, run_id: str) -> dict[str, dict[str, Any]]:
    latest_success: dict[str, dict[str, Any]] = {}
    pipelines: set[str] = set()
    prompt_versions: set[str] = set()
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
            pipeline = item.get("pipeline", "sentence-v1")
            pipelines.add(pipeline)
            prompt_versions.add(item.get("prompt_version", pipeline))
            latest_success[str(item["report_id"])] = item
    if len(pipelines) > 1 or len(prompt_versions) > 1:
        raise ValueError(
            f"Run id {run_id!r} mixes pipelines or prompt versions; use separate run ids."
        )
    return latest_success


def join_predictions(
    gold: list[dict[str, Any]],
    results: dict[str, dict[str, Any]],
    split: str | None,
    stage: str | None,
    confidence_thresholds: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], set[str]]:
    joined: list[dict[str, Any]] = []
    expected_reports: set[str] = set()
    for label in gold:
        if split and label["split"] != split:
            continue
        if stage and label["stage"] != stage:
            continue
        expected_reports.add(label["report_id"])
        result = results.get(label["report_id"])
        if result is None:
            continue
        predictions = (
            result["symptom_predictions"]
            if label["scale"] == "symptom"
            else result["competence_predictions"]
        )
        if label["criterion"] not in predictions:
            raise ValueError(
                f"Missing prediction for {label['report_id']} / {label['scale']} / "
                f"{label['criterion']}"
            )
        prediction = int(predictions[label["criterion"]])
        raw_prediction = prediction
        model_confidence: float | str = ""
        evidence_ids: list[str] = []
        evidence: list[str] = []
        thresholds = confidence_thresholds or {}
        threshold = float(thresholds.get(label["scale"], 0.0))
        criterion_thresholds = thresholds.get("criteria", {})
        if isinstance(criterion_thresholds, dict):
            scale_thresholds = criterion_thresholds.get(label["scale"], {})
            if isinstance(scale_thresholds, dict):
                threshold = float(
                    scale_thresholds.get(label["criterion"], threshold)
                )
        if is_report_pipeline(result.get("pipeline")):
            detail_scale = "symptoms" if label["scale"] == "symptom" else "competencies"
            try:
                detail = result["criterion_details"][detail_scale][label["criterion"]]
                model_confidence = float(detail["confidence"])
                evidence_ids = list(detail.get("evidence_ids", []))
                evidence = list(detail.get("evidence", []))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"Missing confidence for {label['report_id']} / {label['criterion']}"
                ) from exc
            if threshold > 0 and prediction > 0 and model_confidence < threshold:
                prediction = 0
        elif threshold > 0:
            raise ValueError(
                "Confidence thresholds are only supported for report-v2 pipelines."
            )

        joined.append(
            {
                **label,
                "y_pred": prediction,
                "y_pred_raw": raw_prediction,
                "model_confidence": model_confidence,
                "confidence_threshold": threshold,
                "threshold_changed_prediction": raw_prediction != prediction,
                "evidence_ids_json": json.dumps(evidence_ids, ensure_ascii=False),
                "evidence_json": json.dumps(evidence, ensure_ascii=False),
                "run_id": result["run_id"],
                "model": result.get("model", ""),
                "pipeline": result.get("pipeline", "sentence-v1"),
                "prompt_version": result.get("prompt_version", "sentence-v1"),
                "duration_seconds": result.get("duration_seconds", ""),
            }
        )
    return joined, expected_reports


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def bootstrap_clustered(
    rows: list[dict[str, Any]],
    classes: tuple[int, ...],
    replicates: int,
    seed: int,
    requested_metrics: dict[str, Callable[[dict[str, Any]], float]],
) -> list[dict[str, Any]]:
    rows_by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        rows_by_case[row["case_id"]].append(row)
    case_ids = sorted(rows_by_case)
    if not case_ids or replicates <= 0:
        return []
    generator = random.Random(seed)
    samples: dict[str, list[float]] = {name: [] for name in requested_metrics}
    for _ in range(replicates):
        sampled_rows: list[dict[str, Any]] = []
        for _index in range(len(case_ids)):
            sampled_case = generator.choice(case_ids)
            sampled_rows.extend(rows_by_case[sampled_case])
        metrics = metric_bundle(sampled_rows, classes)
        for name, extractor in requested_metrics.items():
            samples[name].append(float(extractor(metrics)))

    estimate = metric_bundle(rows, classes)
    return [
        {
            "metric": name,
            "estimate": extractor(estimate),
            "ci_95_lower": percentile(samples[name], 0.025),
            "ci_95_upper": percentile(samples[name], 0.975),
            "bootstrap_replicates": replicates,
            "cluster_unit": "case_id",
            "n_case_ids": len(case_ids),
        }
        for name, extractor in requested_metrics.items()
    ]


def transition_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    symptom_rows = [row for row in rows if row["scale"] == "symptom"]
    transitions = ((2, 0), (2, 1), (1, 0))
    output = []
    groups = {"__ALL__": symptom_rows}
    for criterion in sorted({row["criterion"] for row in symptom_rows}):
        groups[criterion] = [row for row in symptom_rows if row["criterion"] == criterion]
    for criterion, group in groups.items():
        for actual, predicted in transitions:
            opportunities = sum(int(row["y_true"]) == actual for row in group)
            count = sum(
                int(row["y_true"]) == actual and int(row["y_pred"]) == predicted
                for row in group
            )
            output.append(
                {
                    "scale": "symptom",
                    "criterion": criterion,
                    "transition": f"{actual}->{predicted}",
                    "count": count,
                    "opportunities_y_true": opportunities,
                    "rate_among_source_class": safe_div(count, opportunities),
                }
            )
    return output


def criterion_error_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create directly sortable error counts, especially competence false positives."""
    output: list[dict[str, Any]] = []
    for scale in ("symptom", "competence"):
        scale_rows = [row for row in rows if row["scale"] == scale]
        criteria = sorted({row["criterion"] for row in scale_rows})
        scale_output: list[dict[str, Any]] = []
        for criterion in criteria:
            group = [row for row in scale_rows if row["criterion"] == criterion]
            false_positive = sum(
                int(row["y_true"]) == 0 and int(row["y_pred"]) > 0 for row in group
            )
            false_negative = sum(
                int(row["y_true"]) > 0 and int(row["y_pred"]) == 0 for row in group
            )
            underestimated = sum(
                int(row["y_pred"]) < int(row["y_true"]) for row in group
            )
            overestimated = sum(
                int(row["y_pred"]) > int(row["y_true"]) for row in group
            )
            correct = sum(int(row["y_pred"]) == int(row["y_true"]) for row in group)
            predicted_positive = sum(int(row["y_pred"]) > 0 for row in group)
            actual_positive = sum(int(row["y_true"]) > 0 for row in group)
            true_positive_binary = sum(
                int(row["y_true"]) > 0 and int(row["y_pred"]) > 0 for row in group
            )
            scale_output.append(
                {
                    "scale": scale,
                    "criterion": criterion,
                    "n": len(group),
                    "correct": correct,
                    "errors": len(group) - correct,
                    "error_rate": safe_div(len(group) - correct, len(group)),
                    "false_positive": false_positive,
                    "false_negative": false_negative,
                    "underestimated": underestimated,
                    "overestimated": overestimated,
                    "actual_positive": actual_positive,
                    "predicted_positive": predicted_positive,
                    "positive_precision_binary": safe_div(
                        true_positive_binary, predicted_positive
                    ),
                    "positive_recall_binary": safe_div(
                        true_positive_binary, actual_positive
                    ),
                }
            )
        scale_output.sort(
            key=lambda row: (-row["false_positive"], -row["errors"], row["criterion"])
        )
        for rank, row in enumerate(scale_output, start=1):
            row["false_positive_rank_within_scale"] = rank
            output.append(row)
    return output


def _confidence_outcome(row: dict[str, Any]) -> str:
    actual = int(row["y_true"])
    predicted = int(row["y_pred"])
    if actual == 0 and predicted == 0:
        return "true_negative"
    if actual == 0 and predicted > 0:
        return "false_positive"
    if actual > 0 and predicted == 0:
        return "false_negative"
    if predicted == actual:
        return "true_positive_exact"
    if predicted < actual:
        return "underestimated_positive"
    return "overestimated_positive"


def confidence_diagnostic_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare confidence distributions for correct and incorrect decisions."""
    usable = [row for row in rows if isinstance(row.get("model_confidence"), float)]
    if not usable:
        return []
    output: list[dict[str, Any]] = []
    for scale in ("symptom", "competence"):
        scale_rows = [row for row in usable if row["scale"] == scale]
        groups = {"__ALL__": scale_rows}
        for criterion in sorted({row["criterion"] for row in scale_rows}):
            groups[criterion] = [
                row for row in scale_rows if row["criterion"] == criterion
            ]
        for criterion, group in groups.items():
            outcomes = sorted({_confidence_outcome(row) for row in group})
            for outcome in outcomes:
                values = [
                    float(row["model_confidence"])
                    for row in group
                    if _confidence_outcome(row) == outcome
                ]
                output.append(
                    {
                        "scale": scale,
                        "criterion": criterion,
                        "outcome": outcome,
                        "n": len(values),
                        "confidence_mean": sum(values) / len(values),
                        "confidence_min": min(values),
                        "confidence_p25": percentile(values, 0.25),
                        "confidence_median": percentile(values, 0.5),
                        "confidence_p75": percentile(values, 0.75),
                        "confidence_max": max(values),
                    }
                )
    return output


def calculate(args: argparse.Namespace) -> dict[str, Any]:
    gold = load_gold(args.labels)
    results = load_results(args.results, args.run_id)
    if not results:
        raise ValueError("No successful predictions found for this run id.")
    confidence_thresholds: dict[str, Any] = {
        "symptom": 0.0,
        "competence": 0.0,
        "criteria": {"symptom": {}, "competence": {}},
    }
    if args.threshold_config:
        with args.threshold_config.open("r", encoding="utf-8") as handle:
            threshold_payload = json.load(handle)
        result_pipelines = {
            item.get("pipeline", "sentence-v1") for item in results.values()
        }
        result_prompt_versions = {
            item.get("prompt_version", item.get("pipeline", "sentence-v1"))
            for item in results.values()
        }
        if len(result_pipelines) != 1 or not next(
            iter(result_pipelines)
        ).startswith("report-v2"):
            raise ValueError("Threshold config requires one report-v2 pipeline.")
        if threshold_payload.get("pipeline") not in (None, next(iter(result_pipelines))):
            raise ValueError("Threshold config was selected for a different pipeline.")
        if threshold_payload.get("prompt_version") not in (
            None,
            next(iter(result_prompt_versions)),
        ):
            raise ValueError("Threshold config was selected for a different prompt version.")
        confidence_thresholds = {
            "symptom": float(threshold_payload["symptom_min_confidence"]),
            "competence": float(threshold_payload["competence_min_confidence"]),
            "criteria": threshold_payload.get(
                "criterion_min_confidence",
                {"symptom": {}, "competence": {}},
            ),
        }
        all_thresholds = [
            confidence_thresholds["symptom"],
            confidence_thresholds["competence"],
        ]
        criterion_thresholds = confidence_thresholds["criteria"]
        if not isinstance(criterion_thresholds, dict):
            raise ValueError("criterion_min_confidence must be an object.")
        for scale in ("symptom", "competence"):
            scale_values = criterion_thresholds.get(scale, {})
            if not isinstance(scale_values, dict):
                raise ValueError(
                    f"criterion_min_confidence/{scale} must be an object."
                )
            unknown = set(scale_values) - set(
                SYMPTOM_DEFINITIONS if scale == "symptom" else COMPETENCE_DEFINITIONS
            )
            if unknown:
                raise ValueError(
                    f"Unknown {scale} criterion threshold: {sorted(unknown)[0]}"
                )
            all_thresholds.extend(float(value) for value in scale_values.values())
        if any(not 0.0 <= value <= 1.0 for value in all_thresholds):
            raise ValueError("Confidence thresholds must be between 0 and 1.")
    rows, expected_reports = join_predictions(
        gold,
        results,
        args.split,
        args.stage,
        confidence_thresholds,
    )
    completed_reports = {row["report_id"] for row in rows}
    if not rows:
        raise ValueError("No successful predictions match run id and selected filters.")

    output_dir = args.output_dir.resolve()
    atomic_csv(output_dir / "predictions_long.csv", rows)

    overall_json: dict[str, Any] = {}
    overall_rows = []
    per_criterion_rows = []
    diagnosis_rows = []
    bootstrap_rows = []

    for scale, classes in (("symptom", SYMPTOM_CLASSES), ("competence", COMPETENCE_CLASSES)):
        scale_rows = [row for row in rows if row["scale"] == scale]
        metrics = metric_bundle(scale_rows, classes)
        overall_json[scale] = metrics
        overall_rows.append(
            flatten_metrics(
                {
                    "scale": scale,
                    "n_reports": len({row["report_id"] for row in scale_rows}),
                    "n_case_ids": len({row["case_id"] for row in scale_rows}),
                },
                metrics,
                classes,
            )
        )

        for criterion in sorted({row["criterion"] for row in scale_rows}):
            subset = [row for row in scale_rows if row["criterion"] == criterion]
            per_criterion_rows.append(
                flatten_metrics(
                    {
                        "scale": scale,
                        "criterion": criterion,
                        "n_reports": len({row["report_id"] for row in subset}),
                        "n_case_ids": len({row["case_id"] for row in subset}),
                    },
                    metric_bundle(subset, classes),
                    classes,
                )
            )

        for diagnosis in sorted({row["diagnosis_group"] for row in scale_rows}):
            subset = [row for row in scale_rows if row["diagnosis_group"] == diagnosis]
            n_case_ids = len({row["case_id"] for row in subset})
            diagnosis_rows.append(
                flatten_metrics(
                    {
                        "diagnosis_group": diagnosis,
                        "scale": scale,
                        "n_reports": len({row["report_id"] for row in subset}),
                        "n_case_ids": n_case_ids,
                        "interpretation_flag": "small_n" if n_case_ids < 5 else "",
                    },
                    metric_bundle(subset, classes),
                    classes,
                )
            )

        if scale == "symptom":
            extractors = {
                "accuracy": lambda metric: metric["accuracy"],
                "balanced_accuracy": lambda metric: metric["balanced_accuracy"],
                "macro_f1": lambda metric: metric["macro_f1"],
                "cohen_kappa": lambda metric: metric["cohen_kappa"],
                "class_2_recall": lambda metric: metric["per_class"]["2"]["recall"],
                "class_2_precision": lambda metric: metric["per_class"]["2"]["precision"],
            }
        else:
            extractors = {
                "accuracy": lambda metric: metric["accuracy"],
                "balanced_accuracy": lambda metric: metric["balanced_accuracy"],
                "macro_f1": lambda metric: metric["macro_f1"],
                "cohen_kappa": lambda metric: metric["cohen_kappa"],
                "class_1_recall": lambda metric: metric["per_class"]["1"]["recall"],
                "class_1_precision": lambda metric: metric["per_class"]["1"]["precision"],
            }
        for bootstrap in bootstrap_clustered(
            scale_rows,
            classes,
            args.bootstrap_replicates,
            args.bootstrap_seed + (0 if scale == "symptom" else 1),
            extractors,
        ):
            bootstrap_rows.append({"scale": scale, **bootstrap})

    transitions = transition_rows(rows)
    criterion_errors = criterion_error_rows(rows)
    confidence_diagnostics = confidence_diagnostic_rows(rows)
    atomic_csv(output_dir / "overall_metrics.csv", overall_rows)
    atomic_csv(output_dir / "per_criterion_metrics.csv", per_criterion_rows)
    atomic_csv(output_dir / "error_transitions.csv", transitions)
    atomic_csv(output_dir / "criterion_error_analysis.csv", criterion_errors)
    atomic_csv(output_dir / "confidence_diagnostics.csv", confidence_diagnostics)
    atomic_csv(output_dir / "diagnosis_group_metrics.csv", diagnosis_rows)
    atomic_csv(output_dir / "bootstrap_ci.csv", bootstrap_rows)

    symptom = overall_json["symptom"]
    comparison = [
        {
            "model": "Qwen 2.5 235B (Kuhlmeier et al.)",
            "dataset": "published ADHD-ZEBRA benchmark",
            "accuracy": 0.711,
            "macro_f1": 0.558,
            "class_2_recall": 0.501,
            "class_2_precision": 0.619,
            "cohen_kappa": 0.536,
        },
        {
            "model": next(iter(results.values())).get("model", "Qwen evaluation run"),
            "dataset": f"current data; split={args.split or 'all'}; stage={args.stage or 'all'}",
            "accuracy": symptom["accuracy"],
            "macro_f1": symptom["macro_f1"],
            "class_2_recall": symptom["per_class"]["2"]["recall"],
            "class_2_precision": symptom["per_class"]["2"]["precision"],
            "cohen_kappa": symptom["cohen_kappa"],
        },
    ]
    atomic_csv(output_dir / "kuhlmeier_comparison.csv", comparison)

    missing_reports = sorted(expected_reports - completed_reports)
    summary = {
        "run_id": args.run_id,
        "pipeline": next(iter(results.values())).get("pipeline", "sentence-v1"),
        "prompt_version": next(iter(results.values())).get(
            "prompt_version", "sentence-v1"
        ),
        "confidence_thresholds": confidence_thresholds,
        "filters": {"split": args.split, "stage": args.stage},
        "expected_reports": len(expected_reports),
        "completed_reports": len(completed_reports),
        "missing_reports": len(missing_reports),
        "missing_report_ids": missing_reports,
        "complete_for_selected_scope": not missing_reports,
        "overall_metrics": overall_json,
        "bootstrap": {
            "replicates": args.bootstrap_replicates,
            "seed": args.bootstrap_seed,
            "cluster_unit": "case_id C",
        },
        "interpretation": (
            "Kuhlmeier values are an external reference unless the exact same test split, "
            "criterion mapping and prompt are used."
        ),
    }
    atomic_json(output_dir / "metrics_summary.json", summary)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--labels", type=Path, default=Path("/code/evaluation_data/prepared/labels.csv")
    )
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("/code/evaluation_results/metrics")
    )
    parser.add_argument("--split", choices=("development", "test"))
    parser.add_argument("--stage")
    parser.add_argument("--bootstrap-replicates", type=int, default=1000)
    parser.add_argument("--bootstrap-seed", type=int, default=20250929)
    parser.add_argument(
        "--threshold-config",
        type=Path,
        help="Frozen report-v2 confidence thresholds selected on development data.",
    )
    return parser


def main() -> None:
    summary = calculate(build_parser().parse_args())
    print(
        json.dumps(
            {
                "expected_reports": summary["expected_reports"],
                "completed_reports": summary["completed_reports"],
                "missing_reports": summary["missing_reports"],
                "complete": summary["complete_for_selected_scope"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
