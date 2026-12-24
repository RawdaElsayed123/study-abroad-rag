"""Step 1 repairs from the acceptance test (offline: scripted model, stored guide text)."""

import json
import re
from functools import lru_cache
from pathlib import Path

import pytest

from src import query_normalization
from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from src.retrieval.bm25_retriever import BM25Retriever
from src.retrieval.hybrid_retriever import HybridRetriever
from src.retrieval.reranker import RRFFusion


HERE = Path(__file__).parent
FREE_TEXT = "FREE MODEL TEXT"


class FreeTextModel:
    def __init__(self):
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return FREE_TEXT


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


# ------------------------------------------------- A. compound questions

@pytest.mark.parametrize(
    ("question", "facts"),
    [
        ("Do I need to buy health insurance for Hungary and how much is it?", ["325"]),
        ("What type of visa do Egyptians need to study in Georgia and what does it cost?", ["D3", "20 USD"]),
        ("كم رسوم الطب في جامعة وارسو الطبية؟ أقصد بولندا", ["18,800"]),
        ("كم عدد أسئلة امتحان YÖS-TR ومدته ورسومه في تركيا؟", ["80", "100", "3,700"]),
        ("How much is the residence card in Turkey and how long does the decision take?", ["964", "90"]),
        ("لازم يكون معايا كام في الحساب لفيزا إيطاليا، وينفع حساب خالي؟", ["10,179.85", "الرابعة"]),
        ("الفيزا المجرية اترفضت، اقدر اعترض؟ وفي خلال قد ايه؟", ["8 أيام"]),
        ("كم مادة يمكنني أن أمتحن فيها في PCE في إسبانيا، وإلى كم ترتفع الدرجة؟", ["14"]),
        ("ابني لو وصل إسبانيا، قدامه قد ايه يطلع كارت الإقامة؟", ["TIE", "شهر"]),
        ("When must I apply for the residence permit after arriving in Italy, where, and how much is it?",
         ["8 working days", "post office", "116"]),
        ("ما مدة أول تصريح إقامة مؤقتة للطالب في بولندا وما رسومه؟", ["15", "340", "100"]),
    ],
)
def test_leftover_part_is_never_answered_by_free_text(generator, question, facts):
    answer = _ask(generator, question)
    for fact in facts:
        assert fact in answer
    assert FREE_TEXT not in answer
    assert "Requested information" not in answer and "المعلومة المطلوبة" not in answer


def test_number_is_not_split_at_its_comma(generator):
    question = "هل يكفي تأمين سفر بقيمة 20,000 يورو لتأشيرة بولندا؟"
    assert generator._multi_intent_parts(question) == []
    answer = _ask(generator, question)
    assert "30,000" in answer and "e-Konsulat" not in answer


def test_unrelated_extra_question_is_acknowledged_not_invented(generator):
    answer = _ask(generator, "Tuition fees, visa documents and best football clubs in Poland")
    assert "18,800" in answer and "e-Konsulat" in answer
    assert "One part of your question was not answered here." in answer
    assert FREE_TEXT not in answer


def test_recognised_but_unsupported_part_is_still_reported(generator):
    answer = _ask(generator, "Tuition fees and scholarship opportunities in Spain.")
    assert "Requested information:" in answer
    assert "does not describe any specific scholarship" in answer
    assert FREE_TEXT not in answer


# ---------------------------------------------------- Germany protection

GERMANY = json.loads((HERE / "germany_answers_baseline.json").read_text(encoding="utf-8"))
# Repair P2 (approved) adds exactly this sentence above two of the answers.
VERIFIED_OPENINGS = {
    "هل يمكن تقديم خطاب منحة رسمية بدلًا من الحساب المغلق لتأشيرة ألمانيا؟":
        "نعم، يذكر الدليل خطاب المنحة الرسمية بديلًا للحساب المغلق. (ص. 24)\n\n",
    "My son is 17. Do we have to pay the full 75 euro visa fee for Germany?":
        "No. Applicants under 18 pay 37.5 EUR, not the full 75 EUR. (p. 24)\n\n",
}
# Group C (approved): these five no longer use the old formatter. The new
# answers are checked word for word in test_germany_answers.py.
GROUP_C = {
    "What do I need to get into a German university with an Egyptian Thanaweya certificate?",
    "ابني جايب 55% في الثانوية، ينفع يدخل السنة التحضيرية في ألمانيا؟",
    "كم تبلغ رسوم الدراسة في الجامعات الحكومية في ألمانيا؟",
    "ما مستوى الألمانية المطلوب عند التقديم للبكالوريوس في ألمانيا، وما المطلوب للتسجيل الفعلي؟",
    "If I already finished one year at Cairo University, can I skip the Studienkolleg in Germany?",
}
REMOVED = re.compile(r"\n\n(?:Requested information|المعلومة المطلوبة):\n.*\Z", re.DOTALL)


@pytest.mark.parametrize("question", [question for question in GERMANY if question not in GROUP_C])
def test_germany_answers_are_exactly_as_before(generator, question):
    """Recorded before Step 1. Only the unchecked extra section may disappear."""
    before = GERMANY[question]
    result = generator.generate(question, source="guide.pdf")
    expected = REMOVED.sub("", before["answer"]).replace("<<LLM>>", FREE_TEXT)
    assert result["answer"] == VERIFIED_OPENINGS.get(question, "") + expected
    pages = {source["page"] for source in result["sources"]}
    if REMOVED.search(before["answer"]):
        # The removed section's own pages go with it.
        assert pages and pages < set(before["pages"])
    else:
        assert sorted(pages) == before["pages"]


def test_only_the_five_approved_questions_left_the_baseline():
    assert GROUP_C <= set(GERMANY) and len(GROUP_C) == 5


def test_only_two_germany_answers_ever_had_the_removed_section():
    assert sum(bool(REMOVED.search(item["answer"])) for item in GERMANY.values()) == 2
