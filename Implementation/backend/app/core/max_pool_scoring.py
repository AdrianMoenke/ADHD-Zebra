import re
from typing import Iterable, List

from app.schemas.report import Annotation, ValenceType
from app.core.labels import (
    SYMPTOM_DEFINITIONS,
    COMPETENCE_DEFINITIONS,
)


_TRAILING_SCORE = re.compile(r"\s*\([^()]*(?:\)|$)")


def annotation_labels(annotation: Annotation, allowed_labels: Iterable[str]) -> list[str]:
    """Return every valid label stored in an annotation's pipe-separated field.

    The LLM may return up to three labels for one sentence.  Older scoring code
    only kept the first label and silently discarded the remaining evidence.
    """
    allowed = set(allowed_labels)
    raw = getattr(annotation, "subcategory", None)
    if not raw or raw.strip() == "-":
        return []

    labels: list[str] = []
    for part in raw.split("|"):
        label = _TRAILING_SCORE.sub("", part).strip()
        if label in allowed and label not in labels:
            labels.append(label)
    return labels


def aggregate_criterion_ratings(
    annotations: List[Annotation],
) -> tuple[dict[str, int], dict[str, int]]:
    """Max-pool all returned sentence labels into criterion-level ratings."""
    symptom_buckets = {key: 0 for key in SYMPTOM_DEFINITIONS}
    competence_buckets = {key: 0 for key in COMPETENCE_DEFINITIONS}

    for annotation in annotations:
        if annotation.type == ValenceType.SYMPTOM:
            points = 2 if annotation.severity >= 2 else 1
            for label in annotation_labels(annotation, symptom_buckets):
                symptom_buckets[label] = max(symptom_buckets[label], points)
        elif annotation.type == ValenceType.COMPETENCE:
            for label in annotation_labels(annotation, competence_buckets):
                competence_buckets[label] = 1

    return symptom_buckets, competence_buckets


def calculate_study_score_mvp(annotations: List[Annotation]) -> tuple[float, float]:
    """
    Berechnet Scores basierend auf der Waltereit-Studie (Max-Pooling pro Kriterium).
    Max Symptom Score = 22. Max Kompetenz Score = 11.
    """
    symptom_buckets, competence_buckets = aggregate_criterion_ratings(annotations)

    return float(sum(symptom_buckets.values())), float(sum(competence_buckets.values()))
