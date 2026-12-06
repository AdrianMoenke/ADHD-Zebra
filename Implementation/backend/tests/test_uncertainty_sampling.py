import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.ml.ki_toolbox_client import KiToolboxError


def answer(*categories, confidence=0.8):
    """LLM-Antwort im Format von _build_messages, eine Kategorie pro Satz."""
    return json.dumps({"items": [
        {"index": i, "category": category, "severity": 1, "confidence": confidence, "subcategories": []}
        for i, category in enumerate(categories)
    ]})


class FakeClient:
    """Ersetzt die KI-Toolbox und protokolliert, wie angefragt wurde."""

    def __init__(self, batch_answers=(), single_answer=None, reject_n=False, fail_singles=False):
        self.batch_answers = list(batch_answers)
        self.single_answer = single_answer
        self.reject_n = reject_n
        self.fail_singles = fail_singles
        self.sample_requests = []
        self.single_seeds = []

    def chat_samples(self, messages, n, temperature, seed=None, **kwargs):
        self.sample_requests.append({"n": n, "temperature": temperature, "seed": seed})
        if self.reject_n:
            raise KiToolboxError("KI-Toolbox HTTP 400 (chat/completions): Modellkennung und Anfrageparameter pruefen.")
        return list(self.batch_answers)

    def chat(self, messages, temperature=0.0, seed=None, **kwargs):
        self.single_seeds.append(seed)
        if self.fail_singles:
            raise KiToolboxError("KI-Toolbox HTTP 429 (chat/completions): API-Limit erreicht; spaeter erneut versuchen.")
        return self.single_answer


@pytest.fixture
def inference_llm(monkeypatch):
    monkeypatch.setenv("KI_TOOLBOX_API_KEY", "test-token-never-print")
    from app.ml import inference_llm

    return inference_llm


@pytest.fixture
def engine(inference_llm):
    engine = inference_llm.ADHDInference()
    engine.uncertainty_samples = 5
    engine.uncertainty_temperature = 0.7
    engine.uncertainty_seed = 100
    engine.max_workers = 3
    return engine


def test_samples_come_from_one_request_with_fixed_seed(engine):
    engine.client = FakeClient(batch_answers=[answer("SYMPTOM", "COMPETENCE")] * 4 + [answer("IRRELEVANT", "COMPETENCE")])
    first, second = engine._classify_batch_stochastic(["Satz eins.", "Satz zwei."])
    assert engine.client.sample_requests == [{"n": 5, "temperature": 0.7, "seed": 100}]
    assert engine.client.single_seeds == []
    assert (first["category"], first["consistency"], first["parse_failures"]) == ("SYMPTOM", 0.8, 0)
    assert (second["category"], second["consistency"]) == ("COMPETENCE", 1.0)


def test_confidence_combines_agreement_and_self_assessment_of_the_majority(engine):
    engine.client = FakeClient(batch_answers=[
        answer("SYMPTOM", confidence=0.9), answer("SYMPTOM", confidence=0.9),
        answer("SYMPTOM", confidence=0.8), answer("SYMPTOM", confidence=0.8),
        answer("IRRELEVANT", confidence=0.95),
    ])
    (item,) = engine._classify_batch_stochastic(["Ein Satz."])
    assert item["consistency"] == 0.8
    assert item["self_confidence"] == pytest.approx(0.85)  # nur die vier SYMPTOM-Runs
    assert item["confidence"] == pytest.approx(0.765)      # 0.85 × (1 − 0.5 × 0.2): eine Gegenstimme, −10 %


def test_unanimous_samples_keep_the_self_assessment(engine):
    engine.client = FakeClient(batch_answers=[answer("COMPETENCE", confidence=0.86)] * 5)
    (item,) = engine._classify_batch_stochastic(["Ein Satz."])
    assert item["confidence"] == pytest.approx(0.86)


def test_missing_samples_are_fetched_individually_with_consecutive_seeds(engine):
    engine.client = FakeClient(batch_answers=[answer("SYMPTOM", "IRRELEVANT")],
                               single_answer=answer("SYMPTOM", "COMPETENCE"))
    first, second = engine._classify_batch_stochastic(["Satz eins.", "Satz zwei."])
    assert sorted(engine.client.single_seeds) == [101, 102, 103, 104]
    assert (first["consistency"], second["category"], second["consistency"]) == (1.0, "COMPETENCE", 0.8)


def test_rejected_n_parameter_falls_back_to_single_requests(engine):
    engine.client = FakeClient(reject_n=True, single_answer=answer("COMPETENCE"))
    (item,) = engine._classify_batch_stochastic(["Ein Satz."])
    assert sorted(engine.client.single_seeds) == [100, 101, 102, 103, 104]
    assert (item["category"], item["consistency"], item["parse_failures"]) == ("COMPETENCE", 1.0, 0)


def test_unreadable_samples_count_as_failures_not_as_disagreement(engine):
    broken_severity = json.dumps({"items": [{"index": 0, "category": "IRRELEVANT", "severity": "hoch"}]})
    engine.client = FakeClient(batch_answers=[answer("symptom"), answer("SYMPTOM"), answer("Symptom"),
                                              "kein JSON", broken_severity])
    (item,) = engine._classify_batch_stochastic(["Ein Satz."])
    assert (item["category"], item["consistency"], item["parse_failures"]) == ("SYMPTOM", 1.0, 2)


def test_analysis_fails_visibly_when_no_sample_is_usable(engine):
    engine.client = FakeClient(reject_n=True, fail_singles=True)
    with pytest.raises(KiToolboxError, match="429"):
        engine._classify_batch_stochastic(["Ein Satz."])


def fake_nlp(text):
    return SimpleNamespace(sents=[SimpleNamespace(text=text, start_char=0, end_char=len(text))])


@pytest.mark.parametrize("samples", [5, 1])
def test_one_sample_switches_back_to_the_deterministic_request(engine, inference_llm, monkeypatch, samples):
    monkeypatch.setattr(inference_llm, "get_nlp", lambda: fake_nlp)
    engine.uncertainty_samples = samples
    engine.client = FakeClient(batch_answers=[answer("SYMPTOM")] * samples, single_answer=answer("SYMPTOM"))
    (annotation,) = engine.predict("Ein Satz mit Befund.", use_uncertainty=True)
    if samples > 1:
        assert len(engine.client.sample_requests) == 1
        assert (annotation.consistency, annotation.n_samples) == (1.0, 5)
    else:
        assert engine.client.sample_requests == [] and engine.client.single_seeds == [None]
        assert (annotation.consistency, annotation.n_samples) == (None, None)


def test_web_app_always_uses_uncertainty_sampling(inference_llm, monkeypatch):
    from app.core import services
    from app.schemas.report import FileFormat

    monkeypatch.setenv("REPORT_PIPELINE", "legacy")
    calls = []
    monkeypatch.setattr(inference_llm.adhd_engine, "predict", lambda text, **kwargs: calls.append(kwargs) or [])
    file_id = uuid4()
    monkeypatch.setitem(services.file_store, file_id, FileFormat(
        session_id=uuid4(), filename="bericht.txt", text_content="Ein Satz.", status="pending",
        progress=0, meta_year=1, meta_is_half_year=False,
    ))
    services.process_file(file_id)
    assert services.file_store[file_id].status == "done"
    assert calls[0]["use_uncertainty"] is True
