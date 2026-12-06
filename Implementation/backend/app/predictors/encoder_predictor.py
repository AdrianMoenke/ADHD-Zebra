"""
backend/app/predictors/encoder_predictor.py

Encoder-based ZEBRA predictor that wraps the custom instruction-based classifier.

This class integrates the fine-tuned encoder model from
``06_Experimentation/custom-model-training`` into the backend API, so that it
can be used as a drop-in replacement for the LLM-based predictor.

High-level behaviour
--------------------
For each school report:
  1. Split the report text into sentences.
  2. For each ZEBRA item (e.g. ``A1a_N``, ``A1a_P``):
       - Build an instruction prompt (definition + examples + sentence) for
         **each** sentence using the same logic as during training.
       - Run the encoder model on all these prompts in a batch.
       - Aggregate per-sentence predictions into a single rating:
           * if any sentence is predicted as 2 -> overall rating 2
           * elif any sentence is predicted as 1 -> overall rating 1
           * else rating 0
       - Collect evidence snippets:
           * sentences whose prediction equals the final rating (for rating>0)
           * limited to a small number of sentences per item.

  3. Return a ``ReportPrediction`` containing, for each item id, an
     :class:`ItemResult` with ``rating`` and ``evidence``.

The goal is to mimic the ZEBRA multi-item behaviour used by clinicians while
re-using the instruction-based single-label classifier as much as possible.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import torch
from transformers import AutoTokenizer, PreTrainedTokenizerBase

from app.predictors.base import ZebraPredictor
from app.schemas.items import ZebraItem
from app.schemas.prediction import ItemResult, PredictionReport, ReportPrediction


class EncoderZebraPredictor(ZebraPredictor):
    """
    ZEBRA predictor that uses the fine-tuned instruction-based encoder model.

    This class mirrors the public API of :class:`LLMZebraPredictor` so it can be
    registered in ``app.main`` and used by the frontend without changes.

    The heavy lifting (instruction formatting, tokenization, model forward) is
    delegated to the components from the custom-model-training package.
    """

    name = "encoder"
    # Defaults tuned for "prefill" UX: prefer fewer false alarms and stable output.
    DEFAULT_THRESHOLD_1 = 0.50
    DEFAULT_THRESHOLD_2 = 0.65
    DEFAULT_PASSES = 5
    DEFAULT_MC_DROPOUT = True
    DEFAULT_MAX_EVIDENCE_PER_ITEM = 2

    def __init__(
        self,
        model_path: str | None = None,
        max_evidence_per_item: int | None = None,
        *,
        threshold_1: float | None = None,
        threshold_2: float | None = None,
        passes: int | None = None,
        mc_dropout: bool | None = None,
    ) -> None:
        """
        Parameters
        ----------
        model_path:
            Optional explicit path to the *final* model directory
            (e.g. ``runs/20251218_094613/final``). If not provided, we derive a
            default from the project layout or from the ``ENCODER_MODEL_DIR``
            environment variable.
        max_evidence_per_item:
            Maximum number of evidence sentences to attach per item.
        threshold_1 / threshold_2:
            Optional probability thresholds (0..1) for class 1 and 2.
            If set, per-sentence predictions are made via thresholds instead of argmax.
            Environment overrides:
              - ENCODER_THRESHOLD_1
              - ENCODER_THRESHOLD_2
        passes:
            Number of forward passes to average over (ensembling). If > 1 and
            mc_dropout is enabled, this becomes MC-dropout.
            Environment override: ENCODER_PASSES
        mc_dropout:
            If true, enables dropout during inference (model.train()) for
            MC-dropout ensembling. Environment override: ENCODER_MC_DROPOUT
        """
        # We import the training package lazily so that the backend still starts
        # even if the experimentation directory is missing in some deployments.
        self._init_training_integration(model_path=model_path)
        resolved_max_evidence = self._resolve_int_env(
            "ENCODER_MAX_EVIDENCE_PER_ITEM",
            max_evidence_per_item,
            default=self.DEFAULT_MAX_EVIDENCE_PER_ITEM,
        )
        if resolved_max_evidence < 0:
            raise ValueError("max_evidence_per_item must be >= 0")
        self.max_evidence_per_item = resolved_max_evidence
        self.threshold_1 = self._resolve_threshold(
            "ENCODER_THRESHOLD_1",
            threshold_1,
            default=self.DEFAULT_THRESHOLD_1,
        )
        self.threshold_2 = self._resolve_threshold(
            "ENCODER_THRESHOLD_2",
            threshold_2,
            default=self.DEFAULT_THRESHOLD_2,
        )
        self.passes = self._resolve_int_env(
            "ENCODER_PASSES",
            passes,
            default=self.DEFAULT_PASSES,
        )
        self.mc_dropout = self._resolve_bool_env(
            "ENCODER_MC_DROPOUT",
            mc_dropout,
            default=self.DEFAULT_MC_DROPOUT,
        )

        if self.passes < 1:
            raise ValueError("passes must be >= 1")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def predict(
        self,
        reports: List[PredictionReport],
        items: List[ZebraItem],
    ) -> List[ReportPrediction]:
        """
        Predict ZEBRA ratings + evidence for each report using the encoder model.
        """
        if not reports:
            return []

        results: List[ReportPrediction] = []
        for report in reports:
            pred = self._predict_for_single_report(report, items)
            results.append(pred)

        return results

    # ------------------------------------------------------------------
    # Internal: model + tokenizer setup
    # ------------------------------------------------------------------

    def _init_training_integration(self, model_path: Optional[str]) -> None:
        """
        Locate and load the fine-tuned instruction-based classifier and helpers.

        This wires together the backend with the experimentation code:
        - adds the custom-model-training root to sys.path
        - imports InstructionBasedClassifier, config utils and data helpers
        - loads labels.yaml and builds a mapping label_name -> label_info
        - loads the tokenizer and model weights
        """
        import sys

        # Assume backend structure: 04_Implementation/backend/app/...
        backend_dir = Path(__file__).resolve().parents[2]
        # Repo root should contain both 04_Implementation and 06_Experimentation.
        # In this project layout, backend_dir == <repo>/04_Implementation/backend.
        env_training_root = os.getenv("ENCODER_TRAINING_ROOT")
        if env_training_root:
            p = Path(env_training_root)
            training_root = p if p.is_absolute() else (backend_dir.parent.parent / p)
        else:
            repo_root = None
            for candidate in [backend_dir, *backend_dir.parents]:
                if (candidate / "06_Experimentation" / "custom-model-training").exists():
                    repo_root = candidate
                    break
            if repo_root is None:
                raise RuntimeError(
                    "Cannot locate repo root (missing 06_Experimentation/custom-model-training). "
                    "Set ENCODER_TRAINING_ROOT to the custom-model-training directory."
                )
            training_root = repo_root / "06_Experimentation" / "custom-model-training"

        if not training_root.exists():
            raise RuntimeError(
                f"Cannot find custom-model-training directory at {training_root}. "
                "Ensure the experimentation package is available on the server."
            )

        # After refactoring, encoder-specific code lives in encoder-training/ subdirectory
        encoder_root = training_root / "encoder-training"
        if not encoder_root.exists():
            raise RuntimeError(
                f"Cannot find encoder-training directory at {encoder_root}. "
                "Ensure the encoder training package is available."
            )

        if str(encoder_root) not in sys.path:
            sys.path.append(str(encoder_root))

        # Now we can import from src.*
        from src.modeling import InstructionBasedClassifier  # type: ignore
        from src.utils import load_yaml, read_config  # type: ignore
        from src.data import (  # type: ignore
            format_instruction,
        )

        self._InstructionBasedClassifier = InstructionBasedClassifier
        self._format_instruction = format_instruction
        self._read_config = read_config
        self._load_yaml = load_yaml

        # Load config + labels
        # config.yaml is in encoder-training/, labels.yaml stays at custom-model-training/
        config_path = encoder_root / "config.yaml"
        labels_path = training_root / "labels.yaml"

        if not config_path.exists():
            raise FileNotFoundError(f"Encoder config.yaml not found at {config_path}")
        if not labels_path.exists():
            raise FileNotFoundError(f"Encoder labels.yaml not found at {labels_path}")

        self._config = read_config(config_path)
        label_cfg = load_yaml(labels_path) or {}
        labels = label_cfg.get("labels", [])
        if not labels:
            raise ValueError("labels.yaml has no labels. Add at least one label entry.")

        # Map label name (e.g. "A1a_N") -> label_info dict
        self._label_by_name: Dict[str, Dict] = {lbl["name"]: lbl for lbl in labels}

        # Determine model directory:
        #  1) explicit model_path arg
        #  2) ENCODER_MODEL_DIR env
        #  3) default to known good checkpoint
        explicit = Path(model_path) if model_path else None
        env_dir = os.getenv("ENCODER_MODEL_DIR")
        default_dir = encoder_root / "runs" / "20251218_094613" / "final"

        model_dir: Path
        if explicit is not None:
            model_dir = explicit if explicit.is_absolute() else encoder_root / explicit
        elif env_dir:
            p = Path(env_dir)
            model_dir = p if p.is_absolute() else encoder_root / p
        else:
            model_dir = default_dir

        if not model_dir.exists():
            raise FileNotFoundError(
                f"Encoder model directory not found: {model_dir}. "
                "Set ENCODER_MODEL_DIR or pass model_path to EncoderZebraPredictor."
            )

        # Device selection
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        # Load tokenizer and model
        self.tokenizer: PreTrainedTokenizerBase = AutoTokenizer.from_pretrained(
            str(model_dir), use_fast=True
        )
        self.model = InstructionBasedClassifier.load(str(model_dir))
        self.model.to(self.device)
        self.model.eval()

        # Cache max_length from config
        self.max_length: int = int(self._config["model"]["max_length"])

    # ------------------------------------------------------------------
    # Per report prediction
    # ------------------------------------------------------------------

    def _predict_for_single_report(
        self,
        report: PredictionReport,
        items: List[ZebraItem],
    ) -> ReportPrediction:
        """
        Run encoder-based inference for a single report.

        We evaluate the report sentence-wise for each item and aggregate.
        """
        # Split report text into candidate evidence sentences
        sentences = self._split_sentences(report.text)
        if not sentences:
            sentences = [report.text.strip()] if report.text.strip() else []

        item_results: Dict[str, ItemResult] = {}

        for item in items:
            item_id = item.id
            label_info = self._label_by_name.get(item_id)
            if label_info is None:
                # No corresponding training label -> default to 0 without evidence
                item_results[item_id] = ItemResult(rating=0, evidence=[])
                continue

            rating, evidence = self._predict_item_for_report(
                report_id=report.id,
                sentences=sentences,
                label_name=item_id,
                label_info=label_info,
            )
            item_results[item_id] = ItemResult(rating=rating, evidence=evidence)

        return ReportPrediction(report_id=report.id, items=item_results)

    def _predict_item_for_report(
        self,
        report_id: str,
        sentences: List[str],
        label_name: str,
        label_info: Dict,
    ) -> tuple[int, List[str]]:
        """
        Predict the rating for a single ZEBRA item for one report.

        Strategy:
          - Build an instruction-based prompt for each sentence.
          - Run the model on all prompts in a batch.
          - Derive a per-sentence class prediction (0/1/2).
          - Aggregate to a single rating via max rule:
               any 2 -> rating 2
               else any 1 -> rating 1
               else 0
          - Evidence: sentences whose predicted class matches the final rating
            (for ratings > 0), up to ``max_evidence_per_item``.
        """
        if not sentences:
            return 0, []

        # Build instruction prompts for each sentence
        instructions: List[str] = []
        kept_sentences: List[str] = []
        for sent in sentences:
            if not sent.strip():
                continue
            prompt = self._format_instruction(
                label_info=label_info,
                sentence=sent,
                max_examples_per_rating=3,
                separator="[SEP]",
            )
            instructions.append(prompt)
            kept_sentences.append(sent)

        if not instructions:
            return 0, []

        # Tokenize all instructions in one batch
        enc = self.tokenizer(
            instructions,
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt",
        )
        input_ids = enc["input_ids"].to(self.device)
        attention_mask = enc["attention_mask"].to(self.device)

        probs_sum: np.ndarray | None = None
        original_training = bool(getattr(self.model, "training", False))
        try:
            if self.mc_dropout and self.passes > 1:
                self.model.train()
            else:
                self.model.eval()

            with torch.inference_mode():
                for _ in range(self.passes):
                    outputs = self.model(input_ids=input_ids, attention_mask=attention_mask)
                    logits_t = outputs["logits"].detach().cpu()  # (num_sentences, 3)
                    probs_t = torch.softmax(logits_t, dim=-1)
                    probs = probs_t.numpy()
                    probs_sum = probs if probs_sum is None else (probs_sum + probs)
        finally:
            # Restore to a stable state for subsequent calls.
            if original_training:
                self.model.train()
            else:
                self.model.eval()

        assert probs_sum is not None
        probs_avg = probs_sum / float(self.passes)

        # Per-sentence class predictions
        preds: np.ndarray
        if self.threshold_1 is None and self.threshold_2 is None:
            preds = np.argmax(probs_avg, axis=1)
        else:
            t1 = float(self.threshold_1 if self.threshold_1 is not None else 0.0)
            t2 = float(self.threshold_2 if self.threshold_2 is not None else 0.0)
            p0 = probs_avg[:, 0]
            p1 = probs_avg[:, 1]
            p2 = probs_avg[:, 2]

            preds = np.zeros(len(p0), dtype=int)
            passes_t2 = p2 >= t2
            passes_t1 = p1 >= t1

            # Fixed threshold logic: removed p >= p0 requirement that blocked class 1
            # When a symptom class passes its threshold, allow prediction even if p0 is higher
            # (clinical screening: better to flag potential symptoms than miss them)

            # Both pass thresholds: pick higher probability (ties go to class 2)
            both_pass = passes_t1 & passes_t2
            only_t1 = passes_t1 & (~passes_t2)
            only_t2 = passes_t2 & (~passes_t1)

            is_2_both = both_pass & (p2 >= p1)
            is_1_both = both_pass & (p1 > p2)

            is_2 = only_t2 | is_2_both
            is_1 = only_t1 | is_1_both

            preds[is_1] = 1
            preds[is_2] = 2

        # Aggregate to a single rating (max rule)
        if np.any(preds == 2):
            rating = 2
        elif np.any(preds == 1):
            rating = 1
        else:
            rating = 0

        # Select evidence sentences: highest-confidence sentences for the final class.
        evidence: List[str] = []
        if rating > 0:
            class_probs = probs_avg[:, rating]
            idxs = np.argsort(-class_probs)
            for idx in idxs:
                if preds[idx] != rating:
                    continue
                sent = kept_sentences[idx].strip()
                if not sent:
                    continue
                evidence.append(sent)
                if len(evidence) >= self.max_evidence_per_item:
                    break

        return int(rating), evidence

    # ------------------------------------------------------------------
    # Sentence splitting helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _split_sentences(text: str) -> List[str]:
        """
        Split German text into individual sentences for per-sentence classification.

        This is a conservative splitter optimized for school report texts:
            - Splits on sentence-ending punctuation (. ? !) followed by whitespace
            - Normalizes internal whitespace to single spaces
            - Filters out fragments shorter than 3 characters

        Args:
            text: Raw report text, possibly with multiple paragraphs.

        Returns:
            List of sentence strings, each suitable for model input.
        """
        if not text:
            return []

        # Normalize whitespace
        cleaned = re.sub(r"\s+", " ", text.strip())

        # Split on punctuation that usually ends a sentence
        parts = re.split(r"(?<=[.!?])\s+", cleaned)

        sentences: List[str] = []
        for part in parts:
            s = part.strip()
            # Skip very short tokens (e.g., stray punctuation)
            if len(s) < 3:
                continue
            sentences.append(s)

        return sentences

    @staticmethod
    def _resolve_bool_env(name: str, explicit: bool | None, default: bool) -> bool:
        """
        Resolve a boolean configuration value with environment override.

        Priority: explicit argument > environment variable > default.
        Truthy env values: "1", "true", "yes", "y", "on" (case-insensitive).
        """
        if explicit is not None:
            return bool(explicit)
        raw = os.getenv(name)
        if raw is None:
            return default
        return raw.strip().lower() in {"1", "true", "yes", "y", "on"}

    @staticmethod
    def _resolve_int_env(name: str, explicit: int | None, default: int) -> int:
        """
        Resolve an integer configuration value with environment override.

        Priority: explicit argument > environment variable > default.
        """
        if explicit is not None:
            return int(explicit)
        raw = os.getenv(name)
        if raw is None or not raw.strip():
            return default
        return int(raw.strip())

    @staticmethod
    def _resolve_threshold(name: str, explicit: float | None, *, default: float) -> float | None:
        """
        Resolve a probability threshold with environment override.

        Priority: explicit argument > environment variable > default.

        Args:
            name: Environment variable name for error messages.
            explicit: Value passed directly to constructor (takes precedence).
            default: Fallback value if neither explicit nor env is set.

        Returns:
            Threshold value in [0, 1], or None if explicitly disabled.

        Raises:
            ValueError: If the resolved value is outside [0, 1].

        Special env values that disable thresholding:
            "none", "null", "off", "disable", "disabled"
        """
        if explicit is not None:
            v = float(explicit)
            if not (0.0 <= v <= 1.0):
                raise ValueError(f"{name} must be in [0, 1], got {v}")
            return v

        raw = os.getenv(name)
        if raw is None or not raw.strip():
            return float(default)
        if raw.strip().lower() in {"none", "null", "off", "disable", "disabled"}:
            return None
        v = float(raw.strip())
        if not (0.0 <= v <= 1.0):
            raise ValueError(f"{name} must be in [0, 1], got {v}")
        return v
