"""Repair R6: the APS certificate and the price of German student insurance."""

import re
from pathlib import Path

import pytest

from src.generation import general_facts
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


DE12 = "محتاج شهادة APS عشان اقدم على ألمانيا؟"
DE13 = "كم تكلفة التأمين الصحي الحكومي للطالب في ألمانيا شهريًا؟"
APS_AR = (
    "لا، شهادة APS غير مطلوبة من المصريين للدراسة في ألمانيا.\n\n"
    "- يذكر الدليل أن هذه الشهادة للصين والهند وفيتنام، وليست للمصريين. (ص. 24)"
)
PRICE_AR = (
    "يتوقف سعر التأمين الصحي الحكومي للطالب في ألمانيا على عمره.\n\n"
    "- التأمين الحكومي للطالب نحو 141 يورو شهريًا حتى سن 23، و146 يورو شهريًا بعدها. "
    "ويستمر حتى سن 30، وبعد سن 30 يصبح أغلى بكثير. (ص. 15)"
)


@pytest.fixture(scope="module")
def pdf_pages():
    pymupdf = pytest.importorskip("pymupdf")
    guide = Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf"
    with pymupdf.open(guide) as document:
        return [re.sub(r"\s+", " ", page.get_text()) for page in document]


def test_aps_fact_is_in_the_pdf_on_page_24_only(pdf_pages):
    assert [n for n, text in enumerate(pdf_pages, 1) if "APS" in text] == [24]
    assert "مش مطلوب شهادة" in pdf_pages[23]
    assert "للمصريين (دي للصين والهند وفيتنام" in pdf_pages[23]


def test_insurance_price_is_in_the_pdf_and_consistent(pdf_pages):
    page = pdf_pages[14]
    start = page.index("التأمين الحكومي للطالب حوالي")
    passage = page[start:page.index("التأمين الخاص للطالب", start)]
    assert re.findall(r"\d+", passage) == ["141", "23", "146", "30", "30"]
    assert "شهريا" in passage and "أغلى" in passage
    # Page 25 repeats the same prices and age.
    again = pdf_pages[24]
    start = again.index("التأمين الحكومي")
    assert re.findall(r"\d+", again[start:start + 60])[:3] == ["141", "23", "146"]


@pytest.mark.parametrize(("question", "answer"), [(DE12, APS_AR), (DE13, PRICE_AR)])
def test_the_two_acceptance_cases(generator, question, answer):  # noqa: F811
    assert _ask(generator, question) == answer


@pytest.mark.parametrize(
    ("question", "start", "facts"),
    [
        ("Do Egyptians need an APS certificate for Germany?", "No.", ["China, India and Vietnam", "(p. 24)"]),
        ("هل شهادة APS مطلوبة للمصريين؟", "لا،", ["(ص. 24)"]),
        ("What is the APS certificate?", "Egyptians do not need", ["China, India and Vietnam"]),
        ("How much is public health insurance in Germany per month?", "The price",
         ["141 EUR per month up to age 23", "146 EUR per month after", "until age 30", "(p. 15)"]),
        ("التأمين الصحي في ألمانيا بكام؟", "يتوقف سعر", ["141", "146"]),
        # over 30: the student price must not be given as the answer
        ("How much is health insurance in Germany for a 32 year old student?", "The price",
         ["after 30 it becomes much more expensive"]),
    ],
)
def test_same_question_in_other_words(generator, question, start, facts):  # noqa: F811
    answer = _ask(generator, question)
    assert answer.startswith(start)
    assert [fact for fact in facts if fact not in answer] == []
    assert "30,000" not in answer


@pytest.mark.parametrize(
    "question",
    [
        "Is health insurance required in Germany?", "What insurance do I need for Germany?",
        "هل التأمين الصحي مطلوب في ألمانيا؟", "ما شروط القبول والتأمين الصحي في ألمانيا؟",
        "How much coverage must health insurance for Germany have?",
        "How much is travel insurance for a German visa?", "تأمين السفر لفيزا ألمانيا بكام؟",
        "How much is private health insurance in Germany?",
        "How much are tuition and health insurance in Germany?",
        "What documents do I need for Germany, and is APS one of them?",
        "ما هي شروط القبول في ألمانيا؟", "What are the admission requirements in Germany?",
        "How much are living costs in Germany?",
    ],
)
def test_every_other_germany_question_keeps_its_own_path(question):
    assert general_facts.find_topic(question, ["ألمانيا"]) is None


def test_other_countries_are_not_given_german_prices():
    assert general_facts.find_topic("How much is health insurance in Italy?", ["إيطاليا"]) is None
    assert general_facts.find_topic(
        "How much is health insurance in Germany and Italy?", ["ألمانيا", "إيطاليا"]
    ) is None
