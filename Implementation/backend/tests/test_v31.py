import argparse
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import evaluation.train_v31 as train_v31_module
from app.core.labels import SYMPTOM_DEFINITIONS
from app.ml.report_v3 import V3_EMBEDDING_DIM, v3_feature_names
from app.ml.report_v31 import (
    FEATURE_SET_NAMES,
    REPORT_V31_ARTIFACT_SCHEMA_VERSION,
    REPORT_V31_PIPELINE,
    REPORT_V31_RESULT_SCHEMA_VERSION,
    build_report_v31_adjudication_messages,
    predict_v31,
    should_adjudicate_v31,
    v31_feature_indices,
    validate_v31_artifact,
)
from evaluation.evaluate_v31_ablation import choose_adjudication_policy
from evaluation.freeze_v31 import _selected_success_checks
from evaluation.run_v31 import _verify_inputs
from evaluation.train_v31 import _combine_probabilities


class V31RuntimeTests(unittest.TestCase):
    def test_trainer_imports_oof_result_schema_contract(self):
        self.assertEqual(
            train_v31_module.REPORT_V31_RESULT_SCHEMA_VERSION,
            REPORT_V31_RESULT_SCHEMA_VERSION,
        )

    def test_training_writes_candidate_oof_and_cv_outputs(self):
        import numpy as np

        criteria = list(SYMPTOM_DEFINITIONS)
        cases = []
        baseline = {}
        evidence = {}
        vectors = []
        labels = []
        groups = []
        feature_count = len(v3_feature_names())
        for case_index in range(9):
            report_id = f"R{case_index}"
            case_id = f"C{case_index}"
            text = f"Synthetischer Bericht {case_index}."
            cases.append(
                {
                    "report_id": report_id,
                    "case_id": case_id,
                    "diagnosis_group": "synthetic",
                    "slot": case_index,
                    "split": "development",
                    "stage": "v3_training",
                    "text": text,
                }
            )
            symptom_predictions = {}
            evidence_details = {}
            for criterion_index, criterion in enumerate(criteria):
                label = (case_index + criterion_index) % 3
                symptom_predictions[criterion] = 0
                evidence_details[criterion] = {
                    "summary": {
                        "evidence_total": int(label > 0),
                        "positive_signal_count": int(label > 0),
                        "has_any_severity_signal": bool(label == 2),
                        "specificity_high": int(label == 2),
                    }
                }
                labels.append(label)
                groups.append(case_id)
                vectors.append(
                    [
                        float(label)
                        + 0.01 * float((feature_index + case_index) % 7)
                        for feature_index in range(feature_count)
                    ]
                )
            baseline[report_id] = {
                "model": "synthetic-llm",
                "symptom_predictions": symptom_predictions,
                "competence_predictions": {},
                "criterion_details": {"competencies": {}},
            }
            evidence[report_id] = {
                "model": "synthetic-llm",
                "embedding_model": "synthetic-embedding",
                "embedding_source_dim": V3_EMBEDDING_DIM,
                "evidence_details": evidence_details,
            }

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cases_path = root / "cases.csv"
            baseline_path = root / "baseline.jsonl"
            evidence_path = root / "evidence.jsonl"
            for source in (cases_path, baseline_path, evidence_path):
                source.write_text("synthetic\n", encoding="utf-8")
            args = argparse.Namespace(
                cases=cases_path,
                baseline_results=baseline_path,
                baseline_run_id="baseline-run",
                evidence_results=evidence_path,
                evidence_run_id="evidence-run",
                candidate_output=root / "candidate.json",
                cv_output=root / "cv.json",
                oof_output=root / "oof.jsonl",
                outer_splits=3,
                inner_splits=3,
                seed=20260726,
                class_boundary_margin=0.12,
            )
            with (
                patch.object(
                    train_v31_module, "load_cases", return_value=cases
                ),
                patch.object(
                    train_v31_module,
                    "load_jsonl_results",
                    side_effect=[baseline, evidence],
                ),
                patch.object(train_v31_module, "_verify_complete"),
                patch.object(
                    train_v31_module,
                    "build_dataset",
                    return_value=(
                        vectors,
                        labels,
                        groups,
                        [{} for _ in labels],
                    ),
                ),
                patch.object(
                    train_v31_module,
                    "_base_configurations",
                    return_value=[
                        {
                            "feature_set": "structured_baseline",
                            "c": 0.1,
                            "class_weight": "balanced",
                        }
                    ],
                ),
                patch.object(
                    train_v31_module, "DIRECT_WEIGHT_GRID", (1.0,)
                ),
                patch.object(
                    train_v31_module, "CLASS_1_MULTIPLIER_GRID", (1.0,)
                ),
                patch.object(
                    train_v31_module, "CLASS_2_MULTIPLIER_GRID", (1.0,)
                ),
            ):
                report = train_v31_module.train(args)

            self.assertTrue(args.candidate_output.is_file())
            self.assertTrue(args.oof_output.is_file())
            self.assertTrue(args.cv_output.is_file())
            oof_rows = [
                json.loads(line)
                for line in args.oof_output.read_text(
                    encoding="utf-8"
                ).splitlines()
            ]
            self.assertEqual(len(oof_rows), len(cases))
            self.assertTrue(
                all(
                    row["schema_version"]
                    == REPORT_V31_RESULT_SCHEMA_VERSION
                    for row in oof_rows
                )
            )
            self.assertEqual(report["reports"], len(cases))
            self.assertEqual(report["case_ids"], len(cases))

    def artifact(self, status="candidate_after_nested_cv"):
        feature_set = "structured_baseline"
        count = len(v31_feature_indices(feature_set))

        def binary(intercept):
            return {
                "mean": [0.0] * count,
                "scale": [1.0] * count,
                "coefficients": [[0.0] * count],
                "intercepts": [intercept],
                "classes": [0, 1],
            }

        artifact = {
            "schema_version": REPORT_V31_ARTIFACT_SCHEMA_VERSION,
            "pipeline": REPORT_V31_PIPELINE,
            "artifact_status": status,
            "feature_set": feature_set,
            "feature_names": [
                v3_feature_names()[index]
                for index in v31_feature_indices(feature_set)
            ],
            "models": {
                "direct": {
                    "mean": [0.0] * count,
                    "scale": [1.0] * count,
                    "coefficients": [[0.0] * count for _ in range(3)],
                    "intercepts": [0.0, 2.0, 0.0],
                    "classes": [0, 1, 2],
                },
                "present": binary(math.log(0.8 / 0.2)),
                "severe_all": binary(math.log(0.2 / 0.8)),
            },
            "decision_rule": {
                "direct_weight": 1.0,
                "class_multipliers": [1.0, 1.0, 1.0],
            },
            "adjudication_gate": {
                "uncertainty_threshold": 0.30,
                "class_boundary_margin": 0.12,
            },
            "adjudication_policy": {
                "mode": (
                    "disabled"
                    if status == "frozen_after_training_and_oof_ablation"
                    else "pending_oof_ablation"
                )
            },
        }
        return artifact

    def test_feature_sets_are_stable_subsets(self):
        full_count = len(v3_feature_names())
        for name in FEATURE_SET_NAMES:
            indices = v31_feature_indices(name)
            self.assertEqual(indices, sorted(set(indices)))
            self.assertTrue(indices)
            self.assertTrue(all(0 <= index < full_count for index in indices))
        self.assertEqual(len(v31_feature_indices("all")), full_count)

    def test_direct_multiclass_model_can_preserve_class_one(self):
        prediction = predict_v31(
            self.artifact(), [0.0] * len(v3_feature_names())
        )
        self.assertEqual(prediction["rating"], 1)
        self.assertGreater(
            prediction["probabilities"]["1"],
            prediction["probabilities"]["0"],
        )
        self.assertAlmostEqual(
            sum(prediction["probabilities"].values()), 1.0
        )

    def test_frozen_artifact_requires_final_adjudication_policy(self):
        artifact = self.artifact("frozen_after_training_and_oof_ablation")
        validate_v31_artifact(artifact)
        artifact["adjudication_policy"]["mode"] = "pending_oof_ablation"
        with self.assertRaises(ValueError):
            validate_v31_artifact(artifact)

    def test_gate_marks_baseline_disagreement(self):
        prediction = predict_v31(
            self.artifact(), [0.0] * len(v3_feature_names())
        )
        gated, reasons = should_adjudicate_v31(
            0,
            prediction,
            {"summary": {"evidence_total": 1}},
            self.artifact(),
        )
        self.assertTrue(gated)
        self.assertIn("baseline_model_disagreement", reasons)

    def test_prompt_is_v31_label_free(self):
        criterion = next(iter(SYMPTOM_DEFINITIONS))
        messages = build_report_v31_adjudication_messages(
            "Sie benötigte wiederholt Hilfe.",
            [
                {
                    "criterion": criterion,
                    "baseline_candidate": 0,
                    "v31_oof_candidate": 1,
                    "v31_oof_probabilities": {
                        "0": 0.3,
                        "1": 0.6,
                        "2": 0.1,
                    },
                    "gate_reasons": ["baseline_model_disagreement"],
                }
            ],
        )
        payload = messages[1]["content"]
        self.assertIn("report-v3.1-adjudication-1", payload)
        self.assertNotIn("true_symptom", payload)
        self.assertNotIn("gold", payload.lower())

    def test_probability_blend_is_normalized(self):
        import numpy as np

        combined = _combine_probabilities(
            np.asarray([[0.6, 0.3, 0.1]]),
            np.asarray([0.7]),
            np.asarray([0.2]),
            0.5,
            1.5,
            1.2,
        )
        self.assertAlmostEqual(float(combined.sum()), 1.0)
        self.assertTrue((combined >= 0).all())


class V31AblationAndSafetyTests(unittest.TestCase):
    @staticmethod
    def metrics(
        macro=0.70,
        kappa=0.65,
        class_1_f1=0.50,
        precision_2=0.65,
        recall_2=0.65,
    ):
        return {
            "macro_f1": macro,
            "cohen_kappa": kappa,
            "per_class": {
                "0": {"f1": 0.9, "precision": 0.9, "recall": 0.9},
                "1": {
                    "f1": class_1_f1,
                    "precision": 0.5,
                    "recall": 0.5,
                },
                "2": {
                    "f1": 0.65,
                    "precision": precision_2,
                    "recall": recall_2,
                },
            },
        }

    def test_qwen_is_enabled_only_on_predeclared_improvement(self):
        without = self.metrics()
        with_qwen = self.metrics(
            macro=0.71,
            kappa=0.65,
            class_1_f1=0.50,
            precision_2=0.65,
            recall_2=0.65,
        )
        policy, checks, _ = choose_adjudication_policy(without, with_qwen)
        self.assertEqual(policy, "enabled")
        self.assertTrue(all(checks.values()))

    def test_qwen_is_disabled_when_class_one_degrades(self):
        without = self.metrics()
        with_qwen = self.metrics(
            macro=0.71,
            kappa=0.65,
            class_1_f1=0.47,
            precision_2=0.65,
            recall_2=0.65,
        )
        policy, checks, _ = choose_adjudication_policy(without, with_qwen)
        self.assertEqual(policy, "disabled")
        self.assertFalse(
            checks["class_1_f1_delta_not_below_minus_0_01"]
        )

    def test_freeze_checks_selected_stack_not_only_candidate(self):
        cv = {"baseline_v2_5_3_metrics": {"macro_f1": 0.50}}
        ablation = {
            "metrics": {
                "selected": self.metrics(
                    macro=0.61,
                    kappa=0.61,
                    precision_2=0.61,
                    recall_2=0.61,
                )
            },
            "uncertainty_concentration": {
                "selected": {"error_capture_rate": 0.75}
            },
        }
        checks = _selected_success_checks(cv, ablation)
        self.assertTrue(all(checks.values()))

    def test_formal_runner_rejects_opened_lockbox_a(self):
        text = "Testbericht."
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        case = {
            "report_id": "R1",
            "stage": "v3_lockbox_a",
            "split": "development",
            "text": text,
        }
        with self.assertRaisesRegex(ValueError, "Lockbox A"):
            _verify_inputs(
                [case],
                {"R1": {"text_sha256": digest}},
                {"R1": {"text_sha256": digest}},
                False,
            )

    def test_formal_runner_keeps_final_test_locked(self):
        text = "Testbericht."
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        case = {
            "report_id": "R1",
            "stage": "final_test",
            "split": "test",
            "text": text,
        }
        with self.assertRaisesRegex(ValueError, "final_test"):
            _verify_inputs(
                [case],
                {"R1": {"text_sha256": digest}},
                {"R1": {"text_sha256": digest}},
                False,
            )


if __name__ == "__main__":
    unittest.main()
