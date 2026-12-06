"""
backend/app/predictors/t5_predictor.py

T5-based ZEBRA predictor that runs a locally fine-tuned seq2seq model.
It mirrors the LLM predictor workflow: one prompt for negative items and
one prompt for positive items, then merges the results.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Set

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, BitsAndBytesConfig

try:
    from peft import PeftModel
except Exception:  # pragma: no cover
    PeftModel = None  # type: ignore[assignment]

from app.predictors.base import ZebraPredictor
from app.schemas.items import ZebraItem
from app.schemas.prediction import ItemResult, PredictionReport, ReportPrediction
from app.prompting import build_negative_prompt, build_positive_prompt

logger = logging.getLogger(__name__)


class T5ZebraPredictor(ZebraPredictor):
    """
    ZEBRA predictor that uses a local seq2seq model (T5Gemma or compatible).

    The model is prompted twice per report (negative and positive items) to
    match the training setup in custom-model-training/t5-training.
    """

    name = "t5"

    DEFAULT_MAX_INPUT_LENGTH = 4096
    DEFAULT_MAX_NEW_TOKENS = 2048
    DEFAULT_NUM_BEAMS = 1
    DEFAULT_DO_SAMPLE = False
    DEFAULT_TEMPERATURE = 1.0
    DEFAULT_INCLUDE_REASONING = False
    DEFAULT_REASONING_TAG = "begruendung"
    DEFAULT_JSON_TAG = "json"
    DEFAULT_LOAD_IN_4BIT = False
    DEFAULT_LOAD_IN_8BIT = False

    def __init__(
        self,
        model_path: str | None = None,
        *,
        include_reasoning: bool | None = None,
        max_input_length: int | None = None,
        max_new_tokens: int | None = None,
        do_sample: bool | None = None,
        num_beams: int | None = None,
        temperature: float | None = None,
        load_in_4bit: bool | None = None,
        load_in_8bit: bool | None = None,
    ) -> None:
        training_root = self._resolve_training_root(os.getenv("T5_TRAINING_ROOT"))
        model_dir = self._resolve_model_dir(model_path, training_root)

        self.include_reasoning = self._resolve_bool_env(
            "T5_INCLUDE_REASONING",
            include_reasoning,
            default=self.DEFAULT_INCLUDE_REASONING,
        )
        self.reasoning_tag = os.getenv("T5_REASONING_TAG", self.DEFAULT_REASONING_TAG)
        self.json_tag = os.getenv("T5_JSON_TAG", self.DEFAULT_JSON_TAG)

        self.max_input_length = self._resolve_int_env(
            "T5_MAX_INPUT_LENGTH",
            max_input_length,
            default=self.DEFAULT_MAX_INPUT_LENGTH,
        )
        self.max_new_tokens = self._resolve_int_env(
            "T5_MAX_NEW_TOKENS",
            max_new_tokens,
            default=self.DEFAULT_MAX_NEW_TOKENS,
        )
        self.do_sample = self._resolve_bool_env(
            "T5_DO_SAMPLE",
            do_sample,
            default=self.DEFAULT_DO_SAMPLE,
        )
        self.num_beams = self._resolve_int_env(
            "T5_NUM_BEAMS",
            num_beams,
            default=self.DEFAULT_NUM_BEAMS,
        )
        self.temperature = self._resolve_float_env(
            "T5_TEMPERATURE",
            temperature,
            default=self.DEFAULT_TEMPERATURE,
        )

        use_4bit = self._resolve_bool_env(
            "T5_LOAD_IN_4BIT",
            load_in_4bit,
            default=self.DEFAULT_LOAD_IN_4BIT,
        )
        use_8bit = self._resolve_bool_env(
            "T5_LOAD_IN_8BIT",
            load_in_8bit,
            default=self.DEFAULT_LOAD_IN_8BIT,
        )
        if use_4bit and use_8bit:
            raise ValueError("T5_LOAD_IN_4BIT and T5_LOAD_IN_8BIT are mutually exclusive.")

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model, self.tokenizer = self._load_model(
            model_dir=model_dir,
            load_in_4bit=use_4bit,
            load_in_8bit=use_8bit,
        )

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
        prompt_neg = build_negative_prompt(
            items=items,
            report_text=report.text,
            report_id=report.id,
        )
        prompt_pos = build_positive_prompt(
            items=items,
            report_text=report.text,
            report_id=report.id,
        )

        prompt_neg = self._rewrite_output_instructions(prompt_neg, self.include_reasoning)
        prompt_pos = self._rewrite_output_instructions(prompt_pos, self.include_reasoning)

        raw_neg = self._generate(prompt_neg)
        raw_pos = self._generate(prompt_pos)

        parsed_neg = self._parse_json_or_raise(raw_neg, label=f"negative items for report {report.id}")
        parsed_pos = self._parse_json_or_raise(raw_pos, label=f"positive items for report {report.id}")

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

    # ------------------------------------------------------------------
    # Model + prompt helpers
    # ------------------------------------------------------------------

    def _generate(self, prompt: str) -> str:
        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=self.max_input_length,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        gen_kwargs = {
            "max_new_tokens": self.max_new_tokens,
            "num_beams": self.num_beams,
            "do_sample": self.do_sample,
            "pad_token_id": self.tokenizer.pad_token_id,
            "eos_token_id": self.tokenizer.eos_token_id,
        }
        if self.do_sample:
            gen_kwargs["temperature"] = self.temperature

        with torch.inference_mode():
            outputs = self.model.generate(**inputs, **gen_kwargs)

        return self.tokenizer.decode(outputs[0], skip_special_tokens=True)

    def _rewrite_output_instructions(self, prompt: str, include_reasoning: bool) -> str:
        base = prompt.rstrip()
        json_template = (
            f"<{self.json_tag}>\n"
            '{"report_id": "<report_id>", "items": {"<item_id>": {"rating": <int>, "evidence": ["Zitat"]}}}\n'
            f"</{self.json_tag}>"
        )
        if include_reasoning:
            reasoning_block = f"<{self.reasoning_tag}>\n...\n</{self.reasoning_tag}>"
            instruction = "Gib zuerst die Begruendung und danach den JSON-Block aus."
            block = f"AUSGABEFORMAT:\n{reasoning_block}\n\n{json_template}\n{instruction}"
        else:
            instruction = "Gib nur den JSON-Block aus, keine Begruendung."
            block = f"AUSGABEFORMAT:\n{json_template}\n{instruction}"

        pattern = re.compile(
            r"GIB\\s+NUR\\s+VALIDES\\s+JSON.*?(?=\\n\\n(?:ITEMS\\b|ITEMS ZUR ANALYSE\\b|ITEMS:|ITEMS ZUR ANALYSE:|ZEUGNISTEXT:|TEXT:))",
            re.DOTALL | re.IGNORECASE,
        )
        if pattern.search(base):
            return pattern.sub(block + "\n\n", base, count=1)

        marker = "AUSGABEFORMAT:"
        idx = base.find(marker)
        if idx != -1:
            head = base[:idx].rstrip()
            return f"{head}\n\n{block}"

        marker = "Gib NUR valides JSON zurück"
        idx = base.find(marker)
        if idx != -1:
            head = base[:idx].rstrip()
            return f"{head}\n\n{block}"

        return f"{base}\n\n{block}"

    # ------------------------------------------------------------------
    # JSON parsing helpers
    # ------------------------------------------------------------------

    def _parse_json_or_raise(self, raw: str, *, label: str) -> Dict[str, Any]:
        raw_s = (raw or "").strip()
        if not raw_s:
            raise RuntimeError(f"T5 model returned empty response for {label}")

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

        print(f"\n===== RAW T5 OUTPUT ({label}) =====")
        print(raw)
        print("=========== END RAW ===========\n")
        raise RuntimeError(f"T5 output for {label} was not valid JSON")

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

    # ------------------------------------------------------------------
    # Model loading helpers
    # ------------------------------------------------------------------

    def _resolve_training_root(self, explicit: Optional[str]) -> Path:
        backend_dir = Path(__file__).resolve().parents[2]
        if explicit:
            p = Path(explicit)
            return p if p.is_absolute() else (backend_dir.parent.parent / p)

        for candidate in [backend_dir, *backend_dir.parents]:
            maybe = candidate / "06_Experimentation" / "custom-model-training"
            if maybe.exists():
                return maybe

        raise RuntimeError(
            "Cannot locate custom-model-training. Set T5_TRAINING_ROOT to the directory."
        )

    def _resolve_model_dir(self, model_path: Optional[str], training_root: Path) -> Path:
        t5_root = training_root / "t5-training"
        explicit = Path(model_path) if model_path else None
        env_dir = os.getenv("T5_MODEL_DIR")

        if explicit is not None:
            model_dir = explicit if explicit.is_absolute() else t5_root / explicit
        elif env_dir:
            p = Path(env_dir)
            model_dir = p if p.is_absolute() else t5_root / p
        else:
            model_dir = self._find_latest_model_dir(t5_root / "runs")

        if not model_dir.exists():
            raise FileNotFoundError(
                f"T5 model directory not found: {model_dir}. Set T5_MODEL_DIR."
            )
        return model_dir

    @staticmethod
    def _find_latest_model_dir(runs_dir: Path) -> Path:
        if not runs_dir.exists():
            raise FileNotFoundError(f"Runs directory not found: {runs_dir}")

        candidates: List[Path] = []
        for run_dir in runs_dir.iterdir():
            if not run_dir.is_dir():
                continue
            final_dir = run_dir / "final"
            if final_dir.exists():
                candidates.append(final_dir)

        if not candidates:
            raise FileNotFoundError(
                f"No model checkpoints found under {runs_dir}. Set T5_MODEL_DIR."
            )
        return max(candidates, key=lambda p: p.stat().st_mtime)

    def _load_model(
        self,
        *,
        model_dir: Path,
        load_in_4bit: bool,
        load_in_8bit: bool,
    ) -> tuple[Any, Any]:
        logger.info("Loading T5 model from %s", model_dir)
        tokenizer = AutoTokenizer.from_pretrained(str(model_dir), use_fast=True)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token

        quant_config = None
        if load_in_4bit or load_in_8bit:
            try:
                if load_in_4bit:
                    quant_config = BitsAndBytesConfig(
                        load_in_4bit=True,
                        bnb_4bit_quant_type="nf4",
                        bnb_4bit_use_double_quant=True,
                        bnb_4bit_compute_dtype=torch.bfloat16,
                    )
                else:
                    quant_config = BitsAndBytesConfig(load_in_8bit=True)
            except Exception as exc:  # pragma: no cover
                logger.warning("Disabling quantization: %s", exc)
                quant_config = None

        device_map = "auto" if quant_config is not None else None

        adapter_config = model_dir / "adapter_config.json"
        if adapter_config.exists():
            if PeftModel is None:
                raise RuntimeError("peft is required to load adapter models")
            with open(adapter_config, "r", encoding="utf-8") as f:
                adapter_cfg = json.load(f)
            base_model_name = adapter_cfg.get("base_model_name_or_path")
            if not base_model_name:
                raise RuntimeError("adapter_config.json missing base_model_name_or_path")

            base_model = AutoModelForSeq2SeqLM.from_pretrained(
                base_model_name,
                quantization_config=quant_config,
                device_map=device_map,
                trust_remote_code=True,
            )
            model = PeftModel.from_pretrained(base_model, str(model_dir))
        else:
            model = AutoModelForSeq2SeqLM.from_pretrained(
                str(model_dir),
                quantization_config=quant_config,
                device_map=device_map,
                trust_remote_code=True,
            )

        if quant_config is None:
            model.to(self.device)
        model.eval()
        return model, tokenizer

    @staticmethod
    def _resolve_bool_env(name: str, explicit: bool | None, default: bool) -> bool:
        if explicit is not None:
            return bool(explicit)
        raw = os.getenv(name)
        if raw is None:
            return default
        return raw.strip().lower() in {"1", "true", "yes", "y", "on"}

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
