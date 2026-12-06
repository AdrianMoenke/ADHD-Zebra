# backend/app/predictors/llm_predictor.py
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, Iterable, List, Mapping, Set

from app.predictors.base import ZebraPredictor
from app.schemas.items import ZebraItem
from app.schemas.prediction import PredictionReport, ReportPrediction, ItemResult
from app.llm_client import LLMClient
from app.prompting import build_negative_prompt, build_positive_prompt


class LLMZebraPredictor(ZebraPredictor):
    """
    ZEBRA predictor that uses a large language model to infer, for each report:
      - a discrete rating per item
      - supporting evidence snippets per item

    Design:

    * Each school report is analysed in isolation.
      For every report we send two prompts to the LLM:
        - one prompt for all negative items (symptoms)
        - one prompt for all positive items (competencies)

    * This avoids huge prompts that contain many reports and keeps JSON parsing
      simple and robust.

    * Reports are processed in a small thread pool so that multiple LLM calls
      can run in parallel without changing the public API.
    """

    name = "llm"

    def __init__(self, llm_client: LLMClient) -> None:
        """
        Create a new LLM based ZEBRA predictor.

        Parameters
        ----------
        llm_client:
            Concrete implementation of :class:`LLMClient` that wraps the
            actual provider (OpenAI, dummy client, etc.).
        """
        self.llm = llm_client

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def predict(
        self,
        reports: List[PredictionReport],
        items: List[ZebraItem],
    ) -> List[ReportPrediction]:
        """
        Predict ZEBRA ratings and evidence for each report.

        This method is synchronous to match the abstract base class, but
        internally uses a thread pool so several reports can be analysed in
        parallel.

        Parameters
        ----------
        reports:
            List of input reports (id plus raw text).
        items:
            Full list of ZEBRA item definitions loaded from ``zebra_items.json``.

        Returns
        -------
        List[ReportPrediction]
            One prediction object per report, in the same order as the input
            list.
        """
        if not reports:
            return []

        # We use a small pool to avoid sending too many requests at once.
        # The LLM client is thread safe, so this is fine.
        max_workers = min(4, len(reports))

        def worker(report: PredictionReport) -> ReportPrediction:
            return self._predict_for_single_report(report, items)

        predictions_by_id: Dict[str, ReportPrediction] = {}

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(worker, r): r.id for r in reports}
            for fut in as_completed(futures):
                prediction = fut.result()
                predictions_by_id[prediction.report_id] = prediction

        # Preserve the original ordering of reports
        ordered: List[ReportPrediction] = [
            predictions_by_id[r.id] for r in reports if r.id in predictions_by_id
        ]
        return ordered

    # ------------------------------------------------------------------
    # Per report prediction
    # ------------------------------------------------------------------

    def _predict_for_single_report(
        self,
        report: PredictionReport,
        items: List[ZebraItem],
    ) -> ReportPrediction:
        """
        Run the full LLM workflow for a single report.

        Steps:
        1. Build a negative prompt and a positive prompt for this report.
        2. Call the LLM twice (negative and positive).
        3. Parse the JSON into item level structures.
        4. Merge negative and positive item results into one mapping.
        """
        # Build prompts using the shared prompting helpers.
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

        # Call LLM once for negatives, once for positives.
        raw_neg = self.llm.complete(prompt_neg)
        raw_pos = self.llm.complete(prompt_pos)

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

        return ReportPrediction(
            report_id=report.id,
            items=merged,
        )

    # ------------------------------------------------------------------
    # JSON parsing helpers
    # ------------------------------------------------------------------

    def _fix_trailing_commas(self, json_str: str) -> str:
        """
        Remove trailing commas in JSON objects and arrays.
        
        LLMs often produce JSON with trailing commas like:
        {"items": {"A1": {...},}}  <-- trailing comma before }
        
        This is invalid JSON but easy to fix.
        """
        # Remove trailing commas before } or ]
        # Pattern matches: comma, optional whitespace, then } or ]
        fixed = re.sub(r',(\s*[}\]])', r'\1', json_str)
        return self._remove_comments(fixed)

    def _parse_json_or_raise(self, raw: str, *, label: str) -> Dict[str, Any]:
        """
        Parse an LLM response as JSON.

        The LLM is instructed to return pure JSON, but this helper is defensive
        and also handles the case where the model wraps the JSON in additional
        text or includes trailing commas.

        Parameters
        ----------
        raw:
            Raw string returned by :meth:`LLMClient.complete`.
        label:
            Human readable label used in error messages and debug output.

        Returns
        -------
        dict
            Parsed JSON payload.

        Raises
        ------
        RuntimeError
            If no valid JSON object can be extracted from ``raw``.
        """
        raw_s = (raw or "").strip()
        if not raw_s:
            raise RuntimeError(f"LLM returned empty response for {label}")

        # First attempt: assume the entire string is JSON.
        try:
            return json.loads(raw_s)
        except json.JSONDecodeError:
            pass

        # Second attempt: fix trailing commas and try again
        fixed = self._fix_trailing_commas(raw_s)
        try:
            return json.loads(fixed)
        except json.JSONDecodeError:
            pass

        # Third attempt: cut out the first {...} block and parse that.
        start = raw_s.find("{")
        end = raw_s.rfind("}")
        if start != -1 and end != -1 and end > start:
            candidate = raw_s[start : end + 1]
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass
            
            # Try with trailing comma fix on the extracted block
            fixed_candidate = self._fix_trailing_commas(candidate)
            try:
                return json.loads(fixed_candidate)
            except json.JSONDecodeError:
                pass

        # If all attempts fail we print the raw content for debugging and
        # raise an explicit error so the caller sees what went wrong.
        print(f"\n===== RAW LLM OUTPUT ({label}) =====")
        print(raw)
        print("=========== END RAW ===========\n")
        raise RuntimeError(f"LLM output for {label} was not valid JSON")

        # add a function that also removes coments that might have been added to the json by the llm
    def _remove_comments(self, json_str: str) -> str:
        return re.sub(r'//.*', '', json_str)

    def _extract_single_report_items(
        self,
        struct: Mapping[str, Any],
        allowed_item_ids: Set[str],
        *,
        label: str,
    ) -> Dict[str, ItemResult]:
        """
        Convert the parsed JSON for one report into a mapping of
        ``item_id -> ItemResult``.

        Expected JSON shape (see ``build_negative_prompt`` and
        ``build_positive_prompt``):

        {
          "report_id": "<id>",
          "items": {
            "<item_id>": {
              "rating": <int>,
              "evidence": ["...", "..."]
            },
            ...
          }
        }

        Parameters
        ----------
        struct:
            Parsed JSON object (one report).
        allowed_item_ids:
            Set of item ids that are relevant in this call (either only
            negative or only positive items).
        label:
            Human readable label for error messages.

        Returns
        -------
        Dict[str, ItemResult]
            Mapping from item id to rating and evidence.
        """
        items_raw = struct.get("items")
        if not isinstance(items_raw, Mapping):
            raise RuntimeError(
                f"Parsed JSON for {label} does not contain a valid 'items' object"
            )

        cleaned: Dict[str, ItemResult] = {}

        for item_id, item_obj in items_raw.items():
            # Ignore unknown item ids so the backend remains robust when
            # the model hallucinates ids.
            if item_id not in allowed_item_ids:
                continue

            if not isinstance(item_obj, Mapping):
                continue

            rating_raw = item_obj.get("rating")
            evidence_raw = item_obj.get("evidence", [])

            try:
                rating = int(rating_raw)
            except (TypeError, ValueError):
                # If the rating cannot be coerced into an int, skip this item.
                continue

            if not isinstance(evidence_raw, list):
                evidence_raw = []

            evidence_strings = [str(e) for e in evidence_raw if isinstance(e, str)]

            cleaned[item_id] = ItemResult(
                rating=rating,
                evidence=evidence_strings,
            )

        return cleaned

    # ------------------------------------------------------------------
    # Legacy helper (currently unused)
    # ------------------------------------------------------------------

    def _extract_predictions(  # type: ignore[unused-argument]
        self,
        struct: Mapping[str, Any],
        allowed_report_ids: Set[str],
        allowed_item_ids: Set[str],
        *,
        label: str,
    ) -> Dict[str, Dict[str, ItemResult]]:
        """
        Legacy helper kept for backwards compatibility.

        Currently the predictor works on one report per LLM call and uses
        :meth:`_extract_single_report_items` instead. This method is kept in
        place so older experimental code still imports correctly, but it is
        no longer used by the main workflow.
        """
        raise NotImplementedError(
            "Multi report extraction is no longer used. "
            "The predictor now works per report."
        )
