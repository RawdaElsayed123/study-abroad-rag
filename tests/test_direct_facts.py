"""Repair P1: the fact asked for comes first, without the unrelated ones."""

import re
from pathlib import Path

import pytest

from src.generation import guide_facts
from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


def bullets(answer):
    return re.findall(r"(?m)^- .+", answer)


# question, what the first fact must contain, page, facts at most, what may not appear
CASES = {
    "ES03": ("كيف أعادل شهادة الثانوية المصرية للدراسة في إسبانيا؟", ["Homologación", "ترجمة محلفة", "Tasa 079"], 28, 2, "PCE|140"),
    "ES10": ("كم مادة يمكنني أن أمتحن فيها في PCE في إسبانيا، وإلى كم ترتفع الدرجة؟", ["حتى 6 مواد", "أعلى 4", "حتى 10 أو 14"], 28, 2, "Tasa|140"),
    "IT03": ("What are tuition fees at Sapienza University for an Egyptian student?", ["Sapienza", "300 EUR per year"], 26, 1, "18,550|Turin|Bologna"),
    "HU01": ("How much is medicine at Semmelweis in Hungary?", ["10,450 USD per semester for medicine", "400 USD", "2,000 USD deposit"], 30, 1, "7,900|Debrecen"),
    "HU11": ("ما درجة IELTS المطلوبة في جامعة كورفينوس في المجر؟", ["كورفينوس IELTS 6.0"], 30, 2, "BME|IBS|5\\.5"),
    "TR04": ("How much does Koç University charge for medicine in Turkey?", ["59,000 USD for medicine", "38,000 USD"], 34, 1, "28,000|Medipol"),
}


@pytest.mark.parametrize("case", CASES)
def test_requested_fact_comes_first(generator, case):  # noqa: F811
    question, wanted, page, most, unrelated = CASES[case]
    answer = _ask(generator, question)
    facts = bullets(answer)
    assert answer.startswith("- ") and 1 <= len(facts) <= most
    assert all(text in facts[0] for text in wanted)
    assert all(re.search(rf"\((?:p|ص)\. {page}\)$", fact) for fact in facts)
    assert not re.search(unrelated, answer)


@pytest.mark.parametrize(
    ("question", "first"),
    [
        ("ازاي اعادل الثانوية المصرية في إسبانيا؟", "Homologación"),
        ("How do I get my Egyptian high school certificate recognised in Spain?", "Homologación"),
        ("كام مادة في امتحان PCE في إسبانيا وبتوصل الدرجة لكام؟", "امتحانات PCE"),
        ("How many PCE subjects can I take in Spain and what score can I reach?", "PCE exams"),
        ("مصاريف جامعة سابينزا كام؟", "300 يورو"), ("الطب في سيملفايس في المجر بكام؟", "10,450 دولار"),
        ("What IELTS score does Corvinus in Hungary need?", "Corvinus asks for IELTS 6.0"),
        ("الطب في جامعة كوتش في تركيا بكام؟", "59,000 دولار للطب"),
        ("What are the tuition fees at Koç University in Turkey?", "38,000 USD"),
        ("How much is medicine at Medipol in Turkey?", "medicine 40,000 USD"),
    ],
)
def test_other_wordings(generator, question, first):  # noqa: F811
    assert first in bullets(_ask(generator, question))[0]


@pytest.mark.parametrize(
    ("question", "count"),
    [
        ("What are the admission requirements in Spain?", 6), ("ما شروط القبول في إسبانيا؟", 6),
        ("When are the PCE exams in Spain and how much do they cost?", 6), ("What are the tuition fees in Italy?", 9),
        ("How much is medicine in Hungary?", 4), ("How much is medicine in Turkey?", 4), ("ما مستوى اللغة المطلوب في المجر؟", 2),
        ("Which is cheaper for medicine in Hungary, Semmelweis or Debrecen?", 4),
    ],
)
def test_wider_questions_keep_every_fact(generator, question, count):  # noqa: F811
    assert len(bullets(_ask(generator, question))) == count


def test_comparison_is_untouched(generator):  # noqa: F811
    answer = _ask(generator, "Compare medicine tuition in Hungary and Turkey.")
    assert all(name in answer for name in ("Semmelweis", "Debrecen", "Medipol", "Koç"))
    assert len(bullets(answer)) > 6


def test_subject_the_university_does_not_list_is_not_narrowed(generator):  # noqa: F811
    # Semmelweis has no engineering fee in the guide.
    assert "BME" in _ask(generator, "How much is engineering at Semmelweis in Hungary?")


def test_no_model_call(generator):  # noqa: F811
    class NoModel:
        def generate(self, prompt):
            pytest.fail("the fact itself is the answer")

    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModel(), max_context_chunks=4)
    for question, *_ in CASES.values():
        assert mine.generate(question, source="guide.pdf")["answer"]


def test_every_university_key_names_a_fact():
    for country, names in guide_facts._ONE_UNIVERSITY.items():
        facts = " ".join(rule[3] for rule in guide_facts.RULES[country] if "tuition" in rule[0].split())
        assert all(name in facts for name in names)


def test_figures_are_in_the_pdf():
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf") as document:
        page = {n: re.sub(r"\s+", "", document[n - 1].get_text()) for n in (26, 28, 30, 34)}
    assert "كوتش38,000والطب59,000" in page[34]
    assert "10,450،دوالرللفصلللطبواألسنان" in page[30]
    assert "ELTEوكورفينوسIELTS6.0" in page[30] and "المطلوبB2" in page[30]
    assert "سابينزا300يوروفيالسنة" in page[26]
    assert "Tasa079" in page[28] and "PCE" in page[28]
