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
    # two universities, not about fees
    "ما المنح في جامعتي سابانجي وميديبول في تركيا؟",
    # two topics
    "مصاريف جامعة IE في إسبانيا والتأشيرة كام؟",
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
        ("Which is cheaper for medicine in Hungary, Semmelweis or Debrecen?", 2),
    ],
)
def test_wider_questions_keep_every_fact(generator, question, count):  # noqa: F811
    assert len(bullets(_ask(generator, question))) == count


# Prices of two named universities, or of one asked "is it expensive?": P4, P5, P6, P7
# and P9 of the live check. The stored facts are shown, in the order asked, without a verdict.
KOZMINSKI = "خاص، كوزمينسكي (وارسو، الأقوى في البيزنس): 19,400 زلوتي للفصل في السنة الأولى وتزيد كل سنة. (ص. 32)"
KOZMINSKI_EN = "Private, Kozminski (Warsaw, strongest in business): 19,400 PLN per semester in the first year, rising each year. (p. 32)"
WARSAW = "حكومي، جامعة وارسو: البيزنس والإدارة 4,000 يورو، والبيزنس الدولي 4,200، وعلوم البيانات 4,900، والعلاقات الدولية 4,300، والآثار 2,300. (ص. 32)"
WARSAW_EN = "Public, University of Warsaw: business and management 4,000 EUR, international business 4,200 EUR, data science 4,900 EUR, international relations 4,300 EUR, archaeology 2,300 EUR. (p. 32)"
ILIA = "حكومي، جامعة إيليا الحكومية، سنويًا: هندسة الحاسبات 5,000 دولار، وعلوم الحاسب 4,500، والمدني والكهرباء 4,000، والماجستير 3,200 دولار. (ص. 36)"
ILIA_EN = "Public, Ilia State University, per year: computer engineering 5,000 USD, computer science 4,500 USD, civil and electrical engineering 4,000 USD, master's 3,200 USD. (p. 36)"
CAUCASUS = "خاص، جامعة القوقاز: البيزنس والحاسبات 5,500 دولار، والعمارة والعلاقات الدولية 5,000، والطب 6,000 دولار سنويًا. (ص. 36)"
CAUCASUS_EN = "Private, Caucasus University: business and computing 5,500 USD, architecture and international relations 5,000 USD, medicine 6,000 USD per year. (p. 36)"
IE = "الجامعات الخاصة: جامعة IE (الأشهر في البيزنس والتقنية) 26,500 يورو للسنة الأولى. (ص. 28)"
IE_EN = "Private: IE University (best known for business and technology) charges 26,500 EUR for the first year. (p. 28)"
EUROPEA = "الجامعات الخاصة: الجامعة الأوروبية (Universidad Europea) تأخذ 65 يورو لاختبار القبول و500 يورو رسوم حجز، وتختلف رسومها الدراسية حسب الحرم والبرنامج. (ص. 28)"
EUROPEA_EN = "Private: Universidad Europea charges 65 EUR for the admission test and a 500 EUR reservation fee; its tuition depends on campus and programme. (p. 28)"
SEMMELWEIS_EN = "Public, Semmelweis (best known for medicine): 10,450 USD per semester for medicine and dentistry, 6,620 USD for pharmacy, plus a 400 USD application fee and a 2,000 USD deposit deducted from tuition. (p. 30)"
DEBRECEN_EN = "Public, Debrecen: medicine 16,900 USD, dentistry 17,500 USD, pharmacy 8,000 USD per year, plus a 150 USD application fee and 350 USD exam fee. Health insurance is included. (p. 30)"
FEES_LEAD = {True: "These are the fees the guide gives:", False: "هذه الرسوم التي يذكرها الدليل:"}
NOT_COMPARABLE = {
    True: "The currency or the period (semester or year) is not the same, so these figures cannot be compared directly.",
    False: "العملة أو المدة (فصل أو سنة) ليست واحدة، فلا يمكن مقارنة هذه الأرقام مباشرة.",
}
PROGRAMMES = {
    True: "The guide does not establish that these fees are for equivalent programmes or study levels, so this is not a like-for-like comparison.",
    False: "لا يوضح الدليل أن هذه الرسوم لبرامج أو مراحل دراسية متكافئة، لذلك لا تُعد هذه مقارنة بين حالتين متماثلتين.",
}
NO_TUITION_FIGURE = {
    True: "The guide gives no tuition figure for Universidad Europea: the 65 EUR and 500 EUR are admission-test and reservation fees, not tuition.",
    False: "لا يذكر الدليل رسومًا دراسية للجامعة الأوروبية: 65 يورو لاختبار القبول و500 يورو رسوم حجز، وليست رسومًا دراسية.",
}
# question, facts in order, the closing note
NAMED_FEES = [
    # the exact questions of the live check
    ("Which is cheaper in Poland, Kozminski or University of Warsaw?", [KOZMINSKI_EN, WARSAW_EN], NOT_COMPARABLE),  # P4
    ("Ilia or Caucasus University in Georgia — compare their tuition.", [ILIA_EN, CAUCASUS_EN], PROGRAMMES),  # P5
    ("Is IE University expensive?", [IE_EN], None),  # P6
    ("Is Kozminski expensive?", [KOZMINSKI_EN], None),  # P7
    ("What are the costs at IE University and Universidad Europea?", [IE_EN, EUROPEA_EN], NO_TUITION_FIGURE),  # P9
    # no topic recognised
    ("أنهي أرخص في بولندا، كوزمينسكي ولا جامعة وارسو؟", [KOZMINSKI, WARSAW], NOT_COMPARABLE),
    ("Which is cheaper in Poland, Kozminski or the University of Warsaw?", [KOZMINSKI_EN, WARSAW_EN], NOT_COMPARABLE),
    ("Which is cheaper in Georgia, Ilia State University or Caucasus University?", [ILIA_EN, CAUCASUS_EN], PROGRAMMES),
    ("جامعة إيليا ولا جامعة القوقاز أرخص في جورجيا؟", [ILIA, CAUCASUS], PROGRAMMES),
    ("هل جامعة القوقاز أغلى من جامعة إيليا في جورجيا؟", [CAUCASUS, ILIA], PROGRAMMES),
    ("هل جامعة IE في إسبانيا غالية؟", [IE], None),
    ("جامعة IE في إسبانيا غالية ولا لأ؟", [IE], None),
    ("Is IE University in Spain cheap?", [IE_EN], None),
    ("Is Kozminski University in Poland expensive?", [KOZMINSKI_EN], None),
    ("هل كوزمينسكي في بولندا غالية؟", [KOZMINSKI], None),
    ("How much are IE University and Universidad Europea in Spain?", [IE_EN, EUROPEA_EN], NO_TUITION_FIGURE),
    ("مصاريف كوزمينسكي وجامعة وارسو في بولندا كام؟", [KOZMINSKI, WARSAW], NOT_COMPARABLE),
    # tuition already recognised
    ("قارن مصاريف جامعة إيليا وجامعة القوقاز في جورجيا.", [ILIA, CAUCASUS], PROGRAMMES),
    ("ما الفرق بين رسوم جامعة إيليا وجامعة القوقاز في جورجيا؟", [ILIA, CAUCASUS], PROGRAMMES),
    ("مصاريف جامعة كوزمينسكي وجامعة وارسو كام؟", [KOZMINSKI, WARSAW], NOT_COMPARABLE),
    ("مصاريف جامعة وارسو وجامعة كوزمينسكي في بولندا كام؟", [WARSAW, KOZMINSKI], NOT_COMPARABLE),
    ("مصاريف جامعة IE والجامعة الأوروبية كام؟", [IE, EUROPEA], NO_TUITION_FIGURE),
    ("Which is cheaper for medicine in Hungary, Semmelweis or Debrecen?", [SEMMELWEIS_EN, DEBRECEN_EN], NOT_COMPARABLE),
    ("Is medicine at Semmelweis in Hungary expensive?", [SEMMELWEIS_EN], None),
    ("Are tuition fees at Kozminski in Poland expensive?", [KOZMINSKI_EN], None),
    # IE's full name without the country
    ("هل جامعة IE غالية؟", [IE], None),
    ("هل مصاريف جامعة IE غالية؟", [IE], None),
    ("Are the fees at IE University expensive?", [IE_EN], None),
]


class NoModelAtAll:
    def generate(self, *args, **kwargs):
        pytest.fail("no model may write or judge this answer")


@pytest.mark.parametrize(("question", "facts", "note"), NAMED_FEES)
def test_named_fees_are_shown_without_a_verdict_or_a_model(generator, question, facts, note):  # noqa: F811
    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModelAtAll(), max_context_chunks=4)
    english = not re.search("[ء-ي]", question)
    expected = f"{FEES_LEAD[english]}\n\n" + "\n".join(f"- {fact}" for fact in facts)
    if note:
        expected += f"\n\n{note[english]}"
    # Word for word: no converted, yearly or invented figure and no "cheaper".
    assert mine.generate(question, source="guide.pdf")["answer"] == expected


def test_the_stand_in_model_fails_as_soon_as_it_is_called(generator):  # noqa: F811
    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModelAtAll(), max_context_chunks=4)
    with pytest.raises(pytest.fail.Exception, match="no model may write"):
        mine.generate("Is IE expensive?", source="guide.pdf")


@pytest.mark.parametrize(("question", "fact"), [
    ("جامعة IE بكام؟", IE), ("How much does IE University cost?", IE_EN), ("What is the tuition at IE University?", IE_EN),
])
def test_ie_university_is_in_spain_when_its_fees_are_asked(generator, question, fact):  # noqa: F811
    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModelAtAll(), max_context_chunks=4)
    assert mine.generate(question, source="guide.pdf")["answer"] == f"- {fact}"


MEDIPOL_LAW = "خاص، ميديبول: هندسة الحاسبات 6,500 دولار، والهندسة المدنية 5,000، والبيزنس 5,500، والاقتصاد 4,500، والحقوق 8,000 دولار. (ص. 34)"
MEDIPOL_LAW_EN = "Private, Medipol: computer engineering 6,500 USD, civil engineering 5,000 USD, business 5,500 USD, economics 4,500 USD, law 8,000 USD. (p. 34)"


@pytest.mark.parametrize(("question", "fact"), [
    ("Is law tuition at Medipol in Turkey expensive?", MEDIPOL_LAW_EN), ("Is law at Medipol in Turkey expensive?", MEDIPOL_LAW_EN),
    ("هل مصاريف الحقوق في ميديبول في تركيا غالية؟", MEDIPOL_LAW), ("هل كلية الحقوق في جامعة ميديبول في تركيا غالية؟", MEDIPOL_LAW),
])
def test_law_is_a_subject_with_its_own_stored_fee(generator, question, fact):  # noqa: F811
    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModelAtAll(), max_context_chunks=4)
    lead = FEES_LEAD[not re.search("[ء-ي]", question)]
    assert mine.generate(question, source="guide.pdf")["answer"] == f"{lead}\n\n- {fact}"


@pytest.mark.parametrize("question", [
    "Compare law tuition at Ilia and Caucasus University in Georgia.", "قارن مصاريف الحقوق في جامعة إيليا وجامعة القوقاز في جورجيا.",
])
def test_two_universities_with_law_fees_would_be_compared(generator, question, monkeypatch):  # noqa: F811
    # Only Medipol has a law fee in the guide, so the tag is added here.
    real = guide_facts._matched_rules
    monkeypatch.setattr(guide_facts, "_matched_rules", lambda country, topic, chunks: [
        {**rule, "tags": rule["tags"] | {"law"}} if re.search("Ilia|Caucasus University", rule["text"][0]) else rule
        for rule in real(country, topic, chunks)
    ])
    english = question.isascii()
    facts = [ILIA_EN, CAUCASUS_EN] if english else [ILIA, CAUCASUS]
    assert bullets(_ask(generator, question)) == [f"- {fact}" for fact in facts]


@pytest.mark.parametrize(("question", "countries"), [
    ("What is the law tuition at IE University?", ["إسبانيا"]), ("مصاريف كلية الحقوق في جامعة IE كام؟", ["إسبانيا"]),
    # law does not open the door to another topic, or to "IE" alone
    ("How much is a dorm for law students at IE University?", []), ("How much are living costs for law at IE University?", []),
    ("How much is the visa for a law student at IE University?", []), ("How much is the law language test at IE University?", []),
    ("How much is the deposit for law at IE University?", []), ("What are the application fees for law at IE University?", []),
    ("سكن طلاب الحقوق في جامعة IE بكام؟", []), ("عربون الحقوق في جامعة IE كام؟", []), ("تأشيرة طالب حقوق في جامعة IE بكام؟", []),
    ("رسوم التقديم لكلية الحقوق في جامعة IE كام؟", []), ("How much is law at IE?", []), ("What is the best law school, IE University?", []),
])
def test_law_at_ie_university_is_about_its_tuition_only(question, countries):
    assert guide_facts.place_countries(question) == countries


@pytest.mark.parametrize("question", [
    "Is IE expensive?", "هل IE غالية؟", "How much does IE cost?", "IE tuition fees?", "How much is tuition, i.e. at a university?",
    "Is IE University good?", "What documents does IE University need?", "What IELTS does IE University need?",
    "How much is the dorm at IE University?", "How much are living costs near IE University?", "How much is the deposit at IE University?",
    "مصاريف جامعة IE والتأشيرة كام؟", "How much is the application fee at IE University?",
    "Which is better, IE University or Universidad Europea, and how much is it?",
    "Is IE University cheaper than Bocconi?", "Compare tuition at IE University and Caucasus University.",
    "Compare the fees of IE University with universities in Italy.",
])
def test_ie_alone_or_outside_its_fees_names_no_country_by_itself(monkeypatch, question):
    found = guide_facts.place_countries(question)
    monkeypatch.setattr(guide_facts, "_IE_UNIVERSITY", re.compile(r"(?!)"))
    assert found == guide_facts.place_countries(question)


@pytest.mark.parametrize(("question", "warned"), [
    ("Which is cheaper in Hungary, ELTE or Corvinus?", True),  # EUR per semester, EUR per year
    ("Which is cheaper in Hungary, BME or ELTE?", False),  # both EUR per semester
    ("Which is cheaper in Hungary, Debrecen or Szeged?", True),  # USD per year, EUR per semester
    ("Which is cheaper in Turkey, METU or Medipol?", True),  # per semester, period not stated
    ("Which is cheaper in Georgia, Kutaisi International University or Ilia State University?", True),  # EUR, USD
    ("Which is cheaper in Italy, Sapienza or Bocconi?", False),
])
def test_the_warning_follows_the_stored_currency_and_period(generator, question, warned):  # noqa: F811
    answer = _ask(generator, question)
    assert answer.startswith(FEES_LEAD[True]) and (NOT_COMPARABLE[True] in answer) is warned
    assert not re.search(r"cheaper|cheapest|expensive", answer)


@pytest.mark.parametrize("question", [
    # no university, or not clearly one
    "كم رسوم الجامعات في بولندا؟", "How much is a Warsaw university in Poland?", "هل الجامعات في بولندا غالية؟",
    "Is studying in Poland expensive?", "إيليا ولا القوقاز أرخص في جورجيا؟",
    # one university without "expensive", or compared with others
    "جامعة IE في إسبانيا أول سنة بكام؟", "مصاريف كوزمينسكي في بولندا كام؟", "هل IE أغلى جامعة في إسبانيا؟",
    "Is IE University more expensive than other universities in Spain?", "كوزمينسكي ولا جامعة لودز أرخص في بولندا؟",
    # three universities, known or not
    "أنهي أرخص في بولندا، كوزمينسكي ولا ياجيلونيان ولا جامعة وارسو؟",
    "Which is cheaper in Poland, Kozminski, Lodz or the University of Warsaw?",
    "أنهي أرخص في بولندا، كوزمينسكي ولا جامعة وارسو ولا جامعة لودز؟",
    # two countries
    "أنهي أرخص، كوزمينسكي في بولندا ولا كورفينوس في المجر؟", "Which is cheaper, IE in Spain or Bocconi in Italy?",
    "Where would a student spend less each month, Poland or Spain?",
    # not about the price
    "أنهي أحسن في بولندا، كوزمينسكي ولا جامعة وارسو؟", "Which is better in Poland, Kozminski or the University of Warsaw?",
    "كم عدد الطلاب في كوزمينسكي وجامعة وارسو في بولندا؟",
    # another price, or a second subject
    "سكن جامعة وارسو في بولندا غالي؟", "هل المعيشة في وارسو في بولندا غالية؟", "Is the dorm at Kozminski in Poland expensive?",
    "مصاريف جامعة IE في إسبانيا والتأشيرة كام؟", "Is the IE University entrance exam in Spain expensive?",
    "Are the application fees of Kozminski and the University of Warsaw in Poland the same?",
    "كوزمينسكي في بولندا بتقبل على كام دفعة، ومصاريف الفصل الأول كام؟",
    "أنهي أرخص في بولندا، كوزمينسكي ولا جامعة وارسو؟\nوالسكن بكام؟",
    "How many questions are in the Jagiellonian medical entrance exam in Poland, and how long does it last?",
    "ما درجة IELTS المطلوبة في جامعة كورفينوس في المجر؟",
    "هل ميونخ التقنية في ألمانيا غالية؟",
    # tuition already recognised: general, vague or one plain university
    "كم رسوم الجامعات في إسبانيا؟", "How much is tuition at a Warsaw university?",
    "What are the tuition fees at Sapienza University for an Egyptian student?",
    # three universities, known or not, in any position
    "Compare tuition at IE University, Universidad Europea and Carlos III.",
    "Compare tuition at Ilia and Caucasus University with UG in Georgia.",
    "Compare tuition at Lodz, Kozminski and the University of Warsaw in Poland.",
    "Compare tuition at Kozminski, Lodz and the University of Warsaw in Poland.",
    "قارن مصاريف جامعة لودز وكوزمينسكي وجامعة وارسو في بولندا.", "قارن مصاريف كوزمينسكي وجامعة لودز وجامعة وارسو في بولندا.",
    "قارن مصاريف كوزمينسكي وجامعة وارسو وجامعة لودز في بولندا.", "أنهي أرخص في بولندا، لودز وكوزمينسكي وجامعة وارسو؟",
    # two countries
    "Compare tuition at IE University and Bocconi.", "Is IE University cheaper than Bocconi?",
    "Compare the fees of IE University with universities in Italy.", "Compare tuition at IE University and Caucasus University.",
    "قارن مصاريف جامعة IE وجامعة القوقاز.",
    # better, or another kind of fee or topic
    "Which is better, IE University or Universidad Europea?", "مصاريف جامعة IE والتأشيرة كام؟",
    "How much is the deposit at IE University?", "How much is the dorm at IE University?",
    "Compare tuition and living costs at Ilia and Caucasus University in Georgia.",
    "What are the application fees at Kozminski and the University of Warsaw?",
    "ما رسوم التقديم في كوزمينسكي وجامعة وارسو في بولندا؟", "قارن مصاريف السكن في جامعة إيليا وجامعة القوقاز في جورجيا.",
    # different programmes, or one the university has no stored fee for
    "Is medicine at Semmelweis or engineering at BME cheaper in Hungary?", "Is computer science at Semmelweis in Hungary expensive?",
    "Compare law tuition at Ilia and Caucasus University in Georgia.", "قارن مصاريف الحقوق في جامعة إيليا وجامعة القوقاز في جورجيا.",
    "Compare law tuition at Medipol and Bilkent in Turkey.",
    "Compare architecture tuition at Ilia and Caucasus University in Georgia.",
    # law with another kind of fee
    "What is the law deposit at Ilia and Caucasus University in Georgia?", "عربون الحقوق في جامعة إيليا وجامعة القوقاز في جورجيا كام؟",
    "Compare law application fees at Ilia and Caucasus University in Georgia.", "سكن طلاب الحقوق في ميديبول في تركيا غالي؟",
    # "IE" alone
    "Is IE expensive?", "هل IE غالية؟", "How much does IE cost?", "IE tuition fees?",
])
def test_other_price_questions_are_answered_as_before(generator, question, monkeypatch):  # noqa: F811
    answer = _ask(generator, question)
    assert FEES_LEAD[True] not in answer and FEES_LEAD[False] not in answer
    monkeypatch.setattr(guide_facts, "_named_fees", lambda *args: None)
    monkeypatch.setattr(guide_facts, "_IE_UNIVERSITY", re.compile(r"(?!)"))
    assert _ask(generator, question) == answer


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
