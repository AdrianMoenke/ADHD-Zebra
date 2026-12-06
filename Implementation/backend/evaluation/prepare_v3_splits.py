"""Create case-id-disjoint V3 training and sealed development lockboxes.

Only ``cases_development.csv`` is accepted. Case IDs already touched by
technical_10, format_50 or pilot_200 become V3 training groups. Previously
untouched development case IDs are split, diagnosis-stratified, into two
equally sized lockboxes. Diagnosis is used only for split stratification and
is never an ordinal-model feature.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from app.core.labels import COMPETENCE_DEFINITIONS, SYMPTOM_DEFINITIONS


TOUCHED_STAGES = {"technical_10", "format_50", "pilot_200"}
PUBLIC_FIELDS = (
    "case_id",
    "report_id",
    "diagnosis_group",
    "slot",
    "split",
    "stage",
    "source_excel_row",
    "text",
)


def stable_key(seed: str, value: str) -> str:
    return hashlib.sha256(f"{seed}|{value}".encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_csv(
    path: Path,
    rows: list[dict[str, Any]],
    fieldnames: list[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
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


def _allocate_lockbox_a_counts(
    groups: dict[str, list[str]],
    target: int,
    seed: str,
) -> dict[str, int]:
    counts = {diagnosis: len(case_ids) // 2 for diagnosis, case_ids in groups.items()}
    remaining = target - sum(counts.values())
    odd_groups = [
        diagnosis for diagnosis, case_ids in groups.items() if len(case_ids) % 2
    ]
    odd_groups.sort(key=lambda diagnosis: stable_key(seed, f"odd|{diagnosis}"))
    if remaining < 0 or remaining > len(odd_groups):
        raise ValueError("Cannot create balanced stratified V3 lockboxes")
    for diagnosis in odd_groups[:remaining]:
        counts[diagnosis] += 1
    return counts


def _label_rows(cases: list[dict[str, str]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for case in cases:
        for scale, definitions in (
            ("symptom", SYMPTOM_DEFINITIONS),
            ("competence", COMPETENCE_DEFINITIONS),
        ):
            for criterion in definitions:
                key = f"true_{scale}__{criterion}"
                if key not in case or str(case[key]).strip() == "":
                    raise ValueError(
                        f"Missing training label {key!r} for {case['report_id']}"
                    )
                rows.append(
                    {
                        "case_id": case["case_id"],
                        "report_id": case["report_id"],
                        "diagnosis_group": case["diagnosis_group"],
                        "slot": case["slot"],
                        "split": case["split"],
                        "stage": case["stage"],
                        "scale": scale,
                        "criterion": criterion,
                        "y_true": int(case[key]),
                    }
                )
    return rows


def prepare(args: argparse.Namespace) -> dict[str, Any]:
    input_path = args.cases.resolve()
    if "development" not in input_path.name.lower():
        raise ValueError(
            "V3 split preparation accepts only an explicitly named development file"
        )
    with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        source_fields = list(reader.fieldnames or [])
        cases = list(reader)
    if not cases:
        raise ValueError("Development cases file is empty")
    invalid = [
        case["report_id"]
        for case in cases
        if case.get("split") != "development"
        or case.get("stage") == "final_test"
    ]
    if invalid:
        raise ValueError(
            "V3 split input contains non-development or final_test rows; "
            f"first invalid report: {invalid[0]}"
        )
    required = set(PUBLIC_FIELDS) | {
        f"true_symptom__{criterion}" for criterion in SYMPTOM_DEFINITIONS
    } | {
        f"true_competence__{criterion}" for criterion in COMPETENCE_DEFINITIONS
    }
    missing = sorted(required - set(source_fields))
    if missing:
        raise ValueError("V3 split input is missing fields: " + ", ".join(missing))

    case_rows: dict[str, list[dict[str, str]]] = defaultdict(list)
    diagnoses: dict[str, str] = {}
    for case in cases:
        case_rows[case["case_id"]].append(case)
        prior = diagnoses.setdefault(case["case_id"], case["diagnosis_group"])
        if prior != case["diagnosis_group"]:
            raise ValueError(f"Diagnosis changes within case_id {case['case_id']}")

    touched_ids = {
        case_id
        for case_id, rows in case_rows.items()
        if any(row["stage"] in TOUCHED_STAGES for row in rows)
    }
    untouched_ids = set(case_rows) - touched_ids
    if not touched_ids or len(untouched_ids) < 2:
        raise ValueError("V3 requires touched training groups and untouched lockboxes")

    by_diagnosis: dict[str, list[str]] = defaultdict(list)
    for case_id in untouched_ids:
        by_diagnosis[diagnoses[case_id]].append(case_id)
    for diagnosis, case_ids in by_diagnosis.items():
        case_ids.sort(
            key=lambda case_id: stable_key(
                args.seed, f"lockbox|{diagnosis}|{case_id}"
            )
        )
    target_a = len(untouched_ids) // 2
    a_counts = _allocate_lockbox_a_counts(by_diagnosis, target_a, args.seed)
    lockbox_a_ids: set[str] = set()
    for diagnosis, case_ids in by_diagnosis.items():
        lockbox_a_ids.update(case_ids[: a_counts[diagnosis]])
    lockbox_b_ids = untouched_ids - lockbox_a_ids

    if touched_ids & lockbox_a_ids or touched_ids & lockbox_b_ids:
        raise AssertionError("V3 case-id groups overlap")
    if lockbox_a_ids & lockbox_b_ids:
        raise AssertionError("V3 lockboxes overlap")

    def collect(case_ids: set[str], stage: str) -> list[dict[str, str]]:
        selected: list[dict[str, str]] = []
        for case_id in sorted(case_ids):
            for source in sorted(case_rows[case_id], key=lambda row: row["report_id"]):
                row = dict(source)
                row["stage"] = stage
                selected.append(row)
        return selected

    training = collect(touched_ids, "v3_training")
    lockbox_a = collect(lockbox_a_ids, "v3_lockbox_a")
    lockbox_b = collect(lockbox_b_ids, "v3_lockbox_b")

    output_dir = args.output_dir.resolve()
    sealed_dir = output_dir / "sealed"
    training_path = output_dir / "v3_training_cases.csv"
    lockbox_a_path = output_dir / "v3_lockbox_a_cases.csv"
    lockbox_b_path = output_dir / "v3_lockbox_b_cases.csv"
    lockbox_a_labels_path = sealed_dir / "v3_lockbox_a_labels.csv"
    lockbox_b_labels_path = sealed_dir / "v3_lockbox_b_labels.csv"
    training_labels_path = output_dir / "v3_training_labels.csv"

    atomic_csv(training_path, training, source_fields)
    atomic_csv(
        lockbox_a_path,
        [{field: row[field] for field in PUBLIC_FIELDS} for row in lockbox_a],
        list(PUBLIC_FIELDS),
    )
    atomic_csv(
        lockbox_b_path,
        [{field: row[field] for field in PUBLIC_FIELDS} for row in lockbox_b],
        list(PUBLIC_FIELDS),
    )
    label_fields = [
        "case_id",
        "report_id",
        "diagnosis_group",
        "slot",
        "split",
        "stage",
        "scale",
        "criterion",
        "y_true",
    ]
    atomic_csv(training_labels_path, _label_rows(training), label_fields)
    atomic_csv(lockbox_a_labels_path, _label_rows(lockbox_a), label_fields)
    atomic_csv(lockbox_b_labels_path, _label_rows(lockbox_b), label_fields)

    output_paths = (
        training_path,
        training_labels_path,
        lockbox_a_path,
        lockbox_b_path,
        lockbox_a_labels_path,
        lockbox_b_labels_path,
    )
    manifest = {
        "schema_version": 1,
        "seed": args.seed,
        "source": {
            "path": input_path.name,
            "sha256": file_sha256(input_path),
            "reports": len(cases),
            "case_ids": len(case_rows),
        },
        "groups": {
            "v3_training": {
                "reports": len(training),
                "case_ids": len(touched_ids),
                "diagnosis_case_ids": dict(
                    sorted(Counter(diagnoses[value] for value in touched_ids).items())
                ),
            },
            "v3_lockbox_a": {
                "reports": len(lockbox_a),
                "case_ids": len(lockbox_a_ids),
                "diagnosis_case_ids": dict(
                    sorted(
                        Counter(diagnoses[value] for value in lockbox_a_ids).items()
                    )
                ),
            },
            "v3_lockbox_b": {
                "reports": len(lockbox_b),
                "case_ids": len(lockbox_b_ids),
                "diagnosis_case_ids": dict(
                    sorted(
                        Counter(diagnoses[value] for value in lockbox_b_ids).items()
                    )
                ),
            },
        },
        "rules": {
            "source_split": "development only",
            "training_case_ids": "case_id touched by technical_10, format_50, or pilot_200",
            "lockbox_case_ids": "previously untouched development case_ids",
            "case_id_overlap": False,
            "diagnosis_used_for": "split stratification only",
            "diagnosis_is_model_feature": False,
            "final_test_read": False,
            "lockbox_labels_location": "sealed/",
        },
        "files": {
            str(path.relative_to(output_dir)): {
                "sha256": file_sha256(path),
                "bytes": path.stat().st_size,
            }
            for path in output_paths
        },
    }
    manifest_path = output_dir / "v3_split_manifest.json"
    atomic_json(manifest_path, manifest)
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path("/code/evaluation_data/prepared/cases_development.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/code/evaluation_data/v3"),
    )
    parser.add_argument("--seed", default="adhd-zebra-v3-lockbox-20260723")
    return parser


def main() -> None:
    manifest = prepare(build_parser().parse_args())
    print(json.dumps(manifest["groups"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
