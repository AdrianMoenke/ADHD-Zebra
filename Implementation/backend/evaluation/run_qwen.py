"""Run a selectable Qwen pipeline over prepared evaluation reports.

Each attempt is appended and fsynced as one JSONL record. Successful reports
for the same run id are skipped when the command is restarted.

``sentence-v1`` preserves the web prototype's sentence annotations and max
pooling. ``report-v2`` preserves the V2.1 verbatim-quote baseline.
``report-v2.2`` sends the complete report as exact, numbered text segments;
the model selects IDs and code resolves them back to the original wording.
``report-v2.3`` retains that evidence mechanism and adds criterion-specific
ADHS-ZEBRA boundaries for the eleven competencies.
``report-v2.4`` keeps the successful V2.3 boundaries and selectively broadens
the five competence criteria with excessive false negatives.
``report-v2.5`` first retrieves criterion-specific evidence candidates and
then rates each criterion from only those candidates, with contrastive rules
for the pilot_200 error clusters.
``report-v2.5.1`` implements Variant D: one rating call sees the complete
ID-segmented report and the recalibrated official direct and indirect markers.
``report-v2.5.2`` keeps that symptom pipeline and tightens only positive
competence attribution to the concrete ADHS-ZEBRA counterpart.
``report-v2.5.3`` keeps V2.5.2's competence rules and makes only the
symptom class-2 decision operational for cumulative evidence.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PIPELINES = (
    "sentence-v1",
    "report-v2",
    "report-v2.2",
    "report-v2.3",
    "report-v2.4",
    "report-v2.5",
    "report-v2.5.1",
    "report-v2.5.2",
    "report-v2.5.3",
)

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def successful_reports(path: Path, run_id: str, pipeline: str) -> set[str]:
    successful: set[str] = set()
    if not path.exists():
        return successful
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {exc}") from exc
            if item.get("run_id") != run_id:
                continue
            stored_pipeline = item.get("pipeline", "sentence-v1")
            if stored_pipeline != pipeline:
                raise ValueError(
                    f"Run id {run_id!r} already exists with pipeline "
                    f"{stored_pipeline!r}; choose a new run id for {pipeline!r}."
                )
            if item.get("status") == "success":
                successful.add(str(item["report_id"]))
    return successful


def load_cases(path: Path, stage: str | None, split: str | None) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        cases = list(csv.DictReader(handle))
    if stage:
        cases = [case for case in cases if case.get("stage") == stage]
    if split:
        cases = [case for case in cases if case.get("split") == split]
    cases.sort(key=lambda case: case["report_id"])
    return cases


def run(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases, args.stage, args.split)
    if args.limit is not None:
        cases = cases[: args.limit]
    if not cases:
        print("No reports match the selected filters.", file=sys.stderr)
        return 2

    completed = successful_reports(args.output, args.run_id, args.pipeline)
    pending = [case for case in cases if case["report_id"] not in completed]
    print(
        json.dumps(
            {
                "selected": len(cases),
                "already_successful": len(cases) - len(pending),
                "pending": len(pending),
                "stage": args.stage,
                "split": args.split,
                "run_id": args.run_id,
                "pipeline": args.pipeline,
                "output": str(args.output),
                "model": os.getenv("KI_TOOLBOX_MODEL", "alias.medium-local"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if args.dry_run:
        for case in pending[:20]:
            print(case["report_id"])
        return 0

    # The heavier spaCy/model client is only loaded for an actual API run.
    from app.ml.inference_llm import adhd_engine

    if args.pipeline == "sentence-v1":
        from app.core.max_pool_scoring import aggregate_criterion_ratings

    failures = 0
    total = len(pending)
    for position, case in enumerate(pending, start=1):
        started = time.monotonic()
        started_at = utc_now()
        attempts = 0
        last_error: Exception | None = None
        while attempts < args.max_attempts:
            attempts += 1
            try:
                if args.pipeline == "sentence-v1":
                    annotations = adhd_engine.predict(case["text"])
                    symptom, competence = aggregate_criterion_ratings(annotations)
                    prediction_payload = {
                        "batch_size": adhd_engine.batch_size,
                        "max_workers": adhd_engine.max_workers,
                        "annotation_count": len(annotations),
                        "annotations": [
                            annotation.model_dump(mode="json")
                            for annotation in annotations
                        ],
                    }
                    schema_version = 1
                else:
                    if args.pipeline == "report-v2.5.3":
                        report_result = adhd_engine.predict_report_criteria_v253(
                            case["text"]
                        )
                        evidence_resolution = (
                            "full_report_model_ids_to_exact_source_spans"
                        )
                        schema_version = 9
                    elif args.pipeline == "report-v2.5.2":
                        report_result = adhd_engine.predict_report_criteria_v252(
                            case["text"]
                        )
                        evidence_resolution = (
                            "full_report_model_ids_to_exact_source_spans"
                        )
                        schema_version = 8
                    elif args.pipeline == "report-v2.5.1":
                        report_result = adhd_engine.predict_report_criteria_v251(
                            case["text"]
                        )
                        evidence_resolution = (
                            "full_report_model_ids_to_exact_source_spans"
                        )
                        schema_version = 7
                    elif args.pipeline == "report-v2.5":
                        report_result = adhd_engine.predict_report_criteria_v25(
                            case["text"]
                        )
                        evidence_resolution = (
                            "two_stage_model_ids_to_exact_source_spans"
                        )
                        schema_version = 6
                    elif args.pipeline == "report-v2.4":
                        report_result = adhd_engine.predict_report_criteria_v24(
                            case["text"]
                        )
                        evidence_resolution = "model_ids_to_exact_source_spans"
                        schema_version = 5
                    elif args.pipeline == "report-v2.3":
                        report_result = adhd_engine.predict_report_criteria_v23(
                            case["text"]
                        )
                        evidence_resolution = "model_ids_to_exact_source_spans"
                        schema_version = 4
                    elif args.pipeline == "report-v2.2":
                        report_result = adhd_engine.predict_report_criteria_v22(
                            case["text"]
                        )
                        evidence_resolution = "model_ids_to_exact_source_spans"
                        schema_version = 3
                    else:
                        report_result = adhd_engine.predict_report_criteria(case["text"])
                        evidence_resolution = "model_verbatim_quotes"
                        schema_version = 2
                    symptom = report_result.symptom_predictions
                    competence = report_result.competence_predictions
                    prediction_payload = {
                        "prompt_version": report_result.prompt_version,
                        "evidence_resolution": evidence_resolution,
                        "criterion_details": report_result.criterion_details,
                        "raw_model_response": report_result.raw_model_response,
                    }
                    if report_result.selection_details is not None:
                        prediction_payload.update(
                            {
                                "selection_details": report_result.selection_details,
                                "raw_evidence_response": (
                                    report_result.raw_evidence_response
                                ),
                            }
                        )
                payload = {
                    "schema_version": schema_version,
                    "run_id": args.run_id,
                    "pipeline": args.pipeline,
                    "status": "success",
                    "case_id": case["case_id"],
                    "report_id": case["report_id"],
                    "diagnosis_group": case["diagnosis_group"],
                    "slot": case["slot"],
                    "split": case["split"],
                    "stage": case["stage"],
                    "model": adhd_engine.client.model,
                    "api_response": adhd_engine.client.last_response_metadata,
                    "base_url": adhd_engine.client.base_url,
                    "temperature": 0.0,
                    "started_at": started_at,
                    "completed_at": utc_now(),
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "attempts": attempts,
                    "text_sha256": hashlib.sha256(case["text"].encode("utf-8")).hexdigest(),
                    "symptom_predictions": symptom,
                    "competence_predictions": competence,
                    **prediction_payload,
                }
                append_jsonl(args.output, payload)
                elapsed = payload["duration_seconds"]
                print(f"[{position}/{total}] OK {case['report_id']} ({elapsed:.1f}s)")
                last_error = None
                break
            except KeyboardInterrupt:
                print("Interrupted; the last completed report is safely stored.")
                return 130
            except Exception as exc:  # keep the batch resumable for API/parser failures
                last_error = exc
                if attempts < args.max_attempts:
                    wait_seconds = args.retry_wait * attempts
                    print(
                        f"[{position}/{total}] retry {attempts}/{args.max_attempts} "
                        f"for {case['report_id']}: {type(exc).__name__}: {exc}",
                        file=sys.stderr,
                    )
                    time.sleep(wait_seconds)

        if last_error is not None:
            failures += 1
            payload = {
                "schema_version": (
                    9
                    if args.pipeline == "report-v2.5.3"
                    else 8
                    if args.pipeline == "report-v2.5.2"
                    else 7
                    if args.pipeline == "report-v2.5.1"
                    else 6
                    if args.pipeline == "report-v2.5"
                    else 5
                    if args.pipeline == "report-v2.4"
                    else 4
                    if args.pipeline == "report-v2.3"
                    else 3
                    if args.pipeline == "report-v2.2"
                    else 2
                    if args.pipeline == "report-v2"
                    else 1
                ),
                "run_id": args.run_id,
                "pipeline": args.pipeline,
                "status": "failed",
                "case_id": case["case_id"],
                "report_id": case["report_id"],
                "diagnosis_group": case["diagnosis_group"],
                "slot": case["slot"],
                "split": case["split"],
                "stage": case["stage"],
                "model": adhd_engine.client.model,
                "started_at": started_at,
                "completed_at": utc_now(),
                "duration_seconds": round(time.monotonic() - started, 3),
                "attempts": attempts,
                "text_sha256": hashlib.sha256(case["text"].encode("utf-8")).hexdigest(),
                "error_type": type(last_error).__name__,
                "error_message": str(last_error)[:2000],
            }
            append_jsonl(args.output, payload)
            print(
                f"[{position}/{total}] FAILED {case['report_id']}: "
                f"{payload['error_type']}: {payload['error_message']}",
                file=sys.stderr,
            )
            if args.stop_on_error:
                return 1

    print(f"Finished: {total - failures} successful, {failures} failed.")
    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cases", type=Path, default=Path("/code/evaluation_data/prepared/cases.csv")
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("/code/evaluation_results/qwen_predictions.jsonl"),
    )
    parser.add_argument("--run-id", required=True, help="Frozen prompt/model run, e.g. qwen35-v1")
    parser.add_argument(
        "--pipeline",
        choices=PIPELINES,
        default="sentence-v1",
        help=(
            "Keep sentence-v1 for the web baseline, report-v2 for the V2.1 "
            "quote baseline, report-v2.2 for ID-based exact evidence, or "
            "report-v2.3 for strict ADHS-ZEBRA competence rules, or "
            "report-v2.4 for the selectively broadened hybrid rules, or "
            "report-v2.5 for two-stage evidence selection and contrastive "
            "criterion rating, or report-v2.5.1 for Variant D with full-report "
            "context and recalibrated official markers, or report-v2.5.2 for "
            "the same symptom pipeline with stricter competence attribution, "
            "or report-v2.5.3 for V2.5.2 with an operational cumulative "
            "symptom class-2 rule."
        ),
    )
    parser.add_argument("--stage", help="technical_10, format_50, pilot_200, or final_test")
    parser.add_argument("--split", choices=("development", "test"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--retry-wait", type=float, default=5.0)
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main() -> None:
    raise SystemExit(run(build_parser().parse_args()))


if __name__ == "__main__":
    main()
