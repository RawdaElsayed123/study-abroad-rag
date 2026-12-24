"""Direct guide answers, checked against the guide text that is really indexed.

guide_index_snapshot.json holds the guide.pdf chunks exactly as stored in
Qdrant. Extracting the PDF again with the installed libraries moves some
numbers around, so re-ingesting requires refreshing and rechecking it.

Only keyword search and answer composition run here. Embeddings, Qdrant and the
language model are not used: the model always fails, so these tests also prove
that the verified facts are returned without it.
"""

import json
import re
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


COUNTRIES = {
    "Germany": "ألمانيا",
    "Spain": "إسبانيا",
    "Italy": "إيطاليا",
    "Hungary": "المجر",
    "Poland": "بولندا",
    "Turkey": "تركيا",
    "Georgia": "جورجيا",
}


class NoModel:
    def generate(self, *args, **kwargs):
        raise AssertionError("The language model must not be needed")


class NoDense:
    def search(self, **kwargs):
        return []


class TextStore:
    def __init__(self, chunks):
        self.chunks = chunks

    def search_by_text(self, text, limit, source=None):
        return [
            chunk for chunk in self.chunks if text.casefold() in chunk["text"].casefold()
        ][:limit]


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
def chunks():
    path = Path(__file__).with_name("guide_index_snapshot.json")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def generator(chunks):
    bm25 = BM25Retriever()
    bm25.index_documents(chunks)
    return AnswerGenerator(
        retriever=HybridRetriever(
            bm25, NoDense(), RRFFusion(), TextStore(chunks), required_source="guide.pdf"
        ),
        prompt_builder=None,
        llm=NoModel(),
    )


def _ask(generator, question):
    return generator.generate(question, source="guide.pdf")["answer"]


def test_every_rule_still_matches_the_guide_and_fills_both_languages(chunks):
    texts = [guide_facts._compact(chunk["text"]) for chunk in chunks]
    for country, rules in guide_facts.RULES.items():
        for topics, _tags, pattern, english, arabic in rules:
            if pattern is None:
                continue
            compiled = guide_facts._compile(pattern)
            hit = next((m for m in map(compiled.search, texts) if m), None)
            assert hit, (country, topics, pattern)
            for template in (english, arabic):
                assert "{" not in template.format(*hit.groups())


# Facts read from the printed guide, one or more per country and topic.
FACTS = [
    ("What are the language requirements in {}?", "ما متطلبات اللغة للدراسة في {}؟", {
        "Germany": ("B2", "DSH-2", "C1", "6.5"), "Spain": ("B2", "DELE", "72", "94"),
        "Italy": ("B2",), "Hungary": ("5.5", "72", "6.0"), "Poland": ("5.5", "6.5", "87"),
        "Turkey": ("Hazırlık",), "Georgia": ("B1", "B2"),
    }),
    ("What is the cost of living in {}?", "كم تكلفة المعيشة في {}؟", {
        "Germany": ("842",), "Spain": ("900", "1,300", "1,360"), "Italy": ("1,700",),
        "Hungary": ("500", "1,100"), "Poland": ("1,500", "2,000", "4,000"),
        "Georgia": ("320", "690"),
    }),
    ("How much is student accommodation in {}?", "السكن في {} بكام؟", {
        "Germany": ("318", "513"), "Spain": ("1,010", "1,190"), "Italy": ("395", "705"),
        "Hungary": ("100", "200"), "Poland": ("400", "600", "1,100"),
        "Georgia": ("150", "400"),
    }),
    ("Can I work while studying in {}?", "ينفع اشتغل وانا بدرس في {}؟", {
        "Germany": ("140", "280"), "Spain": ("30",), "Italy": ("20", "1,040"),
        "Hungary": ("30", "90"), "Turkey": ("e-İzin",),
    }),
    ("What do I do after I arrive in {}?", "كيف أستخرج تصريح الإقامة بعد الوصول إلى {}؟", {
        "Spain": ("TIE",), "Italy": ("8", "116"), "Poland": ("15", "340"),
        "Turkey": ("e-ikamet", "964"), "Georgia": ("40", "300"),
    }),
    ("How much money must I show in the bank for {}?", "لازم اثبت ان معايا فلوس قد ايه في {}؟", {
        "Spain": ("600", "7,200"), "Italy": ("10,179.85",), "Hungary": ("8,000",),
        "Poland": ("75", "2,500"), "Turkey": ("6",), "Georgia": ("3",),
    }),
    ("Is health insurance required in {}?", "محتاج تأمين صحي في {}؟", {
        "Italy": ("30,000", "700"), "Hungary": ("325",), "Poland": ("30,000", "56"),
        "Turkey": ("3",), "Georgia": ("15", "25"),
    }),
    ("What are the tuition fees in {}?", "كم الرسوم الدراسية في {}؟", {
        "Spain": ("6,822", "8,186", "26,500"), "Italy": ("300", "2,990", "18,550"),
        "Hungary": ("7,000", "3,500", "9,200"), "Poland": ("3,000", "5,520", "19,400"),
        "Turkey": ("1,200", "18,400", "36,500"), "Georgia": ("8,000", "5,500"),
    }),
    ("What are the student visa requirements for {}?", "ما متطلبات التأشيرة إلى {}؟", {
        "Spain": ("85", "15"), "Italy": ("50", "90"), "Hungary": ("110", "60"),
        "Poland": ("150", "30"), "Turkey": ("30",), "Georgia": ("D3", "20"),
    }),
    ("What are the admission requirements in {}?", "ما شروط القبول في جامعات {}؟", {
        "Spain": ("UNEDasiss", "14"), "Italy": ("12", "Universitaly"), "Hungary": ("50%",),
        "Poland": ("NAWA",), "Turkey": ("YÖS",), "Georgia": ("EQE",),
    }),
    ("What is the application deadline for {}?", "ما آخر موعد للتقديم في {}؟", {
        "Germany": ("15", "31"), "Spain": ("5", "6", "10"), "Italy": ("30",),
        "Hungary": ("15", "31", "14"), "Poland": ("9", "22", "27"),
        "Turkey": ("13", "20", "17"), "Georgia": ("30", "15"),
    }),
    ("Tell me about {}", "معلومات عن الدراسة في {}", {
        "Germany": ("60%", "140", "842"), "Spain": ("6,822", "30"), "Italy": ("300", "20"),
        "Hungary": ("7,000", "1,100"), "Poland": ("3,000", "2,000"),
        "Turkey": ("1,200",), "Georgia": ("8,000", "690"),
    }),
    ("Which documents are needed to apply in {}?", "ايه الورق المطلوب للتقديم في {}؟", {
        "Germany": ("VIDEX", "11,904"), "Spain": ("15", "17"), "Italy": ("Universitaly", "CIMEA"),
        "Hungary": ("8,000", "325"), "Poland": ("e-Konsulat",), "Turkey": ("12", "40"),
        "Georgia": ("15", "45"),
    }),
]
CASES = [
    (question.format(country if index == 0 else COUNTRIES[country]), values, index)
    for english, arabic, by_country in FACTS
    for country, values in by_country.items()
    for index, question in enumerate((english, arabic))
]


@pytest.mark.parametrize(("question", "values", "arabic"), CASES)
def test_essential_facts_are_answered_in_the_question_language(
    generator, question, values, arabic
):
    result = generator.generate(question, source="guide.pdf")
    answer = result["answer"]

    for value in values:
        assert re.search(rf"(?<![\d.,]){re.escape(value)}(?!\d|[.,]\d)", answer), value
    assert generator._query_language(answer) == ("ar" if arabic else "en")
    if not arabic:
        assert not re.search(r"[\u0600-\u06FF]", answer)
    assert ("(ص. " if arabic else "(p. ") in answer
    assert {source["source"] for source in result["sources"]} == {"guide.pdf"}
    # No other country's name or section may reach the answer.
    assert len(generator.retriever._countries_in_text(answer)) <= 1


@pytest.mark.parametrize(
    ("question", "marker"),
    [
        ("How much does medicine cost in Germany?", "no separate medicine tuition"),
        ("What is the cost of living in Turkey?", "does not state a monthly amount"),
        ("What scholarships are available in Spain?", "does not describe"),
        ("هل توجد منح دراسية في بولندا؟", "لا يذكر"),
        ("What is today's exchange rate for Italy?", "does not state"),
        ("What are the master's admission requirements in Hungary?", "does not state"),
        ("How do I get a residence permit after arrival in Germany?", "does not state"),
    ],
)
def test_missing_information_is_stated_plainly(generator, question, marker):
    assert marker in _ask(generator, question)


def test_guide_really_describes_scholarships_only_for_turkey(chunks):
    mentions = [
        chunk["metadata"]["page"] for chunk in chunks if "منح" in chunk["text"]
    ]
    # Fraud warning, sponsorship alternative, and "not accepted as proof".
    assert set(mentions) <= {21, 24, 26}


def test_subject_question_never_lists_living_costs_or_other_subjects(generator):
    answer = _ask(generator, "How much does medicine cost in Georgia?")
    assert "8,000" in answer
    assert "690" not in answer and "cybersecurity" not in answer


def test_studying_and_after_graduation_work_are_kept_apart(generator):
    during = _ask(generator, "Can I work while studying in Poland?")
    after = _ask(generator, "What can I do after graduation in Poland?")
    assert "After graduation" not in during
    assert "9-month" in after and "work permit, can work" not in after


def test_comparison_covers_every_topic_for_each_country_separately(generator):
    result = generator.generate(
        "Compare health insurance and options after graduation in Italy and Hungary.",
        source="guide.pdf",
    )
    answer = result["answer"]
    for value in ("30,000", "325", "12 months", "9 months"):
        assert value in answer


def test_partial_evidence_is_never_presented_as_complete(generator, chunks):
    without_funds = [c for c in chunks if "IPREM" not in c["text"]]
    assert guide_facts.answer_from_guide(
        "What documents do I need for Spain?", "إسبانيا", without_funds, "en"
    ) is None


def test_shuffled_numbers_are_not_presented_as_a_range(chunks):
    swapped = [
        {**c, "text": c["text"].replace("850 – 1, 100", "1, 100 – 850")} for c in chunks
    ]
    assert swapped != chunks
    result = guide_facts.answer_from_guide(
        "What is the cost of living in Germany?", "ألمانيا",
        [c for c in swapped if c["metadata"]["page"] in (24, 25)
         or "850" in c["text"]], "en",
    )
    assert "842" in result["answer"] and "850" not in result["answer"]


def test_country_page_continuation_without_the_country_name_is_retrieved(generator):
    # Italy's proof of funds sits in a chunk that never says "Italy".
    results = generator.retriever.search("proof of funds in Italy", limit=10)
    assert any("179" in r["text"] and r["metadata"]["page"] == 26 for r in results)


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Do I need IELTS to study in Spain?", "language"),
        ("محتاج ايلتس عشان ادرس في المجر؟", "language"),
        ("Am I allowed to have a part-time job in Italy?", "work"),
        ("هصرف كام في الشهر في تركيا؟", "monthly_living"),
        ("How much is a dormitory in Poland?", "housing"),
        ("Which documents are needed to apply in Georgia?", "documents"),
        ("What do I do after I arrive in Spain?", "residence_permit"),
        ("التأمين بيتكلف كام في المجر؟", "health_insurance"),
        ("How does secondary-school admission work in Spain?", "admission"),
        # "parents" contains "rent" but is not a housing question.
        ("Can my parents visit me in Hungary?", "general"),
    ],
)
def test_everyday_wordings_reach_the_right_topic(generator, question, topic):
    assert generator._classify_question(question) == topic


def test_stated_plan_is_not_treated_as_a_separate_question(generator):
    parts = generator._multi_intent_parts(
        "عايز ادرس طب في جورجيا، التكلفة كام وايه شروط القبول؟"
    )
    assert [topic for topic, _ in parts] == ["study_cost", "admission"]


def test_residence_follow_up_keeps_country_and_topic(generator):
    resolved, clarification = api._contextualize_question(
        "And how do I apply for residence after I arrive?",
        ["What are the visa requirements for Turkey?"],
        generator,
    )
    assert clarification is None
    answer = _ask(generator, resolved)
    assert "e-ikamet" in answer
    assert "SAT" not in answer


@pytest.mark.parametrize(
    ("question", "specific"),
    [
        ("How much are tuition fees in Spain?", True),
        ("الطب في المجر بكام؟", True),
        ("السكن في بولندا بكام؟", True),
        ("How much money must I show in the bank for Italy?", True),
        ("ما سعر صرف اليورو اليوم للطالب في إيطاليا؟", True),
        ("How much money do I need?", False),
        ("كم محتاج فلوس للدراسة بره؟", False),
        ("How much does it cost to study in Spain?", False),
    ],
)
def test_only_open_ended_cost_questions_need_narrowing(question, specific):
    assert guide_facts.is_specific_question(question) is specific


def test_tuition_and_deadline_are_both_answered_without_other_costs(generator):
    answer = _ask(generator, "Tuition fees and application deadline in Turkey")
    assert "18,400" in answer and "13 to 20 July" in answer
    assert "KYK" not in answer


@pytest.mark.parametrize(
    ("question", "visa", "permit"),
    [
        ("Compare study-residence duration and accommodation costs in Hungary and Poland.",
         "national D visa", "15 months"),
        ("كيف أستخرج تصريح الإقامة بعد الوصول إلى بولندا؟", "تأشيرة وطنية D", "15 شهرًا"),
    ],
)
def test_poland_residence_separates_the_visa_from_the_later_permit(
    generator, question, visa, permit
):
    result = generator.generate(question, source="guide.pdf")
    assert visa in result["answer"] and permit in result["answer"]
    assert {32, 33} <= {source["page"] for source in result["sources"]}


def test_masters_question_has_no_leftover_unanswered_part(generator):
    answer = _ask(generator, "إيه المؤهل وشروط قبول الماجستير في تركيا؟")
    assert "لا يذكر الدليل المؤهل السابق" in answer
    assert "المعلومة المطلوبة" not in answer


@pytest.mark.parametrize(
    "question",
    ["What are the student visa requirements for Germany?", "ما متطلبات التأشيرة إلى ألمانيا؟"],
)
def test_germany_visa_keeps_fee_exception_fingerprints_and_pages(generator, question):
    answer = _ask(generator, question)
    for value in ("75", "37.5", "18", "11,904", "30,000", "TLScontact", "24)", "25)"):
        assert value in answer


@pytest.mark.parametrize(
    ("question", "clear"),
    [
        ("Are there scholarships in Poland?", True),
        ("ما سعر صرف اليورو اليوم للطالب في إيطاليا؟", True),
        ("What is the weather in Spain?", True),
        ("Poland", False),
        ("I am planning to study in Poland.", False),
    ],
)
def test_complete_question_in_a_conversation_is_not_asked_for_a_topic(
    generator, question, clear
):
    resolved, clarification = api._contextualize_question(
        question, ["How much are tuition fees in Hungary?"], generator
    )
    assert (clarification is None) is clear
    if clear:
        assert resolved == question


def test_insurance_draft_that_loses_the_until_condition_is_replaced(chunks):
    class DraftModel:
        def generate(self, prompt):
            return (
                "في ألمانيا، تأمين صحي ساري في كل دول شنجن بتغطية 30,000 يورو "
                "بدون استثناءات، يبدأ التأمين الحكومي بعد التسجيل."
            )

    class Retriever:
        def search(self, **kwargs):
            return [c for c in chunks if c["metadata"]["page"] == 24]

    answer = AnswerGenerator(Retriever(), PromptBuilder(), DraftModel()).generate(
        "محتاج تأمين صحي في ألمانيا؟"
    )["answer"]
    assert "30,000" in answer and "حتى" in answer and "24" in answer
