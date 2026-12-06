import json
import unittest
from uuid import uuid4

from app.core.labels import COMPETENCE_DEFINITIONS, SYMPTOM_DEFINITIONS
from app.core.max_pool_scoring import aggregate_criterion_ratings, calculate_study_score_mvp
from app.ml.report_criteria import (
    COMPETENCE_V23_GUIDANCE,
    COMPETENCE_V24_GUIDANCE,
    COMPETENCE_V25_GUIDANCE,
    COMPETENCE_V251_GUIDANCE,
    COMPETENCE_V252_GUIDANCE,
    REPORT_V22_PROMPT_VERSION,
    REPORT_V23_PROMPT_VERSION,
    REPORT_V24_PROMPT_VERSION,
    REPORT_V25_PROMPT_VERSION,
    REPORT_V251_PROMPT_VERSION,
    REPORT_V252_PROMPT_VERSION,
    REPORT_V253_PROMPT_VERSION,
    REPORT_V2_PROMPT_VERSION,
    SYMPTOM_V251_GUIDANCE,
    ReportCriteriaValidationError,
    build_evidence_catalog,
    build_report_messages,
    build_report_v22_messages,
    build_report_v23_messages,
    build_report_v24_messages,
    build_report_v25_evidence_messages,
    build_report_v25_rating_messages,
    build_report_v251_messages,
    build_report_v252_messages,
    build_report_v253_messages,
    validate_report_response,
    validate_report_v22_response,
    validate_report_v23_response,
    validate_report_v24_response,
    validate_report_v25_response,
    validate_report_v25_selection,
    validate_report_v251_response,
    validate_report_v252_response,
    validate_report_v253_response,
)
from app.schemas.report import AnalysisCategory, Annotation, ValenceType
from evaluation.calculate_metrics import (
    confidence_diagnostic_rows,
    criterion_error_rows,
    join_predictions,
    metric_bundle,
    transition_rows,
)
from evaluation.run_qwen import PIPELINES
from evaluation.analyze_v25_failures import (
    apply_threshold,
    classify_origin,
    comparison_state,
    load_thresholds,
    metric_bundle as diagnostic_metric_bundle,
)


def annotation(kind: ValenceType, labels: str, severity: int) -> Annotation:
    category = (
        AnalysisCategory.SYMPTOM
        if kind == ValenceType.SYMPTOM
        else AnalysisCategory.COMPETENCE
    )
    return Annotation(
        id=uuid4(),
        start_offset=0,
        end_offset=5,
        text_segment="Test.",
        category=category,
        subcategory=labels,
        type=kind,
        severity=severity,
        confidence=0.9,
    )


class MultiLabelAggregationTests(unittest.TestCase):
    def test_every_pipe_separated_label_is_aggregated(self):
        annotations = [
            annotation(
                ValenceType.SYMPTOM,
                "Unaufmerksamkeit (0.95) | Ablenkung (0.75)",
                2,
            ),
            annotation(
                ValenceType.COMPETENCE,
                "Aufmerksamkeit (0.80) | Fokussiertes Arbeiten (0.70)",
                1,
            ),
        ]
        symptoms, competences = aggregate_criterion_ratings(annotations)
        self.assertEqual(symptoms["Unaufmerksamkeit"], 2)
        self.assertEqual(symptoms["Ablenkung"], 2)
        self.assertEqual(competences["Aufmerksamkeit"], 1)
        self.assertEqual(competences["Fokussiertes Arbeiten"], 1)
        self.assertEqual(calculate_study_score_mvp(annotations), (4.0, 2.0))


class V25FailureAnalysisTests(unittest.TestCase):
    def test_failure_origin_distinguishes_both_model_stages(self):
        self.assertEqual(
            classify_origin(
                scale="symptom",
                y_true=2,
                v25_prediction=0,
                selected_ids=set(),
                v24_evidence_ids={"E002"},
            ),
            "evidence_selection_empty",
        )
        self.assertEqual(
            classify_origin(
                scale="symptom",
                y_true=2,
                v25_prediction=0,
                selected_ids={"E003"},
                v24_evidence_ids={"E002"},
            ),
            "evidence_selection_dropped_v24_evidence",
        )
        self.assertEqual(
            classify_origin(
                scale="symptom",
                y_true=2,
                v25_prediction=0,
                selected_ids={"E002"},
                v24_evidence_ids={"E002"},
            ),
            "rating_rejected_selected_evidence",
        )
        self.assertEqual(
            classify_origin(
                scale="symptom",
                y_true=2,
                v25_prediction=1,
                selected_ids={"E002"},
                v24_evidence_ids={"E002"},
            ),
            "severity_underestimate_2_to_1",
        )

    def test_threshold_and_comparison_state(self):
        self.assertEqual(apply_threshold(2, 0.59, 0.6), 0)
        self.assertEqual(apply_threshold(2, 0.6, 0.6), 2)
        self.assertEqual(comparison_state(2, 0, 1), "improved")
        self.assertEqual(comparison_state(2, 2, 1), "regressed")

    def test_legacy_fixed_threshold_config_is_supported(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            path = Path(directory) / "thresholds.json"
            path.write_text(
                '{"symptom_min_confidence": 0.6, '
                '"competence_min_confidence": 0.8}',
                encoding="utf-8",
            )
            thresholds = load_thresholds(path)
        self.assertEqual(thresholds["symptom"], 0.6)
        self.assertEqual(thresholds["competence"], 0.8)

    def test_diagnostic_metrics_match_known_confusion_matrix(self):
        rows = [
            {"y_true": 0, "prediction": 0},
            {"y_true": 1, "prediction": 1},
            {"y_true": 2, "prediction": 1},
        ]
        metrics = diagnostic_metric_bundle(
            rows, "prediction", (0, 1, 2)
        )
        self.assertAlmostEqual(metrics["accuracy"], 2 / 3)
        self.assertAlmostEqual(metrics["balanced_accuracy"], 2 / 3)
        self.assertEqual(metrics["class_2_recall"], 0.0)


class ReportLevelPipelineTests(unittest.TestCase):
    def response(self):
        symptoms = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.8,
                "evidence": [],
            }
            for criterion in SYMPTOM_DEFINITIONS
        ]
        symptoms[1].update(
            {
                "rating": 2,
                "confidence": 0.95,
                "evidence": ["ließ sich häufig ablenken"],
            }
        )
        competencies = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.8,
                "evidence": [],
            }
            for criterion in COMPETENCE_DEFINITIONS
        ]
        competencies[0].update(
            {
                "rating": 1,
                "confidence": 0.9,
                "evidence": ["arbeitete sehr sorgfältig"],
            }
        )
        return {"symptoms": symptoms, "competencies": competencies}

    def test_complete_response_with_exact_evidence_is_accepted(self):
        report = "Im Unterricht ließ sich häufig ablenken. Sie arbeitete sehr sorgfältig."
        result = validate_report_response(self.response(), report, "raw-json")
        self.assertEqual(result.symptom_predictions["Unaufmerksamkeit"], 2)
        self.assertEqual(result.competence_predictions["Sorgfältiges Arbeiten"], 1)
        self.assertEqual(len(result.symptom_predictions), 11)
        self.assertEqual(len(result.competence_predictions), 11)

    def test_non_verbatim_evidence_is_rejected(self):
        response = self.response()
        response["symptoms"][1]["evidence"] = ["war immer völlig unkonzentriert"]
        with self.assertRaises(ReportCriteriaValidationError):
            validate_report_response(
                response,
                "Im Unterricht ließ sich häufig ablenken. Sie arbeitete sehr sorgfältig.",
                "raw-json",
            )

    def test_missing_criterion_is_rejected(self):
        response = self.response()
        response["competencies"].pop()
        with self.assertRaises(ReportCriteriaValidationError):
            validate_report_response(
                response,
                "Im Unterricht ließ sich häufig ablenken. Sie arbeitete sehr sorgfältig.",
                "raw-json",
            )

    def test_prompt_contains_full_report_and_every_definition(self):
        report = "Das ist der vollständige Zeugnistext."
        messages = build_report_messages(report)
        self.assertIn(report, messages[1]["content"])
        self.assertEqual(REPORT_V2_PROMPT_VERSION, "report-v2.1")
        self.assertIn("/no_think", messages[0]["content"])
        for criterion in (*SYMPTOM_DEFINITIONS, *COMPETENCE_DEFINITIONS):
            self.assertIn(criterion, messages[1]["content"])

    def test_separate_confidence_thresholds_are_applied(self):
        report_id = "R1"
        result = {
            "run_id": "v2",
            "pipeline": "report-v2",
            "model": "test",
            "symptom_predictions": {criterion: 0 for criterion in SYMPTOM_DEFINITIONS},
            "competence_predictions": {
                criterion: 0 for criterion in COMPETENCE_DEFINITIONS
            },
            "criterion_details": {
                "symptoms": {
                    criterion: {"confidence": 0.9}
                    for criterion in SYMPTOM_DEFINITIONS
                },
                "competencies": {
                    criterion: {"confidence": 0.9}
                    for criterion in COMPETENCE_DEFINITIONS
                },
            },
        }
        result["symptom_predictions"]["Unaufmerksamkeit"] = 2
        result["criterion_details"]["symptoms"]["Unaufmerksamkeit"][
            "confidence"
        ] = 0.4
        result["competence_predictions"]["Aufmerksamkeit"] = 1
        result["criterion_details"]["competencies"]["Aufmerksamkeit"][
            "confidence"
        ] = 0.7
        gold = [
            {
                "report_id": report_id,
                "case_id": "C1",
                "split": "development",
                "stage": "technical_10",
                "scale": "symptom",
                "criterion": "Unaufmerksamkeit",
                "y_true": 2,
            },
            {
                "report_id": report_id,
                "case_id": "C1",
                "split": "development",
                "stage": "technical_10",
                "scale": "competence",
                "criterion": "Aufmerksamkeit",
                "y_true": 1,
            },
        ]
        rows, _ = join_predictions(
            gold,
            {report_id: result},
            "development",
            "technical_10",
            {"symptom": 0.5, "competence": 0.6},
        )
        self.assertEqual(rows[0]["y_pred"], 0)
        self.assertEqual(rows[1]["y_pred"], 1)

        criterion_rows, _ = join_predictions(
            gold,
            {report_id: result},
            "development",
            "technical_10",
            {
                "symptom": 0.0,
                "competence": 0.0,
                "criteria": {
                    "symptom": {"Unaufmerksamkeit": 0.5},
                    "competence": {"Aufmerksamkeit": 0.8},
                },
            },
        )
        self.assertEqual(criterion_rows[0]["y_pred"], 0)
        self.assertEqual(criterion_rows[1]["y_pred"], 0)
        self.assertEqual(criterion_rows[1]["confidence_threshold"], 0.8)


class ReportV22EvidenceTests(unittest.TestCase):
    def response(self):
        symptoms = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.8,
                "evidence_ids": [],
            }
            for criterion in SYMPTOM_DEFINITIONS
        ]
        symptoms[1].update(
            {"rating": 2, "confidence": 0.95, "evidence_ids": ["E001"]}
        )
        competencies = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.8,
                "evidence_ids": [],
            }
            for criterion in COMPETENCE_DEFINITIONS
        ]
        competencies[0].update(
            {"rating": 1, "confidence": 0.9, "evidence_ids": ["E002"]}
        )
        return {"symptoms": symptoms, "competencies": competencies}

    def test_catalog_uses_exact_source_substrings_and_offsets(self):
        report = "  Ließ sich häufig ablenken.\nArbeitete sehr sorgfältig.  "
        catalog = build_evidence_catalog(report)
        self.assertEqual([segment.evidence_id for segment in catalog], ["E001", "E002"])
        for segment in catalog:
            self.assertEqual(
                report[segment.start_offset : segment.end_offset], segment.text
            )

    def test_ids_are_resolved_to_exact_quotes_by_code(self):
        report = "Ließ sich häufig ablenken. Arbeitete sehr sorgfältig."
        result = validate_report_v22_response(self.response(), report, "raw-json")
        symptom = result.criterion_details["symptoms"]["Unaufmerksamkeit"]
        competence = result.criterion_details["competencies"][
            "Sorgfältiges Arbeiten"
        ]
        self.assertEqual(result.prompt_version, REPORT_V22_PROMPT_VERSION)
        self.assertEqual(symptom["evidence"], ["Ließ sich häufig ablenken."])
        self.assertEqual(competence["evidence"], ["Arbeitete sehr sorgfältig."])
        self.assertEqual(symptom["evidence_spans"][0]["start_offset"], 0)

    def test_unknown_evidence_id_is_rejected(self):
        response = self.response()
        response["symptoms"][1]["evidence_ids"] = ["E999"]
        with self.assertRaises(ReportCriteriaValidationError):
            validate_report_v22_response(
                response,
                "Ließ sich häufig ablenken. Arbeitete sehr sorgfältig.",
                "raw-json",
            )

    def test_v22_prompt_contains_full_ordered_catalog(self):
        report = "Erster Satz. Zweiter Satz."
        messages = build_report_v22_messages(report)
        self.assertIn("/no_think", messages[0]["content"])
        self.assertIn(REPORT_V22_PROMPT_VERSION, messages[1]["content"])
        self.assertIn("E001", messages[1]["content"])
        self.assertIn("Erster Satz.", messages[1]["content"])
        self.assertIn("E002", messages[1]["content"])
        self.assertIn("Zweiter Satz.", messages[1]["content"])


class ReportV23PromptTests(unittest.TestCase):
    def response(self):
        symptoms = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.8,
                "evidence_ids": [],
            }
            for criterion in SYMPTOM_DEFINITIONS
        ]
        competencies = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.8,
                "evidence_ids": [],
            }
            for criterion in COMPETENCE_DEFINITIONS
        ]
        competencies[5].update(
            {"rating": 1, "confidence": 0.9, "evidence_ids": ["E001"]}
        )
        return {"symptoms": symptoms, "competencies": competencies}

    def test_guidance_covers_every_existing_competence_name(self):
        self.assertEqual(
            list(COMPETENCE_V23_GUIDANCE), list(COMPETENCE_DEFINITIONS)
        )
        for guidance in COMPETENCE_V23_GUIDANCE.values():
            self.assertIn("zebra_kriterium", guidance)
            self.assertIn("positiver_beleg", guidance)
            self.assertIn("nicht_ausreichend", guidance)

    def test_prompt_retains_v22_evidence_ids_and_symptom_definitions(self):
        messages = build_report_v23_messages("Ein vollständiger Bericht.")
        payload = messages[1]["content"]
        self.assertIn(REPORT_V23_PROMPT_VERSION, payload)
        self.assertIn("E001", payload)
        self.assertIn("Ein vollständiger Bericht.", payload)
        for criterion, definition in SYMPTOM_DEFINITIONS.items():
            self.assertIn(criterion, payload)
            self.assertIn(definition, payload)

    def test_prompt_contains_zebra_boundaries_for_known_false_positives(self):
        payload = build_report_v23_messages("Testbericht.")[1]["content"]
        self.assertIn("F) Anstrengungsbereitschaft", payload)
        self.assertIn("Freude an einzelnen Fächern", payload)
        self.assertIn("C) Aktives Zuhören", payload)
        self.assertIn("sprachliche Verständigung", payload)
        self.assertIn("K) Altersangemessene Impulskontrolle", payload)
        self.assertIn("Wortgewandtheit", payload)
        self.assertIn("B) Ausdauer in der Konzentration", payload)

    def test_v23_validation_keeps_exact_evidence_resolution(self):
        report = (
            "Auch bei schwierigen Aufgaben arbeitet sie ausdauernd und "
            "zielgerichtet weiter."
        )
        result = validate_report_v23_response(self.response(), report, "raw-json")
        detail = result.criterion_details["competencies"]["Arbeitet gerne"]
        self.assertEqual(result.prompt_version, REPORT_V23_PROMPT_VERSION)
        self.assertEqual(detail["evidence_ids"], ["E001"])
        self.assertEqual(detail["evidence"], [report])


class ReportV24PromptTests(unittest.TestCase):
    broadened = {
        "Arbeitet gerne",
        "Vollständige Aufgabenbearbeitung",
        "Aufmerksamkeit",
        "Gute Aufgabenorganisation",
        "Altersangemessenes verbales Verhalten",
    }

    def response(self):
        symptoms = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.8,
                "evidence_ids": [],
            }
            for criterion in SYMPTOM_DEFINITIONS
        ]
        competencies = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.8,
                "evidence_ids": [],
            }
            for criterion in COMPETENCE_DEFINITIONS
        ]
        competencies[1].update(
            {"rating": 1, "confidence": 0.9, "evidence_ids": ["E001"]}
        )
        return {"symptoms": symptoms, "competencies": competencies}

    def test_only_five_false_negative_criteria_are_broadened(self):
        self.assertEqual(
            list(COMPETENCE_V24_GUIDANCE), list(COMPETENCE_DEFINITIONS)
        )
        for criterion in COMPETENCE_DEFINITIONS:
            if criterion in self.broadened:
                self.assertIn(
                    "akzeptierte_beispiele", COMPETENCE_V24_GUIDANCE[criterion]
                )
                self.assertNotEqual(
                    COMPETENCE_V24_GUIDANCE[criterion],
                    COMPETENCE_V23_GUIDANCE[criterion],
                )
            else:
                self.assertEqual(
                    COMPETENCE_V24_GUIDANCE[criterion],
                    COMPETENCE_V23_GUIDANCE[criterion],
                )

    def test_prompt_contains_targeted_positive_examples_and_boundaries(self):
        payload = build_report_v24_messages("Testbericht.")[1]["content"]
        self.assertIn(REPORT_V24_PROMPT_VERSION, payload)
        self.assertIn("lernt sehr gern", payload)
        self.assertIn("langsam, jedoch ausdauernd", payload)
        self.assertIn("organisiert ihren Schulalltag", payload)
        self.assertIn("präzise durchdacht", payload)
        self.assertIn("ausdrücklich unvollständige", payload)
        self.assertIn("Wortgewandtheit", payload)

    def test_symptom_definitions_and_evidence_catalog_match_v23(self):
        report = "Erster Satz. Zweiter Satz."
        v23 = build_report_v23_messages(report)[1]["content"]
        v24 = build_report_v24_messages(report)[1]["content"]
        for criterion, definition in SYMPTOM_DEFINITIONS.items():
            self.assertIn(criterion, v24)
            self.assertIn(definition, v24)
        self.assertIn("E001", v23)
        self.assertIn("E001", v24)
        self.assertIn("E002", v23)
        self.assertIn("E002", v24)

    def test_v24_validation_keeps_exact_evidence_resolution(self):
        report = "Sie verfolgt den Unterricht aufmerksam."
        result = validate_report_v24_response(self.response(), report, "raw-json")
        detail = result.criterion_details["competencies"]["Aufmerksamkeit"]
        self.assertEqual(result.prompt_version, REPORT_V24_PROMPT_VERSION)
        self.assertEqual(detail["evidence_ids"], ["E001"])
        self.assertEqual(detail["evidence"], [report])


class ReportV25PromptTests(unittest.TestCase):
    def selection_response(self):
        return {
            "symptoms": [
                {
                    "criterion": criterion,
                    "candidate_evidence_ids": (
                        ["E001"] if criterion == "Nicht zuhören" else []
                    ),
                }
                for criterion in SYMPTOM_DEFINITIONS
            ],
            "competencies": [
                {
                    "criterion": criterion,
                    "candidate_evidence_ids": (
                        ["E001"] if criterion == "Arbeitet gerne" else []
                    ),
                }
                for criterion in COMPETENCE_DEFINITIONS
            ],
        }

    def rating_response(self, evidence_id="E001"):
        return {
            "symptoms": [
                {
                    "criterion": criterion,
                    "rating": 1 if criterion == "Nicht zuhören" else 0,
                    "confidence": 0.9,
                    "evidence_ids": (
                        [evidence_id] if criterion == "Nicht zuhören" else []
                    ),
                }
                for criterion in SYMPTOM_DEFINITIONS
            ],
            "competencies": [
                {
                    "criterion": criterion,
                    "rating": 1 if criterion == "Arbeitet gerne" else 0,
                    "confidence": 0.9,
                    "evidence_ids": (
                        [evidence_id] if criterion == "Arbeitet gerne" else []
                    ),
                }
                for criterion in COMPETENCE_DEFINITIONS
            ],
        }

    def test_v25_has_two_distinct_evidence_and_rating_prompts(self):
        report = (
            "Arbeitsanweisungen müssen häufig wiederholt werden. "
            "Sie malt besonders gern."
        )
        evidence_payload = build_report_v25_evidence_messages(report)[1]["content"]
        self.assertIn(f"{REPORT_V25_PROMPT_VERSION}-evidence", evidence_payload)
        self.assertIn("candidate_evidence_ids", evidence_payload)
        self.assertIn("Vergisst häufig die Hausaufgaben", evidence_payload)
        self.assertIn("Beteiligt sich rege", evidence_payload)

        selection = validate_report_v25_selection(
            self.selection_response(),
            report,
        )
        rating_payload = build_report_v25_rating_messages(
            report,
            selection,
        )[1]["content"]
        self.assertIn(REPORT_V25_PROMPT_VERSION, rating_payload)
        self.assertIn("Arbeitsanweisungen müssen häufig wiederholt werden.", rating_payload)
        self.assertNotIn("Sie malt besonders gern.", rating_payload)

    def test_v25_narrows_only_pilot_justified_competence(self):
        self.assertEqual(
            list(COMPETENCE_V25_GUIDANCE),
            list(COMPETENCE_DEFINITIONS),
        )
        self.assertNotEqual(
            COMPETENCE_V25_GUIDANCE["Arbeitet gerne"],
            COMPETENCE_V24_GUIDANCE["Arbeitet gerne"],
        )
        for criterion in COMPETENCE_DEFINITIONS:
            if criterion != "Arbeitet gerne":
                self.assertEqual(
                    COMPETENCE_V25_GUIDANCE[criterion],
                    COMPETENCE_V24_GUIDANCE[criterion],
                )

    def test_v25_validation_rejects_evidence_not_selected_for_criterion(self):
        report = (
            "Arbeitsanweisungen müssen häufig wiederholt werden. "
            "Sie arbeitet gern."
        )
        selection = validate_report_v25_selection(
            self.selection_response(),
            report,
        )
        with self.assertRaises(ReportCriteriaValidationError):
            validate_report_v25_response(
                self.rating_response("E002"),
                report,
                "ratings",
                selection,
                "selection",
            )

    def test_v25_validation_persists_both_stages(self):
        report = "Arbeitsanweisungen müssen häufig wiederholt werden."
        selection = validate_report_v25_selection(
            self.selection_response(),
            report,
        )
        result = validate_report_v25_response(
            self.rating_response(),
            report,
            "ratings",
            selection,
            "selection",
        )
        self.assertEqual(result.prompt_version, REPORT_V25_PROMPT_VERSION)
        self.assertEqual(result.raw_evidence_response, "selection")
        self.assertEqual(
            result.criterion_details["symptoms"]["Nicht zuhören"]["evidence"],
            [report],
        )


class ReportV251VariantDTests(unittest.TestCase):
    def response(self):
        symptoms = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.9,
                "evidence_ids": [],
            }
            for criterion in SYMPTOM_DEFINITIONS
        ]
        symptoms[2].update(
            {
                "rating": 2,
                "confidence": 0.9,
                "evidence_ids": ["E001", "E002"],
            }
        )
        competencies = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.9,
                "evidence_ids": [],
            }
            for criterion in COMPETENCE_DEFINITIONS
        ]
        competencies[5].update(
            {
                "rating": 1,
                "confidence": 0.9,
                "evidence_ids": ["E003"],
            }
        )
        return {"symptoms": symptoms, "competencies": competencies}

    def test_marker_guidance_covers_all_criteria_in_stable_order(self):
        self.assertEqual(
            list(SYMPTOM_V251_GUIDANCE),
            list(SYMPTOM_DEFINITIONS),
        )
        self.assertEqual(
            list(COMPETENCE_V251_GUIDANCE),
            list(COMPETENCE_DEFINITIONS),
        )
        for guidance in SYMPTOM_V251_GUIDANCE.values():
            self.assertIn("direkte_und_indirekte_marker", guidance)
            self.assertIn("abgrenzung", guidance)
        for guidance in COMPETENCE_V251_GUIDANCE.values():
            self.assertIn("positiver_beleg", guidance)
            self.assertIn("nicht_ausreichend", guidance)

    def test_variant_d_prompt_keeps_complete_report_and_official_markers(self):
        report = (
            "Sie wirkte häufig verträumt. Hinweise mussten wiederholt werden. "
            "Sie zeigte Interesse an allen schulischen Aufgaben und arbeitete rege mit."
        )
        payload = build_report_v251_messages(report)[1]["content"]
        self.assertIn(REPORT_V251_PROMPT_VERSION, payload)
        self.assertIn("E001", payload)
        self.assertIn("E002", payload)
        self.assertIn("E003", payload)
        self.assertIn("gedanklich abwesend oder verträumt", payload)
        self.assertIn("Materialien wiederholt nicht mitbringen", payload)
        self.assertIn("viel Hilfe zum Strukturieren", payload)
        self.assertIn(
            "Interesse an schulischen Aufgaben, fleißiges und reges Mitarbeiten",
            payload,
        )
        self.assertIn("Mehrere schwächere, aber konsistente Belege", payload)
        self.assertIn("Ein einzelnes Verstärkungswort ist nicht erforderlich", payload)
        self.assertNotIn("candidate_evidence_ids", payload)

    def test_variant_d_validation_resolves_all_cumulative_evidence(self):
        report = (
            "Sie wirkte häufig verträumt. Hinweise mussten wiederholt werden. "
            "Sie arbeitete fleißig und rege mit."
        )
        result = validate_report_v251_response(
            self.response(),
            report,
            "raw-ratings",
        )
        detail = result.criterion_details["symptoms"]["Nicht zuhören"]
        self.assertEqual(result.prompt_version, REPORT_V251_PROMPT_VERSION)
        self.assertEqual(detail["evidence_ids"], ["E001", "E002"])
        self.assertEqual(
            detail["evidence"],
            [
                "Sie wirkte häufig verträumt.",
                "Hinweise mussten wiederholt werden.",
            ],
        )
        self.assertIsNone(result.selection_details)
        self.assertIsNone(result.raw_evidence_response)

    def test_runner_exposes_variant_d_without_removing_old_pipelines(self):
        self.assertIn("report-v2.5", PIPELINES)
        self.assertIn("report-v2.5.1", PIPELINES)
        self.assertIn("report-v2.5.2", PIPELINES)
        self.assertIn("report-v2.5.3", PIPELINES)
        self.assertEqual(len(PIPELINES), 9)


class ReportV252CompetencePrecisionTests(unittest.TestCase):
    def response(self):
        symptoms = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.9,
                "evidence_ids": [],
            }
            for criterion in SYMPTOM_DEFINITIONS
        ]
        competencies = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.9,
                "evidence_ids": [],
            }
            for criterion in COMPETENCE_DEFINITIONS
        ]
        competencies[2].update(
            {
                "rating": 1,
                "confidence": 0.9,
                "evidence_ids": ["E001"],
            }
        )
        return {"symptoms": symptoms, "competencies": competencies}

    def test_v252_reuses_every_v251_symptom_marker_unchanged(self):
        report = "Im Morgenkreis hörte er den anderen aufmerksam zu."
        v251 = json.loads(build_report_v251_messages(report)[1]["content"])
        v252 = json.loads(build_report_v252_messages(report)[1]["content"])
        self.assertEqual(
            v252["symptom_rating"],
            v251["symptom_rating"],
        )
        self.assertEqual(
            v252["symptom_markerleitfaden_v2_5_2"],
            v251["symptom_markerleitfaden_v2_5_1"],
        )

    def test_v252_guidance_changes_only_three_error_cluster_criteria(self):
        changed = {
            "Fokussiertes Arbeiten",
            "Psychomotorische Ausgeglichenheit",
            "Altersangemessenes verbales Verhalten",
        }
        self.assertEqual(
            list(COMPETENCE_V252_GUIDANCE),
            list(COMPETENCE_DEFINITIONS),
        )
        for criterion in COMPETENCE_DEFINITIONS:
            if criterion in changed:
                self.assertNotEqual(
                    COMPETENCE_V252_GUIDANCE[criterion],
                    COMPETENCE_V251_GUIDANCE[criterion],
                )
            else:
                self.assertEqual(
                    COMPETENCE_V252_GUIDANCE[criterion],
                    COMPETENCE_V251_GUIDANCE[criterion],
                )

    def test_v252_prompt_contains_observed_false_positive_boundaries(self):
        report = (
            "Er folgt dem Unterricht still. Sie ist eine ruhige Schülerin. "
            "Seine Aussprache ist klar."
        )
        payload = build_report_v252_messages(report)[1]["content"]
        self.assertIn(REPORT_V252_PROMPT_VERSION, payload)
        self.assertIn(
            "Allgemeine Aufmerksamkeit ist nicht aktives Zuhören",
            payload,
        )
        self.assertIn(
            "ruhige Persönlichkeit ist nicht motorische Selbstregulation",
            payload,
        )
        self.assertIn(
            "sprachliche Leistung oder allgemeine Regelbefolgung ist nicht "
            "verbale Impulskontrolle",
            payload,
        )
        self.assertIn(
            "Interesse, Freude, Fleiß, Einsatz, Motivation, Engagement oder "
            "aktive Mitarbeit",
            payload,
        )
        self.assertNotIn("candidate_evidence_ids", payload)

    def test_v252_validation_keeps_exact_id_resolution(self):
        report = "Im Morgenkreis hörte er den anderen aufmerksam zu."
        result = validate_report_v252_response(
            self.response(),
            report,
            "raw-ratings",
        )
        detail = result.criterion_details["competencies"]["Fokussiertes Arbeiten"]
        self.assertEqual(result.prompt_version, REPORT_V252_PROMPT_VERSION)
        self.assertEqual(detail["evidence_ids"], ["E001"])
        self.assertEqual(detail["evidence"], [report])
        self.assertIsNone(result.selection_details)
        self.assertIsNone(result.raw_evidence_response)


class ReportV253SeverityCalibrationTests(unittest.TestCase):
    def response(self):
        symptoms = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.9,
                "evidence_ids": [],
            }
            for criterion in SYMPTOM_DEFINITIONS
        ]
        competencies = [
            {
                "criterion": criterion,
                "rating": 0,
                "confidence": 0.9,
                "evidence_ids": [],
            }
            for criterion in COMPETENCE_DEFINITIONS
        ]
        symptoms[1].update(
            {
                "rating": 2,
                "confidence": 0.9,
                "evidence_ids": ["E001", "E002"],
            }
        )
        return {"symptoms": symptoms, "competencies": competencies}

    def test_v253_changes_only_prompt_version_and_class_2_instructions(self):
        report = (
            "Sie konnte sich nicht lange konzentrieren. "
            "Wiederholt benötigte sie persönliche Erklärungen."
        )
        v252_messages = build_report_v252_messages(report)
        v253_messages = build_report_v253_messages(report)
        self.assertEqual(v253_messages[0], v252_messages[0])

        v252 = json.loads(v252_messages[1]["content"])
        v253 = json.loads(v253_messages[1]["content"])
        self.assertEqual(v253["prompt_version"], REPORT_V253_PROMPT_VERSION)
        self.assertEqual(v253["symptom_rating"]["0"], v252["symptom_rating"]["0"])
        self.assertEqual(v253["symptom_rating"]["1"], v252["symptom_rating"]["1"])
        self.assertNotEqual(v253["symptom_rating"]["2"], v252["symptom_rating"]["2"])
        self.assertEqual(v253["competence_rating"], v252["competence_rating"])
        self.assertEqual(
            v253["symptom_markerleitfaden_v2_5_2"],
            v252["symptom_markerleitfaden_v2_5_2"],
        )
        self.assertEqual(
            v253["kompetenz_markerleitfaden_v2_5_2"],
            v252["kompetenz_markerleitfaden_v2_5_2"],
        )
        for key in (
            "aufgabe",
            "ausgabeformat",
            "symptomkriterien",
            "kompetenzkriterien",
            "zeugnistext_segmente",
        ):
            self.assertEqual(v253[key], v252[key])

    def test_v253_operationalizes_cumulative_class_2_and_keeps_guardrails(self):
        payload = build_report_v253_messages(
            "Er unterbricht die Arbeit. Wiederholt benötigt er Hilfe."
        )[1]["content"]
        self.assertIn("mindestens zwei voneinander unabhängige", payload)
        self.assertIn("Kein einzelnes Segment muss", payload)
        self.assertIn("Gib alle für diese Kumulation entscheidenden", payload)
        self.assertIn("'unruhig' ohne weiteren motorischen Kontext", payload)
        self.assertIn("immer häufiger", payload)
        self.assertNotIn("candidate_evidence_ids", payload)

    def test_v253_validation_resolves_all_cumulative_evidence(self):
        report = (
            "Sie konnte sich nicht lange konzentrieren. "
            "Wiederholt benötigte sie persönliche Erklärungen."
        )
        result = validate_report_v253_response(
            self.response(),
            report,
            "raw-ratings",
        )
        detail = result.criterion_details["symptoms"]["Unaufmerksamkeit"]
        self.assertEqual(result.prompt_version, REPORT_V253_PROMPT_VERSION)
        self.assertEqual(detail["evidence_ids"], ["E001", "E002"])
        self.assertEqual(
            detail["evidence"],
            [
                "Sie konnte sich nicht lange konzentrieren.",
                "Wiederholt benötigte sie persönliche Erklärungen.",
            ],
        )
        self.assertIsNone(result.selection_details)
        self.assertIsNone(result.raw_evidence_response)


class MetricTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"case_id": "A", "criterion": "x", "scale": "symptom", "y_true": 0, "y_pred": 0},
            {"case_id": "A", "criterion": "x", "scale": "symptom", "y_true": 1, "y_pred": 0},
            {"case_id": "B", "criterion": "x", "scale": "symptom", "y_true": 2, "y_pred": 2},
            {"case_id": "B", "criterion": "x", "scale": "symptom", "y_true": 2, "y_pred": 1},
        ]

    def test_metrics_and_error_transitions(self):
        metrics = metric_bundle(self.rows, (0, 1, 2))
        self.assertAlmostEqual(metrics["accuracy"], 0.5)
        self.assertAlmostEqual(metrics["per_class"]["2"]["recall"], 0.5)
        transitions = transition_rows(self.rows)
        overall = {
            row["transition"]: row["count"]
            for row in transitions
            if row["criterion"] == "__ALL__"
        }
        self.assertEqual(overall, {"2->0": 0, "2->1": 1, "1->0": 1})

    def test_error_and_confidence_diagnostics_are_generated(self):
        rows = [
            {
                "case_id": "A",
                "criterion": "x",
                "scale": "competence",
                "y_true": 0,
                "y_pred": 1,
                "model_confidence": 0.8,
            },
            {
                "case_id": "B",
                "criterion": "x",
                "scale": "competence",
                "y_true": 1,
                "y_pred": 1,
                "model_confidence": 0.9,
            },
        ]
        error_row = criterion_error_rows(rows)[0]
        self.assertEqual(error_row["false_positive"], 1)
        self.assertEqual(error_row["positive_precision_binary"], 0.5)
        diagnostics = confidence_diagnostic_rows(rows)
        overall = {
            row["outcome"]: row
            for row in diagnostics
            if row["criterion"] == "__ALL__"
        }
        self.assertEqual(overall["false_positive"]["confidence_mean"], 0.8)
        self.assertEqual(overall["true_positive_exact"]["confidence_mean"], 0.9)


if __name__ == "__main__":
    unittest.main()
