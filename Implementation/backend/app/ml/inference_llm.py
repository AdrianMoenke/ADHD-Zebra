import json
import os
import re
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.labels import COMPETENCE_DEFINITIONS, SYMPTOM_DEFINITIONS
from app.ml.report_criteria import (
    ReportCriteriaResult,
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
from collections import Counter

_SCRIPT_DIR = Path(__file__).parent
# Load backend/.env when running locally. Real secrets must never be committed.
load_dotenv(_SCRIPT_DIR.parents[1] / ".env")


_nlp = None
_nlp_lock = threading.Lock()


def get_nlp():
    """Load spaCy only for the legacy sentence pipeline used by the web app."""
    global _nlp
    if _nlp is None:
        with _nlp_lock:
            if _nlp is None:
                from app.ml.spacy_setup import ensure_spacy_model

                _nlp = ensure_spacy_model("de_core_news_sm")
    return _nlp




from app.ml.ki_toolbox_client import (
    KI_TOOLBOX_MODEL_DEFAULT,
    KI_TOOLBOX_EMBEDDING_MODEL_DEFAULT,
    KI_TOOLBOX_BASE_URL_DEFAULT,
    KI_TOOLBOX_TIMEOUT_DEFAULT,
    KiToolboxClient,
    KiToolboxError,
)

UNCERTAINTY_SAMPLES_DEFAULT = 5
UNCERTAINTY_TEMPERATURE_DEFAULT = 0.7
UNCERTAINTY_SEED_DEFAULT = 0
# Gewicht der Uneinigkeit in der angezeigten Sicherheit: Bei 0,5 und 5 Samples kostet
# jede Gegenstimme 10 % des Werts; einstimmig bleibt die Self-Confidence stehen.
UNCERTAINTY_PENALTY = 0.5


class ADHDInference:
    def __init__(self) -> None:
        self.client = KiToolboxClient()
        self.symptom_labels = list(SYMPTOM_DEFINITIONS.keys())
        self.symptom_defs = [SYMPTOM_DEFINITIONS[lbl] for lbl in self.symptom_labels]
        self.comp_labels = list(COMPETENCE_DEFINITIONS.keys())
        self.comp_defs = [COMPETENCE_DEFINITIONS[lbl] for lbl in self.comp_labels]
        # Anzahl Sätze pro LLM-Call. Größer = weniger Round-Trips = schneller,
        # aber pro Call höhere Latenz/Timeout-Risiko. 8 ist ein guter Kompromiss
        # (Original-Prototyp nutzte 4, was zu vielen langsamen Calls führte).
        self.batch_size = int(os.getenv("KI_TOOLBOX_BATCH_SIZE", "8"))
        # Anzahl gleichzeitig laufender LLM-Requests (Parallelität).
        self.max_workers = int(os.getenv("KI_TOOLBOX_MAX_WORKERS", "3"))
        # Uncertainty Sampling: N Samples pro Batch bei dieser Temperatur. Feste Seeds halten
        # das Ergebnis reproduzierbar. KI_TOOLBOX_UNCERTAINTY_SAMPLES=1 schaltet es ab.
        self.uncertainty_samples = int(
            os.getenv("KI_TOOLBOX_UNCERTAINTY_SAMPLES", str(UNCERTAINTY_SAMPLES_DEFAULT))
        )
        self.uncertainty_temperature = float(
            os.getenv("KI_TOOLBOX_UNCERTAINTY_TEMPERATURE", str(UNCERTAINTY_TEMPERATURE_DEFAULT))
        )
        self.uncertainty_seed = int(
            os.getenv("KI_TOOLBOX_UNCERTAINTY_SEED", str(UNCERTAINTY_SEED_DEFAULT))
        )

    def predict(self, full_text: str, use_uncertainty: bool = False, on_progress=None):
        """Existing sentence-level pipeline used by the interactive web app."""
        doc = get_nlp()(full_text)
        spans = []
        segments = []
        for sent in doc.sents:
            text_segment = sent.text.strip()
            if len(text_segment) < 5:
                continue
            spans.append(sent)
            segments.append(text_segment)

        if not segments:
            return []

        if on_progress:
            on_progress(0.05)

        # Sätze in Batches aufteilen
        batches = []
        for start in range(0, len(segments), self.batch_size):
            end = start + self.batch_size
            batches.append((start, segments[start:end], spans[start:end]))

        total_batches = max(1, len(batches))
        completed = 0
        progress_lock = threading.Lock()
        results_by_start: dict[int, list] = {}
        sample_uncertainty = use_uncertainty and self.uncertainty_samples > 1

        def run_batch(batch_tuple):
            start, batch_segments, batch_spans = batch_tuple
            if sample_uncertainty:
                batch_items = self._classify_batch_stochastic(batch_segments)
            else:
                batch_items = self._classify_batch(batch_segments)
            batch_annotations = []
            for item, sent, text_segment in zip(batch_items, batch_spans, batch_segments):
                batch_annotations.append(self._to_annotation(item, sent, text_segment))
            return start, batch_annotations

        # Batches parallel an die KI-Toolbox senden (bis zu max_workers gleichzeitig)
        workers = max(1, min(self.max_workers, total_batches))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(run_batch, b) for b in batches]
            for future in as_completed(futures):
                start, batch_annotations = future.result()
                results_by_start[start] = batch_annotations
                with progress_lock:
                    completed += 1
                    if on_progress:
                        on_progress(0.05 + 0.95 * completed / total_batches)

        # Ergebnisse in Original-Reihenfolge zusammenführen
        annotations = []
        for start in sorted(results_by_start.keys()):
            annotations.extend(results_by_start[start])

        return annotations

    def predict_report_criteria(self, full_text: str) -> ReportCriteriaResult:
        """Evaluate all 22 criteria once using the complete report as context.

        This method is intentionally separate from ``predict``.  It is used by
        offline evaluation and does not alter the OCR/web annotation pipeline.
        """
        if not full_text or not full_text.strip():
            raise ValueError("report-v2 requires a non-empty report text")
        messages = build_report_messages(full_text)
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
        content = self.client.chat(
            messages,
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        parsed = self._parse_response(content)
        return validate_report_response(parsed, full_text, content)

    def predict_report_criteria_v22(self, full_text: str) -> ReportCriteriaResult:
        """Evaluate all criteria with model-selected exact-text evidence IDs."""
        if not full_text or not full_text.strip():
            raise ValueError("report-v2.2 requires a non-empty report text")
        messages = build_report_v22_messages(full_text)
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
        content = self.client.chat(
            messages,
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        parsed = self._parse_response(content)
        return validate_report_v22_response(parsed, full_text, content)

    def predict_report_criteria_v23(self, full_text: str) -> ReportCriteriaResult:
        """Evaluate with exact evidence IDs and ADHS-ZEBRA competence rules."""
        if not full_text or not full_text.strip():
            raise ValueError("report-v2.3 requires a non-empty report text")
        messages = build_report_v23_messages(full_text)
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
        content = self.client.chat(
            messages,
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        parsed = self._parse_response(content)
        return validate_report_v23_response(parsed, full_text, content)

    def predict_report_criteria_v24(self, full_text: str) -> ReportCriteriaResult:
        """Evaluate with V2.4's hybrid ADHS-ZEBRA competence rules."""
        if not full_text or not full_text.strip():
            raise ValueError("report-v2.4 requires a non-empty report text")
        messages = build_report_v24_messages(full_text)
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
        content = self.client.chat(
            messages,
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        parsed = self._parse_response(content)
        return validate_report_v24_response(parsed, full_text, content)

    def predict_report_criteria_v25(self, full_text: str) -> ReportCriteriaResult:
        """Select evidence first, then rate criteria from those candidates only."""
        if not full_text or not full_text.strip():
            raise ValueError("report-v2.5 requires a non-empty report text")
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))

        evidence_content = self.client.chat(
            build_report_v25_evidence_messages(full_text),
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        evidence_parsed = self._parse_response(evidence_content)
        selection_details = validate_report_v25_selection(
            evidence_parsed,
            full_text,
        )

        rating_content = self.client.chat(
            build_report_v25_rating_messages(full_text, selection_details),
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        rating_parsed = self._parse_response(rating_content)
        return validate_report_v25_response(
            rating_parsed,
            full_text,
            rating_content,
            selection_details,
            evidence_content,
        )

    def predict_report_criteria_v251(self, full_text: str) -> ReportCriteriaResult:
        """Rate Variant D from the complete report with recalibrated markers."""
        if not full_text or not full_text.strip():
            raise ValueError("report-v2.5.1 requires a non-empty report text")
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
        content = self.client.chat(
            build_report_v251_messages(full_text),
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        parsed = self._parse_response(content)
        return validate_report_v251_response(parsed, full_text, content)

    def predict_report_criteria_v252(self, full_text: str) -> ReportCriteriaResult:
        """Rate V2.5.2 with frozen symptoms and precise competencies."""
        if not full_text or not full_text.strip():
            raise ValueError("report-v2.5.2 requires a non-empty report text")
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
        content = self.client.chat(
            build_report_v252_messages(full_text),
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        parsed = self._parse_response(content)
        return validate_report_v252_response(parsed, full_text, content)

    def predict_report_criteria_v253(self, full_text: str) -> ReportCriteriaResult:
        """Rate V2.5.3 with V2.5.2 competencies and explicit class-2 rules."""
        if not full_text or not full_text.strip():
            raise ValueError("report-v2.5.3 requires a non-empty report text")
        max_tokens = int(os.getenv("KI_TOOLBOX_REPORT_MAX_TOKENS", "5000"))
        content = self.client.chat(
            build_report_v253_messages(full_text),
            temperature=0.0,
            max_tokens=max_tokens,
            json_mode=True,
            enable_thinking=False,
        )
        parsed = self._parse_response(content)
        return validate_report_v253_response(parsed, full_text, content)

    def _classify_batch(self, segments: list[str]) -> list[dict[str, Any]]:
        messages = self._build_messages(segments)
        content = self.client.chat(messages, temperature=0.0)
        parsed = self._parse_response(content)

        if isinstance(parsed, list):
            items = parsed
        elif isinstance(parsed, dict):
            items = parsed.get("items", [])
        else:
            items = []
        if not isinstance(items, list):
            raise ValueError("Invalid LLM response format: 'items' must be a list.")

        # Ensure order alignment with the input segments
        items_by_index = {item.get("index"): item for item in items if "index" in item}
        aligned = []
        for idx in range(len(segments)):
            aligned.append(items_by_index.get(idx, self._default_item(idx)))
        return aligned

    def _build_messages(self, segments: list[str]) -> list[dict[str, str]]:
        system = (
            "You are an expert German-language annotation engine for ADHD-related school "
            "report sentences. Output JSON only, with no extra text."
        )
        instructions = {
            "task": "Classify each sentence as SYMPTOM, COMPETENCE, or IRRELEVANT.",
            "severity_rules": {
                "SYMPTOM": "Use severity 2 for clear/strong symptoms, 1 for mild/possible.",
                "COMPETENCE": "Use severity 1 for competence.",
                "IRRELEVANT": "Use severity 0 for irrelevant."
            },
            "subcategory_rules": (
                "For SYMPTOM choose up to 3 labels from symptom_labels. "
                "For COMPETENCE choose up to 3 labels from competence_labels. "
                "For IRRELEVANT use an empty list."
            ),
            "output_format": {
                "items": [
                    {
                        "index": 0,
                        "category": "SYMPTOM|COMPETENCE|IRRELEVANT",
                        "severity": 0,
                        "confidence": 0.0,
                        "subcategories": [
                            {"label": "LABEL_NAME", "score": 0.0}
                        ],
                    }
                ]
            },
        }
        payload = {
            "symptom_labels": dict(zip(self.symptom_labels, self.symptom_defs)),
            "competence_labels": dict(zip(self.comp_labels, self.comp_defs)),
            "sentences": [{"index": i, "text": s} for i, s in enumerate(segments)],
            "instructions": instructions,
        }
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]

    def _classify_batch_stochastic(self, segments: list[str]) -> list[dict[str, Any]]:
        """
        Wie _classify_batch, aber mit N Samples bei temperature > 0.
        Die KI-Toolbox sampelt ohne Seed deterministisch (gleiche Anfrage -> gleiche Antwort),
        daher eine Anfrage mit n=N und festem Seed. Liefert das Gateway weniger Antworten,
        werden die fehlenden einzeln mit Seed+i nachgeholt.
        Aggregiert pro Satz: Mehrheitskategorie, Mehrheits-Severity,
        Konsistenz-Score (Anteil der Runs, die der Mehrheit zustimmen), deren Self-Confidence,
        die daraus kombinierte Sicherheit
        (confidence = Self-Confidence × (1 − UNCERTAINTY_PENALTY × (1 − Konsistenz)))
        und die Anzahl fehlgeschlagener Samples (separat, nicht als Uneinigkeit gezählt).
        """
        messages = self._build_messages(segments)
        n = max(1, self.uncertainty_samples)
        temperature = self.uncertainty_temperature
        last_error: Exception | None = None

        try:
            contents = self.client.chat_samples(
                messages, n=n, temperature=temperature, seed=self.uncertainty_seed
            )[:n]
        except KiToolboxError as exc:
            # z. B. wenn ein Modell den Parameter n ablehnt -> alle Samples einzeln holen
            contents, last_error = [], exc

        def sample_once(seed: int) -> str | None:
            nonlocal last_error
            try:
                return self.client.chat(messages, temperature=temperature, seed=seed)
            except KiToolboxError as exc:
                last_error = exc
                return None

        missing_seeds = [self.uncertainty_seed + i for i in range(len(contents), n)]
        if missing_seeds:
            with ThreadPoolExecutor(max_workers=min(len(missing_seeds), self.max_workers)) as executor:
                contents += executor.map(sample_once, missing_seeds)

        runs = [self._sample_items(content, len(segments)) for content in contents if content is not None]
        valid_runs = [r for r in runs if r is not None]
        if not valid_runs:
            # Wie ohne Uncertainty Sampling sichtbar scheitern, statt alle Sätze still als IRRELEVANT zu werten
            raise last_error or ValueError("Keine verwertbare KI-Antwort: alle Samples waren unlesbar.")
        parse_failures = n - len(valid_runs)

        aggregated = []
        for idx in range(len(segments)):
            categories = [r[idx]["category"] for r in valid_runs]
            severities = [r[idx]["severity"] for r in valid_runs]
            confidences = [r[idx]["confidence"] for r in valid_runs]

            cat_counts = Counter(categories)
            majority_cat, majority_count = cat_counts.most_common(1)[0]
            consistency = majority_count / len(categories)

            # Severity nur unter den Runs mitteln, die der Mehrheitskategorie zustimmen
            matching_severities = [
                sev for cat, sev in zip(categories, severities) if cat == majority_cat
            ]
            majority_severity = Counter(matching_severities).most_common(1)[0][0]

            # Selbsteinschätzung der Runs, die der Mehrheitskategorie zustimmen
            self_confidence = sum(
                conf for cat, conf in zip(categories, confidences) if cat == majority_cat
            ) / majority_count

            # Bestes Item der Mehrheitskategorie als Basis für Subcategories nehmen
            base_item = next(
                r[idx] for r, cat in zip(valid_runs, categories) if cat == majority_cat
            )

            aggregated.append({
                **base_item,
                "category": majority_cat,
                "severity": majority_severity,
                # Angezeigte Sicherheit: Self-Confidence der Mehrheit, abgeschwächt um die Uneinigkeit
                "confidence": self_confidence * (1 - UNCERTAINTY_PENALTY * (1 - consistency)),
                "self_confidence": self_confidence,     # Self-Confidence (aus Paper-Terminologie)
                "consistency": consistency,              # Sampling-Konsistenz
                "parse_failures": parse_failures,
                "n_samples": n,
            })

        return aggregated

    def _sample_items(self, content: str, n_segments: int) -> list[dict[str, Any]] | None:
        """Ein Sample parsen und vereinheitlichen; None zählt als fehlgeschlagenes Sample."""
        try:
            parsed = self._parse_response(content)
            items = parsed if isinstance(parsed, list) else parsed.get("items", [])
            if not isinstance(items, list):
                return None
            items_by_index = {item.get("index"): item for item in items if "index" in item}
            aligned = [items_by_index.get(idx, self._default_item(idx)) for idx in range(n_segments)]
            return [
                {
                    **item,
                    "category": str(item.get("category", "IRRELEVANT")).upper(),
                    "severity": int(item.get("severity", 0)),
                    "confidence": min(1.0, max(0.0, float(item.get("confidence", 0.0)))),
                }
                for item in aligned
            ]
        except Exception:
            return None  # zählt als fehlgeschlagenes Sample, nicht als "Uneinigkeit"

    def _parse_response(self, content: str) -> Any:
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # Try to extract JSON from code fences
        fenced = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", content, re.DOTALL)
        if fenced:
            return json.loads(fenced.group(1))

        # Fallback: parse first JSON value from the first { or [
        start_match = re.search(r"[\{\[]", content)
        if start_match:
            start_idx = start_match.start()
            decoder = json.JSONDecoder()
            try:
                parsed, _ = decoder.raw_decode(content[start_idx:])
                return parsed
            except json.JSONDecodeError:
                pass

        raise ValueError("Failed to parse LLM response as JSON.")

    def _default_item(self, index: int) -> dict[str, Any]:
        return {
            "index": index,
            "category": "IRRELEVANT",
            "severity": 0,
            "confidence": 0.0,
            "subcategories": [],
        }

    def _to_annotation(
        self, item: dict[str, Any], sent, text_segment: str
    ) -> Annotation:
        category = str(item.get("category", "IRRELEVANT")).upper()
        severity = int(item.get("severity", 0))
        try:
            confidence = float(item.get("confidence", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))
        # Kennzahlen des Uncertainty Samplings (None, wenn ohne Sampling klassifiziert)
        sampling = {key: item.get(key) for key in ("self_confidence", "consistency", "parse_failures", "n_samples")}
        subcategories = item.get("subcategories", [])

        start_offset = sent.start_char
        end_offset = sent.end_char

        if category == "COMPETENCE":
            subcategory = self._format_subcategories(subcategories, self.comp_labels)
            return Annotation(
                id=str(uuid4()),
                start_offset=start_offset,
                end_offset=end_offset,
                text_segment=text_segment,
                category=AnalysisCategory.COMPETENCE,
                subcategory=subcategory,
                type=ValenceType.COMPETENCE,
                severity=1,
                confidence=confidence,
                **sampling,
            )

        if category == "SYMPTOM":
            severity_score = 2 if severity >= 2 else 1
            subcategory = self._format_subcategories(subcategories, self.symptom_labels)
            return Annotation(
                id=str(uuid4()),
                start_offset=start_offset,
                end_offset=end_offset,
                text_segment=text_segment,
                category=AnalysisCategory.SYMPTOM,
                subcategory=subcategory,
                type=ValenceType.SYMPTOM,
                severity=severity_score,
                confidence=confidence,
                **sampling,
            )

        return Annotation(
            id=str(uuid4()),
            start_offset=start_offset,
            end_offset=end_offset,
            text_segment=text_segment,
            category=AnalysisCategory.IRRELEVANT,
            type=ValenceType.IRRELEVANT,
            severity=0,
            confidence=confidence,
            **sampling,
        )

    def _format_subcategories(
        self, subcategories: list[dict[str, Any]], allowed_labels: list[str]
    ) -> str:
        if not isinstance(subcategories, list) or not subcategories:
            return "-"
        cleaned = []
        for entry in subcategories:
            label = str(entry.get("label", "")).strip()
            if label not in allowed_labels:
                continue
            try:
                score = float(entry.get("score", 0.0))
            except (TypeError, ValueError):
                score = 0.0
            score = max(0.0, min(1.0, score))
            cleaned.append((label, score))
        if not cleaned:
            return "-"
        cleaned.sort(key=lambda x: x[1], reverse=True)
        return " | ".join([f"{lbl} ({score:.2f})" for lbl, score in cleaned[:3]])


adhd_engine = ADHDInference()
