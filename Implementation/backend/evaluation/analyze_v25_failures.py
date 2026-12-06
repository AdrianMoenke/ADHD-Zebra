"""Diagnose why report-v2.5 changed the format_50 development results.

The analysis is deliberately offline: it reads already stored JSONL results
and never calls a model.  For every criterion-level decision it compares the
V2.4 baseline with both V2.5 stages and classifies regressions as evidence
selection, rating, severity, or false-positive errors.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Iterable


SYMPTOM_CLASSES = (0, 1, 2)
COMPETENCE_CLASSES = (0, 1)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: Iterable[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")


def load_successes(
    path: Path,
    *,
    pipeline: str,
    run_id: str | None,
    stage: str,
    split: str,
) -> tuple[dict[str, dict[str, Any]], str]:
    latest: dict[str, dict[str, Any]] = {}
    matching_run_ids: set[str] = set()
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {exc}") from exc
            if item.get("status") != "success":
                continue
            if item.get("pipeline") != pipeline:
                continue
            if item.get("stage") != stage or item.get("split") != split:
                continue
            item_run_id = str(item.get("run_id", ""))
            if run_id is not None and item_run_id != run_id:
                continue
            matching_run_ids.add(item_run_id)
            latest[str(item["report_id"])] = item

    if run_id is None:
        if len(matching_run_ids) != 1:
            raise ValueError(
                f"{path}: expected exactly one matching {pipeline} run id, "
                f"found {sorted(matching_run_ids)}"
            )
        resolved_run_id = next(iter(matching_run_ids))
    else:
        resolved_run_id = run_id
    if not latest:
        raise ValueError(
            f"{path}: no successful {pipeline} rows for run={resolved_run_id!r}, "
            f"stage={stage!r}, split={split!r}"
        )
    return latest, resolved_run_id


def find_result_file(
    explicit: Path | None,
    search_dir: Path,
    pipeline: str,
    stage: str,
    split: str,
) -> Path:
    if explicit is not None:
        if not explicit.exists():
            raise FileNotFoundError(explicit)
        return explicit

    candidates = sorted(search_dir.glob("*.jsonl"))
    viable: list[Path] = []
    for candidate in candidates:
        try:
            load_successes(
                candidate,
                pipeline=pipeline,
                run_id=None,
                stage=stage,
                split=split,
            )
        except (OSError, ValueError):
            continue
        viable.append(candidate)
    if len(viable) != 1:
        raise ValueError(
            f"Could not uniquely resolve {pipeline} results in {search_dir}. "
            f"Matching files: {[str(path) for path in viable]}. "
            "Pass the exact path with --v24-results or --v25-results."
        )
    return viable[0]


def load_thresholds(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {"symptom": 0.0, "competence": 0.0, "criteria": {}}
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    if "thresholds" in payload and isinstance(payload["thresholds"], dict):
        payload = payload["thresholds"]
    if "symptom_min_confidence" in payload:
        payload = {
            "symptom": float(payload["symptom_min_confidence"]),
            "competence": float(payload["competence_min_confidence"]),
            "criteria": payload.get("criteria", {}),
        }
    return payload


def threshold_for(thresholds: dict[str, Any], scale: str, criterion: str) -> float:
    value = float(thresholds.get(scale, 0.0))
    criteria = thresholds.get("criteria", {})
    if isinstance(criteria, dict):
        scale_values = criteria.get(scale, {})
        if isinstance(scale_values, dict):
            value = float(scale_values.get(criterion, value))
    return value


def detail_for(
    result: dict[str, Any], scale: str, criterion: str
) -> dict[str, Any]:
    key = "symptoms" if scale == "symptom" else "competencies"
    return result.get("criterion_details", {}).get(key, {}).get(criterion, {})


def selection_for(
    result: dict[str, Any], scale: str, criterion: str
) -> dict[str, Any]:
    key = "symptoms" if scale == "symptom" else "competencies"
    return result.get("selection_details", {}).get(key, {}).get(criterion, {})


def predicted_for(result: dict[str, Any], scale: str, criterion: str) -> int:
    key = "symptom_predictions" if scale == "symptom" else "competence_predictions"
    return int(result[key][criterion])


def apply_threshold(
    prediction: int, confidence: float, threshold: float
) -> int:
    if prediction > 0 and threshold > 0 and confidence < threshold:
        return 0
    return prediction


def classify_origin(
    *,
    scale: str,
    y_true: int,
    v25_prediction: int,
    selected_ids: set[str],
    v24_evidence_ids: set[str],
) -> str:
    if y_true == v25_prediction:
        return "correct"
    if y_true > 0 and v25_prediction == 0:
        if not selected_ids:
            return "evidence_selection_empty"
        if v24_evidence_ids and not (selected_ids & v24_evidence_ids):
            return "evidence_selection_dropped_v24_evidence"
        return "rating_rejected_selected_evidence"
    if scale == "symptom" and y_true == 2 and v25_prediction == 1:
        return "severity_underestimate_2_to_1"
    if scale == "symptom" and y_true == 1 and v25_prediction == 2:
        return "severity_overestimate_1_to_2"
    if y_true == 0 and v25_prediction > 0:
        return "false_positive_rating"
    if v25_prediction < y_true:
        return "other_underestimate"
    return "other_overestimate"


def confusion(rows: list[dict[str, Any]], prediction_key: str, classes: tuple[int, ...]) -> dict[int, dict[int, int]]:
    matrix = {actual: {predicted: 0 for predicted in classes} for actual in classes}
    for row in rows:
        actual = int(row["y_true"])
        predicted = int(row[prediction_key])
        matrix[actual][predicted] += 1
    return matrix


def metric_bundle(
    rows: list[dict[str, Any]], prediction_key: str, classes: tuple[int, ...]
) -> dict[str, float]:
    matrix = confusion(rows, prediction_key, classes)
    total = sum(matrix[a][p] for a in classes for p in classes)
    correct = sum(matrix[c][c] for c in classes)
    recalls: list[float] = []
    f1s: list[float] = []
    for cls in classes:
        tp = matrix[cls][cls]
        support = sum(matrix[cls].values())
        predicted = sum(matrix[actual][cls] for actual in classes)
        recall = tp / support if support else 0.0
        precision = tp / predicted if predicted else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
        recalls.append(recall)
        f1s.append(f1)

    observed = correct / total if total else 0.0
    expected = 0.0
    if total:
        for cls in classes:
            actual_share = sum(matrix[cls].values()) / total
            predicted_share = sum(matrix[a][cls] for a in classes) / total
            expected += actual_share * predicted_share
    kappa = (observed - expected) / (1 - expected) if expected < 1 else 0.0
    result = {
        "accuracy": observed,
        "balanced_accuracy": sum(recalls) / len(classes),
        "macro_f1": sum(f1s) / len(classes),
        "cohen_kappa": kappa,
    }
    if 2 in classes:
        support_2 = sum(matrix[2].values())
        predicted_2 = sum(matrix[a][2] for a in classes)
        result["class_2_recall"] = matrix[2][2] / support_2 if support_2 else 0.0
        result["class_2_precision"] = (
            matrix[2][2] / predicted_2 if predicted_2 else 0.0
        )
    return result


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def paired_bootstrap(
    rows: list[dict[str, Any]],
    classes: tuple[int, ...],
    baseline_key: str,
    candidate_key: str,
    metric_name: str,
    metric: Callable[[dict[str, float]], float],
    replicates: int,
    seed: int,
) -> dict[str, Any]:
    by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_case[str(row["case_id"])].append(row)
    case_ids = sorted(by_case)
    rng = random.Random(seed)
    differences: list[float] = []
    for _ in range(replicates):
        sample: list[dict[str, Any]] = []
        for case_id in (rng.choice(case_ids) for _ in case_ids):
            sample.extend(by_case[case_id])
        baseline = metric(metric_bundle(sample, baseline_key, classes))
        candidate = metric(metric_bundle(sample, candidate_key, classes))
        differences.append(candidate - baseline)
    estimate = metric(metric_bundle(rows, candidate_key, classes)) - metric(
        metric_bundle(rows, baseline_key, classes)
    )
    return {
        "metric": metric_name,
        "estimate_v25_minus_v24": estimate,
        "ci_95_lower": percentile(differences, 0.025),
        "ci_95_upper": percentile(differences, 0.975),
        "probability_difference_positive": (
            sum(value > 0 for value in differences) / len(differences)
            if differences
            else 0.0
        ),
        "bootstrap_replicates": replicates,
        "cluster_unit": "case_id",
        "n_case_ids": len(case_ids),
    }


def comparison_state(y_true: int, baseline: int, candidate: int) -> str:
    baseline_error = abs(y_true - baseline)
    candidate_error = abs(y_true - candidate)
    if candidate_error < baseline_error:
        return "improved"
    if candidate_error > baseline_error:
        return "regressed"
    if candidate_error == 0:
        return "unchanged_correct"
    return "unchanged_wrong"


def build_rows(
    gold: list[dict[str, str]],
    cases: dict[str, dict[str, str]],
    v24: dict[str, dict[str, Any]],
    v25: dict[str, dict[str, Any]],
    thresholds: dict[str, Any],
    stage: str,
    split: str,
) -> tuple[list[dict[str, Any]], set[str]]:
    rows: list[dict[str, Any]] = []
    expected_reports: set[str] = set()
    for label in gold:
        if label["stage"] != stage or label["split"] != split:
            continue
        report_id = label["report_id"]
        expected_reports.add(report_id)
        if report_id not in v24 or report_id not in v25:
            continue
        scale = label["scale"]
        criterion = label["criterion"]
        y_true = int(label["y_true"])
        v24_detail = detail_for(v24[report_id], scale, criterion)
        v25_detail = detail_for(v25[report_id], scale, criterion)
        selection = selection_for(v25[report_id], scale, criterion)

        v24_raw = predicted_for(v24[report_id], scale, criterion)
        v24_confidence = float(v24_detail.get("confidence", 0.0))
        threshold = threshold_for(thresholds, scale, criterion)
        v24_thresholded = apply_threshold(v24_raw, v24_confidence, threshold)
        v25_prediction = predicted_for(v25[report_id], scale, criterion)

        selected_ids = set(selection.get("evidence_ids", []))
        v24_evidence_ids = set(v24_detail.get("evidence_ids", []))
        v25_evidence_ids = set(v25_detail.get("evidence_ids", []))
        origin = classify_origin(
            scale=scale,
            y_true=y_true,
            v25_prediction=v25_prediction,
            selected_ids=selected_ids,
            v24_evidence_ids=v24_evidence_ids if v24_raw > 0 else set(),
        )
        case = cases.get(report_id, {})
        rows.append(
            {
                "case_id": label["case_id"],
                "report_id": report_id,
                "diagnosis_group": label.get("diagnosis_group", ""),
                "slot": label.get("slot", ""),
                "scale": scale,
                "criterion": criterion,
                "y_true": y_true,
                "v24_raw": v24_raw,
                "v24_thresholded": v24_thresholded,
                "v24_confidence": v24_confidence,
                "v24_threshold": threshold,
                "v25_prediction": v25_prediction,
                "v25_confidence": float(v25_detail.get("confidence", 0.0)),
                "comparison_v24_thresholded_to_v25": comparison_state(
                    y_true, v24_thresholded, v25_prediction
                ),
                "failure_origin": origin,
                "v24_evidence_ids": json.dumps(
                    sorted(v24_evidence_ids), ensure_ascii=False
                ),
                "v24_evidence": json.dumps(
                    v24_detail.get("evidence", []), ensure_ascii=False
                ),
                "v25_candidate_ids": json.dumps(
                    sorted(selected_ids), ensure_ascii=False
                ),
                "v25_candidate_evidence": json.dumps(
                    selection.get("evidence", []), ensure_ascii=False
                ),
                "v25_rating_evidence_ids": json.dumps(
                    sorted(v25_evidence_ids), ensure_ascii=False
                ),
                "v25_rating_evidence": json.dumps(
                    v25_detail.get("evidence", []), ensure_ascii=False
                ),
                "v24_evidence_preserved_in_v25_selection": bool(
                    v24_evidence_ids & selected_ids
                ),
                "report_text": case.get("text", ""),
            }
        )
    return rows, expected_reports


def aggregate_origin(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: Counter[tuple[str, str]] = Counter(
        (row["scale"], row["failure_origin"]) for row in rows
    )
    result = []
    for (scale, origin), count in sorted(counts.items()):
        result.append({"scale": scale, "failure_origin": origin, "count": count})
    return result


def criterion_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["scale"], row["criterion"])].append(row)
    result = []
    for (scale, criterion), group in sorted(grouped.items()):
        states = Counter(row["comparison_v24_thresholded_to_v25"] for row in group)
        origins = Counter(row["failure_origin"] for row in group)
        positive = [row for row in group if int(row["y_true"]) > 0]
        result.append(
            {
                "scale": scale,
                "criterion": criterion,
                "n": len(group),
                "gold_positive": len(positive),
                "v24_thresholded_correct": sum(
                    int(row["v24_thresholded"]) == int(row["y_true"])
                    for row in group
                ),
                "v25_correct": sum(
                    int(row["v25_prediction"]) == int(row["y_true"])
                    for row in group
                ),
                "improved": states["improved"],
                "regressed": states["regressed"],
                "evidence_selection_empty": origins["evidence_selection_empty"],
                "evidence_selection_dropped_v24_evidence": origins[
                    "evidence_selection_dropped_v24_evidence"
                ],
                "rating_rejected_selected_evidence": origins[
                    "rating_rejected_selected_evidence"
                ],
                "severity_underestimate_2_to_1": origins[
                    "severity_underestimate_2_to_1"
                ],
                "false_positive_rating": origins["false_positive_rating"],
            }
        )
    return result


def render_report(
    *,
    rows: list[dict[str, Any]],
    expected_reports: set[str],
    v24_reports: int,
    v25_reports: int,
    comparison: list[dict[str, Any]],
    origin_rows: list[dict[str, Any]],
    criterion_rows: list[dict[str, Any]],
    bootstrap_rows: list[dict[str, Any]],
    v24_path: Path,
    v25_path: Path,
) -> str:
    symptom_origins = Counter(
        {
            row["failure_origin"]: row["count"]
            for row in origin_rows
            if row["scale"] == "symptom"
        }
    )
    retrieval = (
        symptom_origins["evidence_selection_empty"]
        + symptom_origins["evidence_selection_dropped_v24_evidence"]
    )
    rating = symptom_origins["rating_rejected_selected_evidence"]
    severity = symptom_origins["severity_underestimate_2_to_1"]
    symptom_rows = [row for row in rows if row["scale"] == "symptom"]
    symptom_regressions = [
        row
        for row in symptom_rows
        if row["comparison_v24_thresholded_to_v25"] == "regressed"
    ]
    symptom_improvements = [
        row
        for row in symptom_rows
        if row["comparison_v24_thresholded_to_v25"] == "improved"
    ]
    regression_origins = Counter(
        row["failure_origin"] for row in symptom_regressions
    )
    exact_v25_fixes = sum(
        int(row["v24_thresholded"]) != int(row["y_true"])
        and int(row["v25_prediction"]) == int(row["y_true"])
        for row in symptom_rows
    )
    exact_v25_new_errors = sum(
        int(row["v24_thresholded"]) == int(row["y_true"])
        and int(row["v25_prediction"]) != int(row["y_true"])
        for row in symptom_rows
    )

    lines = [
        "# V2.5-Ursachenanalyse",
        "",
        "Diese Auswertung verwendet ausschließlich den Entwicklungsabschnitt "
        "`format_50` und führt keine Modellaufrufe aus.",
        "",
        "## Vollständigkeit",
        "",
        f"- Erwartete Berichte: {len(expected_reports)}",
        f"- V2.4-Berichte: {v24_reports}",
        f"- V2.5-Berichte: {v25_reports}",
        f"- Vollständig gemeinsam auswertbare Kriterienentscheidungen: {len(rows)}",
        f"- V2.4-Datei: `{v24_path}`",
        f"- V2.5-Datei: `{v25_path}`",
        "",
        "## Vergleich der Gesamtmetriken",
        "",
        "| Skala | Variante | Accuracy | Balanced Accuracy | Macro-F1 | Kappa |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in comparison:
        lines.append(
            f"| {row['scale']} | {row['variant']} | "
            f"{row['accuracy']:.4f} | {row['balanced_accuracy']:.4f} | "
            f"{row['macro_f1']:.4f} | {row['cohen_kappa']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## Herkunft aller V2.5-Symptomfehler",
            "",
            f"- Evidenzauswahlfehler: **{retrieval}**",
            f"- Rating verwirft vorhandene Kandidaten: **{rating}**",
            f"- Schweregradfehler 2→1: **{severity}**",
            f"- False Positives: **{symptom_origins['false_positive_rating']}**",
            "",
            "Diese Werte beschreiben alle noch falschen V2.5-Entscheidungen, "
            "einschließlich der Fehler, die bereits V2.4 machte. Für die Ursache "
            "der Veränderung ist der gepaarte Vergleich entscheidend.",
            "",
            "## Gepaarte Änderungen gegenüber V2.4 thresholded",
            "",
            f"- Verbesserungen nach absolutem Klassenfehler: **{len(symptom_improvements)}**",
            f"- Regressionen nach absolutem Klassenfehler: **{len(symptom_regressions)}**",
            f"- V2.4 falsch, V2.5 exakt richtig: **{exact_v25_fixes}**",
            f"- V2.4 exakt richtig, V2.5 falsch: **{exact_v25_new_errors}**",
            f"- Regressionen durch leere/ungeeignete Evidenzauswahl: "
            f"**{regression_origins['evidence_selection_empty'] + regression_origins['evidence_selection_dropped_v24_evidence']}**",
            f"- Regressionen durch Ablehnung vorhandener Kandidaten: "
            f"**{regression_origins['rating_rejected_selected_evidence']}**",
            f"- Regressionen durch Schweregradfehler 2→1: "
            f"**{regression_origins['severity_underestimate_2_to_1']}**",
            f"- Sonstige Symptomregressionen: "
            f"**{len(symptom_regressions) - regression_origins['evidence_selection_empty'] - regression_origins['evidence_selection_dropped_v24_evidence'] - regression_origins['rating_rejected_selected_evidence'] - regression_origins['severity_underestimate_2_to_1']}**",
            "",
            "Die Datei `item_diagnosis.csv` enthält für jede Entscheidung "
            "Goldwert, V2.4-Beleg, V2.5-Kandidaten, finales V2.5-Rating und "
            "den vollständigen pseudonymisierten Zeugnistext.",
            "",
            "## Kriterien mit den meisten Regressionen",
            "",
            "| Skala | Kriterium | Regressionen | Verbesserungen | Retrieval | Rating | 2→1 |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    ranked = sorted(
        criterion_rows,
        key=lambda row: (-int(row["regressed"]), row["scale"], row["criterion"]),
    )[:15]
    for row in ranked:
        retrieval_count = int(row["evidence_selection_empty"]) + int(
            row["evidence_selection_dropped_v24_evidence"]
        )
        lines.append(
            f"| {row['scale']} | {row['criterion']} | {row['regressed']} | "
            f"{row['improved']} | {retrieval_count} | "
            f"{row['rating_rejected_selected_evidence']} | "
            f"{row['severity_underestimate_2_to_1']} |"
        )
    lines.extend(
        [
            "",
            "## Gepaarte Bootstrap-Differenzen",
            "",
            "| Skala | Metrik | V2.5−V2.4 | 95%-KI | P(Differenz>0) |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for row in bootstrap_rows:
        lines.append(
            f"| {row['scale']} | {row['metric']} | "
            f"{row['estimate_v25_minus_v24']:.4f} | "
            f"{row['ci_95_lower']:.4f} bis {row['ci_95_upper']:.4f} | "
            f"{row['probability_difference_positive']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## Ablationsentscheidung",
            "",
            "Die Zahlen trennen Informationsverlust in Stufe 1 von Ablehnung in "
            "Stufe 2. Für die endgültige Wahl gilt:",
            "",
            "- Dominieren Evidenzauswahlfehler: breite Auswahl gegen vollständigen Text testen.",
            "- Dominieren Rating- und 2→1-Fehler: Ratinglogik neu kalibrieren.",
            "- Treten beide Fehlerarten relevant auf: Variante D (`vollständiger Text + "
            "überarbeitete Ratinglogik`) ist die risikoärmste nächste Baseline, weil sie "
            "den Retrieval-Flaschenhals vollständig entfernt.",
            "",
            "Es wurden keine `final_test`-Ergebnisdateien ausgewertet und keine "
            "`final_test`-Vorhersagen für diese Entscheidung verwendet.",
        ]
    )
    return "\n".join(lines) + "\n"


def run(args: argparse.Namespace) -> int:
    if args.split != "development" or args.stage == "final_test":
        raise SystemExit("This diagnostic is restricted to non-final development data.")

    v24_path = find_result_file(
        args.v24_results,
        args.results_dir,
        "report-v2.4",
        args.stage,
        args.split,
    )
    v25_path = find_result_file(
        args.v25_results,
        args.results_dir,
        "report-v2.5",
        args.stage,
        args.split,
    )
    v24, v24_run_id = load_successes(
        v24_path,
        pipeline="report-v2.4",
        run_id=args.v24_run_id,
        stage=args.stage,
        split=args.split,
    )
    v25, v25_run_id = load_successes(
        v25_path,
        pipeline="report-v2.5",
        run_id=args.v25_run_id,
        stage=args.stage,
        split=args.split,
    )
    gold = read_csv(args.labels)
    cases = {row["report_id"]: row for row in read_csv(args.cases)}
    thresholds = load_thresholds(args.v24_threshold_config)
    rows, expected_reports = build_rows(
        gold, cases, v24, v25, thresholds, args.stage, args.split
    )
    if len({row["report_id"] for row in rows}) != len(expected_reports):
        missing_v24 = sorted(expected_reports - set(v24))
        missing_v25 = sorted(expected_reports - set(v25))
        raise ValueError(
            "Incomplete comparison. "
            f"Missing V2.4 reports={missing_v24}; missing V2.5 reports={missing_v25}"
        )

    comparison: list[dict[str, Any]] = []
    bootstrap_rows: list[dict[str, Any]] = []
    metric_functions = {
        "macro_f1": lambda bundle: bundle["macro_f1"],
        "cohen_kappa": lambda bundle: bundle["cohen_kappa"],
    }
    for scale, classes in (
        ("symptom", SYMPTOM_CLASSES),
        ("competence", COMPETENCE_CLASSES),
    ):
        scale_rows = [row for row in rows if row["scale"] == scale]
        for variant, key in (
            ("V2.4 raw", "v24_raw"),
            ("V2.4 thresholded", "v24_thresholded"),
            ("V2.5 raw", "v25_prediction"),
        ):
            comparison.append(
                {
                    "scale": scale,
                    "variant": variant,
                    **metric_bundle(scale_rows, key, classes),
                }
            )
        for metric_name, metric in metric_functions.items():
            bootstrap_rows.append(
                {
                    "scale": scale,
                    **paired_bootstrap(
                        scale_rows,
                        classes,
                        "v24_thresholded",
                        "v25_prediction",
                        metric_name,
                        metric,
                        args.bootstrap_replicates,
                        args.seed,
                    ),
                }
            )
        if scale == "symptom":
            for metric_name in ("class_2_recall", "class_2_precision"):
                bootstrap_rows.append(
                    {
                        "scale": scale,
                        **paired_bootstrap(
                            scale_rows,
                            classes,
                            "v24_thresholded",
                            "v25_prediction",
                            metric_name,
                            lambda bundle, name=metric_name: bundle[name],
                            args.bootstrap_replicates,
                            args.seed,
                        ),
                    }
                )

    origin_rows = aggregate_origin(rows)
    criterion_rows = criterion_summary(rows)
    output = args.output_dir
    item_fields = list(rows[0])
    write_csv(output / "item_diagnosis.csv", rows, item_fields)
    write_csv(
        output / "errors_for_review.csv",
        [row for row in rows if row["failure_origin"] != "correct"],
        item_fields,
    )
    write_csv(
        output / "failure_origin_summary.csv",
        origin_rows,
        ["scale", "failure_origin", "count"],
    )
    write_csv(
        output / "criterion_comparison.csv",
        criterion_rows,
        list(criterion_rows[0]),
    )
    write_csv(
        output / "overall_comparison.csv",
        comparison,
        list(comparison[0]),
    )
    write_csv(
        output / "paired_bootstrap_differences.csv",
        bootstrap_rows,
        list(bootstrap_rows[0]),
    )
    summary = {
        "scope": {"split": args.split, "stage": args.stage},
        "expected_reports": len(expected_reports),
        "v24_reports": len(v24),
        "v25_reports": len(v25),
        "criterion_decisions": len(rows),
        "v24": {"run_id": v24_run_id, "path": str(v24_path)},
        "v25": {"run_id": v25_run_id, "path": str(v25_path)},
        "v24_threshold_config": (
            str(args.v24_threshold_config)
            if args.v24_threshold_config is not None
            else None
        ),
        "failure_origins": origin_rows,
    }
    write_json(output / "analysis_summary.json", summary)
    report = render_report(
        rows=rows,
        expected_reports=expected_reports,
        v24_reports=len(v24),
        v25_reports=len(v25),
        comparison=comparison,
        origin_rows=origin_rows,
        criterion_rows=criterion_rows,
        bootstrap_rows=bootstrap_rows,
        v24_path=v24_path,
        v25_path=v25_path,
    )
    output.mkdir(parents=True, exist_ok=True)
    (output / "ANALYSIS_REPORT.md").write_text(report, encoding="utf-8")
    print(report)
    return 0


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
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("/code/evaluation_results"),
    )
    parser.add_argument("--v24-results", type=Path)
    parser.add_argument("--v25-results", type=Path)
    parser.add_argument("--v24-run-id")
    parser.add_argument("--v25-run-id")
    parser.add_argument(
        "--v24-threshold-config",
        type=Path,
        default=Path(
            "/code/evaluation_results/threshold_config_report_v2_4_fixed.json"
        ),
    )
    parser.add_argument("--stage", default="format_50")
    parser.add_argument("--split", default="development")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/code/evaluation_results/analysis_v2_5_format50"),
    )
    parser.add_argument("--bootstrap-replicates", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20250929)
    return parser


def main() -> None:
    raise SystemExit(run(build_parser().parse_args()))


if __name__ == "__main__":
    main()
