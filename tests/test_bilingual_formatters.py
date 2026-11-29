from pathlib import Path

import pymupdf

from src.generation.answer_generator import AnswerGenerator
from src.pdf_text_reconstructor import reconstruct_page_text


class FakeRetriever:
    def search(self, query, limit, retrieval_limit):
        return []


class FakePromptBuilder:
    def build(self, query, retrieved_chunks):
        return ""


class FakeLLM:
    def generate(self, prompt):
        return ""


def _generator():
    return AnswerGenerator(
        retriever=FakeRetriever(),
        prompt_builder=FakePromptBuilder(),
        llm=FakeLLM()
    )


def test_query_language_uses_arabic_for_arabic_questions():
    generator = _generator()

    assert generator._query_language("ما تكلفة الدراسة في Germany؟") == "ar"
    assert generator._query_language("What is the cost in Germany?") == "en"


def test_budget_formatter_localizes_without_changing_values():
    generator = _generator()
    estimates = {
        "currency": "EUR",
        "public_university": {
            "annual_living": {"min": 10200, "max": 13200},
            "annual_mandatory_fees": {"min": 200, "max": 900},
            "partial_first_year_total": {"min": 10400, "max": 14100},
        },
        "public_university_with_state_fees": None,
        "private_university": {
            "annual_living": {"min": 10200, "max": 13200},
            "annual_tuition": {"min": 9000, "max": 14000},
            "partial_first_year_total": {"min": 19200, "max": 27200},
        },
    }

    english = generator._format_budget_answer(estimates, language="en")
    arabic = generator._format_budget_answer(estimates, language="ar")

    assert "Estimated annual study budget for Germany" in english
    assert "10,200 - 13,200 EUR" in english
    assert "First-year total" in english
    assert "الميزانية السنوية التقديرية للدراسة في ألمانيا" in arabic
    assert "10,200 - 13,200 EUR" in arabic


def test_tuition_formatter_uses_requested_country_and_language():
    generator = _generator()
    estimate = [
        {
            "text": "رسوم حكومية: 100 - 450 يورو / فصل",
            "source": "guide.pdf",
            "page": 2,
        },
        {
            "text": "رسوم جامعة خاصة سنويا: 9,000 - 14,000 يورو",
            "source": "guide.pdf",
            "page": 3,
        },
    ]

    answer = generator._format_tuition_answer(
        estimate,
        country="إسبانيا",
        language="en"
    )

    assert "Tuition information for Spain" in answer
    assert "Germany" not in answer
    assert "100–450 EUR per semester" in answer
    assert "9,000–14,000 EUR" in answer


def _country_row_from_page_38(country):
    pdf_path = (
        Path(__file__).resolve().parents[1]
        / "knowledge"
        / "documents"
        / "guide.pdf"
    )
    with pymupdf.open(pdf_path) as pdf:
        page_text = reconstruct_page_text(pdf[37])

    marker = f"الدولة: {country}"
    return next(
        line for line in page_text.splitlines()
        if marker in line
    )


def test_page_38_spanish_annual_public_tuition_is_localized():
    chunk = {
        "chunk_id": "spain-page-38",
        "text": _country_row_from_page_38("إسبانيا"),
        "metadata": {"source": "guide.pdf", "page": 38},
    }
    generator = _generator()
    generator.retriever.search = lambda **kwargs: [chunk]

    english = generator.generate(
        "What is the annual public tuition in Spain for business and engineering?"
    )["answer"]
    arabic = generator.generate(
        "ما مصاريف الجامعات الحكومية في إسبانيا؟"
    )["answer"]

    assert (
        "Annual public tuition (business/engineering) in Madrid: "
        "6,800–8,200 EUR."
    ) in english
    assert (
        "الرسوم الحكومية السنوية (بيزنس / هندسة) في مدريد: "
        "6,800 - 8,200 يورو."
    ) in arabic
    assert "state" not in english.lower()
    assert "الولايات" not in arabic


def test_page_38_spanish_extraction_does_not_leak_into_italy():
    chunk = {
        "chunk_id": "italy-page-38",
        "text": _country_row_from_page_38("إيطاليا"),
        "metadata": {"source": "guide.pdf", "page": 38},
    }
    generator = _generator()
    generator.retriever.search = lambda **kwargs: [chunk]

    answer = generator.generate(
        "What is the annual public tuition in Italy?"
    )["answer"]

    assert "Madrid" not in answer
    assert "6,800" not in answer
    assert "8,200" not in answer


def test_housing_formatter_localizes_and_uses_requested_country():
    answer = _generator()._format_housing_answer(
        {
            "university": 400,
            "shared_room": 500,
            "munich": None,
        },
        "What is the housing cost in Spain?"
    )

    assert "Housing costs for Spain" in answer
    assert "400 EUR per month" in answer


def test_monthly_comparison_formatter_localizes_country_names():
    data = [
        {
            "country": "ألمانيا",
            "min": 850,
            "max": 1100,
            "currency": "EUR",
        },
        {
            "country": "إسبانيا",
            "min": 900,
            "max": 1360,
            "currency": "EUR",
        },
    ]

    answer = _generator()._format_monthly_comparison(data, language="en")

    assert "Monthly living-cost comparison" in answer
    assert "Germany: 850 - 1,100 EUR" in answer
    assert "Spain: 900 - 1,360 EUR" in answer


def test_visa_formatter_localizes_fixed_germany_guidance():
    chunks = [{
        "text": "TLScontact القاهرة بموعد مسبق. رسوم التأشيرة 75 يورو."
    }]

    english = AnswerGenerator._format_visa_answer(chunks, language="en")
    arabic = AnswerGenerator._format_visa_answer(chunks, language="ar")

    assert "German student visa" in english
    assert "75 EUR" in english
    assert "تأشيرة الدراسة في ألمانيا" in arabic
    assert "75 يورو" in arabic
