"""Extract V3 evidence maps and projected embeddings for prepared reports.

Every successful report is appended and fsynced immediately. Restarts skip
already successful report IDs for the same run. Raw high-dimensional
embeddings are never persisted; they are deterministically projected to the
64-dimensional V3 contract on receipt.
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

from app.ml.report_v3 import (
    REPORT_V3_EVIDENCE_PROMPT_VERSION,
    V3_EMBEDDING_DIM,
    V3_EMBEDDING_PROJECTION,
    build_report_v3_evidence_messages,
    build_v3_embedding_text,
    project_embedding,
    validate_report_v3_evidence_response,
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


def successful_reports(path: Path, run_id: str) -> set[str]:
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
            if item.get("prompt_version") != REPORT_V3_EVIDENCE_PROMPT_VERSION:
                raise ValueError(
                    f"Run id {run_id!r} already belongs to a different prompt."
                )
            if item.get("status") == "success":
                successful.add(str(item["report_id"]))
    return successful


def load_cases(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        cases = list(csv.DictReader(handle))
    required = {
        "case_id",
        "report_id",
        "slot",
        "split",
        "stage",
        "text",
    }
    missing = required - set(cases[0] if cases else ())
    if missing:
        raise ValueError("V3 evidence cases are missing fields: " + ", ".join(sorted(missing)))
    cases.sort(key=lambda case: case["report_id"])
    return cases


def _reject_locked_rows(cases: list[dict[str, str]], allow_final_test: bool) -> None:
    locked = [
        case
        for case in cases
        if case.get("split") == "test" or case.get("stage") == "final_test"
    ]
    if locked and not allow_final_test:
        raise ValueError(
            "V3 evidence input contains final_test rows. This run is locked until "
            "the complete V3 pipeline is frozen; do not use --allow-final-test now."
        )


def run(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases)
    _reject_locked_rows(cases, args.allow_final_test)
    if args.limit is not None:
        cases = cases[: args.limit]
    completed = successful_reports(args.output, args.run_id)
    pending = [case for case in cases if case["report_id"] not in completed]
    print(
        json.dumps(
            {
                "selected": len(cases),
                "already_successful": len(cases) - len(pending),
                "pending": len(pending),
                "run_id": args.run_id,
                "prompt_version": REPORT_V3_EVIDENCE_PROMPT_VERSION,
                "embedding_model": os.getenv(
                    "KI_TOOLBOX_EMBEDDING_MODEL", "kit.qwen3-embedding-8b"
                ),
                "embedding_projection": V3_EMBEDDING_PROJECTION,
                "embedding_dim": V3_EMBEDDING_DIM,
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

    from app.ml.inference_llm import adhd_engine

    max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
    embedding_model = os.getenv(
        "KI_TOOLBOX_EMBEDDING_MODEL", "kit.qwen3-embedding-8b"
    ).strip()
    failures = 0
    for position, case in enumerate(pending, start=1):
        started = time.monotonic()
        started_at = utc_now()
        attempts = 0
        last_error: Exception | None = None
        while attempts < args.max_attempts:
            attempts += 1
            try:
                raw_response = adhd_engine.client.chat(
                    build_report_v3_evidence_messages(case["text"]),
                    temperature=0.0,
                    max_tokens=max_tokens,
                    json_mode=True,
                    enable_thinking=False,
                )
                parsed = adhd_engine._parse_response(raw_response)
                evidence_result = validate_report_v3_evidence_response(
                    parsed,
                    case["text"],
                    raw_response,
                )
                embedding_inputs = [
                    build_v3_embedding_text(criterion, detail)
                    for criterion, detail in evidence_result.evidence_details.items()
                ]
                raw_embeddings = adhd_engine.client.embed(
                    embedding_inputs,
                    model=embedding_model,
                )
                source_dims = {len(values) for values in raw_embeddings}
                if len(source_dims) != 1:
                    raise ValueError("Embedding dimensions differ within one report")
                projected_embeddings = {
                    criterion: project_embedding(values)
                    for criterion, values in zip(
                        evidence_result.evidence_details,
                        raw_embeddings,
                    )
                }
                payload = {
                    "schema_version": 1,
                    "run_id": args.run_id,
                    "pipeline": "report-v3.0-evidence",
                    "prompt_version": evidence_result.prompt_version,
                    "status": "success",
                    "case_id": case["case_id"],
                    "report_id": case["report_id"],
                    "diagnosis_group": case.get("diagnosis_group", ""),
                    "slot": case["slot"],
                    "split": case["split"],
                    "stage": case["stage"],
                    "model": adhd_engine.client.model,
                    "api_response": adhd_engine.client.last_response_metadata,
                    "embedding_model": embedding_model,
                    "embedding_source_dim": next(iter(source_dims)),
                    "embedding_projection": V3_EMBEDDING_PROJECTION,
                    "embedding_dim": V3_EMBEDDING_DIM,
                    "started_at": started_at,
                    "completed_at": utc_now(),
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "attempts": attempts,
                    "text_sha256": hashlib.sha256(
                        case["text"].encode("utf-8")
                    ).hexdigest(),
                    "evidence_details": evidence_result.evidence_details,
                    "projected_embeddings": projected_embeddings,
                    "raw_model_response": evidence_result.raw_model_response,
                }
                append_jsonl(args.output, payload)
                print(
                    f"[{position}/{len(pending)}] OK {case['report_id']} "
                    f"({payload['duration_seconds']:.1f}s)"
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
                "schema_version": 1,
                "run_id": args.run_id,
                "pipeline": "report-v3.0-evidence",
                "prompt_version": REPORT_V3_EVIDENCE_PROMPT_VERSION,
                "status": "failed",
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
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--retry-wait", type=float, default=10.0)
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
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
