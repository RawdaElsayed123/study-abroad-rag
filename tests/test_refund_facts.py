"""Repair R2: refunds of university payments after a refused visa."""

import re
from pathlib import Path

import pytest

from src.api import main as api
from src.generation import general_facts
from src.generation.guide_facts import _compact, _compile
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


PL12 = "لو الفيزا البولندية اترفضت الجامعة بترجع الفلوس؟"
DEPENDS_EN = "It depends on the university: some refund the money and some do not."
DEPENDS_AR = "يتوقف ذلك على الجامعة: بعضها يرد المبلغ وبعضها لا يرده."


@pytest.fixture(scope="module")
def pdf_pages():
    pymupdf = pytest.importorskip("pymupdf")
    guide = Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf"
    with pymupdf.open(guide) as document:
        return [re.sub(r"\s+", " ", page.get_text()) for page in document]


@pytest.mark.parametrize(
    ("page", "parts"),
    [
        (15, ["بعض الجامعات في بولندا وجورجيا بترد المصاريف لو التأشيرة اترفضت", "مكتوب في عقد القبول"]),
        (13, ["خاصة في المجر وبولندا", "بتطلب دفع سنة أو فصل كامل قبل إصدار خطاب القبول النهائي",
              "وبعضها بيرد الفلوس", "سياسة", "كتابة قبل الدفع"]),
        (32, ["الخاص بيطلب دفع سنة أو فصل كامل قبل خطاب القبول وبيرده لو التأشيرة", "150", "غير مستردة"]),
    ],
)
def test_facts_are_in_the_pdf_on_the_cited_page(pdf_pages, page, parts):
    assert [part for part in parts if part not in pdf_pages[page - 1]] == []


def test_pl12_gets_the_refund_answer(generator):  # noqa: F811
    answer = _ask(generator, PL12)
    assert answer.startswith(DEPENDS_AR)
    assert "مكتوبًا في عقد القبول. (ص. 15)" in answer
    assert "اسأل عن سياسة الاسترداد هذه كتابةً قبل الدفع. (ص. 13)" in answer
    assert "الجامعات الخاصة" in answer and "(ص. 32)" in answer
    assert "e-Konsulat" not in answer and "2,500" not in answer
    assert answer.count("\n- ") <= 4


@pytest.mark.parametrize(
    ("question", "start", "facts", "absent"),
    [
        ("If the Polish visa is refused, does the university refund the fees?", DEPENDS_EN,
         ["written in the admission contract", "in writing before paying", "private universities"], ["Yes", "150 USD"]),
        ("Does Kozminski refund the tuition if my visa is refused?", DEPENDS_EN, ["admission contract"], ["Yes"]),
        ("لو ابني ما خدش الفيزا لبولندا الجامعة هترجع المصاريف؟", DEPENDS_AR, ["عقد القبول"], ["نعم"]),
        ("هل ترد الجامعات في جورجيا المصاريف إذا رُفضت التأشيرة؟", DEPENDS_AR,
         ["بولندا وجورجيا", "كتابةً قبل الدفع"], ["قسم بولندا", "نعم"]),
        ("Will we get our money back if the visa for Hungary is rejected?", DEPENDS_EN,
         ["especially in Hungary and Poland"], ["Georgia", "Poland section", "150 USD"]),
        # a promise the guide does not make
        ("Universities always refund when a Polish visa is refused, right?", DEPENDS_EN, ["some do not"], ["Yes"]),
        # "the money" may also mean the visa fee
        ("لو فيزا بولندا اترفضت الفلوس بترجع؟", DEPENDS_AR, ["150 دولارًا نقدًا) غير مستردة"], []),
        # countries without a rule of their own
        ("Do universities in Turkey refund tuition if the visa is denied?",
         "The guide gives no refund rule for this country", ["in writing before paying"], ["Georgia", "some refund the money and"]),
        ("لو الفيزا اترفضت في إيطاليا الجامعة بترجع المصاريف؟", "لا يذكر الدليل قاعدة استرداد لهذه الدولة",
         ["كتابةً قبل الدفع"], ["جورجيا"]),
    ],
)
def test_refund_after_a_refused_visa(generator, question, start, facts, absent):  # noqa: F811
    answer = _ask(generator, question)
    assert answer.startswith(start)
    assert [fact for fact in facts if fact not in answer] == []
    assert [text for text in absent if text in answer] == []
    assert "FREE MODEL TEXT" not in answer


@pytest.mark.parametrize(
    ("question", "countries"),
    [
        ("هل رسوم تأشيرة بولندا مستردة لو اترفضت؟", ["بولندا"]),
        ("Is the Polish visa fee refundable if refused?", ["بولندا"]),
        ("If my son withdraws from a Polish university, do we get a refund?", ["بولندا"]),
        ("If the visa for Poland is refused, does the agency return our money?", ["بولندا"]),
        ("لو الفيزا البولندية اترفضت اقدم تظلم ازاي؟", ["بولندا"]),
        ("What are the reasons a visa for Poland is refused?", ["بولندا"]),
        ("لو الفيزا اترفضت في بولندا هل يرجع مصر؟", ["بولندا"]),
        ("Which visa documents does Poland require?", ["بولندا"]),
        ("How much money must I show for a visa to Poland?", ["بولندا"]),
        ("If the German visa is refused, does the university refund the fees?", ["ألمانيا"]),
        ("How do I open a blocked account and when is the money returned?", ["ألمانيا"]),
    ],
)
def test_other_questions_are_not_refund_answers(question, countries):
    assert general_facts.find_topic(question, countries) != "refund"


def test_missing_country_is_still_asked_for(generator):  # noqa: F811
    assert _ask(generator, "لو الفيزا اترفضت الجامعة بترجع الفلوس؟").startswith("تقصد أي دولة؟")


def test_refund_question_in_a_conversation(generator):  # noqa: F811
    resolved, clarification = api._contextualize_question(
        "If the visa is refused, does the university refund the fees?",
        ["What are the visa requirements for Poland?"], generator,
    )
    assert clarification is None
    assert _ask(generator, resolved).startswith(DEPENDS_EN)


@pytest.mark.parametrize("removed", ["لازم يكون مكتوب", "وبعضها أل", "وبيرده لو"])
def test_no_refund_answer_when_a_condition_is_missing(removed):
    import json

    chunks = json.loads(
        (Path(__file__).parent / "guide_index_snapshot.json").read_text(encoding="utf-8")
    )
    source = {
        "لازم يكون مكتوب": general_facts.FACTS["refund"][1]["contract"][0],
        "وبعضها أل": general_facts.FACTS["refund"][1]["ask"][0],
        "وبيرده لو": general_facts.FACTS["refund"][1]["private"][0],
    }[removed]
    without = [c for c in chunks if not _compile(source).search(_compact(c["text"]))]
    assert len(without) < len(chunks)
    assert general_facts.answer_general(PL12, ["بولندا"], "ar", lambda text: without) is None
