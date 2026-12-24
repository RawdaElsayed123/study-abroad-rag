"""Change D: name the country, or ask for it, instead of mixing countries."""

import json
from functools import lru_cache
from pathlib import Path

import pytest

from src import query_normalization
from src.api import main as api
from src.generation import guide_facts
from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from src.retrieval.bm25_retriever import BM25Retriever
from src.retrieval.hybrid_retriever import HybridRetriever
from src.retrieval.reranker import RRFFusion


ASK = ("Which country do you mean?", "تقصد أي دولة؟")
HERE = Path(__file__).parent


class FreeTextModel:
    def generate(self, prompt):
        return "FREE MODEL TEXT"


class NoDense:
    def search(self, **kwargs):
        return []


class TextStore:
    def __init__(self, chunks):
        self.chunks = chunks

    def search_by_text(self, text, limit, source=None):
        return [c for c in self.chunks if text.casefold() in c["text"].casefold()][:limit]


@pytest.fixture(scope="module", autouse=True)
def fast_normalization():
    """Remember repeated normalizations of the same guide text (pure function)."""
    original = query_normalization._replace_variants
    cached = lru_cache(maxsize=None)(lambda text, variants: original(text, variants))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            query_normalization,
            "_replace_variants",
            lambda text, variants: cached(text, tuple(variants)),
        )
        yield


@pytest.fixture(scope="module")
def generator():
    chunks = json.loads((HERE / "guide_index_snapshot.json").read_text(encoding="utf-8"))
    bm25 = BM25Retriever()
    bm25.index_documents(chunks)
    retriever = HybridRetriever(
        bm25, NoDense(), RRFFusion(), TextStore(chunks), required_source="guide.pdf"
    )
    return AnswerGenerator(retriever, PromptBuilder(), FreeTextModel(), max_context_chunks=4)


def _ask(generator, question):
    return generator.generate(question, source="guide.pdf")["answer"]


# ES01, IT03
@pytest.mark.parametrize(
    ("question", "facts"),
    [
        ("How much does a public bachelor's degree in Madrid cost per year?", ["6,822", "8,186"]),
        ("What are tuition fees at Sapienza University for an Egyptian student?", ["300 EUR"]),
    ],
)
def test_place_identifies_its_country(generator, question, facts):
    answer = _ask(generator, question)
    assert all(fact in answer for fact in facts)
    assert not answer.startswith(ASK)
    assert "PLN" not in answer and "FREE MODEL TEXT" not in answer


# VG01, VG02, VG03, VG05
@pytest.mark.parametrize(
    "question",
    [
        "المصاريف كام؟", "What documents do I need?", "أريد الدراسة في الخارج.", "How much is it?",
        "بكام؟", "عايز ادرس بره", "I want to study abroad", "How much is student housing?",
        "Can I work while studying?", "ما متطلبات اللغة؟", "هل التأمين الصحي مطلوب؟",
        "How do I get a residence permit after I arrive?", "I want to study medicine",
        "الدراسة في بولونيا بكام؟", "مصاريف الدراسة هناك كام؟", "How much are the tuition fees there?",
        "التأمين الصحي لازم يكون عامل ازاي؟", "ايه شروط القبول؟",
    ],
)
def test_country_is_requested_when_it_is_missing(generator, question):
    result = generator.generate(question, source="guide.pdf")
    assert result["answer"].startswith(ASK)
    assert result["sources"] == []


@pytest.mark.parametrize(
    ("question", "country"),
    [
        ("كم تكلفة السكن في برشلونة؟", "إسبانيا"), ("غرفة في ميونخ بكام؟", "ألمانيا"),
        ("How much is a dorm in Warsaw?", "بولندا"), ("السكن في كراكوف بكام؟", "بولندا"),
        ("How much is medicine at Semmelweis?", "المجر"), ("سكن بيتش بكام؟", "المجر"),
        ("How much is medicine at Koç University?", "تركيا"), ("المعيشة في تبليسي بكام؟", "جورجيا"),
        ("السكن في تورينو بكام؟", "إيطاليا"), ("رسوم جامعة بولونيا كام؟", "إيطاليا"),
        ("What is Studienkolleg?", "ألمانيا"), ("How do I register on Universitaly?", "إيطاليا"),
        ("What is the NAWA fee?", "بولندا"), ("ما هو اختبار YÖS؟", "تركيا"), ("PCE exam fee?", "إسبانيا"), ("Is Istanbul expensive for students?", "تركيا"),
    ],
)
def test_cities_and_universities_map_to_one_country(generator, question, country):
    assert guide_facts.place_countries(question) == [country]
    completed = generator._with_country_of_place(question, generator._query_language(question))
    assert generator._detect_countries(completed) == [country]
    assert completed.splitlines()[0] == question


@pytest.mark.parametrize(
    ("question", "earlier", "expected", "foreign"),
    [
        ("How much does a public bachelor's degree in Madrid cost per year?",
         "What are living costs in Poland?", "6,822", ("PLN", "Warsaw")),
        ("How much is a dorm in Warsaw?", "How much is housing in Spain?", "1,100 PLN", ("Madrid", "Barcelona")),
        ("كم تكلفة السكن في مدريد؟", "كم تكلفة المعيشة في بولندا؟", "1,190", ("زلوتي", "وارسو")),
    ],
)
def test_city_outranks_the_country_of_the_earlier_conversation(
    generator, question, earlier, expected, foreign
):
    resolved, clarification = api._contextualize_question(question, [earlier], generator)
    assert clarification is None
    answer = _ask(generator, resolved)
    assert expected in answer
    assert not any(word in answer for word in foreign)


def test_city_is_compared_with_a_named_country(generator):
    answer = _ask(generator, "Is housing in Madrid cheaper than in Poland?")
    assert "- Spain:" in answer and "- Poland:" in answer


def test_named_country_is_not_changed_by_an_unrelated_city(generator):
    question = "I live in Istanbul now. How much is tuition in Hungary?"
    assert generator._with_country_of_place(question, "en") == question


@pytest.mark.parametrize(
    "question",
    [
        "Can we apply to more than one country at the same time?",
        "أنهي دولة من السبعة أرخص في دراسة الطب؟", "هل التأمين الصحي إجباري في كل الدول؟",
        "الشهادة اللي هيرجع بيها ابني من بره معترف بيها في مصر؟",
        "ابني عليه تجنيد، يعمل ايه قبل ما يسافر يدرس بره؟", "رسوم المعادلة من المجلس الأعلى كام؟",
        "How many universities should I apply to?", "كام جامعة أقدم فيها؟",
        "What is the difference between IELTS and TOEFL?",
        "How can I tell if a study abroad agency is a scam?", "لو ابني ضاع منه الباسبور هناك يعمل ايه؟",
    ],
)
def test_general_questions_are_not_interrupted(generator, question):
    assert not _ask(generator, question).startswith(ASK)


@pytest.mark.parametrize(
    "question",
    ["What are tuition fees in Spain?", "كم الرسوم الدراسية في بولندا؟", "Tell me about Georgia",
     "How much is the blocked account?"],
)
def test_clear_country_is_never_asked_for_again(generator, question):
    assert not _ask(generator, question).startswith(ASK)


def test_follow_up_still_uses_the_earlier_country(generator):
    resolved, clarification = api._contextualize_question(
        "And can I work there?", ["What are the visa requirements for Italy?"], generator
    )
    assert clarification is None
    assert "1,040" in _ask(generator, resolved)


@pytest.mark.parametrize("sentence", ["سيجد الطالب سكنا", "i.e. the fees", "I will be in Romeo's class"])
def test_ordinary_words_are_not_places(sentence):
    assert guide_facts.place_countries(sentence) == []
