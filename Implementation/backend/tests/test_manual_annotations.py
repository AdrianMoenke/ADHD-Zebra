"""Manuelle Annotationen aus der Textauswahl im Details-Tab (create_annotation_in_store)."""
from uuid import uuid4

import pytest

from app.core import services
from app.schemas.report import (
    AnalysisCategory,
    AnalysisContent,
    Annotation,
    FileFormat,
    SingleFileResult,
    ValenceType,
    YearMetric,
)

TEXT = "Er arbeitet sorgfältig. Er ist oft unruhig und stört den Unterricht."
FIRST_END = TEXT.index(".") + 1


def model_annotation(start, end, category, type_, severity, subcategory="-"):
    return Annotation(
        id=uuid4(),
        start_offset=start,
        end_offset=end,
        text_segment=TEXT[start:end],
        category=category,
        subcategory=subcategory,
        type=type_,
        severity=severity,
        confidence=0.8,
    )


@pytest.fixture
def file_id():
    """Zwei Sätze wie aus der Satz-Pipeline: eine Kompetenz, ein irrelevanter Satz."""
    fid = uuid4()
    annotations = [
        model_annotation(0, FIRST_END, AnalysisCategory.COMPETENCE, ValenceType.COMPETENCE, 1, "Sorgfältiges Arbeiten"),
        model_annotation(FIRST_END + 1, len(TEXT), AnalysisCategory.IRRELEVANT, ValenceType.IRRELEVANT, 0),
    ]
    stored = FileFormat(
        session_id=uuid4(),
        filename="zeugnis.txt",
        text_content=TEXT,
        status="done",
        progress=100,
        meta_year=1,
        meta_is_half_year=False,
    )
    stored.result = SingleFileResult(
        file_id=fid,
        filename="zeugnis.txt",
        content=AnalysisContent(full_text=TEXT, annotations=annotations),
        file_metrics=YearMetric(year=1, competence_score=1.0),
    )
    services.file_store[fid] = stored
    yield fid
    del services.file_store[fid]


def mark(fid, passage, **labels):
    """Simuliert eine Markierung im Text; Standard ist ein klinisches Symptom."""
    start = TEXT.index(passage)
    data = {
        "start_offset": start,
        "end_offset": start + len(passage),
        "text_segment": passage,
        "category": AnalysisCategory.SYMPTOM,
        "subcategory": "Hyperaktivität",
        "type": ValenceType.SYMPTOM,
        "severity": 2,
        **labels,
    }
    return services.create_annotation_in_store(fid, data)


def segments(result):
    return sorted(
        (a.start_offset, a.text_segment, a.category.value)
        for a in result.content.annotations
    )


def test_marking_inside_a_sentence_splits_it(file_id):
    original_id = services.file_store[file_id].result.content.annotations[1].id

    result, _ = mark(file_id, "oft unruhig")

    assert [(text, cat) for _, text, cat in segments(result)] == [
        ("Er arbeitet sorgfältig.", "Competence"),
        ("Er ist", "Irrelevant"),
        ("oft unruhig", "Symptom"),
        ("und stört den Unterricht.", "Irrelevant"),
    ]
    remainders = [a for a in result.content.annotations if a.category == AnalysisCategory.IRRELEVANT]
    assert remainders[0].id == original_id
    assert remainders[1].id != original_id
    for ann in result.content.annotations:
        assert TEXT[ann.start_offset:ann.end_offset] == ann.text_segment


def test_marking_across_sentences_trims_both_and_strips_whitespace(file_id):
    result, _ = mark(file_id, " sorgfältig. Er ist ", category=AnalysisCategory.IRRELEVANT,
                     type=ValenceType.IRRELEVANT, severity=0, subcategory="-")

    assert [(text, cat) for _, text, cat in segments(result)] == [
        ("Er arbeitet", "Competence"),
        ("sorgfältig. Er ist", "Irrelevant"),
        ("oft unruhig und stört den Unterricht.", "Irrelevant"),
    ]


def test_covering_a_whole_annotation_replaces_it(file_id):
    result, _ = mark(file_id, "Er arbeitet sorgfältig.", category=AnalysisCategory.IRRELEVANT,
                     type=ValenceType.IRRELEVANT, severity=0, subcategory="-")

    first_sentence = [a for a in result.content.annotations if a.start_offset < FIRST_END]
    assert len(first_sentence) == 1
    assert first_sentence[0].is_manual_correction
    assert result.file_metrics.competence_score == 0


def test_punctuation_only_remainder_is_dropped(file_id):
    result, _ = mark(file_id, "Er arbeitet sorgfältig", category=AnalysisCategory.IRRELEVANT,
                     type=ValenceType.IRRELEVANT, severity=0, subcategory="-")

    assert [text for start, text, _ in segments(result) if start < FIRST_END] == ["Er arbeitet sorgfältig"]


def test_scores_are_recalculated(file_id):
    result, _ = mark(file_id, "oft unruhig")

    assert result.file_metrics.symptom_score == 2
    assert result.file_metrics.competence_score == 1


def test_deleting_an_annotation_unmarks_the_passage(file_id):
    competence = services.file_store[file_id].result.content.annotations[0]

    result, _ = services.delete_annotation_in_store(file_id, competence.id)

    assert [a.text_segment for a in result.content.annotations] == [TEXT[FIRST_END + 1:]]
    assert result.file_metrics.competence_score == 0


def test_deleting_a_manual_annotation_reverts_its_score(file_id):
    result, _ = mark(file_id, "oft unruhig")
    manual = next(a for a in result.content.annotations if a.text_segment == "oft unruhig")

    result, _ = services.delete_annotation_in_store(file_id, manual.id)

    assert "oft unruhig" not in [a.text_segment for a in result.content.annotations]
    assert result.file_metrics.symptom_score == 0


def test_deleting_an_unknown_annotation_is_rejected(file_id):
    result, _ = services.delete_annotation_in_store(file_id, uuid4())

    assert result is None
    assert len(services.file_store[file_id].result.content.annotations) == 2


def test_whitespace_only_selection_is_rejected(file_id):
    start = FIRST_END
    result, _ = services.create_annotation_in_store(file_id, {
        "start_offset": start,
        "end_offset": start + 1,
        "text_segment": " ",
        "category": AnalysisCategory.IRRELEVANT,
        "subcategory": "-",
        "type": ValenceType.IRRELEVANT,
        "severity": 0,
    })

    assert result is None
    assert len(services.file_store[file_id].result.content.annotations) == 2
