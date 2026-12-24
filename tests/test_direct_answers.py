"""Repair P2: a verified yes or no first, only when the guide settles it."""

import re
from pathlib import Path

import pytest

from src.generation import direct_answers
from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


CASES = {
    "DE05": ("هل يمكن تقديم خطاب منحة رسمية بدلًا من الحساب المغلق لتأشيرة ألمانيا؟", "نعم،", "(ص. 24)"),
    "DE09": ("My son is 17. Do we have to pay the full 75 euro visa fee for Germany?", "No. Applicants under 18 pay 37.5 EUR", "(p. 24)"),
    "ES02": ("معايا B1 إسباني، ده كفاية عشان ادرس في إسبانيا؟", "لأ،", "(ص. 28)"),
    "ES06": ("هل يُسمح بالعمل خلال إقامة البحث عن عمل بعد التخرج في إسبانيا؟", "لا،", "(ص. 29)"),
    "ES09": ("What is the price of the health insurance I need for Spain?", "The guide does not state a price", "(p. 28)"),
    "HU04": ("Is it legal to work full time during the summer holiday in Hungary?", "Yes, for up to 90 days", "(p. 31)"),
    "HU08": ("الفيزا المجرية اترفضت، اقدر اعترض؟ وفي خلال قد ايه؟", "أيوه، ممكن تتظلم من الرفض في السفارة خلال 8 أيام", "(ص. 31)"),
    "PL08": ("ينفع اقدم صورة من خطاب القبول لفيزا بولندا؟", "لأ، لازم خطاب القبول الأصلي", "(ص. 32)"),
    "PL11": ("هل يكفي تأمين سفر بقيمة 20,000 يورو لتأشيرة بولندا؟", "لا، التأشيرة تتطلب تأمين سفر بقيمة 30,000 يورو", "(ص. 32)"),
    "TR01": ("Can a first-year bachelor's student work part time in Turkey?", "No. Student residence alone does not allow work", "(p. 35)"),
    "TR08": ("ينفع ادخل تركيا للدراسة بالفيزا الإلكترونية؟", "لأ، الفيزا الإلكترونية للسياحة بس", "(ص. 34)"),
    "TR10": ("If I fail the English test at a Turkish university, do I lose my place?", "No. Students who do not pass enter a preparatory year", "(p. 34)"),
    "IT06": ("ينفع اقدم على فيزا إيطاليا من غير ما احجز سكن؟", "لأ، السكن المؤكد شرط للفيزا", "(ص. 27)"),
    "IT11": ("هل تكفي شهادة اللغة الإنجليزية في مهارتين فقط لتأشيرة إيطاليا؟", "لا، للبرامج الإنجليزية تقبل السفارة فقط شهادة B2 في المهارات الأربع", "(ص. 26)"),
    "IT12": ("لو سقطت في كل المواد أول سنة في إيطاليا، الإقامة هتتجدد؟", "لأ، التجديد شرطه", "(ص. 27)"),
}


class NoModel:
    def generate(self, prompt):
        pytest.fail("the opening is already verified")


@pytest.mark.parametrize("case", CASES)
def test_direct_answer_first_and_every_fact_kept(generator, monkeypatch, case):  # noqa: F811
    question, start, page = CASES[case]
    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModel(), max_context_chunks=4)
    answer = mine.generate(question, source="guide.pdf")["answer"]
    opening, facts = answer.split("\n\n", 1)
    assert opening.startswith(start) and opening.endswith(page)
    # The same facts as without this step, untouched.
    monkeypatch.setattr("src.generation.answer_generator.verified_opening", lambda *args: None)
    monkeypatch.setattr("src.generation.answer_generator.lead_in", lambda *args: "INTRODUCTION")
    before = _ask(generator, question)
    assert facts == before.removeprefix("INTRODUCTION\n\n")
    assert page in facts


@pytest.mark.parametrize(
    ("question", "start"),
    [
        ("Can I use an official scholarship letter instead of a blocked account for Germany?", "Yes."),
        ("ابني عنده 16 سنة، هندفع رسوم فيزا ألمانيا كاملة؟", "لأ،"),
        ("Is B1 Spanish enough to study in Spain?", "No."),
        ("Can I work while on the job-search residence in Spain after graduation?", "No."),
        ("ينفع اشتغل دوام كامل في الصيف في المجر؟", "أيوه،"),
        ("Can I appeal if my Hungarian visa is refused?", "Yes."),
        ("Can I submit a copy of the acceptance letter for the Poland visa?", "No."),
        ("Is travel insurance of 20,000 euros enough for the Poland visa?", "No."),
        ("هل يمكن لطالب البكالوريوس في السنة الأولى العمل في تركيا؟", "لا،"),
        ("Can I enter Turkey to study with an e-visa?", "No."),
        ("Can I apply for the Italy visa without booking accommodation?", "No."),
    ],
)
def test_other_wordings(generator, question, start):  # noqa: F811
    assert _ask(generator, question).startswith(start)


@pytest.mark.parametrize(
    ("country", "question"),
    [
        ("ألمانيا", "My son is 19. Do we have to pay the full 75 euro visa fee for Germany?"),
        ("ألمانيا", "Is there a discount on the 75 euro visa fee for my 17-year-old for Germany?"),
        ("ألمانيا", "My son is 17. Does he need the full visa file for Germany?"),
        ("ألمانيا", "Can a partial scholarship letter replace the blocked account in Germany?"),
        ("إسبانيا", "Is B2 Spanish enough to study in Spain?"), ("إسبانيا", "Is B1 English enough to study in Spain?"),
        ("إسبانيا", "Can I work after graduation in Spain?"), ("إسبانيا", "Is health insurance required for Spain?"),
        ("المجر", "Do I need a permit to work full time in summer in Hungary?"),
        ("المجر", "Can I work full time in summer for 120 days in Hungary?"),
        ("المجر", "How do I appeal a visa refusal in Hungary?"),
        ("بولندا", "Is travel insurance of 30,000 euros enough for the Poland visa?"),
        ("بولندا", "Is travel insurance of 20,000 zloty enough for the Poland visa?"),
        ("بولندا", "Do I need a copy of the acceptance letter for the Poland visa?"),
        ("تركيا", "Can a bachelor's student work after completing the first year in Turkey?"),
        ("تركيا", "Can a first-year master's student work in Turkey?"),
        ("تركيا", "What is the difference between the e-visa and studying on a residence in Turkey?"),
        ("تركيا", "Do I need a student visa to study in Turkey if I have an e-visa?"),
        ("إيطاليا", "Will the Italy visa be refused without accommodation?"),
        ("إيطاليا", "If he fails all exams, will Italy refuse to renew the residence?"),
        ("إيطاليا", "Is an English certificate in four skills enough for the Italy visa?"),
        ("إسبانيا", "Isn't B1 Spanish enough to study in Spain?"),
    ],
)
def test_no_verdict_when_unsure(country, question):
    every_fact = "\n".join(
        f"- {text} (p. 1)" for text in (
            "official scholarship letter", "37.5", "B1 is not enough", "working is not allowed during it", "company authorised in Spain",
            "full-time for up to 90", "appealed to the embassy within 8 days", "copies are not accepted", "travel insurance of 30,000",
            "after completing the first year", "e-visa is for tourism only", "Confirmed accommodation is a visa condition", "all four skills",
            "passed at least one exam",
        )
    )
    assert direct_answers.verified_opening(question, every_fact, [country], "en") is None


def test_no_verdict_without_the_deciding_fact_or_with_two_countries():
    question = CASES["DE09"][0]
    fact = "- The fee is 75 EUR (37.5 EUR for applicants under 18). (p. 24)"
    assert direct_answers.verified_opening(question, fact, ["ألمانيا"], "en")
    assert direct_answers.verified_opening(question, "- The fee is 75 EUR. (p. 24)", ["ألمانيا"], "en") is None
    assert direct_answers.verified_opening(question, fact, ["ألمانيا", "إسبانيا"], "en") is None


def test_every_verdict_is_in_the_pdf():
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf") as document:
        page = {n: re.sub(r"\s+", "", document[n - 1].get_text()) for n in range(1, 41)}
    for number, text in (
        (24, "أوخطابمنحةرسمية"), (24, "37.5لألقلمن18"), (28, "وB1مشكفاية"), (29, "(بدونشغلخاللها)"), (28, "منشركةمعتمدةفيإسبانيا"),
        (31, "دواملكاملحد|ودوامكامللحد90يومفيالسنةخارجفترةالدراسة"), (31, "التظلممنالرفضخالل8"), (32, "خطابالقبولاألصلي(الصورمشمقبولة)"),
        (32, "تأمينسفر30,000يورو"), (35, "بعدإتمامالسنةاألولى"), (34, "(التأشيرةاإللكترونيةللسياحةبس)"), (34, "ماينجحشبيدخلسنةتحضيرية"),
        (27, "السكنالمؤكدشرطللتأشيرة"), (26, "السفارةبتقبلبسشهادةB2فيالمهاراتاألربع"), (16, "إيطاليابتطلبامتحانواحدناجحللتجديداألول"),
    ):
        assert any(option in page[number] for option in text.split("|")), (number, text)
