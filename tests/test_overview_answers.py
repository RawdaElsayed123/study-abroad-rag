"""Group E: two exact overview questions with their page and figures."""

import re
from pathlib import Path

import pytest

from src.generation import overview_answers
from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


CMP5 = "أنهي دولة من السبعة أرخص في دراسة الطب؟"
VG04 = "ايطاليا حلوة للدراسة؟"
ANSWERS = {
    CMP5: (
        "الدليل ذاكر جورجيا على إنها الأرخص في دراسة الطب: من 5,000 لـ8,000 دولار في السنة (ص. 5).\n\n"
        "- بولندا والمجر: من 16,000 لـ21,000 دولار/يورو في السنة، بامتحانات قبول في البيولوجي والكيميا. (ص. 5)\n"
        "- تركيا، الجامعات الخاصة: من حوالي 14,000 لـ59,000 دولار حسب الجامعة. (ص. 5)\n"
        "- ألمانيا وإيطاليا وإسبانيا: الطب في الجامعات الحكومية وصعب جدًا (لغة البلد وامتحان قومي)، والصفحة مش ذاكرة رسوم منفصلة للطب فيهم. (ص. 5)",
        5,
    ),
    VG04: (
        "ده ملخص الدليل عن الدراسة في إيطاليا:\n\n"
        "- إيطاليا من أقل الوجهات الأوروبية في مصاريف الجامعة الحكومية للمصريين. (ص. 27)\n"
        "- لازم تختار الجامعة بعناية: المصاريف 300–3,950 يورو، والفرق حسب الجامعة. (ص. 27)\n"
        "- الإثبات المالي والسكن المؤكد أصعب جزء في ملف التأشيرة. (ص. 27)\n"
        "- الدليل بيوصفها بإنها ممتازة للهندسة والعمارة والتصميم والماجستير بالإنجليزي. (ص. 27)",
        27,
    ),
}


class NoModel:
    def generate(self, prompt):
        pytest.fail("these answers need no model")


@pytest.mark.parametrize("question", ANSWERS)
def test_answer_word_for_word(generator, question):  # noqa: F811
    expected, page = ANSWERS[question]
    mine = AnswerGenerator(generator.retriever, PromptBuilder(), NoModel(), max_context_chunks=4)
    result = mine.generate(question, source="guide.pdf")
    assert result["answer"] == expected
    assert [source["page"] for source in result["sources"]] == [page]


@pytest.mark.parametrize("question", ANSWERS)
def test_model_answer_stays_without_the_page(generator, monkeypatch, question):  # noqa: F811
    page, used = ANSWERS[question][1], []
    search = generator.retriever.search
    monkeypatch.setattr(generator.retriever, "search", lambda *args, **kwargs: [
        chunk for chunk in search(*args, **kwargs) if chunk["metadata"]["page"] != page])

    class Model:
        def generate(self, prompt):
            used.append(prompt)
            return "إيطاليا وجورجيا من الدول المذكورة في الدليل للدراسة."

    mine = AnswerGenerator(generator.retriever, PromptBuilder(), Model(), max_context_chunks=4)
    answer = mine.generate(question, source="guide.pdf")["answer"]
    assert used and answer != ANSWERS[question][0]


@pytest.mark.parametrize("question", ANSWERS)
def test_one_missing_statement_is_enough_to_step_back(generator, question):  # noqa: F811
    page = ANSWERS[question][1]
    countries = generator._detect_countries(question)
    chunks = generator.retriever.search(query=question, limit=10, retrieval_limit=20, source="guide.pdf")
    assert overview_answers.overview_answer(question, countries, chunks, "ar")
    damaged = [{**chunk, "text": chunk["text"].replace("قومي", "").replace("ممتازة", "")} for chunk in chunks]
    assert any(chunk["metadata"]["page"] == page for chunk in damaged)
    assert overview_answers.overview_answer(question, countries, damaged, "ar") is None
    assert overview_answers.overview_answer(question, countries, [], "ar") is None


@pytest.mark.parametrize("question", ["ما أرخص دولة لدراسة الطب؟", "Which country is the cheapest for medicine?"])
def test_same_medicine_question_in_other_languages(generator, question):  # noqa: F811
    chunks = generator.retriever.search(query=CMP5, limit=10, retrieval_limit=20, source="guide.pdf")
    english = question.isascii()
    answer = overview_answers.overview_answer(question, [], chunks, "en" if english else "ar")["answer"]
    assert answer.startswith("The guide lists Georgia as the cheapest for medicine: 5,000–8,000 USD per year (p. 5)." if english
                             else "يذكر الدليل جورجيا بوصفها الأرخص في دراسة الطب")
    assert ("lists no separate medicine fees" if english else "ولا تذكر الصفحة رسومًا منفصلة للطب") in answer


@pytest.mark.parametrize("question", ["هل إيطاليا جيدة للدراسة؟", "Is Italy good for studying?"])
def test_same_italy_question_in_other_languages(generator, question):  # noqa: F811
    answer = _ask(generator, question)
    assert "300–3,950" in answer and not re.match(r"yes|no\b|نعم|لا،|أيوه|لأ", answer, re.IGNORECASE)
    assert set(re.findall(r"\((?:p|ص)\. (\d+)\)", answer)) == {"27"}


@pytest.mark.parametrize(
    "question",
    [
        "ما أرخص دولة في المعيشة؟", "Which country is best for studying medicine?", "What is the cheapest medical degree in Georgia according to the guide?",
        "أنهي دولة من السبعة أرخص في دراسة الهندسة؟", "أنهي دولة من السبعة أرخص في طب الأسنان؟", "أنهي دولة أحسن في دراسة الطب؟",
        "أنهي دولة أوروبية أرخص في دراسة الطب؟", "أنهي دولة من السبعة أرخص في دراسة الطب والمعيشة؟", "ما أفضل دولة لدراسة الهندسة؟",
        "إسبانيا حلوة للدراسة؟", "ألمانيا كويسة للدراسة؟", "Is Spain good for studying?", "ايطاليا حلوة للشغل؟", "ايطاليا حلوة لدراسة الطب؟",
        "Is Italy good for studying medicine?", "Is Italy good for working after graduation?", "ايطاليا حلوة للدراسة ولا إسبانيا؟",
        "What are the tuition fees in Italy?", "How much is medicine in Italy?", "قارن تكلفة دراسة الطب بين جورجيا وتركيا.",
        "أنهي دولة أحسن للشغل بعد التخرج؟",
    ],
)
def test_similar_questions_are_unchanged(generator, monkeypatch, question):  # noqa: F811
    assert overview_answers.overview_kind(question, generator._detect_countries(question)) is None
    now = _ask(generator, question)
    monkeypatch.setattr("src.generation.answer_generator.overview_answer", lambda *args: None)
    assert _ask(generator, question) == now


def test_statements_are_in_the_pdf():
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf") as document:
        page = {n: re.sub(r"\s+", "", document[n - 1].get_text()) for n in (5, 27)}
    assert "جورجيا(من5,000لـ8,000" in page[5] and "وبولنداوالمجر(من16,000لـ21,000" in page[5]
    assert "14,000لـ59,000" in page[5] and "حكوميصعبةجداللطب" in page[5]
    assert "بين300و3,950" in page[27] and "أصعبجزءفيملفالتأشيرة" in page[27] and "ممتازةللهندسةوالعمارة" in page[27]
