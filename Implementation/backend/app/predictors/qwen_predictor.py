"""
backend/app/predictors/qwen_predictor.py

Qwen-based ZEBRA predictor that loads a GGUF model via llama-cpp-python.
Runs inference directly on the backend server (CPU).

Uses the TRAINING prompt format (not the backend prompting.py format)
to match what the model was fine-tuned on.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, Generator, List, Mapping, Optional, Set, Tuple

from llama_cpp import Llama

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
sondern nur, dass der Lehrer es nicht beschrieben hat.

KRITISCH - KEINE MEHRFACHVERWENDUNG VON EVIDENZ:
- Jede Textstelle/Zitat darf nur für EIN EINZIGES Item als Evidenz verwendet werden.
- Verwende dieselbe Textstelle NIEMALS für mehrere Items.
- Wenn eine Textstelle zu mehreren Items passen könnte, wähle das am besten passende Item.
- Du darfst nur Ratings vergeben, wenn du auch eine (noch nicht verwendete) Evidenz hast."""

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
eine Kompetenz bedeuten, SOLANGE keine Problemformulierung im selben Kontext steht.

KRITISCH - KEINE MEHRFACHVERWENDUNG VON EVIDENZ:
- Jede Textstelle/Zitat darf nur für EIN EINZIGES Item als Evidenz verwendet werden.
- Verwende dieselbe Textstelle NIEMALS für mehrere Items.
- Wenn eine Textstelle zu mehreren Items passen könnte, wähle das am besten passende Item.
- Du darfst nur Ratings vergeben, wenn du auch eine (noch nicht verwendete) Evidenz hast."""

TASK_DESCRIPTION = """========== VORGEHEN ==========
1. Lies den Zeugnistext genau.
2. Vergib für jedes Item ein Rating gemäß der Rating Skala.
3. Füge 0-3 wörtliche Zitate (verbatim) aus dem Zeugnis als Evidence hinzu.
4. Wenn keine passende Textstelle: Rating 0 und Evidence [].

WICHTIG - EVIDENCE FORMAT:
- Jedes Zitat muss EIN EINZELNER Satz sein.
- NIEMALS mehrere Sätze in einem Zitat kombinieren.
- Richtig: "evidence": ["Satz eins.", "Satz zwei."]
- Falsch: "evidence": ["Satz eins. Satz zwei."]"""

OUTPUT_FORMAT = """AUSGABEFORMAT:
Gib NUR das JSON aus, KEINE Begründung.

<json>
{"items": {"<item_id>": {"rating": <int>, "evidence": ["Einzelner Satz 1.", "Einzelner Satz 2."]}}}
</json>"""

OUTPUT_FORMAT_WITH_REASONING = """AUSGABEFORMAT:
Erkläre deine Bewertung in <begruendung> Tags, dann JSON in <json> Tags.

<begruendung>
[Deine Item-für-Item Analyse hier...]
</begruendung>
<json>
{"items": {"<item_id>": {"rating": <int>, "evidence": ["Einzelner Satz 1.", "Einzelner Satz 2."]}}}
</json>"""


def build_training_prompt_negative(
    items: List[ZebraItem], report_text: str, use_reasoning: bool = False
) -> str:
    """Build negative prompt in training format."""
    neg_items = [it for it in items if it.polarity == "N"]

    items_section = "\n\n".join(
        f"ID: {it.id}\nLabel: {it.label}\nBeschreibung: {it.description}"
        for it in neg_items
    )

    role = "Du bist ein klinischer Experte spezialisiert auf die Erkennung von ADHS-SYMPTOMEN in deutschen Schulzeugnissen."
    output_format = OUTPUT_FORMAT_WITH_REASONING if use_reasoning else OUTPUT_FORMAT

    return f"""{role}

{NEGATIVE_SYSTEM_CONTEXT}

{NEGATIVE_BACKGROUND}

{TASK_DESCRIPTION}

{NEGATIVE_RATING_SCALE}

========== ITEMS ZUR ANALYSE ==========
{items_section}

{output_format}

========== ZEUGNISTEXT ==========
\"\"\"{report_text}\"\"\""""


def build_training_prompt_positive(
    items: List[ZebraItem], report_text: str, use_reasoning: bool = False
) -> str:
    """Build positive prompt in training format."""
    pos_items = [it for it in items if it.polarity == "P"]

    items_section = "\n\n".join(
        f"ID: {it.id}\nLabel: {it.label}\nBeschreibung: {it.description}"
        for it in pos_items
    )

    role = "Du bist ein klinischer Experte spezialisiert auf die Erkennung von KOMPETENZEN in deutschen Schulzeugnissen."
    output_format = OUTPUT_FORMAT_WITH_REASONING if use_reasoning else OUTPUT_FORMAT

    return f"""{role}

{POSITIVE_SYSTEM_CONTEXT}

{POSITIVE_BACKGROUND}

{TASK_DESCRIPTION}

{POSITIVE_RATING_SCALE}

========== ITEMS ZUR ANALYSE ==========
{items_section}

{output_format}

========== ZEUGNISTEXT ==========
\"\"\"{report_text}\"\"\""""


class QwenZebraPredictor(ZebraPredictor):
    """
    ZEBRA predictor that loads a GGUF model via llama-cpp-python.

    Uses the TRAINING prompt format to match what the model learned during SFT.

    The model file should be placed in the backend/models/ directory
    or specified via QWEN_MODEL_PATH environment variable.

    Environment variables:
    - QWEN_MODEL_PATH: Path to GGUF model file (required)
    - QWEN_N_CTX: Context length (default: 4096)
    - QWEN_N_THREADS: CPU threads (default: 4)
    - QWEN_MAX_TOKENS: Max tokens for generation (default: 1024)
    - QWEN_TEMPERATURE: Temperature for sampling (default: 0.0)
    """

    name = "qwen"

    DEFAULT_N_CTX = 4096
    DEFAULT_N_THREADS = os.cpu_count() or 4
    DEFAULT_MAX_TOKENS = 1024
    DEFAULT_TEMPERATURE = 0.0
    DEFAULT_JSON_TAG = "json"

    def __init__(
        self,
        model_path: str | None = None,
        *,
        n_ctx: int | None = None,
        n_threads: int | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> None:
        # Resolve model path
        self.model_path = self._resolve_model_path(model_path)

        self.n_ctx = self._resolve_int_env(
            "QWEN_N_CTX", n_ctx, default=self.DEFAULT_N_CTX
        )
        self.n_threads = self._resolve_int_env(
            "QWEN_N_THREADS", n_threads, default=self.DEFAULT_N_THREADS
        )
        self.max_tokens = self._resolve_int_env(
            "QWEN_MAX_TOKENS", max_tokens, default=self.DEFAULT_MAX_TOKENS
        )
        self.temperature = self._resolve_float_env(
            "QWEN_TEMPERATURE", temperature, default=self.DEFAULT_TEMPERATURE
        )

        self.json_tag = os.getenv("QWEN_JSON_TAG", self.DEFAULT_JSON_TAG)

        # Load model
        self.model = self._load_model()

    def _resolve_model_path(self, explicit: str | None) -> Path:
        """Resolve the GGUF model path."""
        if explicit:
            p = Path(explicit)
            if p.exists():
                return p

        env_path = os.getenv("QWEN_MODEL_PATH")
        if env_path:
            p = Path(env_path)
            if p.exists():
                return p
            raise FileNotFoundError(f"QWEN_MODEL_PATH not found: {env_path}")

        # Default: look in backend/models/
        backend_dir = Path(__file__).resolve().parents[2]
        models_dir = backend_dir / "models"

        # Try to find any .gguf file
        if models_dir.exists():
            gguf_files = list(models_dir.glob("*.gguf"))
            if gguf_files:
                return max(gguf_files, key=lambda p: p.stat().st_mtime)

        raise FileNotFoundError(
            "No GGUF model found. Set QWEN_MODEL_PATH or place a .gguf file in backend/models/"
        )

    def _load_model(self) -> Llama:
        """Load the GGUF model."""
        logger.info("Loading Qwen GGUF model from %s", self.model_path)
        logger.info("  Context length: %d", self.n_ctx)
        logger.info("  Threads: %d", self.n_threads)

        model = Llama(
            model_path=str(self.model_path),
            n_ctx=self.n_ctx,
            n_threads=self.n_threads,
            n_gpu_layers=0,  # CPU only
            verbose=False,
            logits_all=True,  # Required for logprobs/confidence scores
            use_mmap=False,  # Load full model into RAM for faster inference
            use_mlock=True,  # Lock model in RAM to prevent swapping
            n_batch=2048,  # Larger batch for faster prompt processing
            numa=True,  # Optimize memory access on multi-socket systems
        )
        logger.info("Qwen model loaded successfully!")
        return model

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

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

    # ------------------------------------------------------------------
    # Per report inference
    # ------------------------------------------------------------------

    def _predict_for_single_report(
        self,
        report: PredictionReport,
        items: List[ZebraItem],
    ) -> ReportPrediction:
        # Use training prompt format
        prompt_neg = build_training_prompt_negative(items, report.text)
        prompt_pos = build_training_prompt_positive(items, report.text)

        # Generate responses with logprobs for confidence
        raw_neg, logprobs_neg = self._generate_with_logprobs(prompt_neg)
        raw_pos, logprobs_pos = self._generate_with_logprobs(prompt_pos)

        # Parse JSON responses
        parsed_neg = self._parse_json_or_raise(
            raw_neg, label=f"negative items for report {report.id}"
        )
        parsed_pos = self._parse_json_or_raise(
            raw_pos, label=f"positive items for report {report.id}"
        )

        # Extract items
        negative_ids: Set[str] = {it.id for it in items if it.polarity == "N"}
        positive_ids: Set[str] = {it.id for it in items if it.polarity == "P"}

        # Build confidence maps from logprobs
        conf_map_neg = self._build_confidence_map(raw_neg, logprobs_neg, negative_ids)
        conf_map_pos = self._build_confidence_map(raw_pos, logprobs_pos, positive_ids)

        neg_items = self._extract_single_report_items(
            struct=parsed_neg,
            allowed_item_ids=negative_ids,
            confidence_map=conf_map_neg,
            label=f"negative items for report {report.id}",
        )
        pos_items = self._extract_single_report_items(
            struct=parsed_pos,
            allowed_item_ids=positive_ids,
            confidence_map=conf_map_pos,
            label=f"positive items for report {report.id}",
        )

        merged: Dict[str, ItemResult] = {}
        merged.update(neg_items)
        merged.update(pos_items)

        return ReportPrediction(report_id=report.id, items=merged)

    # ------------------------------------------------------------------
    # Model inference
    # ------------------------------------------------------------------

    def _generate(self, prompt: str) -> str:
        """Generate a response from the model (without logprobs)."""
        output, _ = self._generate_with_logprobs(prompt)
        return output

    def _generate_with_logprobs(self, prompt: str) -> Tuple[str, Optional[Dict]]:
        """Generate a response from the model with logprobs for confidence."""
        messages = [{"role": "user", "content": prompt}]

        response = self.model.create_chat_completion(
            messages=messages,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            stop=["</json>"],  # Stop after JSON closes
            logprobs=True,
            top_logprobs=5,
        )

        output = response["choices"][0]["message"]["content"]
        logprobs = response["choices"][0].get("logprobs")

        # Ensure </json> is included if we stopped there
        if "<json>" in output and "</json>" not in output:
            output += "</json>"

        return output, logprobs

    def _generate_stream(self, prompt: str) -> Generator[str, None, str]:
        """Generate tokens as a stream, yielding each chunk (without logprobs)."""
        messages = [{"role": "user", "content": prompt}]

        full_output = ""
        for chunk in self.model.create_chat_completion(
            messages=messages,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            stop=["</json>"],
            stream=True,
        ):
            delta = chunk["choices"][0]["delta"].get("content", "")
            if delta:
                full_output += delta
                yield delta

        # Ensure </json> tag is included
        if "<json>" in full_output and "</json>" not in full_output:
            yield "</json>"
            full_output += "</json>"

        return full_output

    def generate_stream_with_logprobs(
        self, prompt: str, on_token: callable, max_tokens: Optional[int] = None
    ) -> Tuple[str, List[Dict]]:
        """
        Generate tokens as a stream with logprobs collection.

        Args:
            prompt: The prompt to generate from
            on_token: Callback function called with each token string
            max_tokens: Override for max tokens (default: self.max_tokens)

        Returns:
            Tuple of (full_output, list of logprob entries)
        """
        messages = [{"role": "user", "content": prompt}]
        effective_max_tokens = max_tokens if max_tokens is not None else self.max_tokens

        full_output = ""
        all_logprobs: List[Dict] = []

        for chunk in self.model.create_chat_completion(
            messages=messages,
            max_tokens=effective_max_tokens,
            temperature=self.temperature,
            stop=["</json>"],
            stream=True,
            logprobs=True,
            top_logprobs=5,
        ):
            choice = chunk["choices"][0]
            delta = choice.get("delta", {}).get("content", "")
            logprobs = choice.get("logprobs")

            if delta:
                full_output += delta
                on_token(delta)

            # Collect logprobs for confidence calculation
            if logprobs and "content" in logprobs:
                all_logprobs.extend(logprobs["content"])

        # Ensure </json> tag is included
        if "<json>" in full_output and "</json>" not in full_output:
            on_token("</json>")
            full_output += "</json>"

        return full_output, all_logprobs

    def build_confidence_from_stream_logprobs(
        self, output: str, logprobs_list: List[Dict], item_ids: Set[str]
    ) -> Dict[str, float]:
        """
        Build confidence map from streaming logprobs.

        This is similar to _build_confidence_map but works with the
        list format from streaming (list of token logprob entries).
        """
        if not logprobs_list:
            return {}

        confidence_map: Dict[str, float] = {}

        # Build list of rating token positions with their probabilities
        rating_positions: List[Dict] = []
        for token_info in logprobs_list:
            token = token_info.get("token", "").strip()
            if token in ("0", "1", "2"):
                top_logprobs = token_info.get("top_logprobs", [])
                probs = self._extract_rating_probs(top_logprobs)
                if probs:
                    rating_positions.append({
                        "token": token,
                        "probs": probs,
                    })

        # Match each item to its rating position
        rating_idx = 0
        for item_id in sorted(item_ids):
            pattern = rf'"{re.escape(item_id)}":\s*\{{\s*"rating":\s*(\d)'
            match = re.search(pattern, output)
            if match and rating_idx < len(rating_positions):
                rating = match.group(1)
                pos_info = rating_positions[rating_idx]

                if pos_info["token"] == rating:
                    conf = pos_info["probs"].get(rating, 0.0)
                    confidence_map[item_id] = round(conf, 4)

                rating_idx += 1

        return confidence_map

    def generate_summary(self, prompt: str) -> str:
        """Generate a clinical summary (free-form text, not JSON)."""
        messages = [{"role": "user", "content": prompt}]

        response = self.model.create_chat_completion(
            messages=messages,
            max_tokens=self.max_tokens,
            temperature=0.3,  # Slightly creative for summaries
        )

        return response["choices"][0]["message"]["content"]

    # ------------------------------------------------------------------
    # JSON parsing helpers
    # ------------------------------------------------------------------

    def _parse_json_or_raise(self, raw: str, *, label: str) -> Dict[str, Any]:
        raw_s = (raw or "").strip()
        if not raw_s:
            raise RuntimeError(f"Qwen model returned empty response for {label}")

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

        logger.error("Raw Qwen output (%s): %s", label, raw)
        raise RuntimeError(f"Qwen output for {label} was not valid JSON")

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
    def extract_reasoning(text: str) -> Optional[str]:
        """Extract reasoning from <begruendung> tags in the output."""
        match = re.search(
            r"<begruendung>(.*?)</begruendung>",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if match:
            return match.group(1).strip()
        return None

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

    # ------------------------------------------------------------------
    # Confidence extraction from logprobs
    # ------------------------------------------------------------------

    def _build_confidence_map(
        self,
        output: str,
        logprobs: Optional[Dict],
        item_ids: Set[str],
    ) -> Dict[str, float]:
        """
        Map each item_id to its rating confidence score.

        Strategy:
        1. Parse logprobs to find all positions where "0", "1", or "2" was generated
        2. For each item, find its rating in the output and match to logprob position
        3. Extract the probability of the chosen rating token
        """
        if not logprobs or "content" not in logprobs:
            return {}

        confidence_map: Dict[str, float] = {}
        content = logprobs.get("content", [])

        # Build list of rating token positions with their probabilities
        rating_positions: List[Dict] = []
        for i, token_info in enumerate(content):
            token = token_info.get("token", "").strip()
            if token in ("0", "1", "2"):
                top_logprobs = token_info.get("top_logprobs", [])
                probs = self._extract_rating_probs(top_logprobs)
                if probs:
                    rating_positions.append({
                        "index": i,
                        "token": token,
                        "probs": probs,
                    })

        # Match each item to its rating position
        # Items appear in order in the JSON output, so rating positions should match
        # Sort item_ids to ensure consistent ordering (sets have no guaranteed order)
        rating_idx = 0
        for item_id in sorted(item_ids):
            # Find this item in the output
            pattern = rf'"{re.escape(item_id)}":\s*\{{\s*"rating":\s*(\d)'
            match = re.search(pattern, output)
            if match and rating_idx < len(rating_positions):
                rating = match.group(1)
                pos_info = rating_positions[rating_idx]

                # Verify the token matches the rating we found
                if pos_info["token"] == rating:
                    conf = pos_info["probs"].get(rating, 0.0)
                    confidence_map[item_id] = round(conf, 4)

                rating_idx += 1

        return confidence_map

    def _extract_rating_probs(self, top_logprobs: List[Dict]) -> Dict[str, float]:
        """Extract probabilities for rating tokens (0, 1, 2) from top_logprobs."""
        probs: Dict[str, float] = {}
        for lp in top_logprobs:
            token = lp.get("token", "").strip()
            if token in ("0", "1", "2"):
                logprob = lp.get("logprob", -100)
                probs[token] = math.exp(logprob)
        return probs

    def _extract_single_report_items(
        self,
        struct: Mapping[str, Any],
        allowed_item_ids: Set[str],
        *,
        confidence_map: Optional[Dict[str, float]] = None,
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

        confidence_map = confidence_map or {}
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

            cleaned[item_id] = ItemResult(
                rating=rating,
                evidence=evidence_strings,
                confidence=confidence_map.get(item_id),
            )

        return cleaned

    # ------------------------------------------------------------------
    # Env helpers
    # ------------------------------------------------------------------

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
