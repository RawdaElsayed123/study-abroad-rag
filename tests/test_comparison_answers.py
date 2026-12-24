"""Group D: a verified conclusion for three exact comparisons."""

import re
from pathlib import Path

import pytest

from src.generation import comparison_answers
from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


CMP2 = "بولندا ولا المجر أحسن للشغل وانا بدرس؟"
CMP3 = "قارن تكلفة دراسة الطب بين جورجيا وتركيا."
CMP6 = "ما الفرق بين تأشيرة ألمانيا وتأشيرة تركيا من حيث إثبات القدرة المالية؟"
CONCLUSIONS = {
    CMP2: "بولندا أكثر مرونة للعمل أثناء الدراسة: لا يحتاج الطالب المنتظم تصريح عمل، ولا يوجد حد رسمي للساعات (ص. 33). "
          "أما المجر فتضع حدودًا: 30 ساعة أسبوعيًا أثناء فترة الدراسة، ودوام كامل حتى 90 يومًا في السنة خارجها (ص. 31).",
    CMP3: "حسب أرقام الدليل، جورجيا أرخص في دراسة الطب: من 5,000 إلى 8,000 دولار سنويًا (ص. 38)، مقابل 14,000 إلى 59,000 دولار سنويًا في تركيا (ص. 38). "
          "ونطاق تركيا يخص الجامعات الخاصة فقط.",
    CMP6: "الفرق الأساسي هو المبلغ المحدد: تطلب ألمانيا 11,904 يورو للسنة في حساب مغلق، أو بدلًا منه تعهد كفالة من مقيم في ألمانيا أو خطاب منحة رسمية (ص. 24). "
          "أما تركيا فلا تحدد مبلغًا رسميًا (ص. 9)، والمطلوب كشف حساب 6 أشهر أو خطاب كفالة من ولي الأمر (ص. 38). "
          "وتختلف صفحات الدليل في مدة كشف الحساب لتركيا: تذكر الصفحة 9 من 3 إلى 6 أشهر (ص. 9).",
}


def _without_conclusion(generator, monkeypatch, question):  # noqa: F811
    with monkeypatch.context() as patch:
        patch.setattr("src.generation.answer_generator.comparison_kind", lambda *args: None)
        return _ask(generator, question)


class NoModel:
    def generate(self, prompt):
        pytest.fail("these conclusions need no model")


@pytest.mark.parametrize("question", CONCLUSIONS)
def test_conclusion_first(generator, question):  # noqa: F811
    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModel(), max_context_chunks=4)
    result = mine.generate(question, source="guide.pdf")
    assert result["answer"].split("\n\n")[0] == CONCLUSIONS[question]
    cited = {int(page) for page in re.findall(r"\(ص\. (\d+)\)", result["answer"])}
    assert cited <= {source["page"] for source in result["sources"]}


@pytest.mark.parametrize("question", [CMP2, CMP3])
def test_every_fact_is_kept_below(generator, monkeypatch, question):  # noqa: F811
    before = _without_conclusion(generator, monkeypatch, question)
    assert _ask(generator, question) == f"{CONCLUSIONS[question]}\n\n{before}"


def test_proof_of_funds_only(generator, monkeypatch):  # noqa: F811
    answer = _ask(generator, CMP6)
    before = _without_conclusion(generator, monkeypatch, CMP6)
    bullets = re.findall(r"(?m)^- .+[^:]$", answer)
    assert len(bullets) == 3 and len(set(bullets)) == 3
    assert all(bullet in before for bullet in bullets)
    assert not re.search("VIDEX|TLScontact|تصريح سفر|فحص طبي|هذا ما يذكره", answer)


@pytest.mark.parametrize(
    ("question", "start"),
    [
        ("Which is better for working while studying, Poland or Hungary?", "Poland offers more flexibility for working while studying"),
        ("Compare the cost of studying medicine in Georgia and Turkey.", "By the guide's figures, Georgia is cheaper for medicine: 5,000–8,000 USD"),
        ("مصاريف الطب أرخص في جورجيا ولا تركيا؟", "حسب أرقام الدليل، جورجيا أرخص"),
        ("What is the difference between the Germany and Turkey visas in terms of proof of funds?", "The main difference is a fixed amount."),
        ("Compare the proof of funds for Germany and Turkey.", "The main difference is a fixed amount."),
    ],
)
def test_other_wordings(generator, question, start):  # noqa: F811
    answer = _ask(generator, question)
    assert answer.startswith(start)
    if "medicine" in question:
        assert "The Turkish range covers private universities only." in answer


@pytest.mark.parametrize(
    "question",
    [
        # Other pairs.
        "Compare the proof of funds for Italy and Spain.", "Which country allows more student working hours, Germany or Spain?",
        "Compare medicine tuition in Hungary and Turkey.", "قارن ساعات عمل الطلاب أثناء الدراسة في إيطاليا وإسبانيا.",
        "Compare the proof of funds for Germany, Turkey and Italy.",
        # The same pairs, asked about something else.
        "Do I need a work permit to work as a student in Hungary or Poland?", "Which gives graduates longer to look for a job, Poland or Hungary?",
        "Compare student wages while studying in Poland and Hungary.", "Compare living costs in Poland and Hungary.",
        "Compare dentistry tuition in Georgia and Turkey.", "Compare public university medicine tuition in Georgia and Turkey.",
        "Compare engineering tuition in Georgia and Turkey.", "Compare medicine at Medipol in Turkey and Batumi in Georgia.",
        "Compare the visa requirements for Germany and Turkey.", "Compare the visa fees and proof of funds for Germany and Turkey.",
        "قارن بين التأشيرة وإثبات القدرة المالية في ألمانيا وتركيا.",
        # One country.
        "Can I work while studying in Poland?", "How much is medicine in Turkey?", "What proof of funds does Germany need?",
    ],
)
def test_all_other_comparisons_are_unchanged(generator, monkeypatch, question):  # noqa: F811
    assert _ask(generator, question) == _without_conclusion(generator, monkeypatch, question)


@pytest.mark.parametrize(("question", "page"), [(CMP3, 38), (CMP6, 9)])
def test_no_conclusion_without_its_evidence(generator, monkeypatch, question, page):  # noqa: F811
    before = _without_conclusion(generator, monkeypatch, question)
    search = comparison_answers._in_guide
    monkeypatch.setattr(comparison_answers, "_in_guide", lambda evidence, find: search(
        evidence, lambda text: [chunk for chunk in find(text) if chunk["metadata"]["page"] != page]))
    assert _ask(generator, question) == before


def test_no_conclusion_when_a_country_fact_is_missing():
    facts = {"بولندا": "- needs no work permit and has no official limit on hours. (p. 33)", "المجر": "- Something else. (p. 31)"}
    assert comparison_answers.comparison_conclusion("work", CMP2, facts, "en", lambda text: []) is None


def test_figures_are_in_the_pdf():
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf") as document:
        page = {n: re.sub(r"\s+", "", document[n - 1].get_text()) for n in (9, 24, 31, 33, 34, 38)}
    assert "14,000–59,000)دوالر(خاص" in page[38] and "5,000–8,000دوالر" in page[38]
    assert "مشمحتاجتصريحعملخالص" in page[33] and "مفيشحدرسميللساعات" in page[33]
    assert "30" in page[31] and "لحد90يومفيالسنةخارجفترةالدراسة" in page[31]
    assert "كشفحسابآلخر3لـ6" in page[9] and "منغيرمبلغمحددرسميا" in page[9]
    assert "11,904" in page[24] and "خطابمنحةرسمية" in page[24]
    assert "كشف6شهورأوكفالة" in page[38] and re.search("كشفحساب6", page[34])
