"""Apply one frozen V3.1 artifact to Lockbox B or the later final test."""

from __future__ import annotations

import argparse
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
    REPORT_V3_EVIDENCE_PROMPT_VERSION,
    build_v3_feature_vector,
    validate_report_v3_adjudication_response,
)
from app.ml.report_v31 import (
    REPORT_V31_ADJUDICATION_PROMPT_VERSION,
    REPORT_V31_PIPELINE,
    REPORT_V31_RESULT_SCHEMA_VERSION,
    build_report_v31_adjudication_messages,
    predict_v31,
    should_adjudicate_v31,
    validate_v31_artifact,
)
from evaluation.run_v3 import append_jsonl, load_cases, load_results
from evaluation.train_v3_ordinal import file_sha256


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _completed(
    path: Path,
    run_id: str,
    artifact_hash: str,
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
                raise ValueError(
                    f"Invalid V3.1 JSONL at line {line_number}"
                ) from exc
            if item.get("run_id") != run_id:
                continue
            if item.get("pipeline") != REPORT_V31_PIPELINE:
                raise ValueError(f"Run id {run_id!r} belongs to another pipeline")
            if item.get("artifact_sha256") != artifact_hash:
                raise ValueError(f"Run id {run_id!r} mixes V3.1 artifacts")
            if item.get("status") == "success":
                successful.add(str(item["report_id"]))
    return successful


def _verify_inputs(
    cases: list[dict[str, str]],
    baseline: dict[str, dict[str, Any]],
    evidence: dict[str, dict[str, Any]],
    allow_final_test: bool,
) -> None:
    for case in cases:
        stage = case.get("stage")
        split = case.get("split")
        if stage == "v3_lockbox_a":
            raise ValueError(
                "V3.1 must never reuse opened Lockbox A. Use only training OOF "
                "for development and Lockbox B for the next formal evaluation."
            )
        if split == "test" or stage == "final_test":
            if not allow_final_test:
                raise ValueError(
                    "final_test remains locked until V3.1 has passed Lockbox B."
                )
        elif stage != "v3_lockbox_b":
            raise ValueError(
                "Formal V3.1 inference accepts only stage=v3_lockbox_b. "
                "Training evaluation must use the OOF workflow."
            )
        report_id = case["report_id"]
        if report_id not in baseline or report_id not in evidence:
            raise ValueError(f"Missing baseline/evidence input for {report_id}")
        expected_hash = hashlib.sha256(case["text"].encode("utf-8")).hexdigest()
        if baseline[report_id].get("text_sha256") != expected_hash:
            raise ValueError(f"Baseline text hash differs for {report_id}")
        if evidence[report_id].get("text_sha256") != expected_hash:
            raise ValueError(f"Evidence text hash differs for {report_id}")


def run(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases)
    if args.limit is not None:
        cases = cases[: args.limit]
    with args.artifact.open("r", encoding="utf-8") as handle:
        artifact = validate_v31_artifact(json.load(handle))
    if artifact.get("artifact_status") != (
        "frozen_after_training_and_oof_ablation"
    ):
        raise ValueError("V3.1 artifact is not formally frozen")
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
    completed = _completed(args.output, args.run_id, artifact_hash)
    pending = [case for case in cases if case["report_id"] not in completed]
    policy = artifact["adjudication_policy"]["mode"]
    print(
        json.dumps(
            {
                "selected": len(cases),
                "already_successful": len(cases) - len(pending),
                "pending": len(pending),
                "run_id": args.run_id,
                "pipeline": REPORT_V31_PIPELINE,
                "artifact_sha256": artifact_hash,
                "artifact_status": artifact["artifact_status"],
                "adjudication_policy": policy,
                "stage": sorted({case.get("stage") for case in cases}),
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if args.dry_run:
        return 0
    if not pending:
        print("Finished: 0 pending, all selected reports already successful.")
        return 0

    engine = None
    failures = 0
    max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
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
                evidence_details = evidence_result["evidence_details"]
                embeddings = evidence_result["projected_embeddings"]
                model_details: dict[str, dict[str, Any]] = {}
                conflicts: list[dict[str, Any]] = []
                for criterion in SYMPTOM_DEFINITIONS:
                    baseline_rating = int(
                        baseline_result["symptom_predictions"][criterion]
                    )
                    complete_vector = build_v3_feature_vector(
                        criterion,
                        baseline_rating,
                        evidence_details[criterion],
                        embeddings[criterion],
                    )
                    prediction = predict_v31(artifact, complete_vector)
                    gated, reasons = should_adjudicate_v31(
                        baseline_rating,
                        prediction,
                        evidence_details[criterion],
                        artifact,
                    )
                    model_details[criterion] = {
                        **prediction,
                        "baseline_rating": baseline_rating,
                        "adjudication_required": gated,
                        "gate_reasons": reasons,
                    }
                    if gated:
                        conflicts.append(
                            {
                                "criterion": criterion,
                                "baseline_candidate": baseline_rating,
                                "v31_candidate": int(prediction["rating"]),
                                "v31_probabilities": {
                                    key: round(float(value), 6)
                                    for key, value in prediction[
                                        "probabilities"
                                    ].items()
                                },
                                "gate_reasons": reasons,
                                "extracted_evidence": evidence_details[
                                    criterion
                                ],
                            }
                        )

                adjudicated: dict[str, dict[str, Any]] = {}
                raw_response: str | None = None
                if conflicts and policy == "enabled":
                    if engine is None:
                        from app.ml.inference_llm import adhd_engine

                        engine = adhd_engine
                    raw_response = engine.client.chat(
                        build_report_v31_adjudication_messages(
                            case["text"], conflicts
                        ),
                        temperature=0.0,
                        max_tokens=max_tokens,
                        json_mode=True,
                        enable_thinking=False,
                    )
                    parsed = engine._parse_response(raw_response)
                    adjudicated = validate_report_v3_adjudication_response(
                        parsed,
                        case["text"],
                        [item["criterion"] for item in conflicts],
                    )

                symptom_predictions: dict[str, int] = {}
                symptom_details: dict[str, dict[str, Any]] = {}
                for criterion in SYMPTOM_DEFINITIONS:
                    model = model_details[criterion]
                    extracted = evidence_details[criterion]
                    if criterion in adjudicated:
                        final_rating = int(adjudicated[criterion]["rating"])
                        source = "qwen_adjudicated"
                        evidence_ids = adjudicated[criterion]["evidence_ids"]
                        evidence_quotes = adjudicated[criterion]["evidence"]
                        evidence_spans = adjudicated[criterion]["evidence_spans"]
                    else:
                        final_rating = int(model["rating"])
                        source = (
                            "v31_frozen_no_qwen"
                            if policy == "disabled"
                            else "v31_not_gated"
                        )
                        if final_rating > 0:
                            evidence_ids = list(extracted["evidence_ids"])
                            evidence_quotes = list(extracted["evidence"])
                            evidence_spans = list(extracted["evidence_spans"])
                        else:
                            evidence_ids = []
                            evidence_quotes = []
                            evidence_spans = []
                    symptom_predictions[criterion] = final_rating
                    symptom_details[criterion] = {
                        **model,
                        "rating": final_rating,
                        "pre_adjudication_rating": int(model["rating"]),
                        "confidence": max(
                            float(value)
                            for value in model["probabilities"].values()
                        ),
                        "decision_source": source,
                        "review_required": bool(
                            model["adjudication_required"]
                            or float(model["uncertainty"])
                            >= float(
                                artifact["adjudication_gate"][
                                    "uncertainty_threshold"
                                ]
                            )
                        ),
                        "evidence_ids": evidence_ids,
                        "evidence": evidence_quotes,
                        "evidence_spans": evidence_spans,
                    }

                payload = {
                    "schema_version": REPORT_V31_RESULT_SCHEMA_VERSION,
                    "run_id": args.run_id,
                    "pipeline": REPORT_V31_PIPELINE,
                    "prompt_version": REPORT_V31_PIPELINE,
                    "adjudication_prompt_version": (
                        REPORT_V31_ADJUDICATION_PROMPT_VERSION
                        if conflicts and policy == "enabled"
                        else None
                    ),
                    "status": "success",
                    "case_id": case["case_id"],
                    "report_id": case["report_id"],
                    "diagnosis_group": case.get("diagnosis_group", ""),
                    "slot": case["slot"],
                    "split": case["split"],
                    "stage": case["stage"],
                    "model": "V3.1 nested-CV classifier stack",
                    "baseline_model": baseline_result.get("model", ""),
                    "baseline_run_id": args.baseline_run_id,
                    "evidence_run_id": args.evidence_run_id,
                    "artifact_sha256": artifact_hash,
                    "adjudication_policy": policy,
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
                    "gated_criteria": [
                        item["criterion"] for item in conflicts
                    ],
                    "adjudicated_criteria": (
                        [item["criterion"] for item in conflicts]
                        if policy == "enabled"
                        else []
                    ),
                    "adjudication_count": (
                        len(conflicts) if policy == "enabled" else 0
                    ),
                    "review_required_count": sum(
                        detail["review_required"]
                        for detail in symptom_details.values()
                    ),
                    "raw_adjudication_response": raw_response,
                }
                append_jsonl(args.output, payload)
                print(
                    f"[{position}/{len(pending)}] OK {case['report_id']} "
                    f"({payload['adjudication_count']} adjudicated, "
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
            append_jsonl(
                args.output,
                {
                    "schema_version": REPORT_V31_RESULT_SCHEMA_VERSION,
                    "run_id": args.run_id,
                    "pipeline": REPORT_V31_PIPELINE,
                    "prompt_version": REPORT_V31_PIPELINE,
                    "status": "failed",
                    "case_id": case["case_id"],
                    "report_id": case["report_id"],
                    "split": case["split"],
                    "stage": case["stage"],
                    "artifact_sha256": artifact_hash,
                    "adjudication_policy": policy,
                    "started_at": started_at,
                    "completed_at": utc_now(),
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "attempts": attempts,
                    "text_sha256": hashlib.sha256(
                        case["text"].encode("utf-8")
                    ).hexdigest(),
                    "error_type": type(last_error).__name__,
                    "error_message": str(last_error)[:2000],
                },
            )
            print(
                f"[{position}/{len(pending)}] FAILED {case['report_id']}: "
                f"{type(last_error).__name__}: {last_error}",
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
    parser.add_argument("--allow-final-test", action="store_true", help=argparse.SUPPRESS)
    return parser


def main() -> None:
    raise SystemExit(run(build_parser().parse_args()))


if __name__ == "__main__":
    main()
