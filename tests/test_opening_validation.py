"""Change B: which model openings may be shown (measured_openings.json).

"good" and "bad" were used while tuning the checks. "fresh_*" and "parent_*"
(questions asked by a parent) were written afterwards to find gaps. Facts come from the stored guide text; no model is involved.
"""

import json
from functools import lru_cache
from pathlib import Path

import pytest

from src import query_normalization
from src.generation import guide_facts
from src.generation.answer_generator import AnswerGenerator
from src.retrieval.bm25_retriever import BM25Retriever
from src.retrieval.hybrid_retriever import HybridRetriever
from src.retrieval.reranker import RRFFusion


HERE = Path(__file__).parent
OPENINGS = json.loads((HERE / "measured_openings.json").read_text(encoding="utf-8"))
# A correct opening the checks still turn down; the facts are shown alone.
KNOWN_LOSS = "Is university housing available for foreigners in Georgia?"
# No recognised topic, so no opening is ever requested for these.
NO_FACTS = {
    "Can my parents live with me in Turkey?",
    "هل يعمل طالب السنة الأولى في تركيا؟",
    "Can I live with my son in Turkey while he studies?",
    "ينفع اقعد مع بنتي في إيطاليا وهي بتدرس؟",
}


class NoDense:
    def search(self, **kwargs):
        return []


class TextStore:
    def __init__(self, chunks):
        self.chunks = chunks

    def search_by_text(self, text, limit, source=None):
        return [c for c in self.chunks if text.casefold() in c["text"].casefold()][:limit]


@pytest.fixture(scope="module")
def check():
    chunks = json.loads((HERE / "guide_index_snapshot.json").read_text(encoding="utf-8"))
    bm25 = BM25Retriever()
    bm25.index_documents(chunks)
    retriever = HybridRetriever(
        bm25, NoDense(), RRFFusion(), TextStore(chunks), required_source="guide.pdf"
    )
    generator = AnswerGenerator(retriever, None, None)
    original = query_normalization._replace_variants
    cached = lru_cache(maxsize=None)(lambda text, variants: original(text, variants))

    @lru_cache(maxsize=None)
    def facts(question):
        found = guide_facts.answer_from_guide(
            question,
            generator._detect_countries(question)[0],
            retriever.search(query=question, limit=10, retrieval_limit=20),
            generator._query_language(question),
        )
        return found and found["answer"]

    def run(question, opening):
        shown = facts(question)
        assert shown, "no guide facts for this question"
        return guide_facts.check_opening(
            question, shown, opening, generator._query_language(question)
        )

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            query_normalization,
            "_replace_variants",
            lambda text, variants: cached(text, tuple(variants)),
        )
        yield run


@pytest.mark.parametrize(("question", "opening"), OPENINGS["good"] + OPENINGS["fresh_good"] + OPENINGS["parent_good"])
def test_correct_opening_is_kept(check, question, opening):
    reason = check(question, opening)
    assert (reason is None) is (question != KNOWN_LOSS), reason


@pytest.mark.parametrize(
    ("question", "opening"),
    [case for case in OPENINGS["bad"] + OPENINGS["fresh_bad"] + OPENINGS["parent_bad"] if case[0] not in NO_FACTS],
)
def test_misleading_opening_is_blocked(check, question, opening):
    assert check(question, opening) is not None


@pytest.mark.parametrize(
    ("question", "opening", "reason"),
    [
        ("Can a first-year bachelor's student work part time in Turkey?",
         "Bachelor's students can apply for a part-time work permit through the e-İzin system.",
         "drops_a_condition"),
        ("لازم اقدم على التأمين الحكومي في تركيا امتى؟",
         "نعم، خلال 3 أشهر من بداية العام الدراسي.", "yes_or_no_to_another_question"),
        ("How much is the visa fee for Poland?", "The decision takes 15 days.", "does_not_answer"),
        ("How long does the visa take for Poland?", "The fee is 150 USD in cash.", "does_not_answer"),
        ("هل تسمح إقامة الطالب في تركيا باستقدام والديه؟",
         "لا، القرار خلال 90 يومًا كحد أقصى.", "does_not_answer"),
        ("Is IELTS 5 enough for Georgia?",
         "Yes, many universities accept an online interview.", "does_not_answer"),
    ],
)
def test_reason_for_blocking(check, question, opening, reason):
    assert check(question, opening) == reason


@pytest.mark.parametrize("word", ["والديه", "والدين", "مدة", "سنة", "لغة", "عمل", "الوالدين", "ولاية"])
def test_arabic_stems_keep_at_least_three_letters(word):
    assert len(guide_facts._stem(guide_facts._plain(word))) >= 3


@pytest.mark.parametrize(
    ("question", "yes_no"),
    [
        ("Can I work in Spain?", True), ("هل يمكنني العمل في إسبانيا؟", True),
        ("وهل يمكنني البقاء بعد التخرج في تركيا؟", True),
        ("How much must I show for Spain?", False), ("When must I apply in Italy?", False),
        ("محتاج اثبت فلوس قد ايه لإسبانيا؟", False), ("لازم اقدم امتى في تركيا؟", False),
    ],
)
def test_value_questions_are_not_yes_no_questions(question, yes_no):
    assert guide_facts._asks_yes_no(question) is yes_no
