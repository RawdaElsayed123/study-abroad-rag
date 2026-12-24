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


# One named university: its own fact and no other.
ONE_UNIVERSITY = [
    # Spain
    ("جامعة IE في إسبانيا أول سنة بكام؟", "26,500 يورو", 28), ("How much does IE University in Spain cost?", "26,500 EUR", 28),
    ("كم رسوم الجامعة الأوروبية في إسبانيا؟", "500 يورو رسوم حجز", 28),
    ("What are the tuition fees at Universidad Europea in Spain?", "500 EUR reservation fee", 28),
    # Poland: three universities share the city's name
    ("كم رسوم البيزنس في جامعة وارسو في بولندا؟", "جامعة وارسو: البيزنس والإدارة 4,000 يورو", 32),
    ("How much is business at the University of Warsaw in Poland?", "University of Warsaw: business and management 4,000 EUR", 32),
    ("بكالوريوس علوم حاسب في جامعة وارسو التقنية في بولندا بكام؟", "علوم الحاسب 5,520 يورو", 32),
    ("How much is computer science at Warsaw University of Technology in Poland?", "computer science 5,520 EUR", 32),
    ("كم رسوم الطب في جامعة وارسو الطبية؟ أقصد بولندا", "الطب 18,800 يورو", 32),
    ("How much is medicine at the Medical University of Warsaw in Poland?", "medicine 18,800 EUR", 32),
    ("كم رسوم الطب في جامعة ياجيلونيان في بولندا؟", "الطب 16,000 يورو", 32),
    ("How much is medicine at Jagiellonian University in Poland?", "medicine 16,000 EUR", 32),
    ("كم رسوم جامعة كوزمينسكي في بولندا؟", "19,400 زلوتي", 32),
    ("What are the tuition fees at Kozminski University in Poland?", "19,400 PLN", 32),
    # Georgia: two universities named after the Caucasus
    ("كم رسوم الصيدلة في جامعة تبليسي الطبية في جورجيا؟", "والصيدلة 3,500", 36),
    ("How much is pharmacy at Tbilisi State Medical University in Georgia?", "pharmacy 3,500 USD", 36),
    ("كم رسوم الطب في جامعة باتومي في جورجيا؟", "جامعة باتومي الحكومية", 36),
    ("How much is medicine at Batumi State University in Georgia?", "Batumi State University", 36),
    ("كم رسوم علوم الحاسب في جامعة إيليا في جورجيا؟", "وعلوم الحاسب 4,500", 36),
    ("How much is computer science at Ilia State University in Georgia?", "computer science 4,500 USD", 36),
    ("كم رسوم جامعة كوتايسي في جورجيا؟", "الإدارة 5,500 يورو", 36),
    ("What are the tuition fees at Kutaisi International University in Georgia?", "management 5,500 EUR", 36),
    ("مصاريف البيزنس في جامعة القوقاز في جورجيا كام؟", "جامعة القوقاز: البيزنس والحاسبات 5,500 دولار", 36),
    ("How much is business at Caucasus University in Georgia?", "business and computing 5,500 USD", 36),
    ("كم رسوم الطب في جامعة القوقاز الدولية في جورجيا؟", "والطب 6,000", 36),
    ("How much is medicine at Caucasus International University in Georgia?", "medicine 6,000 USD, dentistry 5,000 USD", 36),
    ("كم رسوم البيزنس في جامعة أوروبا الشرقية في جورجيا؟", "جامعة أوروبا الشرقية", 36),
    ("How much is business at East European University in Georgia?", "East European University", 36),
    # the merit discounts in Turkey
    ("ما نسب الإعفاء التي تمنحها جامعة سابانجي التركية للمتفوقين؟", "سابانجي من 25% إلى 75%", 34),
    ("What scholarships does Sabancı University in Turkey offer?", "25–75% of tuition", 34),
    ("ما المنح في جامعة كوتش في تركيا؟", "وكوتش إعفاءات جزئية أو كاملة", 34),
    ("What scholarships does Koç University in Turkey offer?", "Koç gives partial or full waivers", 34),
    ("ما المنح في جامعة ميديبول في تركيا؟", "خصم 15% لجنسيات معينة منها المصرية", 34),
    ("What scholarships does Medipol in Turkey offer?", "15% off for certain nationalities including Egyptian", 34),
]


@pytest.mark.parametrize(("question", "wanted", "page"), ONE_UNIVERSITY)
def test_one_named_university_gives_only_its_fact(generator, question, wanted, page):  # noqa: F811
    answer = _ask(generator, question)
    fact, = bullets(answer)
    assert answer == fact and wanted in fact
    assert fact.endswith(f"(ص. {page})" if re.search("[ء-ي]", question) else f"(p. {page})")


@pytest.mark.parametrize(("question", "rule", "law"), [
    ("جامعة إيليا في جورجيا عايزة مستوى إيه في الإنجليزي؟",
     ["جامعة إيليا", "IELTS 5.5", "خطاب من المدرسة", "اختبار إلكتروني", "(ص. 36)"],
     "- قانون جديد من يونيو 2026 يطلب شهادة لغة معترفًا بها من الحكومة، وما زال تطبيقه قيد التحديد. (ص. 36)"),
    ("What IELTS score does Ilia State University in Georgia need?",
     ["Ilia State University", "IELTS 5.5", "a letter from the school", "an online test", "(p. 36)"],
     "- A new law from June 2026 requires a government-recognised language certificate; how it will be applied is still being settled. (p. 36)"),
])
def test_ilia_english_keeps_the_warning_about_the_new_law(generator, question, rule, law):  # noqa: F811
    first, second = _ask(generator, question).splitlines()
    assert all(text in first for text in rule)
    assert second == law


def test_the_new_law_is_only_added_to_ilias_language_rule(generator):  # noqa: F811
    for question, *_ in ONE_UNIVERSITY:
        answer = _ask(generator, question)
        assert "قانون جديد" not in answer and "new law" not in answer


@pytest.mark.parametrize("question", [
    # general, or any university in a place
    "كم رسوم الجامعات في بولندا؟", "مصاريف جامعة في وارسو في بولندا كام؟", "How much is a Warsaw university in Poland?",
    "مصاريف جامعة جورجيا كام؟", "كم رسوم الجامعات في إسبانيا غير IE؟", "ما التخفيضات المتاحة في الجامعات التركية؟",
    "ما مستوى اللغة المطلوب في جورجيا؟",
    # a comparison or two universities
    "أنهي أرخص في بولندا، كوزمينسكي ولا جامعة وارسو؟", "ما الفرق بين رسوم جامعة إيليا وجامعة القوقاز في جورجيا؟",
    "ما المنح في جامعتي سابانجي وميديبول في تركيا؟",
    # yes or no, and two topics
    "هل جامعة IE في إسبانيا غالية؟", "مصاريف جامعة IE في إسبانيا والتأشيرة كام؟",
    # a university or a subject without a stored fact
    "كم رسوم جامعة برشلونة في إسبانيا؟", "كم رسوم جامعة وارسو لعلوم الحياة في بولندا؟", "كم رسوم الطب في جامعة وارسو في بولندا؟",
    "ما المنح في جامعة بهتشه شهير في تركيا؟",
    # another topic
    "مصاريف المعيشة في وارسو في بولندا كام؟", "جامعة وارسو بتقبل أيلتس كام في بولندا؟",
    # countries covered before
    "كم رسوم جامعة بوكوني في إيطاليا؟", "كم رسوم كورفينوس في المجر؟", "كم رسوم جامعة سابانجي في تركيا؟",
    "ما درجة IELTS المطلوبة في جامعة كورفينوس في المجر؟", "What does TUM in Germany charge per semester?",
])
def test_other_questions_are_answered_as_before(generator, question, monkeypatch):  # noqa: F811
    answer = _ask(generator, question)
    former = {country: guide_facts._ONE_UNIVERSITY[country] for country in ("إيطاليا", "المجر", "تركيا")}
    monkeypatch.setattr(guide_facts, "_ONE_UNIVERSITY", former)
    monkeypatch.setattr(guide_facts, "_ONE_UNIVERSITY_ELSEWHERE", {})
    assert _ask(generator, question) == answer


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
