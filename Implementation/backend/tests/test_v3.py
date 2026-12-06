import json
import math
import unittest

from app.core.labels import SYMPTOM_DEFINITIONS
from app.ml.report_v3 import (
    REPORT_V3_ARTIFACT_SCHEMA_VERSION,
    REPORT_V3_PIPELINE,
    V3_EMBEDDING_DIM,
    build_report_v3_adjudication_messages,
    build_report_v3_evidence_messages,
    build_v3_embedding_text,
    build_v3_feature_vector,
    predict_v3_ordinal,
    project_embedding,
    should_adjudicate_v3,
    validate_report_v3_adjudication_response,
    validate_report_v3_evidence_response,
    v3_feature_names,
)
from app.ml.report_criteria import ReportCriteriaValidationError
from evaluation.calculate_metrics import is_report_pipeline
from evaluation.prepare_v3_splits import _allocate_lockbox_a_counts
from evaluation.repair_v3_neutral_markers import (
    count_misplaced_markers,
    verify_neutralized,
)


class V3EvidenceContractTests(unittest.TestCase):
    def evidence_response(self):
        return {
            "symptoms": [
                {
                    "criterion": criterion,
                    "evidence": (
                        [
                            {
                                "evidence_id": "E001",
                                "marker_type": "indirect",
                                "signal_types": [
                                    "frequency",
                                    "functional_impact",
                                ],
                                "criterion_specificity": "high",
                            }
                        ]
                        if criterion == "Unaufmerksamkeit"
                        else []
                    ),
                }
                for criterion in SYMPTOM_DEFINITIONS
            ]
        }

    def test_prompt_is_rating_free_and_contains_full_marker_contract(self):
        messages = build_report_v3_evidence_messages(
            "Sie unterbrach immer häufiger den Lernprozess."
        )
        payload = messages[1]["content"]
        self.assertIn("report-v3.0-evidence-1", payload)
        self.assertNotIn('"rating"', payload)
        self.assertIn("frequency", payload)
        self.assertIn("improvement_only", payload)
        for criterion in SYMPTOM_DEFINITIONS:
            self.assertIn(criterion, payload)

    def test_validator_resolves_exact_spans_and_derives_features(self):
        report = "Sie unterbrach immer häufiger den Lernprozess."
        result = validate_report_v3_evidence_response(
            self.evidence_response(), report, "raw"
        )
        detail = result.evidence_details["Unaufmerksamkeit"]
        self.assertEqual(detail["evidence_ids"], ["E001"])
        self.assertEqual(detail["evidence"], [report])
        self.assertEqual(detail["summary"]["signal_frequency"], 1)
        self.assertEqual(detail["summary"]["signal_functional_impact"], 1)
        self.assertTrue(detail["summary"]["has_any_severity_signal"])

    def test_validator_rejects_unknown_evidence_id(self):
        response = self.evidence_response()
        response["symptoms"][1]["evidence"][0]["evidence_id"] = "E999"
        with self.assertRaises(ReportCriteriaValidationError):
            validate_report_v3_evidence_response(
                response,
                "Sie unterbrach immer häufiger den Lernprozess.",
                "raw",
            )

    def test_validator_normalizes_negation_misplaced_as_marker_type(self):
        response = self.evidence_response()
        symptom = next(
            item
            for item in response["symptoms"]
            if item["criterion"] == "Unaufmerksamkeit"
        )
        item = symptom["evidence"][0]
        item["marker_type"] = "negation"
        item["signal_types"] = []
        result = validate_report_v3_evidence_response(
            response,
            "Sie unterbrach immer häufiger den Lernprozess.",
            "raw",
        )
        span = result.evidence_details["Unaufmerksamkeit"]["evidence_spans"][0]
        summary = result.evidence_details["Unaufmerksamkeit"]["summary"]
        self.assertIsNone(span["marker_type"])
        self.assertEqual(span["signal_types"], ["negation"])
        self.assertEqual(summary["signal_negation"], 1)
        self.assertEqual(summary["positive_signal_count"], 0)
        self.assertEqual(summary["marker_direct"], 0)
        self.assertEqual(summary["marker_indirect"], 0)
        self.assertEqual(summary["marker_euphemistic"], 0)
        embedding_payload = json.loads(
            build_v3_embedding_text(
                "Unaufmerksamkeit",
                result.evidence_details["Unaufmerksamkeit"],
            )
        )
        self.assertNotIn(
            "marker_type",
            embedding_payload["extracted_evidence"][0],
        )

    def test_validator_still_rejects_unknown_marker_type(self):
        response = self.evidence_response()
        symptom = next(
            item
            for item in response["symptoms"]
            if item["criterion"] == "Unaufmerksamkeit"
        )
        symptom["evidence"][0]["marker_type"] = "unknown"
        with self.assertRaises(ReportCriteriaValidationError):
            validate_report_v3_evidence_response(
                response,
                "Sie unterbrach immer häufiger den Lernprozess.",
                "raw",
            )

    def test_repair_helpers_detect_and_accept_only_neutral_signal_markers(self):
        response = self.evidence_response()
        symptom = next(
            item
            for item in response["symptoms"]
            if item["criterion"] == "Unaufmerksamkeit"
        )
        symptom["evidence"][0]["marker_type"] = "negation"
        self.assertEqual(count_misplaced_markers(response), 1)
        result = validate_report_v3_evidence_response(
            response,
            "Sie unterbrach immer häufiger den Lernprozess.",
            "raw",
        )
        verify_neutralized(result.evidence_details)

    def test_repair_helper_rejects_unexplained_neutral_marker(self):
        detail = {
            "Unaufmerksamkeit": {
                "evidence_spans": [
                    {
                        "marker_type": None,
                        "signal_types": [],
                    }
                ]
            }
        }
        with self.assertRaises(ValueError):
            verify_neutralized(detail)


class V3OrdinalContractTests(unittest.TestCase):
    def artifact(self):
        names = v3_feature_names()
        count = len(names)
        return {
            "schema_version": REPORT_V3_ARTIFACT_SCHEMA_VERSION,
            "pipeline": REPORT_V3_PIPELINE,
            "feature_names": names,
            "decision_models": {
                "present": {
                    "mean": [0.0] * count,
                    "scale": [1.0] * count,
                    "coefficients": [0.0] * count,
                    "intercept": math.log(0.8 / 0.2),
                    "calibration": {"coefficient": 1.0, "intercept": 0.0},
                },
                "severe": {
                    "mean": [0.0] * count,
                    "scale": [1.0] * count,
                    "coefficients": [0.0] * count,
                    "intercept": math.log(0.2 / 0.8),
                    "calibration": {"coefficient": 1.0, "intercept": 0.0},
                },
            },
            "thresholds": {"present": 0.5, "severe": 0.5},
            "adjudication_gate": {"threshold_margin": 0.08},
        }

    def evidence_detail(self):
        return {
            "evidence_ids": ["E001"],
            "evidence": ["Test."],
            "evidence_spans": [],
            "summary": {
                "evidence_total": 1,
                "independent_evidence_count": 1,
                "marker_direct": 1,
                "marker_indirect": 0,
                "marker_euphemistic": 0,
                "specificity_high": 1,
                "specificity_medium": 0,
                "specificity_low": 0,
                "signal_frequency": 0,
                "signal_persistence": 0,
                "signal_support_needed": 0,
                "signal_functional_impact": 0,
                "signal_negation": 0,
                "signal_improvement_only": 0,
                "positive_signal_count": 1,
                "severity_signal_count": 0,
                "weak_or_negated_count": 0,
                "has_multiple_independent": False,
                "has_any_severity_signal": False,
            },
        }

    def test_projection_is_deterministic_small_and_normalized(self):
        first = project_embedding([float(index) for index in range(128)])
        second = project_embedding([float(index) for index in range(128)])
        self.assertEqual(first, second)
        self.assertEqual(len(first), V3_EMBEDDING_DIM)
        self.assertAlmostEqual(
            math.sqrt(sum(value * value for value in first)), 1.0, places=8
        )

    def test_feature_vector_has_no_metadata_and_matches_artifact(self):
        vector = build_v3_feature_vector(
            "Unaufmerksamkeit",
            1,
            self.evidence_detail(),
            [0.0] * V3_EMBEDDING_DIM,
        )
        names = v3_feature_names()
        self.assertEqual(len(vector), len(names))
        self.assertFalse(any("diagnosis" in name or "case_id" in name for name in names))

    def test_two_ordinal_probabilities_produce_class_one(self):
        vector = build_v3_feature_vector(
            "Unaufmerksamkeit",
            1,
            self.evidence_detail(),
            [0.0] * V3_EMBEDDING_DIM,
        )
        prediction = predict_v3_ordinal(self.artifact(), vector)
        self.assertEqual(prediction["rating"], 1)
        self.assertAlmostEqual(prediction["p_present"], 0.8)
        self.assertAlmostEqual(prediction["p_severe_given_present"], 0.2)
        gated, reasons = should_adjudicate_v3(
            1, prediction, self.evidence_detail(), self.artifact()
        )
        self.assertFalse(gated)
        self.assertEqual(reasons, [])

    def test_disagreement_triggers_selective_adjudication(self):
        vector = build_v3_feature_vector(
            "Unaufmerksamkeit",
            0,
            self.evidence_detail(),
            [0.0] * V3_EMBEDDING_DIM,
        )
        prediction = predict_v3_ordinal(self.artifact(), vector)
        gated, reasons = should_adjudicate_v3(
            0, prediction, self.evidence_detail(), self.artifact()
        )
        self.assertTrue(gated)
        self.assertIn("baseline_ordinal_disagreement", reasons)


class V3AdjudicationTests(unittest.TestCase):
    def test_adjudicator_uses_two_boolean_decisions_and_exact_ids(self):
        report = "Sie benötigte wiederholt Hilfe."
        conflicts = [
            {
                "criterion": "Planlose Aufgabenorganisation",
                "baseline_candidate": 1,
                "ordinal_candidate": 2,
                "ordinal_probabilities": {"0": 0.1, "1": 0.2, "2": 0.7},
                "gate_reasons": ["class_2_conflict"],
                "extracted_evidence": {"evidence_ids": ["E001"]},
            }
        ]
        messages = build_report_v3_adjudication_messages(report, conflicts)
        self.assertIn("symptom_present", messages[1]["content"])
        response = {
            "decisions": [
                {
                    "criterion": "Planlose Aufgabenorganisation",
                    "symptom_present": True,
                    "clearly_pronounced": True,
                    "evidence_ids": ["E001"],
                }
            ]
        }
        result = validate_report_v3_adjudication_response(
            response, report, ["Planlose Aufgabenorganisation"]
        )
        self.assertEqual(result["Planlose Aufgabenorganisation"]["rating"], 2)
        self.assertEqual(
            result["Planlose Aufgabenorganisation"]["evidence"], [report]
        )

    def test_pronounced_without_present_is_rejected(self):
        response = {
            "decisions": [
                {
                    "criterion": "Unaufmerksamkeit",
                    "symptom_present": False,
                    "clearly_pronounced": True,
                    "evidence_ids": [],
                }
            ]
        }
        with self.assertRaises(ReportCriteriaValidationError):
            validate_report_v3_adjudication_response(
                response, "Testbericht.", ["Unaufmerksamkeit"]
            )


class V3SplitAndMetricsTests(unittest.TestCase):
    def test_stratified_allocation_reaches_exact_global_half(self):
        groups = {
            "A": ["A1", "A2", "A3"],
            "B": ["B1", "B2", "B3"],
            "C": ["C1", "C2", "C3", "C4"],
        }
        counts = _allocate_lockbox_a_counts(groups, 5, "seed")
        self.assertEqual(sum(counts.values()), 5)
        self.assertTrue(all(abs(counts[key] - len(groups[key]) / 2) <= 0.5 for key in groups))

    def test_metrics_recognize_v3_as_evidence_bound_report_pipeline(self):
        self.assertTrue(is_report_pipeline("report-v3.0"))


if __name__ == "__main__":
    unittest.main()
