"""Run the V3.1 Qwen adjudication ablation on training OOF predictions.

The command refuses to run unless every nested-CV model check passed.  Qwen
sees only the report, marker guidance, evidence IDs and out-of-fold candidates;
gold labels are never included in a request.
"""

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
    validate_report_v3_adjudication_response,
)
from app.ml.report_v31 import (
    REPORT_V31_ADJUDICATION_PROMPT_VERSION,
    REPORT_V31_OOF_ADJUDICATED_PIPELINE,
    REPORT_V31_OOF_PIPELINE,
    REPORT_V31_RESULT_SCHEMA_VERSION,
    build_report_v31_adjudication_messages,
    validate_v31_artifact,
)
from evaluation.run_v3 import append_jsonl, load_results
from evaluation.train_v3_ordinal import file_sha256, load_cases


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain one JSON object")
    return payload


def _load_oof(
    path: Path,
    candidate_hash: str,
) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid OOF JSONL at line {line_number}") from exc
            if item.get("pipeline") != REPORT_V31_OOF_PIPELINE:
                raise ValueError("OOF file contains another pipeline")
            if item.get("status") != "success":
                raise ValueError("OOF file contains a non-success row")
            if item.get("candidate_artifact_sha256") != candidate_hash:
                raise ValueError("OOF file belongs to another V3.1 candidate")
            if item.get("gold_labels_in_output") is not False:
                raise ValueError("V3.1 OOF input must be label-free")
            results[str(item["report_id"])] = item
    if not results:
        raise ValueError("V3.1 OOF input is empty")
    return results


def _completed(
    path: Path,
    run_id: str,
    candidate_hash: str,
    cv_hash: str,
    oof_hash: str,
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
                    f"Invalid adjudication JSONL at line {line_number}"
                ) from exc
            if item.get("run_id") != run_id:
                continue
            if item.get("pipeline") != REPORT_V31_OOF_ADJUDICATED_PIPELINE:
                raise ValueError(f"Run id {run_id!r} belongs to another pipeline")
            expected = {
                "candidate_artifact_sha256": candidate_hash,
                "cv_report_sha256": cv_hash,
                "oof_results_sha256": oof_hash,
            }
            if any(item.get(key) != value for key, value in expected.items()):
                raise ValueError(f"Run id {run_id!r} mixes V3.1 source files")
            if item.get("status") == "success":
                successful.add(str(item["report_id"]))
    return successful


def _verify(
    cases: list[dict[str, str]],
    oof: dict[str, dict[str, Any]],
    evidence: dict[str, dict[str, Any]],
) -> None:
    if any(
        case.get("split") != "development"
        or case.get("stage") != "v3_training"
        for case in cases
    ):
        raise ValueError("OOF adjudication accepts only v3_training rows")
    for case in cases:
        report_id = case["report_id"]
        if report_id not in oof or report_id not in evidence:
            raise ValueError(f"Missing V3.1 OOF/evidence input for {report_id}")
        expected_hash = hashlib.sha256(case["text"].encode("utf-8")).hexdigest()
        if oof[report_id].get("text_sha256") != expected_hash:
            raise ValueError(f"OOF text hash differs for {report_id}")
        if evidence[report_id].get("text_sha256") != expected_hash:
            raise ValueError(f"Evidence text hash differs for {report_id}")


def run(args: argparse.Namespace) -> int:
    candidate = validate_v31_artifact(
        _load_json(args.candidate), allow_candidate=True
    )
    if candidate.get("artifact_status") != "candidate_after_nested_cv":
        raise ValueError("OOF ablation requires the unfrozen V3.1 candidate")
    candidate_hash = file_sha256(args.candidate)
    cv_report = _load_json(args.cv_report)
    cv_hash = file_sha256(args.cv_report)
    if cv_report.get("candidate_artifact_sha256") != candidate_hash:
        raise ValueError("CV report belongs to another V3.1 candidate")
    if not cv_report.get("all_model_checks_passed"):
        raise ValueError(
            "V3.1 nested-CV targets were not all reached. Do not spend Qwen "
            "calls or proceed to a lockbox."
        )
    oof_hash = file_sha256(args.oof_results)
    if cv_report.get("oof_results_sha256") != oof_hash:
        raise ValueError("OOF predictions differ from the CV report")

    cases = load_cases(args.cases)
    if args.limit is not None:
        cases = cases[: args.limit]
    oof = _load_oof(args.oof_results, candidate_hash)
    evidence = load_results(
        args.evidence_results,
        args.evidence_run_id,
        "report-v3.0-evidence",
        REPORT_V3_EVIDENCE_PROMPT_VERSION,
    )
    _verify(cases, oof, evidence)
    completed = _completed(
        args.output, args.run_id, candidate_hash, cv_hash, oof_hash
    )
    pending = [case for case in cases if case["report_id"] not in completed]
    pending_calls = sum(
        bool(oof[case["report_id"]].get("gated_criteria"))
        for case in pending
    )
    print(
        json.dumps(
            {
                "selected": len(cases),
                "already_successful": len(cases) - len(pending),
                "pending": len(pending),
                "pending_report_level_chat_calls": pending_calls,
                "run_id": args.run_id,
                "pipeline": REPORT_V31_OOF_ADJUDICATED_PIPELINE,
                "candidate_artifact_sha256": candidate_hash,
                "cv_report_sha256": cv_hash,
                "oof_results_sha256": oof_hash,
                "gold_labels_sent_to_qwen": False,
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
                report_oof = oof[case["report_id"]]
                evidence_details = evidence[case["report_id"]][
                    "evidence_details"
                ]
                gated = list(report_oof.get("gated_criteria", []))
                conflicts: list[dict[str, Any]] = []
                for criterion in gated:
                    detail = report_oof["criterion_details"]["symptoms"][
                        criterion
                    ]
                    conflicts.append(
                        {
                            "criterion": criterion,
                            "baseline_candidate": int(
                                detail["baseline_rating"]
                            ),
                            "v31_oof_candidate": int(detail["rating"]),
                            "v31_oof_probabilities": {
                                key: round(float(value), 6)
                                for key, value in detail[
                                    "probabilities"
                                ].items()
                            },
                            "gate_reasons": list(detail["gate_reasons"]),
                            "extracted_evidence": evidence_details[criterion],
                        }
                    )

                adjudicated: dict[str, dict[str, Any]] = {}
                raw_response: str | None = None
                if conflicts:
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

                predictions: dict[str, int] = {}
                symptom_details: dict[str, dict[str, Any]] = {}
                for criterion in SYMPTOM_DEFINITIONS:
                    original = report_oof["criterion_details"]["symptoms"][
                        criterion
                    ]
                    if criterion in adjudicated:
                        final_rating = int(adjudicated[criterion]["rating"])
                        source = "qwen_oof_adjudicated"
                        evidence_ids = adjudicated[criterion]["evidence_ids"]
                        evidence_quotes = adjudicated[criterion]["evidence"]
                        evidence_spans = adjudicated[criterion]["evidence_spans"]
                    else:
                        final_rating = int(original["rating"])
                        source = "v31_oof_unadjudicated"
                        extracted = evidence_details[criterion]
                        if final_rating > 0:
                            evidence_ids = list(extracted["evidence_ids"])
                            evidence_quotes = list(extracted["evidence"])
                            evidence_spans = list(extracted["evidence_spans"])
                        else:
                            evidence_ids = []
                            evidence_quotes = []
                            evidence_spans = []
                    predictions[criterion] = final_rating
                    symptom_details[criterion] = {
                        **original,
                        "rating": final_rating,
                        "pre_adjudication_rating": int(original["rating"]),
                        "decision_source": source,
                        "evidence_ids": evidence_ids,
                        "evidence": evidence_quotes,
                        "evidence_spans": evidence_spans,
                    }

                payload = {
                    "schema_version": REPORT_V31_RESULT_SCHEMA_VERSION,
                    "run_id": args.run_id,
                    "pipeline": REPORT_V31_OOF_ADJUDICATED_PIPELINE,
                    "prompt_version": REPORT_V31_ADJUDICATION_PROMPT_VERSION,
                    "status": "success",
                    "candidate_artifact_sha256": candidate_hash,
                    "cv_report_sha256": cv_hash,
                    "oof_results_sha256": oof_hash,
                    "case_id": case["case_id"],
                    "report_id": case["report_id"],
                    "diagnosis_group": case.get("diagnosis_group", ""),
                    "slot": case["slot"],
                    "split": case["split"],
                    "stage": case["stage"],
                    "started_at": started_at,
                    "completed_at": utc_now(),
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "attempts": attempts,
                    "text_sha256": hashlib.sha256(
                        case["text"].encode("utf-8")
                    ).hexdigest(),
                    "symptom_predictions": predictions,
                    "competence_predictions": report_oof[
                        "competence_predictions"
                    ],
                    "criterion_details": {
                        "symptoms": symptom_details,
                        "competencies": report_oof["criterion_details"][
                            "competencies"
                        ],
                    },
                    "gated_criteria": gated,
                    "adjudicated_criteria": gated,
                    "adjudication_count": len(gated),
                    "gold_labels_sent_to_qwen": False,
                    "raw_adjudication_response": raw_response,
                }
                append_jsonl(args.output, payload)
                print(
                    f"[{position}/{len(pending)}] OK {case['report_id']} "
                    f"({len(gated)} adjudicated, "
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
                    "pipeline": REPORT_V31_OOF_ADJUDICATED_PIPELINE,
                    "prompt_version": REPORT_V31_ADJUDICATION_PROMPT_VERSION,
                    "status": "failed",
                    "candidate_artifact_sha256": candidate_hash,
                    "cv_report_sha256": cv_hash,
                    "oof_results_sha256": oof_hash,
                    "case_id": case["case_id"],
                    "report_id": case["report_id"],
                    "split": case["split"],
                    "stage": case["stage"],
                    "started_at": started_at,
                    "completed_at": utc_now(),
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "attempts": attempts,
                    "text_sha256": hashlib.sha256(
                        case["text"].encode("utf-8")
                    ).hexdigest(),
                    "error_type": type(last_error).__name__,
                    "error_message": str(last_error)[:2000],
                    "gold_labels_sent_to_qwen": False,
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
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--cv-report", type=Path, required=True)
    parser.add_argument("--oof-results", type=Path, required=True)
    parser.add_argument("--evidence-results", type=Path, required=True)
    parser.add_argument("--evidence-run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--retry-wait", type=float, default=10.0)
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main() -> None:
    raise SystemExit(run(build_parser().parse_args()))


if __name__ == "__main__":
    main()
