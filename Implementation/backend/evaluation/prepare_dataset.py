"""Convert the multi-header ADHD-ZEBRA workbook into reproducible test tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from openpyxl import load_workbook


REGULAR_SLOTS = ("1x1", "1x2", "2x1", "2x2", "3x1", "3x2", "4x1", "4x2")

SYMPTOM_DIRECT = (
    ("Flüchtigkeitsfehler", "A1a_N"),
    ("Unaufmerksamkeit", "A1b_N"),
    ("Nicht zuhören", "A1c_N"),
    ("Aufgaben nicht fertig bekommen", "A1d_N"),
    ("Planlose Aufgabenorganisation", "A1e_N"),
    ("Aufgabenvermeidung", "A1f_N"),
    ("Gegenstände verlieren", "A1g_N"),
    ("Ablenkung", "A1h_N"),
    ("Vergesslichkeit", "A1i_N"),
    ("Hyperaktivität", "A2H_N"),
)
COMPETENCE_DIRECT = (
    ("Sorgfältiges Arbeiten", "A1a_P"),
    ("Aufmerksamkeit", "A1b_P"),
    ("Fokussiertes Arbeiten", "A1c_P"),
    ("Vollständige Aufgabenbearbeitung", "A1d_P"),
    ("Gute Aufgabenorganisation", "A1e_P"),
    ("Arbeitet gerne", "A1f_P"),
    ("Vollständigkeit von Arbeitsmaterialien", "A1g_P"),
    ("Lässt sich nicht ablenken", "A1h_P"),
    ("Denkt an Pflichten und Aufgaben", "A1i_P"),
    ("Psychomotorische Ausgeglichenheit", "A2H_P"),
)
SYMPTOM_NAMES = tuple(name for name, _ in SYMPTOM_DIRECT) + ("Impulsivität",)
COMPETENCE_NAMES = tuple(name for name, _ in COMPETENCE_DIRECT) + (
    "Altersangemessenes verbales Verhalten",
)


def normalize_header(value: Any) -> str:
    return "" if value is None else str(value).strip().replace("A2_H", "A2H")


def stable_key(seed: str, value: str) -> str:
    return hashlib.sha256(f"{seed}|{value}".encode("utf-8")).hexdigest()


def normalized_diagnosis(value: Any) -> str:
    if value is None or str(value).strip() == "":
        return "Unbekannt"
    if value == 0 or str(value).strip() in {"0", "0.0"}:
        return "Kontrolle"
    return str(value).strip()


def parse_integer(value: Any) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not numeric.is_integer():
        return None
    return int(numeric)


def atomic_csv(path: Path, rows: Iterable[dict[str, Any]], fieldnames: list[str]) -> None:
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


def assign_group_split(
    cases: list[dict[str, Any]], test_fraction: float, seed: str
) -> dict[str, str]:
    diagnoses_by_code: dict[str, str] = {}
    for case in cases:
        diagnoses_by_code.setdefault(case["case_id"], case["diagnosis_group"])

    groups: dict[str, list[str]] = defaultdict(list)
    for code, diagnosis in diagnoses_by_code.items():
        groups[diagnosis].append(code)

    split_by_code: dict[str, str] = {}
    for diagnosis, codes in groups.items():
        ordered = sorted(codes, key=lambda code: stable_key(seed, f"split|{diagnosis}|{code}"))
        desired = int(math.floor(len(ordered) * test_fraction + 0.5))
        if len(ordered) >= 5:
            desired = max(1, desired)
        desired = min(desired, max(0, len(ordered) - 1))
        test_codes = set(ordered[:desired])
        for code in ordered:
            split_by_code[code] = "test" if code in test_codes else "development"
    return split_by_code


def assign_stages(
    cases: list[dict[str, Any]], seed: str, technical: int, format_check: int, pilot: int
) -> None:
    development = [case for case in cases if case["split"] == "development"]
    development.sort(key=lambda case: stable_key(seed, f"stage|{case['report_id']}"))
    boundaries = (
        ("technical_10", technical),
        ("format_50", format_check),
        ("pilot_200", pilot),
    )
    cursor = 0
    for stage, count in boundaries:
        for case in development[cursor : cursor + count]:
            case["stage"] = stage
        cursor += count
    for case in development[cursor:]:
        case["stage"] = "development_remaining"
    for case in cases:
        if case["split"] == "test":
            case["stage"] = "final_test"


def workbook_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare(args: argparse.Namespace) -> dict[str, Any]:
    source = args.input.resolve()
    output_dir = args.output_dir.resolve()
    workbook = load_workbook(source, read_only=True, data_only=True)
    if args.sheet not in workbook.sheetnames:
        raise ValueError(f"Worksheet {args.sheet!r} not found. Available: {workbook.sheetnames}")
    sheet = workbook[args.sheet]

    header_row = next(
        sheet.iter_rows(min_row=args.header_row, max_row=args.header_row, values_only=True)
    )
    columns: dict[str, int] = {}
    duplicate_headers: dict[str, list[int]] = defaultdict(list)
    for index, raw in enumerate(header_row):
        header = normalize_header(raw)
        if not header:
            continue
        duplicate_headers[header].append(index)
        columns.setdefault(header, index)

    required = {"C", "D"}
    for slot in REGULAR_SLOTS:
        required.add(f"VB_{slot}")
        required.update(f"{prefix}_{slot}" for _, prefix in SYMPTOM_DIRECT)
        required.update(f"{prefix}_{slot}" for _, prefix in COMPETENCE_DIRECT)
        required.update(f"A3I{number}_N_{slot}" for number in range(1, 5))
        required.update(f"A3I{number}_P_{slot}" for number in range(1, 5))
    missing_columns = sorted(required - columns.keys())
    if missing_columns:
        raise ValueError("Required columns missing: " + ", ".join(missing_columns))

    cases: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    source_rows = 0

    for excel_row, values in enumerate(
        sheet.iter_rows(min_row=args.header_row + 1, values_only=True),
        start=args.header_row + 1,
    ):
        code_value = values[columns["C"]]
        if code_value is None or not str(code_value).strip():
            continue
        source_rows += 1
        case_id = str(code_value).strip()
        diagnosis = normalized_diagnosis(values[columns["D"]])

        for slot in REGULAR_SLOTS:
            text_value = values[columns[f"VB_{slot}"]]
            if text_value is None or not str(text_value).strip():
                continue
            text = str(text_value).strip()
            report_id = f"{case_id}__{slot}"
            missing: list[str] = []
            invalid: list[str] = []

            symptom: dict[str, int] = {}
            competence: dict[str, int] = {}

            for name, prefix in SYMPTOM_DIRECT:
                key = f"{prefix}_{slot}"
                rating = parse_integer(values[columns[key]])
                if rating is None:
                    missing.append(key)
                elif rating not in {0, 1, 2}:
                    invalid.append(f"{key}={rating}")
                else:
                    symptom[name] = rating

            for name, prefix in COMPETENCE_DIRECT:
                key = f"{prefix}_{slot}"
                rating = parse_integer(values[columns[key]])
                if rating is None:
                    missing.append(key)
                elif rating not in {0, 1}:
                    invalid.append(f"{key}={rating}")
                else:
                    competence[name] = rating

            impulsivity_values: list[int] = []
            verbal_values: list[int] = []
            for number in range(1, 5):
                symptom_key = f"A3I{number}_N_{slot}"
                symptom_value = parse_integer(values[columns[symptom_key]])
                if symptom_value is None:
                    missing.append(symptom_key)
                elif symptom_value not in {0, 1, 2}:
                    invalid.append(f"{symptom_key}={symptom_value}")
                else:
                    impulsivity_values.append(symptom_value)

                competence_key = f"A3I{number}_P_{slot}"
                competence_value = parse_integer(values[columns[competence_key]])
                if competence_value is None:
                    missing.append(competence_key)
                elif competence_value not in {0, 1}:
                    invalid.append(f"{competence_key}={competence_value}")
                else:
                    verbal_values.append(competence_value)

            if missing or invalid:
                exclusions.append(
                    {
                        "case_id": case_id,
                        "report_id": report_id,
                        "diagnosis_group": diagnosis,
                        "slot": slot,
                        "excel_row": excel_row,
                        "reason": "missing_or_invalid_ground_truth",
                        "missing_fields": " | ".join(missing),
                        "invalid_fields": " | ".join(invalid),
                    }
                )
                continue

            symptom["Impulsivität"] = max(impulsivity_values)
            competence["Altersangemessenes verbales Verhalten"] = int(max(verbal_values) > 0)
            case = {
                "case_id": case_id,
                "report_id": report_id,
                "diagnosis_group": diagnosis,
                "slot": slot,
                "split": "",
                "stage": "",
                "source_excel_row": excel_row,
                "text": text,
                "symptom": symptom,
                "competence": competence,
            }
            cases.append(case)

    workbook.close()
    split_by_code = assign_group_split(cases, args.test_fraction, args.seed)
    for case in cases:
        case["split"] = split_by_code[case["case_id"]]
    assign_stages(cases, args.seed, args.technical, args.format_check, args.pilot)
    cases.sort(key=lambda case: (case["split"], case["stage"], case["case_id"], case["slot"]))

    case_fields = [
        "case_id",
        "report_id",
        "diagnosis_group",
        "slot",
        "split",
        "stage",
        "source_excel_row",
        "text",
    ] + [f"true_symptom__{name}" for name in SYMPTOM_NAMES] + [
        f"true_competence__{name}" for name in COMPETENCE_NAMES
    ]
    case_rows = []
    label_rows = []
    for case in cases:
        row = {key: case[key] for key in case_fields[:8]}
        row.update(
            {f"true_symptom__{name}": case["symptom"][name] for name in SYMPTOM_NAMES}
        )
        row.update(
            {
                f"true_competence__{name}": case["competence"][name]
                for name in COMPETENCE_NAMES
            }
        )
        case_rows.append(row)
        for scale, names, values in (
            ("symptom", SYMPTOM_NAMES, case["symptom"]),
            ("competence", COMPETENCE_NAMES, case["competence"]),
        ):
            for criterion in names:
                label_rows.append(
                    {
                        "case_id": case["case_id"],
                        "report_id": case["report_id"],
                        "diagnosis_group": case["diagnosis_group"],
                        "slot": case["slot"],
                        "split": case["split"],
                        "stage": case["stage"],
                        "scale": scale,
                        "criterion": criterion,
                        "y_true": values[criterion],
                    }
                )

    atomic_csv(output_dir / "cases.csv", case_rows, case_fields)
    atomic_csv(
        output_dir / "cases_development.csv",
        [row for row in case_rows if row["split"] == "development"],
        case_fields,
    )
    atomic_csv(
        output_dir / "cases_test.csv",
        [row for row in case_rows if row["split"] == "test"],
        case_fields,
    )
    for stage in ("technical_10", "format_50", "pilot_200", "final_test"):
        atomic_csv(
            output_dir / f"stage_{stage}.csv",
            [row for row in case_rows if row["stage"] == stage],
            case_fields,
        )
    atomic_csv(
        output_dir / "labels.csv",
        label_rows,
        [
            "case_id",
            "report_id",
            "diagnosis_group",
            "slot",
            "split",
            "stage",
            "scale",
            "criterion",
            "y_true",
        ],
    )
    atomic_csv(
        output_dir / "excluded_cases.csv",
        exclusions,
        [
            "case_id",
            "report_id",
            "diagnosis_group",
            "slot",
            "excel_row",
            "reason",
            "missing_fields",
            "invalid_fields",
        ],
    )

    symptom_distribution = Counter(
        int(row["y_true"]) for row in label_rows if row["scale"] == "symptom"
    )
    competence_distribution = Counter(
        int(row["y_true"]) for row in label_rows if row["scale"] == "competence"
    )
    summary = {
        "source_file": source.name,
        "source_sha256": workbook_sha256(source),
        "worksheet": args.sheet,
        "header_row": args.header_row,
        "seed": args.seed,
        "test_fraction_requested": args.test_fraction,
        "source_data_rows": source_rows,
        "included_reports": len(cases),
        "excluded_reports": len(exclusions),
        "unique_case_ids": len({case["case_id"] for case in cases}),
        "reports_by_split": dict(Counter(case["split"] for case in cases)),
        "case_ids_by_split": {
            split: len({case["case_id"] for case in cases if case["split"] == split})
            for split in ("development", "test")
        },
        "reports_by_stage": dict(Counter(case["stage"] for case in cases)),
        "diagnosis_groups": dict(Counter(case["diagnosis_group"] for case in cases)),
        "symptom_class_distribution": dict(sorted(symptom_distribution.items())),
        "competence_class_distribution": dict(sorted(competence_distribution.items())),
        "duplicate_headers": {
            key: [index + 1 for index in indices]
            for key, indices in duplicate_headers.items()
            if len(indices) > 1
        },
        "rules": {
            "regular_slots_only": list(REGULAR_SLOTS),
            "excluded_B_and_W": True,
            "symptom_scale": [0, 1, 2],
            "competence_scale": [0, 1],
            "impulsivity": "max(A3I1_N..A3I4_N)",
            "verbal_competence": "int(max(A3I1_P..A3I4_P) > 0)",
            "split_unit": "case_id C",
            "stage_counts_are_disjoint": True,
        },
    }
    atomic_json(output_dir / "summary.json", summary)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Source .xlsx workbook")
    parser.add_argument(
        "--output-dir", type=Path, default=Path("/code/evaluation_data/prepared")
    )
    parser.add_argument("--sheet", default="Rohdaten")
    parser.add_argument("--header-row", type=int, default=4)
    parser.add_argument("--test-fraction", type=float, default=0.20)
    parser.add_argument("--seed", default="adhd-zebra-evaluation-v1")
    parser.add_argument("--technical", type=int, default=10)
    parser.add_argument("--format-check", type=int, default=50)
    parser.add_argument("--pilot", type=int, default=200)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if not 0 < args.test_fraction < 1:
        raise SystemExit("--test-fraction must be between 0 and 1")
    summary = prepare(args)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
