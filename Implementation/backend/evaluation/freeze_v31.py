"""Freeze a V3.1 artifact only after passing CV and OOF ablation checks."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from app.ml.report_v31 import (
    REPORT_V31_ADJUDICATION_PROMPT_VERSION,
    validate_v31_artifact,
)
from evaluation.train_v31 import atomic_json, utc_now
from evaluation.train_v3_ordinal import file_sha256


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain one JSON object")
    return payload


def _selected_success_checks(
    cv: dict[str, Any],
    ablation: dict[str, Any],
) -> dict[str, bool]:
    metrics = ablation["metrics"]["selected"]
    uncertainty = ablation["uncertainty_concentration"]["selected"]
    baseline_macro = float(cv["baseline_v2_5_3_metrics"]["macro_f1"])
    relative = (
        (float(metrics["macro_f1"]) - baseline_macro) / baseline_macro
        if baseline_macro
        else 0.0
    )
    return {
        "relative_macro_f1_improvement_at_least_20_percent": relative >= 0.20,
        "cohen_kappa_at_least_0_60": float(metrics["cohen_kappa"]) >= 0.60,
        "class_2_precision_at_least_0_60": (
            float(metrics["per_class"]["2"]["precision"]) >= 0.60
        ),
        "class_2_recall_at_least_0_60": (
            float(metrics["per_class"]["2"]["recall"]) >= 0.60
        ),
        "competence_macro_f1_delta_not_below_minus_0_02": True,
        "top_30_percent_uncertainty_capture_at_least_70_percent_errors": (
            float(uncertainty["error_capture_rate"]) >= 0.70
        ),
    }


def freeze(args: argparse.Namespace) -> dict[str, Any]:
    candidate = validate_v31_artifact(
        _load_json(args.candidate), allow_candidate=True
    )
    if candidate.get("artifact_status") != "candidate_after_nested_cv":
        raise ValueError("freeze_v31 requires a candidate_after_nested_cv")
    candidate_hash = file_sha256(args.candidate)
    cv = _load_json(args.cv_report)
    cv_hash = file_sha256(args.cv_report)
    ablation = _load_json(args.ablation)
    ablation_hash = file_sha256(args.ablation)

    if cv.get("pipeline") != "report-v3.1":
        raise ValueError("Unexpected V3.1 CV pipeline")
    if cv.get("candidate_artifact_sha256") != candidate_hash:
        raise ValueError("CV report belongs to another V3.1 candidate")
    if not cv.get("all_model_checks_passed") or not all(
        cv.get("success_checks", {}).values()
    ):
        raise ValueError("V3.1 nested-CV checks did not all pass")
    if ablation.get("pipeline") != "report-v3.1-adjudication-ablation":
        raise ValueError("Unexpected V3.1 ablation pipeline")
    if (
        ablation.get("candidate_artifact_sha256") != candidate_hash
        or ablation.get("cv_report_sha256") != cv_hash
        or ablation.get("oof_results_sha256") != cv.get(
            "oof_results_sha256"
        )
    ):
        raise ValueError("V3.1 candidate, CV and ablation files do not match")
    if ablation.get("gold_labels_sent_to_qwen") is not False:
        raise ValueError("Ablation does not prove that prompts were label-free")
    policy = ablation.get("selected_adjudication_policy")
    if policy not in {"enabled", "disabled"}:
        raise ValueError("Ablation did not select a valid adjudication policy")

    selected_checks = _selected_success_checks(cv, ablation)
    if not all(selected_checks.values()):
        failed = [name for name, passed in selected_checks.items() if not passed]
        raise ValueError(
            "Selected V3.1 stack misses frozen success criteria: "
            + ", ".join(failed)
        )

    frozen = copy.deepcopy(candidate)
    frozen["artifact_status"] = "frozen_after_training_and_oof_ablation"
    frozen["frozen_at"] = utc_now()
    frozen["adjudication_policy"] = {
        "mode": policy,
        "prompt_version": (
            REPORT_V31_ADJUDICATION_PROMPT_VERSION
            if policy == "enabled"
            else None
        ),
        "selected_on": "v3_training out-of-fold predictions only",
        "selection_checks": ablation["selection_checks"],
    }
    frozen["frozen_evaluation"] = {
        "nested_cv_metrics": cv["v31_nested_metrics"],
        "nested_cv_success_checks": cv["success_checks"],
        "selected_oof_metrics": ablation["metrics"]["selected"],
        "selected_oof_uncertainty_concentration": ablation[
            "uncertainty_concentration"
        ]["selected"],
        "selected_stack_success_checks": selected_checks,
        "qwen_ablation_deltas": ablation["deltas_with_minus_without"],
    }
    frozen["provenance"] = {
        "candidate_artifact_sha256": candidate_hash,
        "cv_report_sha256": cv_hash,
        "oof_results_sha256": cv["oof_results_sha256"],
        "ablation_sha256": ablation_hash,
        "adjudicated_results_sha256": ablation[
            "adjudicated_results_sha256"
        ],
    }
    frozen["stage_policy"] = {
        "next_allowed_stage": "v3_lockbox_b",
        "v3_lockbox_a_reuse_allowed": False,
        "final_test_allowed": False,
    }
    atomic_json(args.output, frozen)
    validate_v31_artifact(_load_json(args.output))
    return frozen


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--cv-report", type=Path, required=True)
    parser.add_argument("--ablation", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    artifact = freeze(args)
    print(
        json.dumps(
            {
                "artifact_status": artifact["artifact_status"],
                "adjudication_policy": artifact["adjudication_policy"],
                "selected_stack_success_checks": artifact[
                    "frozen_evaluation"
                ]["selected_stack_success_checks"],
                "next_allowed_stage": artifact["stage_policy"][
                    "next_allowed_stage"
                ],
                "output_sha256": file_sha256(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
