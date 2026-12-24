"""Repair R4: how long graduates may stay to look for work, by country."""

import re
from pathlib import Path

import pytest

from src.api import main as api
from src.generation import guide_facts
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


CMP1 = "Which gives graduates longer to look for a job, Germany or Spain?"
DURING_FACTS = re.compile(r"140|hours per week|ساعة أسبوعي|minimum wage|الحد الأدنى للأجر|work permit is required")


@pytest.fixture(scope="module")
def pdf():
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf") as document:
        # The PDF text splits words and drops spaces around numbers.
        return [re.sub(r"\s+", "", page.get_text()) for page in document]


def test_periods_are_in_the_pdf(pdf):
    table = pdf[19]
    for row in (r"24شهرإسبانيا:.{0,60}منغيرشغل", r"18شهرألمانيا:.{0,60}السماحبالشغل", r"12شهرإيطاليا", r"9شهرالمجروبولندا",
                r"خالل6.{0,3}شهورمنالتخرجعلىإقامةلمدةسنةكحدأقصى", r"جورجيامفيشتصريحإقامةمخصص"):
        assert re.search(row, table), row


@pytest.mark.parametrize(
    ("page", "period"),
    [(25, "لحد18شهرمعحقالشغل"), (29, "24شهرغيرقابلةللتمديد(بدونشغل"), (27, "لحد12شهر"), (31, "9شهوركحدأقصى"),
     (33, "إقامةمؤقتة9شهور"), (35, "التقديمخالل6شهورعلىإقامةلمدةسنة"), (37, "مفيشتصريحإقامةمخصصللخريجين")],
)
def test_each_country_page_agrees(pdf, page, period):
    assert period in pdf[page - 1]


@pytest.mark.parametrize(
    "question",
    [
        CMP1, "Which gives graduates longer to look for a job, Spain or Germany?",
        "After graduation, which country lets you stay longer to find work, Germany or Spain?",
        "Germany vs Spain: job search time after finishing the degree?",
        "Once my son graduates, does Germany or Spain give him more time to find a job?",
        "أيهما يمنح الخريج مدة أطول للبحث عن عمل، ألمانيا أم إسبانيا؟",
        "ما مدة الإقامة للبحث عن عمل بعد إنهاء الدراسة في ألمانيا وإسبانيا؟",
        "ألمانيا ولا إسبانيا بتدي وقت أطول للخريج يدور على شغل؟",
        "لما ابني يتخرج يقدر يقعد يدور على شغل أكتر في ألمانيا ولا إسبانيا؟",
        "بعد ما يخلص الكلية يفضل يدور على شغل أكتر في إسبانيا ولا ألمانيا؟",
    ],
)
def test_spain_is_longer_than_germany_in_every_wording(generator, question):  # noqa: F811
    answer = _ask(generator, question)
    lead = answer.split("\n\n")[0]
    if re.search("[ء-ي]", question):
        assert lead == ("المدة الأطول للإقامة والبحث عن عمل بعد التخرج في إسبانيا: 24 شهرًا، مقابل حتى 18 شهرًا في ألمانيا. "
                        "لكن العمل غير مسموح خلال هذه المدة في إسبانيا، بينما هو مسموح في ألمانيا.")
        assert "(ص. 25)" in answer and "(ص. 29)" in answer
    else:
        assert lead == ("Spain gives the longer stay to look for work after graduation: 24 months, compared with up to 18 months in Germany. "
                        "However, working is not allowed during that stay in Spain, while Germany allows it.")
        assert "(p. 25)" in answer and "(p. 29)" in answer
    assert not DURING_FACTS.search(answer)
    assert "FREE MODEL TEXT" not in answer


@pytest.mark.parametrize(
    ("pair", "start"),
    [
        ("Italy or Hungary", "Italy gives the longer stay to look for work after graduation: up to 12 months, compared with up to 9 months in Hungary."),
        ("Poland or Hungary", "The stay to look for work after graduation is equally long in Hungary and Poland: 9 months."),
        ("Germany or Georgia", "Germany gives the longer stay to look for work after graduation: up to 18 months. Georgia has no job-search residence"),
        ("Germany, Spain or Italy", "Spain gives the longest stay to look for work after graduation: 24 months, compared with up to 18 months in Germany and up to 12 months in Italy."),
    ],
)
def test_other_countries(generator, pair, start):  # noqa: F811
    assert _ask(generator, f"Which gives graduates longer to look for a job, {pair}?").startswith(start)


def test_turkey_deadline_is_not_the_length_of_the_stay(generator):  # noqa: F811
    english = _ask(generator, "Which gives graduates longer to look for a job, Turkey or Hungary?")
    assert english.startswith("Turkey gives the longer stay to look for work after graduation: up to 12 months, compared with up to 9 months in Hungary.")
    assert "must apply within 6 months; that is the deadline" in english and "(p. 35)" in english
    arabic = _ask(generator, "تركيا ولا المجر مدة البحث عن عمل بعد التخرج فيهم أطول؟")
    assert "في تركيا: حتى 12 شهرًا، مقابل حتى 9 أشهر في المجر" in arabic
    assert "التقديم خلال 6 أشهر، وهذا موعد التقديم" in arabic
    assert "equally long in Italy and Turkey: up to 12 months" in _ask(
        generator, "Which gives graduates longer to look for a job, Turkey or Italy?")


@pytest.mark.parametrize(
    "question",
    ["Which country gives graduates the longest time to look for a job?", "أنهي دولة أحسن للشغل بعد التخرج؟",
     "ما الدولة التي تمنح أطول إقامة للبحث عن عمل بعد التخرج؟"],
)
def test_no_country_named_compares_all_seven(generator, question):  # noqa: F811
    answer = _ask(generator, question)
    assert re.match(r"Spain gives the longest stay|المدة الأطول .{0,45}في إسبانيا: 24", answer)
    assert {int(n) for n in re.findall(r"\((?:p|ص)\. (\d+)\)", answer)} == {25, 27, 29, 31, 33, 35, 37}
    assert not DURING_FACTS.search(answer)


@pytest.mark.parametrize(
    "question",
    [
        "Which country allows more student working hours, Germany or Spain?", "Can students work while studying in Germany and Spain?",
        "بولندا ولا المجر أحسن للشغل وانا بدرس؟", "قارن ساعات عمل الطلاب أثناء الدراسة في إيطاليا وإسبانيا.",
        "How do undergraduates find a job in Poland during the semester?", "Do I need a work permit to work as a student in Hungary or Poland?",
        "Can graduate students find a job in Hungary or Italy while studying?",
        "لما ابني يخلص الثانوية يقدر يشتغل وهو بيدرس في إيطاليا ولا إسبانيا؟",
    ],
)
def test_work_during_study_stays_separate(generator, question):  # noqa: F811
    answer = _ask(generator, question)
    assert not guide_facts.asks_after_graduation(question)
    assert not re.search(r"After graduation|بعد التخرج", answer)


def test_question_about_both_gets_both(generator):  # noqa: F811
    answer = _ask(generator, "Compare work during study and after graduation in Italy and Hungary.")
    assert "20 hours per week" in answer and "30 hours per week" in answer
    assert "Italy gives the longer stay" in answer and answer.count("After graduation:") == 2


def test_one_country(generator):  # noqa: F811
    answer = _ask(generator, "How long can graduates look for a job in Spain?")
    assert "24-month" in answer and "(p. 29)" in answer and not DURING_FACTS.search(answer)


@pytest.mark.parametrize(
    "question",
    [
        "لما ابني يتخرج الشهادة معترف بيها في مصر؟", "When he graduates, is the degree recognised in Egypt?",
        "After finishing high school can my son study in Italy or Spain?", "How much are graduate programs in Italy?",
        "بعد ما يخلص الجامعة يقدر يعمل ماجستير في إيطاليا؟",
    ],
)
def test_other_questions_are_not_taken_over(question):
    assert not guide_facts.asks_after_graduation(question)
    assert not guide_facts.asks_which_country_after_graduation(question)


def test_work_in_egypt_or_the_gulf_is_not_compared():
    for question in ("Which country's degree helps to work in Egypt after graduation?", "أنهي دولة شهادتها أحسن للشغل في الخليج بعد التخرج؟"):
        assert not guide_facts.asks_which_country_after_graduation(question)


def _follow_up(generator, question, previous):  # noqa: F811
    resolved, asked = api._contextualize_question(question, [previous], generator)
    return asked or _ask(generator, resolved)


@pytest.mark.parametrize(
    ("question", "previous"),
    [("And in Spain?", "How long can graduates look for a job in Germany?"),
     ("طب وفي إسبانيا؟", "لما ابني يتخرج من ألمانيا يقدر يقعد يدور على شغل؟"),
     ("وماذا عن إسبانيا؟", "كم مدة البحث عن عمل بعد التخرج في ألمانيا؟")],
)
def test_follow_up_keeps_after_graduation(generator, question, previous):  # noqa: F811
    answer = _follow_up(generator, question, previous)
    assert re.search(r"24[- ](?:month|شهر)", answer) and "29)" in answer
    assert not DURING_FACTS.search(answer)


def test_follow_up_about_study_keeps_student_work(generator):  # noqa: F811
    answer = _follow_up(generator, "And in Spain?", "How many hours can students work in Germany while studying?")
    assert "30 hours per week" in answer
    changed = _follow_up(generator, "And while studying in Spain?", "How long can graduates look for a job in Germany?")
    assert "30 hours per week" in changed and "24-month" not in changed


def test_unreadable_fact_gives_no_conclusion():
    known = "- After graduation: a residence of up to 12 months to look for work. (p. 27)"
    assert guide_facts.longer_stay_lead(CMP1, [("Italy", known), ("Spain", "- Something else. (p. 29)")], "en") is None
