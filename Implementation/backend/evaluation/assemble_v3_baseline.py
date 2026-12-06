"""Reuse compatible V2.5.3 rows before completing the V3 training baseline.

The output remains a normal report-v2.5.3 JSONL file. Imported rows receive a
new common run ID plus explicit provenance, so ``evaluation.run_qwen`` can
resume the same file and call Qwen only for still-missing training reports.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def load_cases(path: Path) -> dict[str, dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        cases = list(csv.DictReader(handle))
    invalid = [
        case["report_id"]
        for case in cases
        if case.get("split") != "development"
        or case.get("stage") != "v3_training"
    ]
    if invalid:
        raise ValueError(
            "Baseline assembly accepts only v3_training development rows"
        )
    return {case["report_id"]: case for case in cases}


def existing_target(path: Path, run_id: str) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return rows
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
            if item.get("pipeline") != "report-v2.5.3":
                raise ValueError(f"Target run {run_id!r} mixes pipelines")
            if item.get("status") == "success":
                rows[str(item["report_id"])] = item
    return rows


def source_rows(path: Path, run_id: str) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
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
            if (
                item.get("pipeline") != "report-v2.5.3"
                or item.get("prompt_version") != "report-v2.5.3"
            ):
                raise ValueError(
                    f"Source {path} / {run_id!r} is not frozen report-v2.5.3"
                )
            rows[str(item["report_id"])] = item
    if not rows:
        raise ValueError(f"No successful source rows for {path} / {run_id!r}")
    return rows


def assemble(args: argparse.Namespace) -> dict[str, Any]:
    cases = load_cases(args.cases)
    completed = existing_target(args.output, args.run_id)
    imported = 0
    skipped_not_in_training = 0
    duplicates = 0
    models: set[str] = {
        str(item.get("model", "")) for item in completed.values()
    }
    temperatures: set[float] = {
        float(item.get("temperature", 0.0)) for item in completed.values()
    }
    for source_path_raw, source_run_id in args.source:
        source_path = Path(source_path_raw)
        for report_id, item in source_rows(source_path, source_run_id).items():
            case = cases.get(report_id)
            if case is None:
                skipped_not_in_training += 1
                continue
            expected_hash = hashlib.sha256(case["text"].encode("utf-8")).hexdigest()
            if item.get("text_sha256") != expected_hash:
                raise ValueError(
                    f"Source text hash differs from V3 training case {report_id}"
                )
            models.add(str(item.get("model", "")))
            temperatures.add(float(item.get("temperature", 0.0)))
            if len(models) > 1 or len(temperatures) > 1:
                raise ValueError("V3 baseline sources mix models or temperatures")
            if report_id in completed:
                existing = completed[report_id]
                if existing.get("text_sha256") != expected_hash:
                    raise ValueError(f"Conflicting duplicate baseline row {report_id}")
                duplicates += 1
                continue
            imported_item = {
                **item,
                "run_id": args.run_id,
                "case_id": case["case_id"],
                "diagnosis_group": case.get("diagnosis_group", ""),
                "slot": case["slot"],
                "split": case["split"],
                "stage": case["stage"],
                "imported_for_v3_at": utc_now(),
                "source_run_id": source_run_id,
                "source_result_file": source_path.name,
            }
            append_jsonl(args.output, imported_item)
            completed[report_id] = imported_item
            imported += 1
    missing = sorted(set(cases) - set(completed))
    return {
        "target_run_id": args.run_id,
        "training_reports": len(cases),
        "already_present_or_imported": len(completed),
        "imported_now": imported,
        "duplicates_skipped": duplicates,
        "source_rows_not_in_v3_training": skipped_not_in_training,
        "pending_qwen_calls": len(missing),
        "first_pending_report_ids": missing[:20],
        "model": next(iter(models), ""),
        "temperature": next(iter(temperatures), 0.0),
        "output": str(args.output),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument(
        "--source",
        action="append",
        nargs=2,
        metavar=("JSONL_PATH", "SOURCE_RUN_ID"),
        required=True,
        help="May be repeated for format_50, pilot_200 and smoke sources.",
    )
    return parser


def main() -> None:
    print(
        json.dumps(
            assemble(build_parser().parse_args()),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
