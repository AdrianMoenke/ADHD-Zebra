"""Create a blinded double-annotation queue for suspicious gold-label cases."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.core.labels import COMPETENCE_DEFINITIONS, SYMPTOM_DEFINITIONS
from evaluation.calculate_metrics import (
    atomic_csv,
    atomic_json,
    join_predictions,
    load_gold,
    load_results,
)


def load_cases(path: Path) -> dict[str, dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return {
            row["report_id"]: row
            for row in csv.DictReader(handle)
        }


def audit_reason(row: dict[str, Any]) -> str:
    actual = int(row["y_true"])
    predicted = int(row["y_pred_raw"])
    if actual == 2 and predicted == 0:
        return "strong_symptom_missed_2_to_0"
    if actual > 0 and predicted == 0:
        return "gold_positive_model_zero"
    if actual == 0 and predicted > 0:
        return "model_positive_gold_zero"
    return "severity_disagreement"


def priority_key(row: dict[str, Any]) -> tuple[Any, ...]:
    reason_priority = {
        "strong_symptom_missed_2_to_0": 0,
        "gold_positive_model_zero": 1,
        "model_positive_gold_zero": 2,
        "severity_disagreement": 3,
    }
    return (
        reason_priority[row["audit_reason"]],
        -float(row["model_confidence"]),
        row["scale"],
        row["criterion"],
        row["report_id"],
    )


def create_audit(args: argparse.Namespace) -> dict[str, Any]:
    if args.split != "development":
        raise ValueError(
            "Gold-label audit generation is restricted to development data. "
            "Do not inspect final-test disagreements before the pipeline freeze."
        )
    gold = load_gold(args.labels)
    results = load_results(args.results, args.run_id)
    if not results:
        raise ValueError("No successful predictions found for this run id.")
    rows, expected = join_predictions(
        gold,
        results,
        args.split,
        args.stage,
        {"symptom": 0.0, "competence": 0.0},
    )
    completed = {row["report_id"] for row in rows}
    if expected - completed:
        raise ValueError(
            "Selected development scope is incomplete; finish it before auditing."
        )
    cases = load_cases(args.cases)
    target_criteria = set(args.criterion or [])
    disagreements = []
    for row in rows:
        if int(row["y_true"]) == int(row["y_pred_raw"]):
            continue
        if target_criteria and row["criterion"] not in target_criteria:
            continue
        case = cases.get(row["report_id"])
        if case is None:
            raise ValueError(f"Missing report text for {row['report_id']}")
        disagreements.append(
            {
                **row,
                "audit_reason": audit_reason(row),
                "report_text": case["text"],
            }
        )
    disagreements.sort(key=priority_key)
    selected = disagreements[: args.max_items]

    definitions = {
        "symptom": SYMPTOM_DEFINITIONS,
        "competence": COMPETENCE_DEFINITIONS,
    }
    queue_rows = []
    blind_rows = []
    for index, row in enumerate(selected, start=1):
        audit_id = f"AUDIT-{index:04d}"
        queue_rows.append(
            {
                "audit_id": audit_id,
                "priority": index,
                "audit_reason": row["audit_reason"],
                "report_id": row["report_id"],
                "case_id": row["case_id"],
                "scale": row["scale"],
                "criterion": row["criterion"],
                "gold_rating": row["y_true"],
                "model_rating": row["y_pred_raw"],
                "model_confidence": row["model_confidence"],
                "model_evidence": row["evidence_json"],
            }
        )
        blind_rows.append(
            {
                "audit_id": audit_id,
                "report_id": row["report_id"],
                "case_id": row["case_id"],
                "scale": row["scale"],
                "criterion": row["criterion"],
                "criterion_definition": definitions[row["scale"]][row["criterion"]],
                "report_text": row["report_text"],
                "reviewer_rating": "",
                "reviewer_evidence": "",
                "reviewer_notes": "",
            }
        )

    output_dir = args.output_dir.resolve()
    atomic_csv(output_dir / "gold_audit_queue.csv", queue_rows)
    atomic_csv(output_dir / "gold_audit_blind.csv", blind_rows)
    reason_counts = Counter(row["audit_reason"] for row in selected)
    criterion_counts = Counter(
        f"{row['scale']}::{row['criterion']}" for row in selected
    )
    summary = {
        "run_id": args.run_id,
        "split": args.split,
        "stage": args.stage,
        "available_disagreements": len(disagreements),
        "selected_for_double_annotation": len(selected),
        "max_items": args.max_items,
        "criteria_filter": sorted(target_criteria),
        "reason_counts": dict(reason_counts),
        "criterion_counts": dict(criterion_counts),
        "blind_file_excludes_gold_model_and_evidence": True,
        "instruction": (
            "Have a second reviewer complete gold_audit_blind.csv without "
            "seeing gold_audit_queue.csv. Adjudicate disagreements afterwards; "
            "this script never changes labels automatically."
        ),
    }
    atomic_json(output_dir / "gold_audit_summary.json", summary)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--labels",
        type=Path,
        default=Path("/code/evaluation_data/prepared/labels.csv"),
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path("/code/evaluation_data/prepared/cases.csv"),
    )
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--split", choices=("development", "test"), default="development")
    parser.add_argument("--stage", required=True)
    parser.add_argument(
        "--criterion",
        action="append",
        help="Optional exact criterion name; repeat to audit several criteria.",
    )
    parser.add_argument("--max-items", type=int, default=200)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/code/evaluation_results/gold_audit"),
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.max_items < 1:
        raise ValueError("--max-items must be at least 1")
    print(json.dumps(create_audit(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
