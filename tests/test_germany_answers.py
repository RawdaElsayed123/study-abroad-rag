"""Group C: five exact Germany questions answered from the verified facts."""

import re
from pathlib import Path

import pytest

from src.generation import germany_answers
from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


ANSWERS = {
    "DE01": (
        "What do I need to get into a German university with an Egyptian Thanaweya certificate?",
        "With an Egyptian Thanaweya certificate there are two routes: a score of 60% or higher gives access to the preparatory year (Studienkolleg), while direct admission needs one successful year at an Egyptian university first. (p. 24)\n"
        "\n"
        "- An Egyptian secondary certificate with 60% or higher qualifies you for the preparatory year (Studienkolleg), followed by the assessment exam (Feststellungsprüfung). It does not give direct university admission. (p. 24)\n"
        "- Direct admission requires one successfully completed year at an Egyptian university after secondary school. (p. 24)\n"
        "- Public bachelor's programmes are almost entirely in German: B2 when applying, and most universities require DSH-2 or C1 to enrol. English-taught bachelor's programmes are very rare. (p. 24)\n"
        "- Tracks by school stream: Science-Biology opens all preparatory tracks, Science-Math opens the technical track (T), and Literary opens the humanities track (G). (p. 24)\n"
        "- The public preparatory year has no tuition (registration is about 130 EUR per semester in Munich, for example), lasts two semesters, and has deadlines on 15 January and 15 July. (p. 24)\n"
        "- Most universities take applications through uni-assist: 75 EUR for the first programme and 30 EUR for each additional one. Apply at least 8 weeks before the deadline. (p. 24)"
    ),
    "DE02": (
        "ابني جايب 55% في الثانوية، ينفع يدخل السنة التحضيرية في ألمانيا؟",
        "لأ، السنة التحضيرية (Studienkolleg) محتاجة مجموع 60% على الأقل في الثانوية العامة المصرية. (ص. 24)\n"
        "\n"
        "- الثانوية العامة المصرية بمجموع 60% فأكثر تتيح دخول السنة التحضيرية (Studienkolleg) ثم امتحان التثبيت (Feststellungsprüfung)، ولا تمنح قبولًا مباشرًا في الجامعة. (ص. 24)\n"
        "- القبول المباشر يتطلب إتمام سنة دراسية ناجحة في جامعة مصرية بعد الثانوية. (ص. 24)"
    ),
    "DE03": (
        "كم تبلغ رسوم الدراسة في الجامعات الحكومية في ألمانيا؟",
        "- الجامعات الحكومية: معظم الولايات بدون رسوم دراسية، فقط مساهمة فصلية من 100 إلى 450 يورو كل فصل تغطي المواصلات والخدمات. (ص. 24)\n"
        "- استثناء، ولاية بادن-فورتمبرج: 1,500 يورو كل فصل لغير الأوروبيين. (ص. 24)\n"
        "- استثناء، جامعات بافاريا (ميونخ وغيرها): من 500 إلى 3,000 يورو كل فصل. (ص. 24)\n"
        "- جامعة ميونخ التقنية: من 2,000 إلى 3,000 يورو للفصل للبكالوريوس، ومن 4,000 إلى 6,000 يورو للماجستير، وستزيد من 2027/2028. (ص. 24)"
    ),
    "DE10": (
        "ما مستوى الألمانية المطلوب عند التقديم للبكالوريوس في ألمانيا، وما المطلوب للتسجيل الفعلي؟",
        "المطلوب B2 وقت التقديم، وتطلب أغلب الجامعات DSH-2 أو C1 للتسجيل الفعلي. (ص. 24)\n"
        "\n"
        "- برامج البكالوريوس الحكومية بالألمانية بالكامل تقريبًا: مستوى B2 عند التقديم، وأغلب الجامعات تطلب DSH-2 أو C1 للتسجيل الفعلي. وبرامج البكالوريوس بالإنجليزية نادرة جدًا. (ص. 24)"
    ),
    "DE14": (
        "If I already finished one year at Cairo University, can I skip the Studienkolleg in Germany?",
        "Yes, if you completed that year successfully: one successful year at an Egyptian university after secondary school allows direct admission, without the Studienkolleg. (p. 24)\n"
        "\n"
        "- Direct admission requires one successfully completed year at an Egyptian university after secondary school. (p. 24)\n"
        "- An Egyptian secondary certificate with 60% or higher qualifies you for the preparatory year (Studienkolleg), followed by the assessment exam (Feststellungsprüfung). It does not give direct university admission. (p. 24)"
    ),
}


class NoModel:
    def generate(self, prompt):
        pytest.fail("these facts need no model")


@pytest.mark.parametrize("case", ANSWERS)
def test_answer_word_for_word(generator, case):  # noqa: F811
    question, expected = ANSWERS[case]
    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModel(), max_context_chunks=4)
    result = mine.generate(question, source="guide.pdf")
    assert result["answer"] == expected
    assert [source["page"] for source in result["sources"]] == [24]
    bullets = [line for line in expected.splitlines() if line.startswith("- ")]
    assert len(bullets) == len(set(bullets))
    if question.isascii():
        assert not re.search("[ء-ي]", expected)


@pytest.mark.parametrize(
    ("question", "start"),
    [
        ("My son got 58% in Thanaweya Amma. Can he enter the Studienkolleg in Germany?", "No."),
        ("هل يمكن دخول السنة التحضيرية في ألمانيا بمجموع 50% في الثانوية العامة؟", "لا،"),
        ("ابني خلص سنة في جامعة القاهرة، ينفع يقدم مباشر من غير السنة التحضيرية في ألمانيا؟", "أيوه، لو خلصت السنة دي بنجاح"),
        ("What are the tuition fees at public universities in Germany?", "- Public universities: most states charge no tuition"),
        ("What German level do I need to apply for a bachelor's in Germany, and what level to enrol?", "B2 when applying"),
    ],
)
def test_other_wordings(generator, question, start):  # noqa: F811
    assert _ask(generator, question).startswith(start)


@pytest.mark.parametrize(
    "question",
    [
        # At or above the minimum, or not about the preparatory year.
        "My son got 60% in Thanaweya Amma. Can he enter the Studienkolleg in Germany?",
        "ابني جايب 75% في الثانوية، ينفع يدخل السنة التحضيرية في ألمانيا؟",
        "ابني جايب 55% في الثانوية، ايه الحل في ألمانيا؟",
        "My son got 55% in Thanaweya and finished one year at Cairo University. Can he enter the Studienkolleg in Germany?",
        # The year is not finished, failed, or not at an Egyptian university.
        "I am in my first year at Cairo University, can I skip the Studienkolleg in Germany?",
        "If I failed one year at Cairo University, can I skip the Studienkolleg in Germany?",
        "I finished half of my first year at Cairo University, can I skip the Studienkolleg in Germany?",
        "If I finished one year at a university in Sudan, can I skip the Studienkolleg in Germany?",
        "Why can I skip the Studienkolleg in Germany if I finished one year at Cairo University?",
        # Other admission, language and tuition questions.
        "What are the admission requirements in Germany?", "ما شروط القبول في جامعات ألمانيا؟",
        "Can I apply to a university in Germany with an Egyptian high school certificate?",
        "ينفع اقدم على جامعة في ألمانيا بالثانوية العامة؟",
        "What German level do I need for a master's in Germany, to apply and to enrol?",
        "What are the language requirements in Germany?", "How much are tuition fees in Germany?",
        "How much does the whole first year in Germany cost at a public university?",
        "How much is a private university in Germany?", "How much is medicine at public universities in Germany?",
        "How much are public and private universities in Germany?", "Do public universities in Germany charge tuition?", "",
    ],
)
def test_other_questions_keep_their_path(question):
    assert germany_answers.question_kind(question) is None


def test_other_countries_never_use_it(generator, monkeypatch):  # noqa: F811
    monkeypatch.setattr("src.generation.answer_generator.germany_answer", lambda *args: pytest.fail("Germany only"))
    assert "300" in _ask(generator, "What are public university fees in Italy?")
    _ask(generator, "Compare public university tuition in Germany and Italy.")


def test_missing_fact_falls_back():
    question = ANSWERS["DE03"][0]
    assert germany_answers.germany_answer(question, "ar", lambda text: []) is None
    assert germany_answers.germany_answer("Any other question about Germany", "en", lambda text: pytest.fail("no search")) is None


def test_verdicts_are_in_the_pdf():
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf") as document:
        page = {n: re.sub(r"\s+", "", document[n - 1].get_text()) for n in (4, 12, 24)}
    assert "مشبيدخلحتىالسنةالتحضيرية" in page[4] and "الحداألدنى60" in page[24]
    assert "ماعدااللي" in page[12] and "درسسنةناجحةفيجامعةمصرية" in page[12]
    assert "القبولالمباشربيتطلبسنةدراسيةناجحةفيجامعةمصرية" in page[24]
    assert "المطلوبB2وقتالتقديم" in page[24] and "DSH-2أوC1للتسجيلالفعلي" in page[24]
    for figure in ("1,500", "3,000", "6,000"):
        assert figure in page[24]
