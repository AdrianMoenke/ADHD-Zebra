"""Append corrected V3 evidence rows for misplaced signal labels.

This repair reuses the original successful Qwen response, normalizes a
``marker_type`` value of ``negation`` or ``improvement_only`` without inventing
a marker form, regenerates only the criterion embeddings, and appends the
corrected success row to the same JSONL file. V3 loaders intentionally use the
latest successful row per report ID.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.ml.report_v3 import (
    MARKER_TYPES,
    V3_EMBEDDING_DIM,
    V3_EMBEDDING_PROJECTION,
    build_v3_embedding_text,
    project_embedding,
    validate_report_v3_evidence_response,
)
from evaluation.run_v3_evidence import append_jsonl, load_cases


REPAIR_VERSION = "v3-neutral-marker-repair-1"
MISPLACED_VALUES = {"negation", "improvement_only"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def latest_successes(path: Path, run_id: str) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSONL at {path}:{line_number}: {exc}"
                ) from exc
            if item.get("run_id") == run_id and item.get("status") == "success":
                latest[str(item["report_id"])] = item
    return latest


def count_misplaced_markers(parsed: Any) -> int:
    if not isinstance(parsed, dict) or not isinstance(parsed.get("symptoms"), list):
        return 0
    count = 0
    for symptom in parsed["symptoms"]:
        if not isinstance(symptom, dict):
            continue
        evidence = symptom.get("evidence", [])
        if not isinstance(evidence, list):
            continue
        for item in evidence:
            if not isinstance(item, dict):
                continue
            marker = str(item.get("marker_type", "")).strip().lower()
            if marker in MISPLACED_VALUES:
                count += 1
    return count


def verify_neutralized(evidence_details: dict[str, dict[str, Any]]) -> None:
    for criterion, detail in evidence_details.items():
        for index, span in enumerate(detail.get("evidence_spans", [])):
            marker = span.get("marker_type")
            if marker is not None and marker not in MARKER_TYPES:
                raise ValueError(
                    f"{criterion}/evidence_spans[{index}] has invalid marker {marker!r}"
                )
            signals = set(span.get("signal_types", []))
            if marker is None and not signals.intersection(MISPLACED_VALUES):
                raise ValueError(
                    f"{criterion}/evidence_spans[{index}] has a neutral marker "
                    "without a repaired signal"
                )


def run(args: argparse.Namespace) -> int:
    cases = {case["report_id"]: case for case in load_cases(args.cases)}
    latest = latest_successes(args.output, args.run_id)
    targets = list(dict.fromkeys(args.report_id))
    missing_cases = sorted(set(targets) - set(cases))
    missing_results = sorted(set(targets) - set(latest))
    if missing_cases:
        raise ValueError("Missing cases: " + ", ".join(missing_cases))
    if missing_results:
        raise ValueError("Missing successful results: " + ", ".join(missing_results))

    already_repaired: list[str] = []
    plan: list[tuple[str, dict[str, str], dict[str, Any], Any, int]] = []
    from app.ml.inference_llm import adhd_engine

    for report_id in targets:
        case = cases[report_id]
        previous = latest[report_id]
        if previous.get("repair", {}).get("version") == REPAIR_VERSION:
            already_repaired.append(report_id)
            continue
        expected_hash = hashlib.sha256(case["text"].encode("utf-8")).hexdigest()
        if previous.get("text_sha256") != expected_hash:
            raise ValueError(f"Text hash differs for {report_id}")
        raw_response = str(previous.get("raw_model_response", ""))
        parsed = adhd_engine._parse_response(raw_response)
        misplaced_count = count_misplaced_markers(parsed)
        if misplaced_count < 1:
            raise ValueError(f"No misplaced marker found in {report_id}")
        plan.append((report_id, case, previous, parsed, misplaced_count))

    print(
        json.dumps(
            {
                "repair_version": REPAIR_VERSION,
                "run_id": args.run_id,
                "selected": len(targets),
                "already_repaired": len(already_repaired),
                "pending": len(plan),
                "report_ids": targets,
                "chat_calls": 0,
                "embedding_batches": 0 if args.dry_run else len(plan),
                "output": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if args.dry_run:
        for report_id in already_repaired:
            print(f"{report_id}: already_repaired")
        for report_id, _, _, _, count in plan:
            print(f"{report_id}: misplaced_markers={count}")
        return 0
    if not plan:
        print("Finished: 0 pending, all selected reports already repaired.")
        return 0

    for position, (report_id, case, previous, parsed, count) in enumerate(
        plan, start=1
    ):
        started = time.monotonic()
        repair_started_at = utc_now()
        evidence_result = validate_report_v3_evidence_response(
            parsed,
            case["text"],
            str(previous["raw_model_response"]),
        )
        verify_neutralized(evidence_result.evidence_details)
        embedding_inputs = [
            build_v3_embedding_text(criterion, detail)
            for criterion, detail in evidence_result.evidence_details.items()
        ]
        embedding_model = str(previous["embedding_model"])
        raw_embeddings = adhd_engine.client.embed(
            embedding_inputs,
            model=embedding_model,
        )
        source_dims = {len(values) for values in raw_embeddings}
        if len(raw_embeddings) != len(evidence_result.evidence_details):
            raise ValueError(f"Embedding count differs for {report_id}")
        if len(source_dims) != 1:
            raise ValueError(f"Embedding dimensions differ for {report_id}")
        projected_embeddings = {
            criterion: project_embedding(values)
            for criterion, values in zip(
                evidence_result.evidence_details,
                raw_embeddings,
            )
        }
        payload = {
            **previous,
            "schema_version": 1,
            "status": "success",
            "embedding_model": embedding_model,
            "embedding_source_dim": next(iter(source_dims)),
            "embedding_projection": V3_EMBEDDING_PROJECTION,
            "embedding_dim": V3_EMBEDDING_DIM,
            "started_at": repair_started_at,
            "completed_at": utc_now(),
            "duration_seconds": round(time.monotonic() - started, 3),
            "evidence_details": evidence_result.evidence_details,
            "projected_embeddings": projected_embeddings,
            "repair": {
                "version": REPAIR_VERSION,
                "reason": "signal_label_misplaced_as_marker_type",
                "strategy": "preserve_signal_and_omit_unknown_marker_form",
                "misplaced_markers": count,
                "chat_reused": True,
                "source_started_at": previous.get("started_at"),
                "source_completed_at": previous.get("completed_at"),
            },
        }
        append_jsonl(args.output, payload)
        print(
            f"[{position}/{len(plan)}] REPAIRED {report_id} "
            f"({payload['duration_seconds']:.1f}s)"
        )
    print(f"Finished: {len(plan)} repaired, 0 failed.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--report-id", action="append", required=True)
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main() -> None:
    raise SystemExit(run(build_parser().parse_args()))


if __name__ == "__main__":
    main()
