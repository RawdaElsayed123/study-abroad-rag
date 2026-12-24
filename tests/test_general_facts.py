"""Change C, Layer 1: general questions answered from verified guide facts."""

import json
import re
from pathlib import Path

import pytest

from src.generation import general_facts
from src.generation.answer_generator import AnswerGenerator
from src.generation.guide_facts import _compact, _compile
from src.generation.prompt_builder import PromptBuilder
from src.retrieval.bm25_retriever import BM25Retriever
from src.retrieval.hybrid_retriever import HybridRetriever
from src.retrieval.reranker import RRFFusion
from test_country_identification import FreeTextModel, NoDense, TextStore, fast_normalization  # noqa: F401


CHUNKS = json.loads(
    (Path(__file__).parent / "guide_index_snapshot.json").read_text(encoding="utf-8")
)
PAGES = {
    "degree": {4, 5}, "military": {5, 6}, "several": {13}, "apostille": {11}, "lost": {19},
    "scam": {21}, "parents": {18}, "halal": {17}, "absence": {37}, "travel": {6, 18, 35},
    "refund": {13, 15, 32}, "first_year": {7},
    "aps": {24}, "contact": {18}, "germany_insurance": {15}, "germany_renewal": {16, 19},
}


@pytest.fixture(scope="module")
def generator():
    bm25 = BM25Retriever()
    bm25.index_documents(CHUNKS)
    retriever = HybridRetriever(
        bm25, NoDense(), RRFFusion(), TextStore(CHUNKS), required_source="guide.pdf"
    )
    return AnswerGenerator(retriever, PromptBuilder(), FreeTextModel(), max_context_chunks=4)


def _ask(generator, question):
    return generator.generate(question, source="guide.pdf")["answer"]


@pytest.mark.parametrize("topic", general_facts.FACTS)
def test_every_fact_has_its_source_wording_on_the_expected_page(topic):
    texts = [(c["metadata"]["page"], _compact(c["text"])) for c in CHUNKS]
    for name, (source, english, arabic) in general_facts.FACTS[topic][1].items():
        hits = [(page, m) for page, text in texts if (m := _compile(source).search(text))]
        assert hits, name
        assert {page for page, _ in hits} <= PAGES[topic], name
        values = hits[0][1].groups()
        for template in (english, arabic):
            assert all(int(i) < len(values) for i in re.findall(r"\{(\d)\}", template)), name


def test_numbers_come_from_the_guide(generator):
    """Every number shown is captured from, or present in, the source wording."""
    for _, facts in general_facts.FACTS.values():
        for name, (source, english, arabic) in facts.items():
            for template in (english, arabic):
                literal = set(re.findall(r"(?<![{\d])\d+(?![}\d])", re.sub(r"\(\d\)", "", template)))
                assert literal <= set(re.findall(r"\d+", source)) | {"18"}, name


# question, verdict, facts that must appear, wording that must not appear
CASES = [
    # correct claims
    ("Are online degrees not equated in Egypt?", None, ["never equated", "(p. 4)"], []),
    ("Is an online master's from Spain recognised in Egypt?", "No.", ["never equated"], ["Yes"]),
    ("هل تُعادل الشهادات التي تُدرس عن بُعد في مصر؟", "لا،", ["لا تُعادل نهائيًا", "(ص. 4)"], ["نعم"]),
    ("الشهادة اللي هيرجع بيها ابني من بره معترف بيها في مصر؟", "نعم،",
     ["المجلس الأعلى للجامعات", "بحضور كامل", "شهادة الامتياز", "جواز السفر القديم"], []),
    ("Is my son's degree from Spain valid in Egypt?", "Yes.",
     ["Supreme Council of Universities", "conditions", "internship"], []),
    ("Can we apply to more than one country at the same time?", "Yes.",
     ["3 to 5 universities in at most two countries", "recommends", "one country only"], []),
    ("ينفع نقدم في دولتين مع بعض؟", "نعم،", ["3 إلى 5 جامعات", "دولتين كحد أقصى", "لدولة واحدة فقط"], []),
    ("ابني عليه تجنيد، يعمل ايه قبل ما يسافر يدرس بره؟", None,
     ["29", "منطقة التجنيد", "موثقًا ومترجمًا", "الإشراف العلمي", "يسقط التأجيل", "15499"], ["نعم", "15,499"]),
    ("How does my son postpone his military service?", None,
     ["until age 29 as long as", "authenticated and translated", "lapses", "15499"], ["Yes", "No."]),
    ("لو ابني ضاع منه الباسبور هناك يعمل ايه؟", None,
     ["محضر فقد فورًا", "وثيقة سفر مؤقتة", "بدل فاقد لتصريح الإقامة", "شهادة قيد"], []),
    ("My son lost his passport in Poland, what should he do?", None,
     ["loss report immediately", "temporary travel document", "enrolment certificate", "(p. 19)"], []),
    ("How can I tell if a study abroad agency is a scam?", None,
     ["Guaranteed admission", "Guaranteed visa", "in cash", "No written contract", "official name"], []),
    ("إزاي أعرف إن مكتب الدراسة بالخارج نصاب؟", None, ["قبول مضمون", "حساب شخصي", "عقد مكتوب"], []),
    ("في جوامع وأكل حلال في المجر؟", "نعم،", ["الجالية أصغر", "مراكز إسلامية ومحلات حلال", "بيتش"], ["جورجيا"]),
    ("Is halal food available in Poland?", "Yes.", ["smaller community", "Islamic centres and halal shops"], ["Tbilisi"]),
    ("Does Turkey require a travel permit for my 20 year old daughter?", "Yes.",
     ["aged 12 to 40, male and female", "before travelling", "after the request is examined"], ["Georgia"]),
    ("بنتي عندها 20 سنة، محتاجة تصريح سفر عشان تسافر تركيا؟", "نعم،",
     ["12 إلى 40 سنة، ذكورًا وإناثًا", "بعد فحص الطلب", "قبل السفر"], ["15"]),
    ("لو ابني سافر مصر 7 شهور وهو بيدرس في جورجيا، إقامته تتلغي؟", "نعم،", ["183", "90"], []),
    ("If he leaves Georgia for 8 months, will his residence permit be cancelled?", "Yes.", ["183", "90"], []),
    # contradictory claims
    ("Distance degrees are equated in Egypt, right?", "No.", ["never equated"], ["Yes"]),
    ("المكتب قالي ختم الابوستيل كفاية، صح؟", "لا،", ["ليست عضوًا", "سلسلة توثيق كاملة"], ["نعم"]),
    ("Is an apostille stamp enough for the Egyptian certificate?", "No.",
     ["not a member", "Poland and Georgia start"], ["Yes"]),
    ("هل يمكن الاكتفاء بختم الأبوستيل على الشهادة المصرية؟", "لا،", ["(ص. 11)"], ["نعم"]),
    ("Can I live with my son in Spain while he studies there?", "No.",
     ["right of residence", "does not mention parents", "first two weeks"], ["Yes", "euros", "Turkey states"]),
    ("هل تسمح إقامة الطالب في تركيا باستقدام والديه؟", "لا،", ["الزوج والأولاد فقط"], ["نعم", "إسبانيا"]),
    ("ينفع أعيش مع بنتي في إيطاليا؟", "لا،", ["مسارًا رسميًا معلنًا", "الطالب البالغ"], ["نعم"]),
    ("Can he postpone military service until 35?", None, ["until age 29"], ["Yes"]),
    ("Can we apply to five countries at once?", None, ["at most two countries"], ["Yes."]),
    ("Do only males need a travel permit for Turkey?", None, ["male and female"], ["Yes."]),
    ("هل ابني 19 سنة محتاج تصريح سفر للمجر؟", "لا،", ["ليست على قائمة"], ["نعم"]),
    # the guide does not settle these, so no yes or no
    ("My son will be away from Georgia for 5 months, is his permit cancelled?", None, ["183", "90"], []),
    ("Does my daughter, 45 years old, need a travel permit for Turkey?", None, ["12 to 40"], ["Yes.", "No."]),
    ("Can I stay with my son for the first two weeks in Hungary?", None, ["visit visa is possible"], ["No."]),
    ("Are there no mosques in Poland?", None, ["Islamic centres"], ["Yes.", "No."]),
    ("Is there a mosque in Budapest?", None, ["Islamic centres"], ["Yes.", "No."]),
    ("Is a degree from Tbilisi State University recognized in Egypt?", None, ["must be recognised"], ["Yes.", "No."]),
    ("Is the equivalency application online in Egypt?", None, ["electronic", "1,500 EGP", "2,500 EGP"], ["Yes.", "never"]),
    ("رسوم معادلة الشهادة في مصر كام؟", None, ["1,500 جنيه", "2,500 جنيه", "التأكد من الرقم الحالي"], []),
]


@pytest.mark.parametrize(("question", "verdict", "facts", "absent"), CASES)
def test_answer_states_the_guide_facts(generator, question, verdict, facts, absent):
    answer = _ask(generator, question)
    assert "FREE MODEL TEXT" not in answer
    if verdict:
        assert answer.startswith(verdict)
    else:
        assert not re.match(r"(?:yes|no|نعم|لا)\b(?=[.,،])", answer, re.IGNORECASE)
    assert [fact for fact in facts if fact not in answer] == []
    assert [text for text in absent if text in answer] == []
    english = generator._query_language(question) == "en"
    assert bool(re.search(r"[\u0600-\u06ff]", answer)) is not english


@pytest.mark.parametrize(
    "question",
    [
        "Can I live with my son in Germany while he studies there?", "هل أستطيع الإقامة مع ابني في ألمانيا؟",
        "Is my degree from Munich valid in Egypt?", "في مساجد في برلين؟",
        "هل ابني محتاج تصريح سفر لألمانيا؟", "Is halal food available in Germany and Poland?",
    ],
)
def test_germany_is_never_answered_here(generator, question):
    completed = generator._with_country_of_place(question, generator._query_language(question))
    assert general_facts.find_topic(completed, generator._detect_countries(completed)) is None


@pytest.mark.parametrize(
    ("question", "countries"),
    [
        ("هل الثانوية المصرية معترف بها في إسبانيا؟", ["إسبانيا"]),
        ("Can I visit my son in Spain?", ["إسبانيا"]),
        ("Can my son live with a Polish family?", ["بولندا"]),
        ("هل زوجتي تقدر تعيش معايا في تركيا؟", ["تركيا"]),
        ("Can he apply to more than one university in Italy?", ["إيطاليا"]),
        ("What are living costs in Poland for my son?", ["بولندا"]),
        ("How do I renew a residence permit in Georgia?", ["جورجيا"]),
        ("هل يحتاج ابني إقامة في بولندا؟", ["بولندا"]),
        ("His passport was stolen, what now?", []),
        ("ايه أحسن شركة موبايل في بولندا للطلبة؟", ["بولندا"]),
    ],
)
def test_other_questions_are_left_alone(question, countries):
    assert general_facts.find_topic(question, countries) is None


def test_no_answer_when_any_fact_is_missing():
    chunks = [
        {**c, "text": c["text"].replace("مشروطا", "")} for c in CHUNKS if c["metadata"]["page"] in (4, 5)
    ]
    question = "Are foreign degrees equated in Egypt?"
    assert general_facts.answer_general(question, [], "en", lambda text: chunks) is None
    assert general_facts.answer_general(question, [], "en", lambda text: []) is None


def test_changed_number_in_the_guide_changes_the_answer():
    chunks = [
        {**c, "text": c["text"].replace("183", "150")} for c in CHUNKS if c["metadata"]["page"] == 37
    ]
    answer = general_facts.answer_general(
        "لو غاب عن جورجيا 200 يوم التصريح يتلغي؟", ["جورجيا"], "ar", lambda text: chunks
    )["answer"]
    assert "150" in answer and "183" not in answer


def test_the_model_is_not_called(generator):
    class NoModel:
        def generate(self, prompt):
            raise AssertionError("Layer 1 must not call the model")

    direct = AnswerGenerator(generator.retriever, PromptBuilder(), NoModel(), max_context_chunks=4)
    assert _ask(direct, "Is halal food available in Poland?").startswith("Yes.")
