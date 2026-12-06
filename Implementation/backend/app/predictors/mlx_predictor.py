"""
backend/app/predictors/mlx_predictor.py

MLX-based ZEBRA predictor for Apple Silicon.
Uses mlx_lm for fast local inference.

Uses the TRAINING prompt format (not the backend prompting.py format)
to match what the model was fine-tuned on.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Set

from app.predictors.base import ZebraPredictor
from app.schemas.items import ZebraItem
from app.schemas.prediction import ItemResult, PredictionReport, ReportPrediction

logger = logging.getLogger(__name__)


# ==========================================================================
# TRAINING PROMPT TEMPLATES (matching qwen-training/data_pipeline)
# ==========================================================================

NEGATIVE_SYSTEM_CONTEXT = """========== DEINE AUFGABE ==========
Du suchst nach ADHD-SYMPTOMEN im Zeugnistext.

Ein Symptom ist eine Beschreibung, die auf ein Verhalten hinweist, das einem ICD-10 oder DSM-5
ADHS-Kriterium entspricht (Unaufmerksamkeit, Hyperaktivität, Impulsivität) – also eine Abweichung
vom typischen oder gesunden Funktionieren im Klassenzimmer.

WICHTIG: "Nicht erwähnt" bedeutet Rating 0. Das beweist NICHT die Abwesenheit des Verhaltens,
sondern nur, dass der Lehrer es nicht beschrieben hat."""

NEGATIVE_RATING_SCALE = """========== RATING SKALA ==========
0 = nicht erwähnt (keine Textstelle beschreibt dieses Symptom)
1 = subklinisch ("erfüllt Erwartungen mit Einschränkungen" – gelegentlich, manchmal, mit Hilfe, "bemüht sich")
2 = klinisch ("erfüllt Erwartungen nicht" – häufig, deutlich, stark, dauerhaft)"""

NEGATIVE_BACKGROUND = """========== ZEUGNISSPRACHE ==========
Deutsche Schulzeugnisse sind wohlwollend formuliert. Kritik wird oft indirekt beschrieben.
Achte auf typische indirekte Marker für Symptome:
- "bemüht sich", "versucht", "nicht immer", "manchmal"
- "sollte/muss", "fällt schwer", "gelingt (noch) nicht"
- "mit Hilfe/Erinnerung", "braucht Unterstützung"
- "noch nicht altersgemäß", "in Ansätzen"

Diese Formulierungen deuten oft auf subklinische (Rating 1) oder klinische (Rating 2) Symptome hin."""

POSITIVE_SYSTEM_CONTEXT = """========== DEINE AUFGABE ==========
Du suchst nach KOMPETENZEN im Zeugnistext.

Eine Kompetenz ist eine Beschreibung, die auf das erwünschte, adaptive Verhalten hinweist –
also typisches, gut angepasstes Funktionieren in Aufmerksamkeit, Aktivitätsniveau und
Selbstkontrolle im Klassenzimmer.

WICHTIG: "Nicht erwähnt" bedeutet Rating 0. Das beweist NICHT die Abwesenheit der Kompetenz,
sondern nur, dass der Lehrer sie nicht explizit beschrieben hat."""

POSITIVE_RATING_SCALE = """========== RATING SKALA ==========
0 = nicht erwähnt (keine Textstelle beschreibt diese Kompetenz explizit)
1 = Kompetenz vorhanden ("erfüllt Erwartungen" oder "übertrifft Erwartungen")"""

POSITIVE_BACKGROUND = """========== BEWERTUNGSLOGIK ==========
Vergib Rating 1 NUR wenn die Kompetenz im Zeugnis KLAR beschrieben ist UND nicht durch
Einschränkungen relativiert wird.

KEINE Kompetenz (Rating 0) bei:
- "aber/jedoch", "nicht immer", "manchmal"
- "sollte/muss", "bemüht sich", "mit Hilfe/Erinnerung"

Typische Zeugnis-Hedges wie "in der Regel", "weitgehend", "meist" KÖNNEN trotzdem
eine Kompetenz bedeuten, SOLANGE keine Problemformulierung im selben Kontext steht."""

TASK_DESCRIPTION = """========== VORGEHEN ==========
1. Lies den Zeugnistext genau.
2. Vergib für jedes Item ein Rating gemäß der Rating Skala.
3. Füge 0-2 wörtliche Zitate (verbatim) aus dem Zeugnis als Evidence hinzu.
4. Wenn keine passende Textstelle: Rating 0 und Evidence []."""

OUTPUT_FORMAT = """AUSGABEFORMAT:
Gib NUR das JSON aus, KEINE Begründung.

<json>
{"items": {"<item_id>": {"rating": <int>, "evidence": ["Zitat"]}}}
</json>"""


def build_training_prompt_negative(items: List[ZebraItem], report_text: str) -> str:
    """Build negative prompt in training format."""
    neg_items = [it for it in items if it.polarity == "N"]

    items_section = "\n\n".join(
        f"ID: {it.id}\nLabel: {it.label}\nBeschreibung: {it.description}"
        for it in neg_items
    )

    role = "Du bist ein klinischer Experte spezialisiert auf die Erkennung von ADHS-SYMPTOMEN in deutschen Schulzeugnissen."

    return f"""{role}

{NEGATIVE_SYSTEM_CONTEXT}

{NEGATIVE_BACKGROUND}

{TASK_DESCRIPTION}

{NEGATIVE_RATING_SCALE}

========== ITEMS ZUR ANALYSE ==========
{items_section}

{OUTPUT_FORMAT}

========== ZEUGNISTEXT ==========
\"\"\"{report_text}\"\"\""""


def build_training_prompt_positive(items: List[ZebraItem], report_text: str) -> str:
    """Build positive prompt in training format."""
    pos_items = [it for it in items if it.polarity == "P"]

    items_section = "\n\n".join(
        f"ID: {it.id}\nLabel: {it.label}\nBeschreibung: {it.description}"
        for it in pos_items
    )

    role = "Du bist ein klinischer Experte spezialisiert auf die Erkennung von KOMPETENZEN in deutschen Schulzeugnissen."

    return f"""{role}

{POSITIVE_SYSTEM_CONTEXT}

{POSITIVE_BACKGROUND}

{TASK_DESCRIPTION}

{POSITIVE_RATING_SCALE}

========== ITEMS ZUR ANALYSE ==========
{items_section}

{OUTPUT_FORMAT}

========== ZEUGNISTEXT ==========
\"\"\"{report_text}\"\"\""""


class MLXZebraPredictor(ZebraPredictor):
    """
    ZEBRA predictor using MLX for Apple Silicon inference.

    Uses the TRAINING prompt format to match what the model learned during SFT.

    Environment variables:
    - MLX_MODEL_PATH: Path to MLX model directory (required)
    - MLX_MAX_TOKENS: Max tokens for generation (default: 1024)
    - MLX_TEMPERATURE: Temperature for sampling (default: 0.0)
    """

    name = "mlx"

    DEFAULT_MAX_TOKENS = 1024
    DEFAULT_TEMPERATURE = 0.0
    DEFAULT_JSON_TAG = "json"

    def __init__(
        self,
        model_path: str | None = None,
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> None:
        self.model_path = self._resolve_model_path(model_path)
        self.max_tokens = self._resolve_int_env(
            "MLX_MAX_TOKENS", max_tokens, default=self.DEFAULT_MAX_TOKENS
        )
        self.temperature = self._resolve_float_env(
            "MLX_TEMPERATURE", temperature, default=self.DEFAULT_TEMPERATURE
        )
        self.json_tag = os.getenv("MLX_JSON_TAG", self.DEFAULT_JSON_TAG)

        # Load model
        self.model, self.tokenizer = self._load_model()

    def _resolve_model_path(self, explicit: str | None) -> Path:
        """Resolve the MLX model path."""
        if explicit:
            p = Path(explicit)
            if p.exists():
                return p

        env_path = os.getenv("MLX_MODEL_PATH")
        if env_path:
            p = Path(env_path)
            if p.exists():
                return p
            raise FileNotFoundError(f"MLX_MODEL_PATH not found: {env_path}")

        # Default: look for mlx model in qwen-training runs
        default_path = Path(__file__).resolve().parents[4] / \
            "06_Experimentation/custom-model-training/qwen-training/runs/mlx-sft-4bit"
        if default_path.exists():
            return default_path

        raise FileNotFoundError(
            "No MLX model found. Set MLX_MODEL_PATH or ensure mlx-sft-4bit exists"
        )

    def _load_model(self):
        """Load the MLX model."""
        try:
            from mlx_lm import load
        except ImportError:
            raise ImportError(
                "mlx_lm not installed. Install with: pip install mlx-lm"
            )

        logger.info("Loading MLX model from %s", self.model_path)
        model, tokenizer = load(str(self.model_path))
        logger.info("MLX model loaded successfully!")
        return model, tokenizer

    def predict(
        self,
        reports: List[PredictionReport],
        items: List[ZebraItem],
    ) -> List[ReportPrediction]:
        if not reports:
            return []

        results: List[ReportPrediction] = []
        for report in reports:
            results.append(self._predict_for_single_report(report, items))
        return results

    def _predict_for_single_report(
        self,
        report: PredictionReport,
        items: List[ZebraItem],
    ) -> ReportPrediction:
        # Use training prompt format
        prompt_neg = build_training_prompt_negative(items, report.text)
        prompt_pos = build_training_prompt_positive(items, report.text)

        raw_neg = self._generate(prompt_neg)
        raw_pos = self._generate(prompt_pos)

        parsed_neg = self._parse_json_or_raise(
            raw_neg, label=f"negative items for report {report.id}"
        )
        parsed_pos = self._parse_json_or_raise(
            raw_pos, label=f"positive items for report {report.id}"
        )

        negative_ids: Set[str] = {it.id for it in items if it.polarity == "N"}
        positive_ids: Set[str] = {it.id for it in items if it.polarity == "P"}

        neg_items = self._extract_single_report_items(
            struct=parsed_neg,
            allowed_item_ids=negative_ids,
            label=f"negative items for report {report.id}",
        )
        pos_items = self._extract_single_report_items(
            struct=parsed_pos,
            allowed_item_ids=positive_ids,
            label=f"positive items for report {report.id}",
        )

        merged: Dict[str, ItemResult] = {}
        merged.update(neg_items)
        merged.update(pos_items)

        return ReportPrediction(report_id=report.id, items=merged)

    def _generate(self, prompt: str) -> str:
        """Generate a response from the MLX model."""
        from mlx_lm import generate

        messages = [{"role": "user", "content": prompt}]

        # Apply chat template
        text = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )

        # Remove thinking tags if present (for Qwen3)
        if "<|im_start|>think" in text:
            text = text.replace("<|im_start|>think", "<|im_start|>assistant")

        response = generate(
            self.model,
            self.tokenizer,
            prompt=text,
            max_tokens=self.max_tokens,
            verbose=False,
        )

        # Ensure </json> is included if we stopped there
        if "<json>" in response and "</json>" not in response:
            response += "</json>"

        return response

    # ------------------------------------------------------------------
    # JSON parsing helpers
    # ------------------------------------------------------------------

    def _parse_json_or_raise(self, raw: str, *, label: str) -> Dict[str, Any]:
        raw_s = (raw or "").strip()
        if not raw_s:
            raise RuntimeError(f"MLX model returned empty response for {label}")

        json_text = self._extract_json_block(raw_s)
        json_text = self._strip_code_fences(json_text)
        fixed = self._fix_json(json_text)

        try:
            return json.loads(fixed)
        except json.JSONDecodeError:
            pass

        start = fixed.find("{")
        end = fixed.rfind("}")
        if start != -1 and end != -1 and end > start:
            candidate = fixed[start : end + 1]
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass

        logger.error("Raw MLX output (%s): %s", label, raw)
        raise RuntimeError(f"MLX output for {label} was not valid JSON")

    def _extract_json_block(self, text: str) -> str:
        match = re.search(
            rf"<{re.escape(self.json_tag)}>(.*?)</{re.escape(self.json_tag)}>",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if match:
            return match.group(1).strip()
        return text.strip()

    @staticmethod
    def _strip_code_fences(text: str) -> str:
        if text.startswith("```"):
            parts = text.split("```")
            if len(parts) >= 2:
                return parts[1].strip()
        return text

    @staticmethod
    def _fix_json(json_str: str) -> str:
        fixed = re.sub(r",(\s*[}\]])", r"\1", json_str)
        return re.sub(r"//.*", "", fixed)

    def _extract_single_report_items(
        self,
        struct: Mapping[str, Any],
        allowed_item_ids: Set[str],
        *,
        label: str,
    ) -> Dict[str, ItemResult]:
        items_raw = struct.get("items") if isinstance(struct, Mapping) else None
        if items_raw is None and isinstance(struct, Mapping):
            if any(key in allowed_item_ids for key in struct.keys()):
                items_raw = struct

        if not isinstance(items_raw, Mapping):
            raise RuntimeError(
                f"Parsed JSON for {label} does not contain a valid 'items' object"
            )

        cleaned: Dict[str, ItemResult] = {}

        for item_id, item_obj in items_raw.items():
            if item_id not in allowed_item_ids:
                continue

            if not isinstance(item_obj, Mapping):
                continue

            rating_raw = item_obj.get("rating")
            evidence_raw = item_obj.get("evidence", [])

            try:
                rating = int(rating_raw)
            except (TypeError, ValueError):
                continue

            if not isinstance(evidence_raw, list):
                evidence_raw = []

            evidence_strings = [str(e) for e in evidence_raw if isinstance(e, str)]

            cleaned[item_id] = ItemResult(rating=rating, evidence=evidence_strings)

        return cleaned

    @staticmethod
    def _resolve_int_env(name: str, explicit: int | None, default: int) -> int:
        if explicit is not None:
            return int(explicit)
        raw = os.getenv(name)
        if raw is None or not raw.strip():
            return default
        return int(raw.strip())

    @staticmethod
    def _resolve_float_env(name: str, explicit: float | None, default: float) -> float:
        if explicit is not None:
            return float(explicit)
        raw = os.getenv(name)
        if raw is None or not raw.strip():
            return default
        return float(raw.strip())
