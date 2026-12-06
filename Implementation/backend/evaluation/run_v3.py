"""Apply the frozen V3 ordinal model and selectively adjudicate conflicts."""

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

from app.core.labels import SYMPTOM_DEFINITIONS
from app.ml.report_v3 import (
    REPORT_V3_ADJUDICATION_PROMPT_VERSION,
    REPORT_V3_EVIDENCE_PROMPT_VERSION,
    REPORT_V3_PIPELINE,
    REPORT_V3_RESULT_SCHEMA_VERSION,
    build_report_v3_adjudication_messages,
    build_v3_feature_vector,
    predict_v3_ordinal,
    should_adjudicate_v3,
    validate_report_v3_adjudication_response,
    validate_v3_artifact,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def load_cases(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        cases = list(csv.DictReader(handle))
    required = {"case_id", "report_id", "slot", "split", "stage", "text"}
    missing = required - set(cases[0] if cases else ())
    if missing:
        raise ValueError("V3 cases are missing fields: " + ", ".join(sorted(missing)))
    cases.sort(key=lambda case: case["report_id"])
    return cases


def load_results(
    path: Path,
    run_id: str,
    expected_pipeline: str,
    expected_prompt: str,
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
                    f"Run {run_id!r} contains an unexpected pipeline"
                )
            if item.get("prompt_version") != expected_prompt:
                raise ValueError(
                    f"Run {run_id!r} contains an unexpected prompt version"
                )
            results[str(item["report_id"])] = item
    if not results:
        raise ValueError(f"No successful rows found for run id {run_id!r}")
    return results


def successful_reports(
    path: Path,
    run_id: str,
    artifact_sha256: str,
    local_only: bool,
) -> set[str]:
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
            if item.get("pipeline") != REPORT_V3_PIPELINE:
                raise ValueError(f"Run id {run_id!r} belongs to another pipeline")
            if item.get("ordinal_artifact_sha256") != artifact_sha256:
                raise ValueError(f"Run id {run_id!r} mixes V3 model artifacts")
            if bool(item.get("local_only")) != local_only:
                raise ValueError(f"Run id {run_id!r} mixes formal and local-only rows")
            if item.get("status") == "success":
                successful.add(str(item["report_id"]))
    return successful


def _verify_inputs(
    cases: list[dict[str, str]],
    baseline: dict[str, dict[str, Any]],
    evidence: dict[str, dict[str, Any]],
    allow_final_test: bool,
) -> None:
    locked = [
        case
        for case in cases
        if case.get("split") == "test" or case.get("stage") == "final_test"
    ]
    if locked and not allow_final_test:
        raise ValueError(
            "V3 input contains final_test rows. Keep them locked until the artifact "
            "and adjudication policy have passed Lockbox A."
        )
    for case in cases:
        report_id = case["report_id"]
        if report_id not in baseline:
            raise ValueError(f"Missing V2.5.3 baseline for {report_id}")
        if report_id not in evidence:
            raise ValueError(f"Missing V3 evidence for {report_id}")
        expected_hash = hashlib.sha256(case["text"].encode("utf-8")).hexdigest()
        if baseline[report_id].get("text_sha256") != expected_hash:
            raise ValueError(f"Baseline text hash differs for {report_id}")
        if evidence[report_id].get("text_sha256") != expected_hash:
            raise ValueError(f"Evidence text hash differs for {report_id}")


def _confidence_from_ordinal(ordinal: dict[str, Any]) -> float:
    return float(max(ordinal["probabilities"].values()))


def run(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases)
    if args.limit is not None:
        cases = cases[: args.limit]
    with args.artifact.open("r", encoding="utf-8") as handle:
        artifact = validate_v3_artifact(json.load(handle))
    if artifact.get("artifact_status") != "frozen_after_training":
        raise ValueError("V3 artifact is not frozen_after_training")
    artifact_hash = file_sha256(args.artifact)
    baseline = load_results(
        args.baseline_results,
        args.baseline_run_id,
        "report-v2.5.3",
        "report-v2.5.3",
    )
    evidence = load_results(
        args.evidence_results,
        args.evidence_run_id,
        "report-v3.0-evidence",
        REPORT_V3_EVIDENCE_PROMPT_VERSION,
    )
    _verify_inputs(cases, baseline, evidence, args.allow_final_test)
    completed = successful_reports(
        args.output,
        args.run_id,
        artifact_hash,
        args.local_only,
    )
    pending = [case for case in cases if case["report_id"] not in completed]
    print(
        json.dumps(
            {
                "selected": len(cases),
                "already_successful": len(cases) - len(pending),
                "pending": len(pending),
                "run_id": args.run_id,
                "pipeline": REPORT_V3_PIPELINE,
                "artifact_sha256": artifact_hash,
                "local_only": args.local_only,
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if args.dry_run:
        for case in pending[:20]:
            print(case["report_id"])
        return 0
    if not pending:
        print("Finished: 0 pending, all selected reports already successful.")
        return 0

    adhd_engine = None
    max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
    failures = 0
    for position, case in enumerate(pending, start=1):
        started = time.monotonic()
        started_at = utc_now()
        attempts = 0
        last_error: Exception | None = None
        while attempts < args.max_attempts:
            attempts += 1
            try:
                baseline_result = baseline[case["report_id"]]
                evidence_result = evidence[case["report_id"]]
                baseline_symptoms = baseline_result["symptom_predictions"]
                evidence_details = evidence_result["evidence_details"]
                embeddings = evidence_result["projected_embeddings"]
                ordinal_details: dict[str, dict[str, Any]] = {}
                conflicts: list[dict[str, Any]] = []
                for criterion in SYMPTOM_DEFINITIONS:
                    baseline_rating = int(baseline_symptoms[criterion])
                    vector = build_v3_feature_vector(
                        criterion,
                        baseline_rating,
                        evidence_details[criterion],
                        embeddings[criterion],
                    )
                    ordinal = predict_v3_ordinal(artifact, vector)
                    gated, gate_reasons = should_adjudicate_v3(
                        baseline_rating,
                        ordinal,
                        evidence_details[criterion],
                        artifact,
                    )
                    ordinal_details[criterion] = {
                        **ordinal,
                        "baseline_rating": baseline_rating,
                        "adjudication_required": gated,
                        "gate_reasons": gate_reasons,
                    }
                    if gated:
                        conflicts.append(
                            {
                                "criterion": criterion,
                                "baseline_candidate": baseline_rating,
                                "ordinal_candidate": ordinal["rating"],
                                "ordinal_probabilities": {
                                    key: round(float(value), 6)
                                    for key, value in ordinal[
                                        "probabilities"
                                    ].items()
                                },
                                "gate_reasons": gate_reasons,
                                "extracted_evidence": evidence_details[criterion],
                            }
                        )

                adjudicated: dict[str, dict[str, Any]] = {}
                raw_adjudication_response: str | None = None
                if conflicts and not args.local_only:
                    if adhd_engine is None:
                        from app.ml.inference_llm import adhd_engine as loaded_engine

                        adhd_engine = loaded_engine
                    raw_adjudication_response = adhd_engine.client.chat(
                        build_report_v3_adjudication_messages(
                            case["text"], conflicts
                        ),
                        temperature=0.0,
                        max_tokens=max_tokens,
                        json_mode=True,
                        enable_thinking=False,
                    )
                    parsed = adhd_engine._parse_response(raw_adjudication_response)
                    adjudicated = validate_report_v3_adjudication_response(
                        parsed,
                        case["text"],
                        [item["criterion"] for item in conflicts],
                    )

                symptom_predictions: dict[str, int] = {}
                symptom_details: dict[str, dict[str, Any]] = {}
                review_threshold = float(
                    artifact.get("review_policy", {}).get(
                        "review_uncertainty_threshold", 0.33
                    )
                )
                for criterion in SYMPTOM_DEFINITIONS:
                    ordinal = ordinal_details[criterion]
                    extracted = evidence_details[criterion]
                    if criterion in adjudicated:
                        final_rating = int(adjudicated[criterion]["rating"])
                        evidence_ids = adjudicated[criterion]["evidence_ids"]
                        evidence_quotes = adjudicated[criterion]["evidence"]
                        evidence_spans = adjudicated[criterion]["evidence_spans"]
                        source = "qwen_adjudicated"
                    else:
                        final_rating = int(ordinal["rating"])
                        if final_rating > 0:
                            evidence_ids = list(extracted["evidence_ids"])
                            evidence_quotes = list(extracted["evidence"])
                            evidence_spans = list(extracted["evidence_spans"])
                        else:
                            evidence_ids = []
                            evidence_quotes = []
                            evidence_spans = []
                        source = (
                            "ordinal_unadjudicated_local_only"
                            if ordinal["adjudication_required"]
                            else "ordinal_baseline_agreement"
                        )
                    symptom_predictions[criterion] = final_rating
                    review_required = bool(
                        ordinal["adjudication_required"]
                        or float(ordinal["uncertainty"]) >= review_threshold
                    )
                    symptom_details[criterion] = {
                        "rating": final_rating,
                        "confidence": _confidence_from_ordinal(ordinal),
                        "probabilities": ordinal["probabilities"],
                        "p_present": ordinal["p_present"],
                        "p_severe_given_present": ordinal[
                            "p_severe_given_present"
                        ],
                        "uncertainty": ordinal["uncertainty"],
                        "decision_source": source,
                        "review_required": review_required,
                        "baseline_rating": ordinal["baseline_rating"],
                        "ordinal_rating": ordinal["rating"],
                        "gate_reasons": ordinal["gate_reasons"],
                        "evidence_ids": evidence_ids,
                        "evidence": evidence_quotes,
                        "evidence_spans": evidence_spans,
                    }

                payload = {
                    "schema_version": REPORT_V3_RESULT_SCHEMA_VERSION,
                    "run_id": args.run_id,
                    "pipeline": REPORT_V3_PIPELINE,
                    "prompt_version": REPORT_V3_PIPELINE,
                    "adjudication_prompt_version": (
                        REPORT_V3_ADJUDICATION_PROMPT_VERSION
                        if conflicts and not args.local_only
                        else None
                    ),
                    "status": "success",
                    "local_only": args.local_only,
                    "case_id": case["case_id"],
                    "report_id": case["report_id"],
                    "diagnosis_group": case.get("diagnosis_group", ""),
                    "slot": case["slot"],
                    "split": case["split"],
                    "stage": case["stage"],
                    "model": (
                        "V3 ordinal hybrid + "
                        + (
                            baseline_result.get("model", "Qwen")
                            if conflicts and not args.local_only
                            else "no adjudicator"
                        )
                    ),
                    "baseline_model": baseline_result.get("model", ""),
                    "baseline_run_id": args.baseline_run_id,
                    "evidence_run_id": args.evidence_run_id,
                    "ordinal_artifact_sha256": artifact_hash,
                    "started_at": started_at,
                    "completed_at": utc_now(),
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "attempts": attempts,
                    "text_sha256": hashlib.sha256(
                        case["text"].encode("utf-8")
                    ).hexdigest(),
                    "symptom_predictions": symptom_predictions,
                    "competence_predictions": baseline_result[
                        "competence_predictions"
                    ],
                    "criterion_details": {
                        "symptoms": symptom_details,
                        "competencies": baseline_result["criterion_details"][
                            "competencies"
                        ],
                    },
                    "gated_criteria": [item["criterion"] for item in conflicts],
                    "adjudicated_criteria": (
                        []
                        if args.local_only
                        else [item["criterion"] for item in conflicts]
                    ),
                    "adjudication_count": 0 if args.local_only else len(conflicts),
                    "review_required_count": sum(
                        detail["review_required"]
                        for detail in symptom_details.values()
                    ),
                    "raw_adjudication_response": raw_adjudication_response,
                }
                append_jsonl(args.output, payload)
                print(
                    f"[{position}/{len(pending)}] OK {case['report_id']} "
                    f"({len(conflicts)} adjudicated, "
                    f"{payload['duration_seconds']:.1f}s)"
                )
                last_error = None
                break
            except KeyboardInterrupt:
                print("Interrupted; every completed report is safely stored.")
                return 130
            except Exception as exc:
                last_error = exc
                if attempts < args.max_attempts:
                    wait_seconds = args.retry_wait * attempts
                    print(
                        f"[{position}/{len(pending)}] retry "
                        f"{attempts}/{args.max_attempts} for {case['report_id']}: "
                        f"{type(exc).__name__}: {exc}",
                        file=sys.stderr,
                    )
                    time.sleep(wait_seconds)
        if last_error is not None:
            failures += 1
            payload = {
                "schema_version": REPORT_V3_RESULT_SCHEMA_VERSION,
                "run_id": args.run_id,
                "pipeline": REPORT_V3_PIPELINE,
                "prompt_version": REPORT_V3_PIPELINE,
                "status": "failed",
                "local_only": args.local_only,
                "case_id": case["case_id"],
                "report_id": case["report_id"],
                "diagnosis_group": case.get("diagnosis_group", ""),
                "slot": case["slot"],
                "split": case["split"],
                "stage": case["stage"],
                "baseline_run_id": args.baseline_run_id,
                "evidence_run_id": args.evidence_run_id,
                "ordinal_artifact_sha256": artifact_hash,
                "started_at": started_at,
                "completed_at": utc_now(),
                "duration_seconds": round(time.monotonic() - started, 3),
                "attempts": attempts,
                "text_sha256": hashlib.sha256(
                    case["text"].encode("utf-8")
                ).hexdigest(),
                "error_type": type(last_error).__name__,
                "error_message": str(last_error)[:2000],
            }
            append_jsonl(args.output, payload)
            print(
                f"[{position}/{len(pending)}] FAILED {case['report_id']}: "
                f"{payload['error_type']}: {payload['error_message']}",
                file=sys.stderr,
            )
            if args.stop_on_error:
                return 1
    print(f"Finished: {len(pending) - failures} successful, {failures} failed.")
    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--baseline-results", type=Path, required=True)
    parser.add_argument("--baseline-run-id", required=True)
    parser.add_argument("--evidence-results", type=Path, required=True)
    parser.add_argument("--evidence-run-id", required=True)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--retry-wait", type=float, default=10.0)
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--local-only",
        action="store_true",
        help="Do not call the adjudicator; output is diagnostic, not formal V3.",
    )
    parser.add_argument(
        "--allow-final-test",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    return parser


def main() -> None:
    raise SystemExit(run(build_parser().parse_args()))


if __name__ == "__main__":
    main()
