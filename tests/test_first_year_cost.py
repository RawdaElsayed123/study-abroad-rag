"""Repair R3: the whole first year in Italy, from the table on page 7."""

import re
from pathlib import Path

import pytest

from src.generation import general_facts
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


IT13 = "Roughly how much does the whole first year in Italy cost at a public university?"
LEAD_EN = ("The guide's rough estimate for the whole first year at a public university in Italy "
           "is 11,000–15,000 EUR (table on page 7).")
LEAD_AR = ("التقدير التقريبي في الدليل للسنة الأولى الكاملة في جامعة حكومية في إيطاليا "
           "من 11,000 إلى 15,000 يورو (جدول الصفحة 7).")
# Every amount page 7 gives for this estimate, and the year.
ALLOWED = {"11,000", "15,000", "5,000", "35,000", "8,000", "25,000", "2026", "2027", "7"}


@pytest.fixture(scope="module")
def page_7():
    pymupdf = pytest.importorskip("pymupdf")
    guide = Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf"
    with pymupdf.open(guide) as document:
        return re.sub(r"\s+", " ", document[6].get_text())


def test_figure_and_conditions_are_on_page_7_of_the_pdf(page_7):
    row = page_7[page_7.index("إيطاليا (حكومي"):page_7.index("إسبانيا (حكومي")]
    assert re.findall(r"\d+,\d{3}", row) == ["11,000", "15,000"]
    assert "€" in row and "$" not in row
    assert "تقدير تقريبي للسنة األولى الكاملة" in page_7
    assert re.search(r"رسوم\+ معيشة\+ .{0,40}\(جامعة", page_7)
    note = page_7[page_7.index("األرقام دي لتخصصات"):page_7.index("وبتتغير سنويا")]
    assert "البيزنس والهندسة وعلوم الحاسب" in note
    assert re.findall(r"\d+,\d{3}", note) == ["5,000", "35,000", "8,000", "25,000"]
    assert "2026" in note and "2027" in note


def test_it13_is_answered_directly(generator):  # noqa: F811
    answer = _ask(generator, IT13)
    assert answer.startswith(LEAD_EN)
    assert "university, living costs and fees" in answer
    assert "no breakdown" in answer and "flights" in answer
    assert "business, engineering and computer science" in answer
    assert "change every year" in answer
    assert answer.count("(p. 7)") == 3
    assert "Sapienza" not in answer


@pytest.mark.parametrize(
    ("question", "lead"),
    [
        ("What budget do we need for the first year in Italy?", LEAD_EN),
        ("How much is the total first year in Italy, tuition and living together?", LEAD_EN),
        ("السنة الأولى الكاملة في إيطاليا بتكلف كام؟", LEAD_AR),
        ("كم تكلفة السنة الأولى كاملة في جامعة حكومية في إيطاليا؟", LEAD_AR),
        ("ابني هيصرف كام في أول سنة في إيطاليا شامل كل حاجة؟", LEAD_AR),
    ],
)
def test_variations_get_the_same_estimate(generator, question, lead):  # noqa: F811
    assert _ask(generator, question).startswith(lead)


@pytest.mark.parametrize(
    ("question", "more", "extra"),
    [
        ("How much does the first year of medicine in Italy cost in total?", "cost more", "5,000–35,000 USD"),
        ("Total cost of the first year at a private university in Italy?", "cost more", "8,000–25,000 EUR"),
        ("إجمالي تكلفة أول سنة طب في إيطاليا كام؟", "أعلى", "5,000 إلى 35,000 دولار"),
    ],
)
def test_dearer_choices_are_not_given_the_base_figure_as_the_answer(  # noqa: F811
    generator, question, more, extra
):
    answer = _ask(generator, question)
    assert more in answer.splitlines()[0]
    assert extra in answer


@pytest.mark.parametrize(
    "question",
    [IT13, "إجمالي تكلفة أول سنة طب في إيطاليا كام؟", "السنة الأولى الكاملة في إيطاليا بتكلف كام؟"],
)
def test_no_cost_is_invented_or_added_up(generator, question):  # noqa: F811
    answer = _ask(generator, question)
    assert set(re.findall(r"\d+(?:,\d{3})*", answer)) <= ALLOWED


@pytest.mark.parametrize(
    ("question", "countries"),
    [
        ("How much are tuition fees for the first year in Italy?", ["إيطاليا"]),
        ("How much is rent in the first year in Italy?", ["إيطاليا"]),
        ("How much is health insurance in the first year in Italy?", ["إيطاليا"]),
        ("How much does the first year at Bocconi cost?", ["إيطاليا"]),
        ("كم تكلفة الدراسة في إيطاليا؟", ["إيطاليا"]),
        ("What are living costs in Italy?", ["إيطاليا"]),
        ("What happens if he fails the first year in Italy?", ["إيطاليا"]),
        ("How much does the whole first year in Spain cost at a public university?", ["إسبانيا"]),
        ("How much does the whole first year in Germany cost at a public university?", ["ألمانيا"]),
        ("How much does the whole first year in Turkey cost?", ["تركيا"]),
        ("How much does the whole first year in Italy and Spain cost?", ["إيطاليا", "إسبانيا"]),
        ("How much does the whole first year cost?", []),
    ],
)
def test_other_questions_keep_their_own_answers(question, countries):
    assert general_facts.find_topic(question, countries) != "first_year"


def test_chosen_cost_categories_are_respected():
    question = "How much does the first year in Italy cost?\nRequested cost categories: tuition fees."
    assert general_facts.find_topic(question, ["إيطاليا"]) is None


def test_no_answer_when_the_conditions_are_missing():
    assert general_facts.answer_general(IT13, ["إيطاليا"], "en", lambda text: []) is None
