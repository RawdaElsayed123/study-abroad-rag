
import re
import pytest

from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder


class FakeRetriever:
    def search(self, query, limit, retrieval_limit):
        return []


class FakePromptBuilder:
    def build(self, query, retrieved_chunks):
        return ""


class FakeLLM:
    def generate(self, prompt):
        return ""


@pytest.fixture
def generator():
    return AnswerGenerator(
        retriever=FakeRetriever(),
        prompt_builder=FakePromptBuilder(),
        llm=FakeLLM()
    )


@pytest.fixture
def country_chunks():
    return [
        {
            "chunk_id": "germany_001",
            "text": "الدولة: ألمانيا | معيشة شهريا: 850 – 1,100 يورو",
            "metadata": {"source": "guide.pdf", "page": 38}
        },
        {
            "chunk_id": "spain_001",
            "text": "الدولة: إسبانيا | معيشة شهريا: 900 – 1,360 يورو",
            "metadata": {"source": "guide.pdf", "page": 38}
        },
        {
            "chunk_id": "italy_001",
            "text": "الدولة: إيطاليا | معيشة شهريا: 700 – 1,700 يورو",
            "metadata": {"source": "guide.pdf", "page": 38}
        }
    ]


def test_arabic_country_comparison(generator, country_chunks):
    result = generator._filter_context(
        "قارن مصاريف المعيشة شهريا في ألمانيا وإسبانيا",
        country_chunks
    )

    assert len(result) == 2
    assert "ألمانيا" in result[0]["text"]
    assert "إسبانيا" in result[1]["text"]


def test_english_country_comparison(generator, country_chunks):
    result = generator._filter_context(
        "Compare monthly living expenses in Germany and Spain",
        country_chunks
    )

    assert len(result) == 2
    assert any("ألمانيا" in chunk["text"] for chunk in result)
    assert any("إسبانيا" in chunk["text"] for chunk in result)


def test_single_country_filtering(generator, country_chunks):
    result = generator._filter_context(
        "مصاريف المعيشة شهريا في ألمانيا",
        country_chunks
    )

    assert len(result) == 1
    assert "ألمانيا" in result[0]["text"]


def test_non_monthly_question_keeps_only_requested_country_chunks(
    generator,
    country_chunks
):
    result = generator._filter_context(
        "ما شروط الدراسة في ألمانيا؟",
        country_chunks
    )

    assert len(result) == 1
    assert result[0]["chunk_id"] == "germany_001"


def test_no_matching_country_chunk_returns_empty_context(generator):
    chunks = [
        {
            "chunk_id": "general_001",
            "text": "معلومات عامة عن الدراسة في الخارج",
            "metadata": {"source": "guide.pdf", "page": 5}
        }
    ]

    result = generator._filter_context(
        "مصاريف المعيشة شهريا في ألمانيا",
        chunks
    )

    assert result == []


def test_generation_context_is_bounded_and_keeps_each_requested_country():
    chunks = [
        {
            "chunk_id": "general",
            "text": "General study guidance.",
            "metadata": {"source": "guide.pdf", "page": 1},
        },
        {
            "chunk_id": "italy",
            "text": "الدولة: إيطاليا",
            "metadata": {"source": "guide.pdf", "page": 2},
        },
        {
            "chunk_id": "germany",
            "text": "الدولة: ألمانيا | شروط الدراسة",
            "metadata": {"source": "guide.pdf", "page": 3},
        },
        {
            "chunk_id": "spain",
            "text": "الدولة: إسبانيا | شروط الدراسة",
            "metadata": {"source": "guide.pdf", "page": 4},
        },
        {
            "chunk_id": "germany_more",
            "text": "معلومات إضافية عن ألمانيا",
            "metadata": {"source": "guide.pdf", "page": 5},
        },
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit, source=None):
            return chunks

    class CapturingPromptBuilder:
        def __init__(self):
            self.chunk_ids = []

        def build(self, query, retrieved_chunks):
            self.chunk_ids.extend(
                chunk["chunk_id"] for chunk in retrieved_chunks
            )
            return "grounded prompt"

    prompt_builder = CapturingPromptBuilder()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=prompt_builder,
        llm=FakeLLM(),
        max_context_chunks=2,
    )

    result = generator.generate(
        "What should students know about studying in Germany and Spain?"
    )

    assert prompt_builder.chunk_ids == ["germany", "spain"]
    assert [chunk["chunk_id"] for chunk in result["retrieved_chunks"]] == [
        "germany",
        "spain",
    ]


def test_generation_context_uses_ranked_top_chunks_without_country_filter():
    chunks = [
        {
            "chunk_id": f"chunk_{index}",
            "text": f"General guide passage {index}.",
            "metadata": {"source": "guide.pdf", "page": index},
        }
        for index in range(1, 6)
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class CapturingPromptBuilder:
        def __init__(self):
            self.chunk_ids = []

        def build(self, query, retrieved_chunks):
            self.chunk_ids.extend(
                chunk["chunk_id"] for chunk in retrieved_chunks
            )
            return "grounded prompt"

    prompt_builder = CapturingPromptBuilder()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=prompt_builder,
        llm=FakeLLM(),
        max_context_chunks=2,
    )

    result = generator.generate("What general information is in the guide?")

    assert prompt_builder.chunk_ids == ["chunk_1", "chunk_2"]
    assert [chunk["chunk_id"] for chunk in result["retrieved_chunks"]] == [
        "chunk_1",
        "chunk_2",
    ]


def test_safe_prompt_keeps_broad_cost_categories_in_scope():
    chunks = [
        {
            "text": "Public universities have a semester contribution.",
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "text": "Private universities charge annual tuition.",
            "metadata": {"source": "guide.pdf", "page": 24},
        },
    ]
    generator = AnswerGenerator(
        retriever=FakeRetriever(),
        prompt_builder=PromptBuilder(),
        llm=FakeLLM(),
    )

    prompt = generator._build_safe_prompt(
        query="How much does studying in Germany cost?",
        selected_chunks=chunks,
    )

    assert "summarize all relevant categories" in prompt
    assert "إذا كان السؤال عامًا عن التكلفة، لخّص الفئات ذات الصلة" in prompt
    assert "Private universities charge annual tuition." in prompt


def test_broad_germany_cost_keeps_all_cost_categories_and_drops_language():
    chunks = [
        {
            "chunk_id": "language",
            "text": "Germany requires a minimum German language certificate at B1.",
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "public-costs",
            "text": (
                "Germany public universities: most states charge no tuition; "
                "semester contribution €100–€450 per semester. "
                "Baden-Württemberg: €1,500 per semester for non-EU students; "
                "some Bavarian universities: €500–€3,000 per semester; "
                "TUM has specific fees; minimum German language certificate "
                "B1."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "private-costs",
            "text": (
                "Germany private universities: €9,000–€14,000 per year. "
                "Example: a private Business program in Munich costs "
                "€6,960 per semester."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "living-costs",
            "text": (
                "Germany living expenses are approximately €842/month "
                "(2021 data; the guide says current reality is somewhat higher)."
            ),
            "metadata": {"source": "guide.pdf", "page": 25},
        },
        {
            "chunk_id": "visa-fee",
            "text": "Germany student visa fee: €75.",
            "metadata": {"source": "guide.pdf", "page": 38},
        },
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class CapturingLLM:
        def __init__(self):
            self.prompt = ""
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            self.prompt = prompt
            return (
                "Public-university contributions and exceptions are separate "
                "from private tuition. Living expenses and the visa fee are "
                "also listed separately; the Guide does not provide one total."
            )

    llm = CapturingLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
        max_context_chunks=4,
    )

    result = generator.generate("How much does studying in Germany cost?")

    for evidence in (
        "€100–€450 per semester",
        "€1,500 per semester",
        "€500–€3,000 per semester",
        "€9,000–€14,000 per year",
        "€6,960 per semester",
        "€842/month",
        "€75",
    ):
        assert evidence in llm.prompt
    assert "B1" not in llm.prompt
    assert "do not stop after saying no total is provided." in llm.prompt
    assert "at most five concise bullets" in llm.prompt
    assert llm.calls == 1
    assert "Public universities:" in result["answer"]
    assert "Private universities:" in result["answer"]
    assert "Examples (individual programs/cities, not general costs):" in result["answer"]
    assert "Living expenses and accommodation:" in result["answer"]
    assert "Visa and administrative fees:" in result["answer"]
    assert "does not provide a single combined total" in result["answer"]
    for evidence in (
        "€100–€450 per semester",
        "€1,500 per semester",
        "€500–€3,000 per semester",
        "€9,000–€14,000 per year",
        "€6,960 per semester",
        "€842/month",
        "€75",
    ):
        assert evidence in result["answer"]
    assert "Germany can cost between" not in result["answer"]
    assert result["sources"] == [
        {"source": "guide.pdf", "page": 24},
        {"source": "guide.pdf", "page": 25},
        {"source": "guide.pdf", "page": 38},
    ]


def test_broad_germany_cost_arabic_evidence_formats_structured_english_fallback():
    chunks = [
        {
            "chunk_id": "p24",
            "text": (
                "ألمانيا\n"
                "حكومي: معظم الواليات ما بتاخدش مصاريف دراسة من الطالب األجنبي، "
                "بس مساهمة فصلية من 100 لـ 450 يورو كل فصل. "
                "االستثناءات: والية بادن - فورتمبرج بتاخد 1, 500 يورو كل فصل من غير األوروبيين، "
                "وجامعات بافاريا (ميونخ وغيرها) بدأت تاخد من 500 لـ 3, 000 يورو كل فصل، "
                "وجامعة ميونخ التقنية بتاخد من 2, 000 لـ 3, 000 يورو للبكالوريوس "
                "ومن 4, 000 لـ 6, 000 للماجستير في الفصل.\n"
                "خاص: من حوالي 9, 000 لـ 14, 000 يورو في السنة حسب أمثلة معلنة "
                "(مثال: برنامج بيزنس في ميونخ بـ 6, 960 يورو للفصل )."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "p25",
            "text": (
                "ألمانيا: متوسط مصاريف الطالب الشهرية حوالي 842 يورو بدون المساهمة الفصلية "
                "(رقم رسمي بس من بيانات 2021، والواقع الحالي أعلى شوية). "
                "السكن الجامعي (Studentenwerk) متوسطه 318 يورو شامل المرافق. "
                "غرفة في شقة مشتركة متوسطها 513 يورو على مستوى 38 مدينة جامعية، "
                "وفي ميونخ بتوصل720."
            ),
            "metadata": {"source": "guide.pdf", "page": 25},
        },
        {
            "chunk_id": "p38",
            "text": (
                "التأشيرة: 75 يورو | معيشة شهريا إ: 850 – 1, 100 يورو | "
                "خاص سنويا: 9, 000 – 14, 000 يورو | "
                ")حكومي (بيزنس / هندسة سنويا: + بدون مصاريف 100–450 يورو/فصل "
                "(بعض الولايات 1,500–3,000 / )فصل | "
                "لغة البكالوريوس: ( ألمانيC1 )، إنجليزي في الماجستير | الدولة: ألمانيا"
            ),
            "metadata": {"source": "guide.pdf", "page": 38},
        },
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class IncompleteLLM:
        def __init__(self):
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            return "Studying in Germany can cost around 9,000–14,000 EUR per year."

    llm = IncompleteLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate("How much does studying in Germany cost?")
    answer = result["answer"]

    assert llm.calls == 1
    assert "Public universities:" in answer
    assert "100–450 EUR per semester" in answer
    assert "Baden-Württemberg: 1,500 EUR per semester for non-EU students" in answer
    assert "Bavarian universities (Munich and others): 500–3,000 EUR per semester" in answer
    assert "Technical University of Munich (TUM): 2,000–3,000 EUR per semester" in answer
    assert "Private universities:" in answer
    assert "9,000–14,000 EUR per year" in answer
    assert "Examples (individual programs/cities, not general costs):" in answer
    assert "Private university example: a Business program in Munich costs 6,960 EUR per semester" in answer
    assert "approximately 842 EUR per month" in answer
    assert "average 318 EUR per month" in answer
    assert "average 513 EUR per month" in answer
    assert "720 EUR per month" in answer
    assert "period not repeated inline" not in answer
    assert "Student visa fee: 75 EUR" in answer
    assert "لغة البكالوريوس" not in answer
    assert "does not provide a single combined total" in answer


def test_study_cost_rejects_invented_total_and_uses_safe_formatter():
    chunks = [
        {
            "chunk_id": "public",
            "text": "Germany public universities: semester contribution €100–€450 per semester.",
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "private",
            "text": (
                "Germany private universities: €9,000–€14,000 per year. "
                "Example: a private Business program in Munich costs €6,960 per semester."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class InventingTotalLLM:
        def __init__(self):
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            return (
                "Public universities cost €100–€450 per semester and private "
                "universities cost €9,000–€14,000 per year (Munich example: €6,960 per semester). "
                "The combined total annual cost is €15,000."
            )

    llm = InventingTotalLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate("How much does studying in Germany cost?")

    assert llm.calls == 1
    assert "15,000" not in result["answer"]
    assert "does not provide a single combined total" in result["answer"]
    assert "Private university example" in result["answer"] or "Munich" in result["answer"]


def test_study_cost_uncategorizable_evidence_falls_back_to_labeled_excerpts():
    generator = AnswerGenerator(
        retriever=FakeRetriever(),
        prompt_builder=PromptBuilder(),
        llm=FakeLLM(),
    )
    chunks = [
        {
            "text": "General tuition guidance applies across programs.",
            "metadata": {"source": "guide.pdf", "page": 9},
        }
    ]

    answer = generator._format_study_cost_evidence_answer(chunks, language="en")

    assert "Relevant cost excerpts from the Guide:" in answer
    assert "guide.pdf, page 9: General tuition guidance applies across programs." in answer


def test_complete_broad_cost_answer_passes_grounding_check():
    generator = AnswerGenerator(
        retriever=FakeRetriever(),
        prompt_builder=PromptBuilder(),
        llm=FakeLLM(),
    )
    chunks = [
        {
            "text": (
                "Public universities have semester contributions. "
                "Private universities charge annual tuition. "
                "Living expenses are monthly. The student visa fee is €75. "
                "Exceptions include Baden-Württemberg."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
    ]
    answer = (
        "Public universities charge a semester contribution; exceptions "
        "include Baden-Württemberg. Private universities charge tuition "
        "annually. Living expenses are monthly, and the student visa fee "
        "is €75."
    )

    assert generator._study_cost_answer_covers_evidence(answer, chunks)


def test_arabic_cost_filter_preserves_wrapped_ranges_and_category_labels():
    chunks = [{
        "chunk_id": "germany-costs",
        "text": (
            "ألمانيا\nحكومي:\nمعظم الولايات لا تأخذ مصاريف دراسة، "
            "لكن مساهمة فصلية من 100\nلـ\n450\nيورو كل فصل. "
            "الاستثناءات: بعض الجامعات من 500 لـ 3,000 يورو كل فصل.\n"
            "خاص:\nمن 9,000 لـ 14,000 يورو في السنة."
        ),
        "metadata": {"source": "guide.pdf", "page": 24},
    }]
    generator = AnswerGenerator(
        retriever=FakeRetriever(),
        prompt_builder=PromptBuilder(),
        llm=FakeLLM(),
    )

    selected = generator._filter_context(
        "How much does studying in Germany cost?",
        chunks,
    )

    assert len(selected) == 1
    text = selected[0]["text"]
    assert "حكومي:" in text
    assert "100 لـ 450 يورو كل فصل" in text
    assert "الاستثناءات" in text
    assert "خاص:" in text
    assert "9,000 لـ 14,000 يورو في السنة" in text


def test_health_insurance_answer_excludes_same_country_language_evidence():
    chunks = [
        {
            "chunk_id": "insurance",
            "text": (
                "Germany health insurance must be valid throughout the "
                "Schengen area; €30,000 coverage; no exclusions; valid until "
                "public health insurance starts after university enrollment; "
                "minimum German language certificate B1."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "language",
            "text": "Germany requires a minimum German language certificate at B1.",
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "housing-insurance",
            "text": "Germany housing insurance is one or two months of rent.",
            "metadata": {"source": "guide.pdf", "page": 7},
        },
        {
            "chunk_id": "generic-insurance",
            "text": "Germany public insurance costs 141 EUR monthly.",
            "metadata": {"source": "guide.pdf", "page": 25},
        },
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class CapturingLLM:
        def __init__(self):
            self.prompt = ""

        def generate(self, prompt):
            self.prompt = prompt
            return (
                "Health insurance must be valid throughout Schengen, provide "
                "€30,000 coverage with no exclusions, and remain valid until "
                "public health insurance begins after enrollment."
            )

    llm = CapturingLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate(
        "What health insurance coverage is required for studying in Germany?"
    )

    assert "€30,000 coverage" in llm.prompt
    assert "Schengen area" in llm.prompt
    assert "no exclusions" in llm.prompt
    assert "public health insurance starts" in llm.prompt
    assert "B1" not in llm.prompt
    assert "housing insurance" not in llm.prompt
    assert "public insurance costs 141" not in llm.prompt
    assert "€30,000 coverage" in result["answer"]
    assert "B1" not in result["answer"]
    assert result["sources"] == [
        {"source": "guide.pdf", "page": 24}
    ]


def test_same_country_chunk_is_not_used_without_topic_evidence():
    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return [{
                "chunk_id": "language",
                "text": "Germany requires a minimum German language certificate at B1.",
                "metadata": {"source": "guide.pdf", "page": 24},
            }]

    class TrackingLLM:
        called = False

        def generate(self, prompt):
            self.called = True
            return "B1"

    llm = TrackingLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate(
        "What health insurance coverage is required for studying in Germany?"
    )

    assert llm.called is False
    assert result["retrieved_chunks"] == []
    assert result["sources"] == []


def test_health_insurance_fallback_prevents_invented_annual_period_and_language_leak():
    chunks = [
        {
            "chunk_id": "language-first",
            "text": "ألمانيا: شهادة لغة ألماني B2 للتقديم و C1 للتسجيل.",
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "insurance-ar",
            "text": (
                "تعهد كفالة من مقيم في ألمانيا أو خطاب منحة رسمية. "
                "تأمين صحي ساري في كل دول شنجن بتغطية 30, 000 يورو بدون استثناءات "
                "لحد ما التأمين الحكومي يبدأ بعد التسجيل في الجامعة. "
                "شهادة لغة: ألماني B1 على الأقل من مركز معتمد."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class HallucinatingLLM:
        def __init__(self):
            self.calls = 0
            self.prompt = ""

        def generate(self, prompt):
            self.calls += 1
            self.prompt = prompt
            return "Germany requires €30,000 per year health insurance and B1 German."

    llm = HallucinatingLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate(
        "What health insurance coverage is required for studying in Germany?"
    )
    answer = result["answer"]

    assert llm.calls == 1
    assert "B1" not in llm.prompt
    assert "B2" not in llm.prompt
    assert "€30,000" in answer
    assert "Schengen" in answer
    assert "no exclusions" in answer.lower()
    assert "per year" not in answer.lower()
    assert "annual" not in answer.lower()
    assert "B1" not in answer
    assert "B2" not in answer
    assert result["sources"] == [{"source": "guide.pdf", "page": 24}]


def test_health_insurance_excludes_comma_joined_language_evidence():
    chunks = [
        {
            "chunk_id": "mixed-line",
            "text": (
                "Germany health insurance: valid in Schengen with €30,000 coverage, "
                "language certificate B1 German required"
            ),
            "metadata": {"source": "guide.pdf", "page": 14},
        }
    ]

    generator = AnswerGenerator(
        retriever=FakeRetriever(),
        prompt_builder=PromptBuilder(),
        llm=FakeLLM(),
    )

    filtered = generator._filter_context(
        "What health insurance coverage is required for studying in Germany?",
        chunks,
    )

    assert len(filtered) == 1
    assert "€30,000 coverage" in filtered[0]["text"]
    assert "B1" not in filtered[0]["text"]


def test_generate_calls_retriever_with_correct_arguments():
    retriever = FakeRetriever()
    generator = AnswerGenerator(
        retriever=retriever,
        prompt_builder=FakePromptBuilder(),
        llm=FakeLLM()
    )

    result = generator.generate(
        "What is Hybrid Search?",
        limit=5,
        retrieval_limit=15
    )

    assert result["answer"] == "No relevant information was found in the documents."
    assert result["sources"] == []
    assert result["retrieved_chunks"] == []


def test_generate_scopes_retrieval_to_requested_source():
    class SourceAwareRetriever:
        def __init__(self):
            self.source = None

        def search(self, query, limit, retrieval_limit, source=None):
            self.source = source
            return []

    retriever = SourceAwareRetriever()
    generator = AnswerGenerator(
        retriever=retriever,
        prompt_builder=FakePromptBuilder(),
        llm=FakeLLM()
    )

    generator.generate("What is in the Guide?", source="guide.pdf")

    assert retriever.source == "guide.pdf"


def test_generate_returns_llm_answer():
    chunks = [
        {
            "chunk_id": "chunk_001",
            "text": "Hybrid Search combines BM25 and Dense Retrieval.",
            "metadata": {
                "source": "rag_guide.pdf",
                "page": 5
            }
        }
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class LLM:
        def generate(self, prompt):
            return "Hybrid Search combines keyword and semantic retrieval."

    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=FakePromptBuilder(),
        llm=LLM()
    )

    result = generator.generate("What is Hybrid Search?")

    assert result["answer"] == (
        "Hybrid Search combines keyword and semantic retrieval."
    )


def test_germany_requirements_still_use_llm_and_preserve_guide_citation():
    chunk = {
        "chunk_id": "germany_requirements",
        "text": "Germany study requirements include a recognized qualification.",
        "metadata": {"source": "guide.pdf", "page": 24},
    }

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return [chunk]

    class CapturingPromptBuilder:
        def __init__(self):
            self.prompt = None

        def build(self, query, retrieved_chunks):
            self.prompt = retrieved_chunks[0]["text"]
            return "grounded Germany requirements prompt"

    class LLM:
        def generate(self, prompt):
            assert prompt == (
                "grounded Germany requirements prompt"
            ) or "grounded Germany requirements prompt" in prompt
            return "Germany requires a recognized qualification."

    prompt_builder = CapturingPromptBuilder()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=prompt_builder,
        llm=LLM(),
    )

    result = generator.generate(
        "What are the study requirements in Germany?"
    )

    assert prompt_builder.prompt == chunk["text"]
    assert result["answer"] == (
        "Germany requires a recognized qualification."
    )
    assert result["sources"] == [
        {"source": "guide.pdf", "page": 24}
    ]


def test_generate_extracts_sources_correctly():
    chunks = [
        {
            "chunk_id": "chunk_001",
            "text": "Information from page 5.",
            "metadata": {
                "source": "rag_guide.pdf",
                "page": 5
            }
        },
        {
            "chunk_id": "chunk_002",
            "text": "More information from page 5.",
            "metadata": {
                "source": "rag_guide.pdf",
                "page": 5
            }
        },
        {
            "chunk_id": "chunk_003",
            "text": "Information from page 8.",
            "metadata": {
                "source": "rag_guide.pdf",
                "page": 8
            }
        }
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=FakePromptBuilder(),
        llm=FakeLLM()
    )

    result = generator.generate("Explain Hybrid Search")

    assert result["sources"] == [
        {"source": "rag_guide.pdf", "page": 5},
        {"source": "rag_guide.pdf", "page": 8}
    ]


def test_generate_rejects_empty_query(generator):
    with pytest.raises(ValueError, match="Query cannot be empty"):
        generator.generate("")

def test_generate_does_not_call_llm_when_country_context_is_missing():
    class TrackingLLM:
        def __init__(self):
            self.called = False

        def generate(self, prompt):
            self.called = True
            return "إجابة غير موثوقة"

    class CountryRetriever:
        def search(self, query, limit, retrieval_limit):
            return [
                {
                    "chunk_id": "general_001",
                    "text": "معلومات عامة عن الدراسة في الخارج",
                    "metadata": {"source": "guide.pdf", "page": 5}
                }
            ]

    llm = TrackingLLM()

    generator = AnswerGenerator(
        retriever=CountryRetriever(),
        prompt_builder=FakePromptBuilder(),
        llm=llm
    )

    result = generator.generate(
        query="مصاريف المعيشة شهريا في ألمانيا"
    )

    assert llm.called is False
    assert result["sources"] == []
    assert result["retrieved_chunks"] == []
    assert "لم يتم العثور" in result["answer"]


def test_monthly_cost_extraction_normalizes_reversed_range(generator):
    chunks = [
        {
            "chunk_id": "germany_001",
            "text": "الدولة: ألمانيا | معيشة شهريا: 1,100–850 يورو",
            "metadata": {"source": "guide.pdf", "page": 38}
        }
    ]

    result = generator._extract_monthly_country_data(chunks)

    assert len(result) == 1
    assert result[0]["country"] == "ألمانيا"
    assert result[0]["min"] == 850
    assert result[0]["max"] == 1100
    assert result[0]["currency"] == "EUR"


def test_monthly_cost_extraction_uses_living_cost_field(generator):
    chunks = [
        {
            "chunk_id": "germany_038",
            "text": (
                "التأشيرة: 75 يورو | "
                "معيشة شهريا إ: 850 – 1, 100 يورو | "
                "الرسوم الدراسية: 100 – 450 يورو/فصل | "
                "الدولة: ألمانيا"
            ),
            "metadata": {
                "source": "guide.pdf",
                "page": 38
            }
        }
    ]

    result = generator._extract_monthly_country_data(chunks)

    assert len(result) == 1
    assert result[0]["country"] == "ألمانيا"
    assert result[0]["min"] == 850
    assert result[0]["max"] == 1100
    assert result[0]["currency"] == "EUR"


def test_monthly_cost_extraction_recognizes_pdf_dollar_spelling(generator):
    chunks = [
        {
            "chunk_id": "georgia_038",
            "text": (
                "معيشة شهريا إ: 320 – 690 دوالر | "
                "الدولة: جورجيا"
            ),
            "metadata": {
                "source": "guide.pdf",
                "page": 38
            }
        }
    ]

    result = generator._extract_monthly_country_data(chunks)

    assert len(result) == 1
    assert result[0]["country"] == "جورجيا"
    assert result[0]["min"] == 320
    assert result[0]["max"] == 690
    assert result[0]["currency"] == "USD"


def _germany_guide_chunks():
    return [
        {
            "chunk_id": "guide.pdf_p24_c1",
            "text": (
                "ألمانيا: الأقوى سمعة والأرخص في الجامعة\n"
                "الجامعات والمصاريف (2026 / 2027)\n"
                "حكومي: معظم الولايات ما بتاخدش مصاريف دراسة من الطالب الأجنبي، بس مساهمة فصلية من 100 لـ 450 يورو كل فصل. "
                "الاستثناءات: ولاية بادن - فورتمبرج بتاخد 1,500 يورو كل فصل من غير الأوروبيين، "
                "وجامعات بافاريا (ميونخ وغيرها) بدأت تاخد من 500 لـ 3,000 يورو كل فصل، "
                "وجامعة ميونخ التقنية بتاخد من 2,000 لـ 3,000 يورو للبكالوريوس ومن 4,000 لـ 6,000 للماجستير في الفصل.\n"
                "خاص: من حوالي 9,000 لـ 14,000 يورو في السنة (مثال: برنامج بيزنس في ميونخ بـ 6,960 يورو للفصل).\n"
                "اللغة\n"
                "البكالوريوس في الحكومي بالألماني تقريبا بالكامل. المطلوب B2 وقت التقديم، وأغلب الجامعات بتطلب DSH-2 أو C1 للتسجيل الفعلي. "
                "الماجستير بالإنجليزي متاح بشهادة IELTS 6.5 أو TOEFL من 85 لـ 87.\n"
                "القبول للثانوية العامة المصرية\n"
                "القاعدة الرسمية منذ 2022: الثانوية المصرية بمجموع 60% فأكتر بتدي الحق في دخول السنة التحضيرية (Studienkolleg) "
                "ثم امتحان التثبيت، ومش بتدي قبول مباشر في الجامعة. "
                "القبول المباشر بيتطلب سنة دراسية ناجحة في جامعة مصرية بعد الثانوية. "
                "شعبة علمي علوم بتفتح كل مسارات السنة التحضيرية، وعلمي رياضة المسار التقني (T)، والأدبي المسار الإنساني (G)."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "guide.pdf_p24_c2",
            "text": (
                "• السنة التحضيرية في المعاهد الحكومية بدون مصاريف دراسة (رسوم تسجيل حوالي 130 يورو للفصل في ميونخ مثال)، "
                "ومدتها فصلين، ومواعيدها 15 يناير و 15 يوليو.\n"
                "• التقديم عبر منصة uni-assist لمعظم الجامعات: 75 يورو لأول برنامج و 30 لكل برنامج إضافي، "
                "واللازم التقديم قبل الموعد بـ 8 أسابيع لأن التقييم بياخد من 4 لـ 6 أسابيع.\n"
                "• الأوراق: ترجمة ألمانية معتمدة + توثيق كامل قبل موعد السفارة. مش مطلوب شهادة APS للمصريين.\n"
                "الجدول الزمني\n"
                "فصل الشتاء بيبدأ أكتوبر (آخر موعد تقديم عادة 15 يوليو) وفصل الصيف أبريل (15 يناير). "
                "التأشيرة بتاخد من 4 لـ 5 أسابيع من موعد السفارة.\n"
                "التأشيرة من القاهرة (تأشيرة وطنية للدراسة)\n"
                "• التقديم عبر TLScontact بموعد، والرسوم 75 يورو تتدفع كاش بالجنيه (37.5 للأقل من 18)، والبصمات إجبارية لكل متقدم فوق 6 سنين.\n"
                "• الحساب المغلق (Sperrkonto): 11,904 يورو للسنة = 992 يورو شهريا، بيتفتح قبل التقديم. "
                "البديل: تعهد كفالة من مقيم في ألمانيا أو خطاب منحة رسمية.\n"
                "• تأمين صحي ساري في كل دول شنجن بتغطية 30,000 يورو بدون استثناءات لحد ما التأمين الحكومي يبدأ بعد التسجيل في الجامعة.\n"
                "• شهادة لغة: ألماني B1 على الأقل من مركز معتمد، أو إثبات إنجليزي لو البرنامج بالإنجليزي."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "guide.pdf_p25_c1",
            "text": (
                "• الأوراق: جواز (أقل من 10 سنين ومعاه 3 شهور بعد السفر وصفحتين فاضيين)، استمارة VIDEX، صورتين بيومتريتين، "
                "سيرة ذاتية، خطاب دوافع، الشهادة والدرجات موثقين ومترجمين، خطاب القبول (بيحدد لغة الدراسة)، وإقرارين موقعين من نماذج السفارة.\n"
                "المعيشة والسكن\n"
                "متوسط مصاريف الطالب الشهرية حوالي 842 يورو بدون المساهمة الفصلية (بيانات 2021). "
                "السكن الجامعي متوسطه 318 يورو شامل المرافق، وغرفة في شقة مشتركة 513 يورو وفي ميونخ 720.\n"
                "ألمانيا من أقل الدول في المصاريف الجامعية."
            ),
            "metadata": {"source": "guide.pdf", "page": 25},
        },
    ]


@pytest.mark.parametrize(
    ("query", "expected_lang"),
    [
        ("What are the requirements for studying in Germany?", "en"),
        ("ما هي شروط الدراسة في ألمانيا؟", "ar"),
    ],
)
def test_bilingual_broad_germany_requirements_keep_all_sections_and_separate_funds_from_insurance(
    query,
    expected_lang,
):
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class ConfusedLLM:
        def __init__(self):
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            return (
                "Direct admission requires one year in a German university. "
                "Health insurance requires €11,904."
            )

    llm = ConfusedLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate(query)
    answer = result["answer"]

    assert llm.calls == 0
    assert not generator._study_requirements_answer_is_grounded(
        "Direct admission requires one year in a German university. Health insurance requires €11,904.",
        chunks,
        language=expected_lang,
    )
    assert generator._query_language(answer) == expected_lang
    assert "60%" in answer
    assert "Studienkolleg" in answer
    assert "11,904" in answer
    assert "992" in answer
    assert "30,000" in answer
    assert "German university" not in answer
    assert "جامعة ألمانية" not in answer
    assert "uni-assist" in answer
    assert "VIDEX" in answer
    assert result["sources"] == [
        {"source": "guide.pdf", "page": 24},
        {"source": "guide.pdf", "page": 25},
    ]

    # Verify €11,904 and €30,000 never appear in the wrong requirement section.
    for line in answer.splitlines():
        lower = line.lower()
        if "sperrkonto" in lower or "الحساب المغلق" in lower:
            assert "30,000" not in line
        if "health insurance" in lower or "تأمين صحي" in lower or "التأمين الصحي" in lower:
            assert "11,904" not in line
            assert "992" not in line


@pytest.mark.parametrize(
    ("query", "expected_passport_term"),
    [
        ("What are the requirements for studying in Germany?", "passport"),
        ("ما هي شروط الدراسة في ألمانيا؟", "جواز سفر"),
    ],
)
def test_broad_germany_requirements_ranks_passport_and_videx_within_four_chunks(
    query,
    expected_passport_term,
):
    chunks = [
        _germany_guide_chunks()[0],  # p24_c1
        {
            "chunk_id": "guide.pdf_p7_c2",
            "text": (
                "هل الأرقام دي بتزيد كل سنة؟ بيتدفع مرة واحدة • رسوم التقديم • "
                "فتح الحساب المغلق (ألمانيا) أو شهادة البنك • السنة التحضيرية لو مطلوبة"
            ),
            "metadata": {"source": "guide.pdf", "page": 7},
        },
        {
            "chunk_id": "guide.pdf_p38_c2",
            "text": (
                "التأشيرة: 75 يورو | سنة تحضيرية؟: إجبارية | "
                "الإثبات المالي للتأشيرة: حساب مغلق 11,904 يورو | "
                "لغة البكالوريوس: ألماني C1 | الدولة: ألمانيا"
            ),
            "metadata": {"source": "guide.pdf", "page": 38},
        },
        _germany_guide_chunks()[1],  # p24_c2
        _germany_guide_chunks()[2],  # p25_c1 (ranked 5th initially, must enter top 4)
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class NeverCalledLLM:
        def __init__(self):
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            return "should not run"

    llm = NeverCalledLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
        max_context_chunks=4,
    )

    result = generator.generate(query)
    selected_ids = [chunk["chunk_id"] for chunk in result["retrieved_chunks"]]

    assert llm.calls == 0
    assert len(selected_ids) == 4
    assert "guide.pdf_p25_c1" in selected_ids
    assert "guide.pdf_p7_c2" not in selected_ids
    assert "VIDEX" in result["answer"]
    assert expected_passport_term in result["answer"].lower()
    assert {"source": "guide.pdf", "page": 25} in result["sources"]


def test_deduplicate_chunk_sentences_removes_overlap_without_losing_unique_lines(generator):
    overlap = "شعبة علمي علوم بتفتح كل مسارات السنة التحضيرية، وعلمي رياضة المسار التقني (T)."
    chunks = [
        {"chunk_id": "c1", "text": f"السطر الأول.\n{overlap}"},
        {"chunk_id": "c2", "text": f"{overlap}\nالسطر الجديد الفريد."},
    ]

    deduped = generator._deduplicate_chunk_sentences(chunks)

    assert len(deduped) == 2
    assert overlap in deduped[0]["text"]
    assert overlap not in deduped[1]["text"]
    assert "السطر الجديد الفريد." in deduped[1]["text"]


@pytest.mark.parametrize(
    ("query", "expected_lang"),
    [
        ("What financial proof and Sperrkonto are required for studying in Germany?", "en"),
        ("ما هو الحساب المغلق وإثبات القدرة المالية المطلوب في ألمانيا؟", "ar"),
        ("ما هو حساب Sperrkonto المطلوب للدراسة في ألمانيا؟", "ar"),
    ],
)
def test_bilingual_financial_proof_never_mixes_health_insurance(query, expected_lang):
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class MixingLLM:
        def __init__(self):
            self.prompt = ""
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            self.prompt = prompt
            return "You need €30,000 in a Sperrkonto."

    llm = MixingLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate(query)
    answer = result["answer"]

    assert llm.calls == 1
    assert "30,000" not in llm.prompt
    assert "11,904" in llm.prompt
    assert "11,904" in answer
    assert "992" in answer
    assert "30,000" not in answer
    assert generator._query_language(answer) == expected_lang
    assert result["sources"] == [{"source": "guide.pdf", "page": 24}]


@pytest.mark.parametrize(
    ("query", "expected_lang"),
    [
        ("What health insurance coverage is required for studying in Germany?", "en"),
        ("ما هي تغطية التأمين الصحي المطلوبة للدراسة في ألمانيا؟", "ar"),
        ("What is التأمين الصحي required in Germany?", "en"),
    ],
)
def test_bilingual_health_insurance_never_mixes_sperrkonto_or_annual_period(query, expected_lang):
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class MixingLLM:
        def __init__(self):
            self.prompt = ""
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            self.prompt = prompt
            return "Insurance requires €11,904 per year and B1 German."

    llm = MixingLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate(query)
    answer = result["answer"]

    assert llm.calls == 1
    assert "11,904" not in llm.prompt
    assert "B1" not in llm.prompt
    assert "30,000" in answer
    assert "11,904" not in answer
    assert "per year" not in answer.lower()
    assert "سنوي" not in answer
    assert generator._query_language(answer) == expected_lang
    assert result["sources"] == [{"source": "guide.pdf", "page": 24}]


@pytest.mark.parametrize(
    ("query", "expected_lang"),
    [
        ("What are the Egyptian Thanaweya Amma admission requirements for Germany?", "en"),
        ("ما شروط القبول للثانوية العامة المصرية للدراسة في ألمانيا؟", "ar"),
        ("Explain Studienkolleg vs direct admission in Germany", "en"),
        ("ما الفرق بين السنة التحضيرية والقبول المباشر في ألمانيا؟", "ar"),
    ],
)
def test_bilingual_admission_and_studienkolleg_preserve_egyptian_rules(query, expected_lang):
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class FlawedLLM:
        def __init__(self):
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            return "Thanaweya Amma grants direct admission after one year at a German university."

    llm = FlawedLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate(query)
    answer = result["answer"]

    assert llm.calls == 1
    assert generator._query_language(answer) == expected_lang
    assert "60%" in answer
    assert "Studienkolleg" in answer
    assert "Feststellungsprüfung" in answer or "امتحان التثبيت" in answer
    assert "Egyptian university" in answer or "جامعة مصرية" in answer
    assert "German university" not in answer
    assert "جامعة ألمانية" not in answer
    assert "(T)" in answer and "(G)" in answer
    assert result["sources"] == [{"source": "guide.pdf", "page": 24}]


def test_arabic_germany_study_costs_produces_natural_arabic_structured_fallback():
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class IncompleteLLM:
        def __init__(self):
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            return "تكلفة الدراسة في ألمانيا حوالي 9,000 يورو."

    llm = IncompleteLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate("كم تكلفة الدراسة في ألمانيا؟")
    answer = result["answer"]

    assert llm.calls == 1
    assert generator._query_language(answer) == "ar"
    assert "الجامعات الحكومية:" in answer
    assert "الجامعات الخاصة:" in answer
    assert "أمثلة محددة" in answer
    assert "100 لـ 450 يورو" in answer
    assert "1,500 يورو" in answer
    assert "9,000 لـ 14,000 يورو" in answer
    assert "6,960 يورو" in answer
    assert "دون تقديم إجمالي واحد موحّد" in answer


@pytest.mark.parametrize(
    ("query", "expected_topic", "expected_country"),
    [
        ("عاوز اعرف شروط الدراسة في ألمانيا", "study_requirements", ["ألمانيا"]),
        ("محتاج ايه عشان ادرس في ألمانيا؟", "study_requirements", ["ألمانيا"]),
        ("الدراسة في ألمانيا تكلف كام؟", "study_cost", ["ألمانيا"]),
        ("مصاريف الدراسة هناك كام؟", "study_cost", []),
        ("الحساب المغلق ده كام؟", "financial_proof", []),
        ("التأمين الصحي لازم يكون عامل ازاي؟", "health_insurance", []),
        ("ينفع اقدم على جامعة في ألمانيا بعد الثانوية؟", "admission", ["ألمانيا"]),
        ("لو أنا ثانوية عامة مصرية، أقدر أدرس في ألمانيا ازاي؟", "admission", ["ألمانيا"]),
        ("الورق المطلوب ايه؟", "documents", []),
        ("الفيزا بتحتاج ايه؟", "visa", []),
        ("محتاج ألماني كام للدراسة في ألمانيا؟", "language", ["ألمانيا"]),
    ],
)
def test_colloquial_egyptian_arabic_query_classification_and_language(
    generator,
    query,
    expected_topic,
    expected_country,
):
    assert generator._classify_question(query) == expected_topic
    assert generator._detect_countries(query) == expected_country
    assert generator._query_language(query) == "ar"


@pytest.mark.parametrize(
    "query",
    [
        "عاوز اعرف شروط الدراسة في ألمانيا",
        "محتاج ايه عشان ادرس في ألمانيا؟",
    ],
)
def test_colloquial_egyptian_broad_germany_requirements(query):
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class NeverCalledLLM:
        def __init__(self):
            self.calls = 0

        def generate(self, prompt):
            self.calls += 1
            return "should not run"

    llm = NeverCalledLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    result = generator.generate(query)
    answer = result["answer"]

    assert llm.calls == 0
    assert generator._query_language(answer) == "ar"
    assert "60%" in answer
    assert "Studienkolleg" in answer
    assert "11,904" in answer
    assert "992" in answer
    assert "30,000" in answer
    assert "uni-assist" in answer
    assert "VIDEX" in answer
    assert result["sources"] == [
        {"source": "guide.pdf", "page": 24},
        {"source": "guide.pdf", "page": 25},
    ]


@pytest.mark.parametrize(
    "query",
    [
        "الدراسة في ألمانيا تكلف كام؟",
        "مصاريف الدراسة هناك كام؟",
    ],
)
def test_colloquial_egyptian_study_costs_produce_structured_arabic_answer(query):
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class IncompleteLLM:
        def generate(self, prompt):
            return "الدراسة تكلف تقريبا 9,000 يورو."

    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=IncompleteLLM(),
    )

    result = generator.generate(query)
    answer = result["answer"]

    assert generator._query_language(answer) == "ar"
    assert "الجامعات الحكومية:" in answer
    assert "الجامعات الخاصة:" in answer
    assert "100 لـ 450 يورو" in answer
    assert "9,000 لـ 14,000 يورو" in answer
    assert "6,960 يورو" in answer


@pytest.mark.parametrize(
    "query",
    [
        "ينفع اقدم على جامعة في ألمانيا بعد الثانوية؟",
        "لو أنا ثانوية عامة مصرية، أقدر أدرس في ألمانيا ازاي؟",
    ],
)
def test_colloquial_egyptian_admission_preserves_egyptian_thanaweya_rules(query):
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class FlawedLLM:
        def generate(self, prompt):
            return "يمكن التقديم مباشرة بعد الثانوية بدون سنة تحضيرية."

    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=FlawedLLM(),
    )

    result = generator.generate(query)
    answer = result["answer"]

    assert generator._query_language(answer) == "ar"
    assert "60%" in answer
    assert "Studienkolleg" in answer
    assert "امتحان التثبيت" in answer
    assert "جامعة مصرية" in answer
    assert "(T)" in answer and "(G)" in answer
    assert result["sources"] == [{"source": "guide.pdf", "page": 24}]


def test_colloquial_egyptian_financial_proof_and_health_insurance_stay_separated():
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class MixingLLM:
        def generate(self, prompt):
            return "مطلوب 11,904 و 30,000 يورو."

    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=MixingLLM(),
    )

    funds_answer = generator.generate("الحساب المغلق ده كام؟")["answer"]
    insurance_answer = generator.generate("التأمين الصحي لازم يكون عامل ازاي؟")["answer"]

    assert generator._query_language(funds_answer) == "ar"
    assert "11,904" in funds_answer
    assert "992" in funds_answer
    assert "30,000" not in funds_answer

    assert generator._query_language(insurance_answer) == "ar"
    assert "30,000" in insurance_answer
    assert "11,904" not in insurance_answer
    assert "992" not in insurance_answer


def test_colloquial_egyptian_documents_and_visa_preserve_evidence():
    chunks = _germany_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit):
            return chunks

    class EchoPromptLLM:
        def __init__(self):
            self.prompts = []

        def generate(self, prompt):
            self.prompts.append(prompt)
            return "مطلوب جواز سفر ساري واستمارة VIDEX وترجمة ألمانية معتمدة وتوثيق الأوراق (guide.pdf, p. 25)."

    llm = EchoPromptLLM()
    generator = AnswerGenerator(
        retriever=Retriever(),
        prompt_builder=PromptBuilder(),
        llm=llm,
    )

    docs_result = generator.generate("الورق المطلوب في ألمانيا ايه؟")
    visa_result = generator.generate("الفيزا في ألمانيا بتحتاج ايه؟")

    assert "VIDEX" in docs_result["answer"]
    assert any(
        {"source": "guide.pdf", "page": p} in docs_result["sources"]
        for p in (24, 25)
    )
    assert "TLScontact" in visa_result["answer"]
    assert "75 يورو" in visa_result["answer"]
    assert "11,904" in visa_result["answer"]
    assert "30,000" in visa_result["answer"]


def _spain_guide_chunks():
    return [
        {
            "chunk_id": "guide.pdf_p28_c1",
            "text": (
                "إسبانيا: معيشة ممتعة ولغة عالمية تانية\n"
                "الجامعات والمصاريف (2026 / 2027)\n"
                "حكومي: الطالب غير الأوروبي بيدفع سعر أعلى من المواطن. في مدريد (جامعة مدريد التقنية، جامعة كارلوس الثالث) "
                "البكالوريوس من\n6,822 لـ 8,186\nيورو في السنة لـ 60 ساعة معتمدة + رسوم فتح ملف بسيطة. "
                "الماجستير العادي 5,044 يورو، والماجستير المهني 9,288 يورو.\n"
                "خاص: جامعة IE الأشهر في البيزنس والتقنية 26,500 يورو للسنة الأولى.\n"
                "اللغة\n"
                "البرامج الإسبانية بتطلب B2 بشهادة DELE أو SIELE.\n"
                "القبول للثانوية المصرية لوحدها بتدي من 5 لـ 6 من 10."
            ),
            "metadata": {"source": "guide.pdf", "page": 28},
        },
        {
            "chunk_id": "guide.pdf_p28_c2",
            "text": (
                "الرسوم: 70 يورو تقييم + من 35 لـ 140 يورو حسب عدد المواد + رسوم ملف 30 يورو.\n"
                "التأشيرة من القاهرة\n"
                "• التقديم عبر مركز BLS بالقاهرة، رسوم حوالي 85 دولار كاش + رسوم المركز.\n"
                "• إثبات مالي 600\nيورو شهريا (100%\nمن مؤشر IPREM 2026\n) بحد أقصى 12\nشهر، بكشف\nحساب 6\nشهور، ومصاريف الجامعة مش بتتحسب منهم. لو السكن مدفوع لكل المدة المبلغ بيقل.\n"
                "• تأمين صحي من شركة معتمدة في إسبانيا بتغطية شبيهة بالنظام العام لكل المدة."
            ),
            "metadata": {"source": "guide.pdf", "page": 28},
        },
        {
            "chunk_id": "guide.pdf_p29_c1",
            "text": (
                "المعيشة والسكن\n"
                "مدريد من 900 لـ 1,300 يورو شهريا شاملة، واشتراك المواصلات 54. 60 يورو. "
                "السكن الجامعي بإقامة كاملة من 1,010 لـ 1,190 يورو شهريا، وغرفة في شقة مشتركة حوالي 400 في المركز. "
                "برشلونة: غرفة من 450 لـ 650، أكل 350، مواصلات 80، يعني من 1,200 لـ 1,360 شهريا.\n"
                "الخلاصة لولي الأمر: إسبانيا أغلى من إيطاليا في الحكومي، والإثبات المالي للتأشيرة 7,200 يورو."
            ),
            "metadata": {"source": "guide.pdf", "page": 29},
        },
        {
            "chunk_id": "guide.pdf_p38_c4",
            "text": (
                "التأشيرة: ~85 دولار | الإثبات المالي للتأشيرة: 600 يورو/شهر (حد أقصى 7,200) | "
                "معيشة شهريا: 900 – 1,360 يورو | خاص سنويا: 26,500 يورو (IE) | "
                "حكومي (بيزنس / هندسة سنويا): 6,800 – 8,200 يورو (مدريد) | الدولة: إسبانيا"
            ),
            "metadata": {"source": "guide.pdf", "page": 38},
        },
    ]


def _poland_guide_chunks():
    return [
        {
            "chunk_id": "guide.pdf_p32_c1",
            "text": (
                "بولندا: الجامعات والمصاريف (2026 / 2027)\n"
                "حكومي: المتوسط الرسمي للبرامج الإنجليزية حوالي 3,000 يورو في السنة، والنطاق العام من 2,000 لـ 6,000. "
                "جامعة وارسو التقنية: علوم حاسب 5,520 للبكالوريوس و 6,450 للماجستير. "
                "الطب: جامعة وارسو الطبية 18,800 يورو في السنة وأسنان 20,900. "
                "خاص: كوزمينسكي في وارسو 19,400 زلوتي للفصل في السنة الأولى، Vistula 4,000 يورو في السنة + 250 يورو تسجيل، WSB Merito حوالي 2,700 يورو في السنة.\n"
                "رسوم التقديم من 85 زلوتي (الحكومي والخاص) لـ 250 يورو.\n"
                "الاعتراف بالثانوية المصرية عبر NAWA."
            ),
            "metadata": {"source": "guide.pdf", "page": 32},
        },
        {
            "chunk_id": "guide.pdf_p32_c2",
            "text": (
                "التأشيرة من القاهرة\n"
                "• الرسوم 150 دولار كاش غير مستردة.\n"
                "• تأمين سفر 30,000 يورو ساري في شنجن.\n"
                "• الإثبات المالي: 75 زلوتي لكل يوم إقامة + 2,500 زلوتي لو مفيش تذكرة عودة. كشوف البنوك المصرية مش مقبولة."
            ),
            "metadata": {"source": "guide.pdf", "page": 32},
        },
        {
            "chunk_id": "guide.pdf_p33_c1",
            "text": (
                "بعد الوصول: بطاقة إقامة مؤقتة بإثبات 1,010 زلوتي شهريا + الإيجار + 2,500 للعودة، رسوم 340 زلوتي + 100 للبطاقة، وتأمين (التأمين الطوعي الحكومي حوالي 56 زلوتي شهريا).\n"
                "المعيشة والسكن\n"
                "الميزانية الرسمية للطالب من 1,500 لـ 2,000 زلوتي شهريا (حوالي 330 لـ 430 يورو): سكن جامعي من 400 لـ 600، أكل من 700 لـ 900، مواصلات 50 لـ 60، تأمين 40 لـ 60. "
                "الواقع في وارسو أعلى: سكن جامعي من 520 لـ 1,100 زلوتي، غرفة في شقة مشتركة من 1,000 لـ 1,500."
            ),
            "metadata": {"source": "guide.pdf", "page": 33},
        },
        {
            "chunk_id": "guide.pdf_p38_c6",
            "text": (
                "التأشيرة: 150 دولار | الإثبات المالي للتأشيرة: 75 زلوتي/يوم من حساب غير مصري | "
                "معيشة شهريا: 330 – 900 يورو | طب سنويا: 16,000 – 20,900 يورو | "
                "خاص سنويا: 2,700 – 9,000 يورو | حكومي (بيزنس / هندسة سنويا): 2,000 – 5,500 يورو | الدولة: بولندا"
            ),
            "metadata": {"source": "guide.pdf", "page": 38},
        },
    ]


@pytest.mark.parametrize(
    "query",
    [
        "محتاج فلوس كام؟",
        "كم المبلغ المطلوب للدراسة؟",
        "كم محتاج فلوس للدراسة بره؟",
        "تكلفة الدراسة في الخارج كام؟",
        "محتاج ميزانية قد إيه للدراسة؟",
    ],
)
def test_broad_arabic_financial_questions_trigger_clarification_without_retrieval(query):
    class NeverCalledRetriever:
        def search(self, *args, **kwargs):
            raise AssertionError("Retrieval should not run before country clarification")

    class NeverCalledLLM:
        def generate(self, prompt):
            raise AssertionError("LLM should not run before country clarification")

    generator = AnswerGenerator(NeverCalledRetriever(), PromptBuilder(), NeverCalledLLM())
    result = generator.generate(query)

    assert result["sources"] == []
    assert result["retrieved_chunks"] == []
    assert "أي دولة" in result["answer"]


def test_spain_bachelor_tuition_rejects_language_only_answer_and_returns_english_tuition():
    chunks = _spain_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit, **kwargs):
            return chunks

    class LanguageOnlyLLM:
        def generate(self, prompt):
            return "Students need a B2 Spanish certificate (DELE or SIELE)."

    generator = AnswerGenerator(Retriever(), PromptBuilder(), LanguageOnlyLLM())
    result = generator.generate("What are tuition fees in Spain for bachelor's students?")
    answer = result["answer"]

    assert "6,822" in answer and "8,186" in answer
    assert "26,500" in answer
    assert "EUR" in answer and "per year" in answer
    assert not re.search(r"[\u0600-\u06FF]", answer)
    assert "DELE" not in answer


def test_spain_proof_of_funds_preserves_units_cap_and_bank_statement_condition():
    chunks = _spain_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit, **kwargs):
            return chunks

    class BareNumberLLM:
        def generate(self, prompt):
            return "Financial proof in Spain is 600."

    generator = AnswerGenerator(Retriever(), PromptBuilder(), BareNumberLLM())
    result = generator.generate("What is the financial proof required for Spain?")
    answer = result["answer"]

    assert "600 per month" in answer
    assert "7,200" in answer
    assert "12 months" in answer
    assert "six-month bank statement" in answer
    assert not re.search(r"[\u0600-\u06FF]", answer)


def test_spain_and_poland_all_documented_costs_cover_categories_in_both_languages():
    for chunks, query, expected_lang, markers in (
        (
            _spain_guide_chunks(),
            "What are all documented costs for studying in Spain?",
            "en",
            ("6,822", "26,500", "900", "85 USD", "600 EUR per month", "7,200 EUR", "approved Spanish provider"),
        ),
        (
            _spain_guide_chunks(),
            "ما هي كل تكاليف الدراسة في إسبانيا؟",
            "ar",
            ("6,822", "26,500", "900", "85", "600", "7,200", "شركة معتمدة في إسبانيا"),
        ),
        (
            _poland_guide_chunks(),
            "What are all documented costs for studying in Poland?",
            "en",
            ("3,000 EUR", "5,520", "18,800 EUR", "19,400 PLN", "1,500", "150 USD", "75 PLN per day"),
        ),
        (
            _poland_guide_chunks(),
            "ما هي كل تكاليف الدراسة في بولندا؟",
            "ar",
            ("3,000", "5,520", "18,800", "19,400", "1,500", "150 دولار", "75 زلوتي"),
        ),
    ):
        class Retriever:
            def __init__(self, items):
                self.items = items

            def search(self, query, limit, retrieval_limit, **kwargs):
                return self.items

        class IncompleteLLM:
            def generate(self, prompt):
                return "Tuition is not specified."

        generator = AnswerGenerator(Retriever(chunks), PromptBuilder(), IncompleteLLM())
        answer = generator.generate(query)["answer"]

        assert "not specified" not in answer.casefold()
        assert generator._query_language(answer) == expected_lang
        if expected_lang == "en":
            assert not re.search(r"[\u0600-\u06FF]", answer)
        for marker in markers:
            assert marker in answer, f"Missing {marker!r} for {query}"


def test_prompt_trimming_removes_offtopic_sections_and_keeps_spain_poland_prompts_compact(
    monkeypatch,
):
    # These questions are now answered from the guide without the model. The
    # prompt path remains the fallback, so exercise it directly.
    monkeypatch.setattr(
        "src.generation.answer_generator.answer_from_guide",
        lambda *args, **kwargs: None,
    )

    class CaptureLLM:
        def __init__(self, reply):
            self.reply = reply
            self.prompts = []

        def generate(self, prompt):
            self.prompts.append(prompt)
            return self.reply

    chunks = _poland_guide_chunks()
    chunks[0]["text"] += (
        "\nاللغة والقبول\n"
        "B2 إنجليزي: جامعة وارسو بتقبل IELTS 5.5 أو TOEFL 72 أو FCE، "
        "كوزمينسكي وياجيلونيان IELTS 6.5 أو TOEFL 87."
    )

    class Retriever:
        def __init__(self, items):
            self.items = items

        def search(self, query, limit, retrieval_limit, **kwargs):
            return self.items

    lang_llm = CaptureLLM("متطلبات اللغة: B2 إنجليزي (IELTS 5.5 أو TOEFL 72).")
    generator = AnswerGenerator(Retriever(chunks), PromptBuilder(), lang_llm)

    lang_result = generator.generate("ما هي متطلبات اللغة للدراسة في بولندا؟")
    lang_prompt = lang_llm.prompts[-1]
    assert "IELTS 5.5" in lang_prompt
    assert "كوزمينسكي" not in lang_prompt or "IELTS 6.5" in lang_prompt
    assert "19,400" not in lang_prompt
    assert "20,900" not in lang_prompt
    assert len(lang_prompt) <= 4800
    assert lang_result["sources"]

    tuition_llm = CaptureLLM("Tuition fees are 6,822 EUR.")
    spain_generator = AnswerGenerator(Retriever(_spain_guide_chunks()), PromptBuilder(), tuition_llm)
    spain_result = spain_generator.generate("What are tuition fees in Spain for bachelor's students?")
    tuition_prompt = tuition_llm.prompts[-1]
    assert "6,822" in tuition_prompt
    assert "26,500" in tuition_prompt
    assert "DELE" not in tuition_prompt
    assert len(tuition_prompt) <= 4800
    assert "6,822" in spain_result["answer"]


def _hungary_guide_chunks():
    return [
        {
            "chunk_id": "guide.pdf_p30_c1",
            "text": (
                "المجر: الوجهة الأشهر للطب بالإنجليزي، وجامعات حكومية بأسعار واضحة\n"
                "الجامعات والمصاريف (2026 / 2027 )\n"
                "حكومي: جامعة ديبريسن: بيزنس وهندسة وعلوم حاسب 7,000 دولار في السنة، صيدلة 8,000. "
                "جامعة سيجد (2025 / 2026 ): بكالوريوس من 2,200 لـ 3,500 يورو للفصل. "
                "جامعة بيتش: بيزنس 2,750 يورو للفصل. "
                "جامعة بودابست التقنية (BME ): هندسة 3,200 يورو للفصل، ماجستير من 2,200 لـ 4,000 . "
                "جامعة ELTE : آداب 2,000 للفصل، يورو بيزنس 3,600 للفصل. "
                "كورفينوس: من 6,600 لـ 7,000 يورو في السنة للبكالوريوس.\n"
                "خاص: كلية IBS بودابست 4,000 يورو للفصل (بكالوريوس 6 فصول) و 4,300 للماجستير + 1,200 يورو رسوم تسجيل، والدفع 9,200 يورو قبل القبول."
            ),
            "metadata": {"source": "guide.pdf", "page": 30},
        },
        {
            "chunk_id": "guide.pdf_p30_c2",
            "text": (
                "التأشيرة من القاهرة\n"
                "• الرسوم 110 يورو.\n"
                "• الإثبات المالي: مفيش مبلغ رسمي معلن. بيتقبل: شهادة بنكية باسم الطالب، أو إقرار كفالة موثق من ولي الأمر مع إثبات القرابة وقدرته المالية. بعض الجامعات بتنصح بإثبات حوالي 8,000 يورو للسنة، وكشف حساب 6 شهور."
            ),
            "metadata": {"source": "guide.pdf", "page": 30},
        },
        {
            "chunk_id": "guide.pdf_p38_c5",
            "text": (
                "التأشيرة: 110 يورو | الإثبات المالي للتأشيرة: شهادة بنكية أو كفالة ~( 8,000 )يورو | "
                "معيشة شهريا: 500 – 1,100 يورو | خاص سنويا: 8,000 – 9,200 يورو | "
                "حكومي (بيزنس / هندسة سنويا): 3,600 – 8,000 يورو/دولار | الدولة: المجر"
            ),
            "metadata": {"source": "guide.pdf", "page": 38},
        },
    ]


def test_hungary_clarified_tuition_eur_not_hijacked_by_financial_proof():
    chunks = _hungary_guide_chunks()

    class Retriever:
        def search(self, query, limit, retrieval_limit, **kwargs):
            return chunks

    class StubLLM:
        def generate(self, prompt):
            return "الرسوم غير مذكورة."

    generator = AnswerGenerator(Retriever(), PromptBuilder(), StubLLM())

    ar_clarified = (
        "محتاج فلوس كام عشان أدرس بره؟\n"
        "الدولة المقصودة: المجر.\n"
        "فئات التكاليف المطلوبة: الرسوم الدراسية.\n"
        "المرحلة الدراسية: بكالوريوس.\n"
        "العملة المفضلة: EUR، إذا كانت مذكورة في المصدر فقط."
    )
    assert generator._classify_question(ar_clarified) == "study_cost"
    ar_answer = generator.generate(ar_clarified)["answer"]
    assert "متطلبات إثبات القدرة المالية" not in ar_answer
    assert "الرسوم الدراسية في المجر" in ar_answer
    assert "سيجد" in ar_answer and "2,200" in ar_answer
    assert "BME" in ar_answer and "3,200" in ar_answer
    assert "كورفينوس" in ar_answer and "6,600" in ar_answer
    assert "IBS" in ar_answer and "4,000" in ar_answer

    ar_missing_year = ar_clarified + "\nالعام الدراسي: 2028/2029."
    year_answer = generator.generate(ar_missing_year)["answer"]
    assert "2028/2029" in year_answer
    assert "2026/2027" in year_answer
    assert "متطلبات إثبات القدرة المالية" not in year_answer

    en_clarified = (
        "How much money do I need to study abroad?\n"
        "Study country: Hungary.\n"
        "Requested cost categories: tuition fees.\n"
        "Study level: Bachelor's.\n"
        "Preferred currency: EUR, only if stated in the information."
    )
    assert generator._classify_question(en_clarified) == "study_cost"
    en_answer = generator.generate(en_clarified)["answer"]
    assert "Financial proof requirements" not in en_answer
    assert "Tuition fees in Hungary" in en_answer
    assert "Szeged" in en_answer and "2,200" in en_answer
    assert "Corvinus" in en_answer and "6,600" in en_answer
    assert not re.search(r"[\u0600-\u06FF]", en_answer)

    proof_query = "ما هو إثبات القدرة المالية للدراسة في المجر؟"
    assert generator._classify_question(proof_query) == "financial_proof"
    proof_answer = generator.generate(proof_query)["answer"]
    assert "8,000 يورو" in proof_answer
    assert "كفالة" in proof_answer
    assert "ألمانيا" not in proof_answer


def test_hungary_broad_study_costs_sections_units_currencies_and_dedup():
    chunks = [
        {
            "chunk_id": "guide.pdf_p30_c1",
            "text": (
                "الجامعات والمصاريف (2026 / 2027 )\n"
                "حكومي: جامعة ديبريسن: بيزنس وهندسة وعلوم حاسب 7,000 دولار في السنة (مدني وميكاترونكس 7,500 )، "
                "ماجستير 7,500 ، طب 16,900 ، أسنان 17,500 ، صيدلة 8,000 ، مع رسوم تقديم 150 وامتحان 350 دولار، "
                "والتأمين الصحي مدمج في المصاريف. "
                "جامعة سيجد (2025 / 2026 ): بكالوريوس من 2,200 لـ 3,500 يورو للفصل، طب 7,900 وأسنان 8,000 للفصل. "
                "جامعة بيتش: بيزنس 2,750 يورو للفصل، طب 16,750 وأسنان 17,350 دولار في السنة، صيدلة 8,400 يورو. "
                "جامعة بودابست التقنية (BME ): هندسة 3,200 يورو للفصل، ماجستير من 2,200 لـ 4,000 . "
                "جامعة ELTE : آداب 2,000 للفصل، يورو بيزنس 3,600 للفصل. "
                "كورفينوس (الأقوى في البيزنس ): من 6,600 لـ 7,000 يورو في السنة للبكالوريوس ومن 7,000 لـ 12,000 للماجستير. "
                "سيملفايس (الأشهر في الطب: ) 10,450 للفصل للطب والأسنان، دولار 6,620 للصيدلة، "
                "مع 400 دولار رسوم تقديم و 2,000 دولار عربون بيتخصم من الم صاريف.\n"
                "خاص: كلية IBS بودابست 4,000 يورو للفصل (بكالوريوس 6 فصول بشهادة من جامعة بريطانية) "
                "و 4,300 ، للماجستير + 1,200 يورو رسوم تسجيل مرة واحدة لغير الأوروبي، "
                "والزم دفع السنة كاملة (9,200 يورو) قبل خطاب القبول."
            ),
            "metadata": {"source": "guide.pdf", "page": 30, "country": "hungary"},
        },
        {
            "chunk_id": "guide.pdf_p30_c2",
            "text": (
                "البرامج التحضيرية: هندسة تحضيرية في BME بدون امتحان، تحضيري كورفينوس 3,400 يورو للفصل "
                "أو 6,000 للفصلين، تأسيسي IBS 1,200 + 6,000 يورو.\n"
                "سيملفايس طب لحد 31 مايو 2027 .\n"
                "التأشيرة من القاهرة\n"
                "• الرسوم 110 يورو.\n"
                "• بعض الجامعات بتنصح بإث بات حوالي 8,000 يورو للسنة، وكشف حساب 6 شهور.\n"
                "• خطة خاصة حوالي 325 يورو سنويا، وديبريسن بتدمجه في المصاريف."
            ),
            "metadata": {"source": "guide.pdf", "page": 30, "country": "hungary"},
        },
        {
            "chunk_id": "guide.pdf_p31_c1",
            "text": (
                "المعيشة والسكن تقدير كورفينوس: سكن جامعي من 100 لـ 200 يورو، شقة من 250 لـ 750 ، "
                "أكل ومصاريف من 250 لـ 350 ، يعني من 500 لـ 1,100 يورو شهريا.\n"
                "ELTE بتقدر إيجار الشقة في بودابست من 310 لـ 530 يورو.\n"
                "بيتش: سكن جامعي من 160 لـ 210 يورو، وشقة مشتركة من حوالي 200 يورو."
            ),
            "metadata": {"source": "guide.pdf", "page": 31, "country": "hungary"},
        },
        {
            "chunk_id": "guide.pdf_p38_c5",
            "text": (
                "التأشيرة: 110 يورو | الإثبات المالي للتأشيرة: شهادة بنكية أو كفالة ~( 8,000 )يورو | "
                "معيشة شهريا إ: 500 – 1,100 يورو | طب سنويا: 15,800 – 20,900 دولار/يورو | "
                "خاص سنويا: 8,000 – 9,200 يورو ا | )حكومي (بيزنس / هندسة سنويا: 3,600 – 8,000 يورو/دولار | "
                "الدولة: المجر"
            ),
            "metadata": {"source": "guide.pdf", "page": 38, "country": "hungary"},
        },
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit, **kwargs):
            return chunks

    class StubLLM:
        def generate(self, prompt):
            return "غير محدد."

    generator = AnswerGenerator(Retriever(), PromptBuilder(), StubLLM())

    for q, lang in (
        (
            "محتاج فلوس كام عشان أدرس بره؟\n"
            "الدولة المقصودة: المجر.\n"
            "فئات التكاليف المطلوبة: كل فئات التكاليف المتاحة.\n"
            "العملة المفضلة: EUR، إذا كانت مذكورة في المصدر فقط.",
            "ar",
        ),
        (
            "How much money do I need to study abroad?\n"
            "Study country: Hungary.\n"
            "Requested cost categories: all available cost categories.\n"
            "Preferred currency: EUR, only if stated in the information.",
            "en",
        ),
    ):
        answer = generator.generate(q)["answer"]

        # Rule 1: never merge USD and EUR in one range.
        assert "دولار/يورو" not in answer
        assert "يورو/دولار" not in answer
        assert "USD/EUR" not in answer
        assert "EUR/USD" not in answer

        # Rule 5: OCR artifacts fixed cleanly without modifying numbers.
        for noise in (")حكومي (", "شهريا إ", "9,200 يورو ا", "بإث بات", "الم صاريف", "والزم", "يورو بيزنس", "دولار 6,620"):
            assert noise not in answer
        assert re.search(r"(?:يورو|دولار)\s+[إاأ](?=\s|$|[|،.)])", answer) is None

        # Rule 6: no duplicated visa 110 EUR or deadline leakage.
        assert answer.count("110 ") == 1
        assert "31 مايو" not in answer

        # Rule 2 & 3: strict section placement.
        if lang == "ar":
            tuition_sec = answer.split("تكاليف المعيشة والسكن:")[0]
            living_sec = answer.split("تكاليف المعيشة والسكن:")[1].split("التأشيرة والتأمين:")[0]
            visa_sec = answer.split("التأشيرة والتأمين:")[1].split("إثبات القدرة المالية")[0]
            proof_sec = answer.split("إثبات القدرة المالية (منفصل عن الرسوم):")[1].split("مصاريف إضافية")[0]
            add_sec = answer.split("مصاريف إضافية (رسوم التقديم والامتحانات والتسجيل):")[1]

            assert "ديبريسن" in tuition_sec and "ديبريسن" not in living_sec
            assert "سيجد" in tuition_sec and "كورفينوس" in tuition_sec and "IBS" in tuition_sec
            assert tuition_sec.index("سيجد") < tuition_sec.index("ديبريسن")  # EUR ordered before USD-only
            assert "ماجستير 4,300 يورو (" in tuition_sec
            assert "4,300 يورو لكل فصل" not in answer
            assert "ELTE" in living_sec and "310–530" in living_sec
            assert "110 يورو" in visa_sec and "325 يورو" in visa_sec
            assert "8,000" not in visa_sec
            assert "8,000 يورو" in proof_sec
            assert "150 دولار" in add_sec and "400 دولار" in add_sec and "1,200 يورو" in add_sec
            assert answer.count("4,300") == 1
            assert answer.count("9,200") == 1
            assert "سنويًا" in answer and "لكل فصل دراسي" in answer and "شهريًا" in answer and "مرة واحدة" in answer
        else:
            tuition_sec = answer.split("Living expenses and accommodation:")[0]
            living_sec = answer.split("Living expenses and accommodation:")[1].split("Visa & Insurance")[0]
            visa_sec = answer.split("Visa & Insurance")[1].split("Proof of funds")[0]
            proof_sec = answer.split("Proof of funds (separate from tuition/living fees):")[1].split("Additional expenses")[0]
            add_sec = answer.split("Additional expenses (application, exam, and registration fees):")[1]

            assert "Debrecen" in tuition_sec and "Debrecen" not in living_sec
            assert tuition_sec.index("Szeged") < tuition_sec.index("Debrecen")
            assert "Master's 4,300 EUR (billing period not specified" in tuition_sec
            assert "4,300 EUR per semester" not in answer
            assert "ELTE apartment rent" in living_sec and "310–530" in living_sec
            assert "110 EUR" in visa_sec and "325 EUR" in visa_sec
            assert "8,000" not in visa_sec
            assert "8,000 EUR" in proof_sec
            assert "150 USD" in add_sec and "400 USD" in add_sec and "1,200 EUR" in add_sec
            assert answer.count("4,300") == 1
            assert answer.count("9,200") == 1
            assert not re.search(r"[\u0600-\u06FF]", answer)


def test_poland_real_pdf_costs_no_currency_or_unit_guessing_ocr_and_residence_separation():
    chunks = [
        {
            "chunk_id": "guide.pdf_p32_c1",
            "text": (
                "حكومي: المتوسط الرسمي للبرامج الإنجليزية حوالي 3,000 يورو في السنة، والنطاق العام من 2,000 لـ 6,000. "
                "جامعة وارسو: بيزنس وإدارة 4,000، بيزنس دولي 4,200، علوم بيانات 4,900، عالقات دولية 4,300، آثار 2,300. "
                "جامعة وارسو التقنية (قرار 2026 / 2027 ): علوم حاسب 5,520 للبكا لوريوس و 6,450 للماجستير، "
                "هندسة كهربية 4,500، عمارة 6,830. "
                "الطب: جامعة وارسو الطبية 18,800 يورو في السنة (6 سنين) وأسنان 20,900 (5 سنين) + 1,000 يورو رسوم تأكيد بتتخصم، "
                "وجامعة ياجيلونيان في كراكوف 16,000 للطب و 17,000 للأسنان.\n"
                "خاص: كوزمينسكي في وارسو (األقوى في البيزنس) 19,400 للفصل في السنة األولى وبتزيد كل سنة، زلوتي Civitas "
                "حوالي 17,200 في السنة، زلوتي Vistula 4,000 يورو في السنة + 250 تسجيل، يورو WSB Merito حوالي 2,700 يورو في السنة.\n"
                "رسوم التقديم من 85 زلوتي (الحكومي والخاص) لـ 250 يورو (Vistula.)"
            ),
            "metadata": {"source": "guide.pdf", "page": 32, "country": "poland"},
        },
        {
            "chunk_id": "guide.pdf_p32_c2",
            "text": (
                "التأشيرة من القاهرة (تأشيرة وطنية D)\n"
                "• الرسوم 150 دوالر كاش غير مستردة.\n"
                "• األوراق: استمارة e-Konsulat، صورة، جواز ساري 3 شهور بعد السفر وفيه صفح فاضيين، حجز عودة أو إقرار بشرائه، "
                "تين إثبات سكن، تأمين سفر 30,000 يورو ساري في شنجن من شركة على قائمة الخارجية البولندية، واألوراق العربية مترجمة.\n"
                "• اإلثبات المالي: 75 زلوتي لكل يوم إقامة + 2,500 زلوتي لو مفيش تذكرة عودة."
            ),
            "metadata": {"source": "guide.pdf", "page": 32, "country": "poland"},
        },
        {
            "chunk_id": "guide.pdf_p33_c1",
            "text": (
                "• بعد الوصول: بطاقة إقامة مؤقتة (أول تصريح 15 شهر) بإثبات 1,010 زلوتي شهريا + الإيجار + 2,500 للعودة، "
                "رسوم 340 زلوتي + 100 للبطاقة، وتأمين (التأمين الطوعي الحكومي حوالي 56 زلوتي شهريا).\n"
                "المعيشة والسكن\n"
                "الميزانية الرسمية للطالب من 1,500 لـ 2,000 زلوتي شهريا (حوالي 330 لـ 430 يورو): سكن جامعي من 400 لـ 600، "
                "أكل من 700 لـ 900، مواصالت 50 لـ 60، تأمين 40 لـ 60. "
                "الواقع في وارسو أعلى: سكن جامعي من 520 لـ 1,100 زلوتي، غرفة في شقة مشتركة من 1,000 لـ 1,500، "
                "وميزانية كاملة من 3,500 لـ 4,000 زلوتي حسب تقدير إحدى الجامعات. كراكوف: غرفة من 1,000 لـ 1,800 وميزانية من 2,500 لـ 3,500. "
                "فروتسواف: سكن جامعي من 720 لـ 1,500، غرفة من 700 لـ 1,500. جدانسك: سكن جامعي من 550 لـ 900."
            ),
            "metadata": {"source": "guide.pdf", "page": 33, "country": "poland"},
        },
        {
            "chunk_id": "guide.pdf_p38_c6",
            "text": (
                "التأشيرة: 150 دوالر · 15 – 30 يوم | اإلثبات المالي للتأشيرة: 75 زلوتي/يوم من حساب غير مصري أ | "
                "معيشة شهريا إ: 330 – 900 يورو | طب سنويا: 16,000 – 20,900 يورو | خاص سنويا: 2,700 – 9,000 يورو | "
                ")حكومي (بيزنس / هندسة سنويا: 2,000 – 5,500 يورو | الدولة: بولندا"
            ),
            "metadata": {"source": "guide.pdf", "page": 38, "country": "poland"},
        },
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit, **kwargs):
            return chunks

    class StubLLM:
        def generate(self, prompt):
            return "غير محدد."

    generator = AnswerGenerator(Retriever(), PromptBuilder(), StubLLM())

    for q, lang in (
        ("تكاليف الدراسة في بولندا؟", "ar"),
        ("What are the study costs in Poland?", "en"),
    ):
        answer = generator.generate(q)["answer"]

        # OCR fixes and no BiDi swapped tokens
        for noise in ("عالقات", "تين إثبات", "صفح فاضيين", "زلوتي Civitas", "زلوتي Vistula", "يورو WSB", "دوالر", ")حكومي ("):
            assert noise not in answer

        # Deduplicated visa 150 USD and proof 75 PLN/day across p.32 & p.38
        assert answer.count("150 ") == 1
        assert answer.count("75 ") == 1

        if lang == "ar":
            tuition_sec = answer.split("تكاليف المعيشة والسكن:")[0]
            living_sec = answer.split("تكاليف المعيشة والسكن:")[1].split("التأشيرة والتأمين:")[0]
            visa_sec = answer.split("التأشيرة والتأمين:")[1].split("إثبات القدرة المالية")[0]
            proof_sec = answer.split("إثبات القدرة المالية (منفصل عن الرسوم):")[1].split("مصاريف إضافية")[0]
            add_sec = answer.split("مصاريف إضافية (رسوم التقديم والامتحانات والتسجيل):")[1]

            assert "علاقات دولية" in tuition_sec
            assert "غير مذكورتين صراحةً" in tuition_sec  # No guessing for Warsaw / Warsaw Tech / Jagiellonian
            assert "19,400 زلوتي" in tuition_sec and "17,200 زلوتي" in tuition_sec and "250 يورو" in tuition_sec
            assert "1,010" not in living_sec and "340" not in living_sec  # Residence permit out of Living
            assert "الإقامة بعد الوصول" in visa_sec and "1,010 زلوتي" in visa_sec and "340 زلوتي" in visa_sec
            assert "150 دولار" in visa_sec and "30,000 يورو" in visa_sec
            assert "75 زلوتي" in proof_sec and "تأمين سفر" not in proof_sec and "استمارة e-Konsulat" not in proof_sec
            assert "85 زلوتي" in add_sec and "250 يورو" in add_sec
        else:
            tuition_sec = answer.split("Living expenses and accommodation:")[0]
            living_sec = answer.split("Living expenses and accommodation:")[1].split("Visa & Insurance")[0]
            visa_sec = answer.split("Visa & Insurance")[1].split("Proof of funds")[0]
            proof_sec = answer.split("Proof of funds (separate from tuition/living fees):")[1].split("Additional expenses")[0]
            add_sec = answer.split("Additional expenses (application, exam, and registration fees):")[1]

            assert "5,520 EUR" not in tuition_sec and "4,000 EUR, International Business 4,200 EUR" not in tuition_sec
            assert "not stated inline" in tuition_sec and "not stated inline" in living_sec
            assert "Kozminski University (Warsaw): 19,400 PLN per semester" in tuition_sec
            assert "1,010" not in living_sec and "340" not in living_sec
            assert "Post-arrival residence permit" in visa_sec and "1,010 PLN" in visa_sec and "340 PLN" in visa_sec
            assert "150 USD" in visa_sec and "30,000 EUR" in visa_sec
            assert "75 PLN per day" in proof_sec
            assert "85 PLN" in add_sec and "250 EUR" in add_sec
            assert not re.search(r"[\u0600-\u06FF]", answer)


@pytest.mark.parametrize(
    "country_key,chunks,ar_query,en_query,ar_checks,en_checks,forbidden",
    [
        (
            "germany",
            [
                {
                    "chunk_id": "de_p24",
                    "text": (
                        "حكومي: معظم الولايات ما بتاخدش مصاريف دراسة من الطالب الأجنبي، بس\" مساهمة فصلية\" بتغطي المواصلات والخدمات من 100 لـ 450 يورو كل فصل. "
                        "الاستثناءات: ولاية بادن - فورتمبرج بتاخد 1,500 يورو كل فصل من غير الأوروبيين، وجامعات بافاريا (ميونخ وغيرها) بدأت تاخد من 500 لـ 3,000 يورو كل فصل.\n"
                        "التقديم عبر TLScontact بموعد، والرسوم 75 يورو تتدفع كاش بالجنيه.\n"
                        "التقديم عبر منصة uni-assist: 75 يورو لأول برنامج و 30 لكل برنامج إضافي.\n"
                        "الحساب المغلق) Sperrkonto : (11,904 يورو للسنة = 992 يورو شهريا، بيتفتح قبل التقديم، والطالب بيسحب منه شهريا بعد الوصول.\n"
                        "تأمين صحي ساري في كل دول شنجن بتغطية 30,000 يورو بدون استثناءات لحد ما التأمين الحكومي يبدأ بعد التسجيل."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 24, "country": "germany"},
                },
                {
                    "chunk_id": "de_p25",
                    "text": (
                        "المعيشة والسكن\nمتوسط مصاريف الطالب الشهرية حوالي 842 يورو. السكن الجامعي متوسطه 318 يورو شامل المرافق. "
                        "التأمين الحكومي 141 يورو شهريا لحد سن 23 و 146 بعدها."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 25, "country": "germany"},
                },
                {
                    "chunk_id": "de_p38",
                    "text": "التأشيرة: 75 يورو | الإثبات المالي للتأشيرة: حساب مغلق 11,904 يورو | معيشة شهريا إ: 850 – 1,100 يورو | الدولة: ألمانيا",
                    "metadata": {"source": "guide.pdf", "page": 38, "country": "germany"},
                },
            ],
            "تكاليف الدراسة في ألمانيا؟",
            "What are the study costs in Germany?",
            ("ولاية بادن", "100 لـ 450 يورو", "141 يورو", "11,904 يورو", "30,000 يورو", "75 يورو"),
            ("Baden-Württemberg", "141 EUR", "11,904 EUR", "30,000 EUR", "TLScontact"),
            ("1,010 PLN", "340 PLN", "الية بادن"),
        ),
        (
            "spain",
            [
                {
                    "chunk_id": "es_p28",
                    "text": (
                        "حكومي: في مدريد (جامعة مدريد التقنية، جامعة كارلوس الثالث) البكالوريوس من 6,822 لـ 8,186 يورو في السنة لـ 60 ساعة معتمدة + رسوم فتح ملف بسيطة. "
                        "الماجستير العادي 5,044 يورو، والماجستير المهني 9,288 يورو.\n"
                        "خاص: جامعة IE 26,500 يورو للسنة الأولى.\n"
                        "التأشيرة من القاهرة: التقديم عبر مركز BLS بالقاهرة، رسوم حوالي 85 دولار كاش + رسوم المركز.\n"
                        "إثبات مالي 600 يورو شهريا (100% من مؤشر IPREM 2026) بحد أقصى 12 شهر، بكشف حساب 6 شهور.\n"
                        "الرسوم: 70 يورو تقييم + من 35 لـ 140 يورو حسب عدد المواد + رسوم ملف 30 يورو.\n"
                        "تأمين صحي من شركة معتمدة في إسبانيا."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 28, "country": "spain"},
                },
                {
                    "chunk_id": "es_p29",
                    "text": (
                        "المعيشة والسكن: مدريد من 900 لـ 1,300 يورو شهريا شاملة، واشتراك المواصلات 54.60 يورو.\n"
                        "الخلاصة لولي الأمر: الإثبات المالي للتأشيرة من أقل الدول (7,200 يورو)."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 29, "country": "spain"},
                },
                {
                    "chunk_id": "es_p38",
                    "text": "التأشيرة: ~ 85 دولار | الإثبات المالي للتأشيرة: 600 يورو/شهر (حد أقصى 7,200) أ | معيشة شهريا إ: 900 – 1,360 يورو | الدولة: إسبانيا",
                    "metadata": {"source": "guide.pdf", "page": 38, "country": "spain"},
                },
            ],
            "تكاليف الدراسة في إسبانيا؟",
            "What are the study costs in Spain?",
            ("6,822", "26,500", "900", "85 دولار", "600", "7,200"),
            ("Public universities in Madrid", "6,822–8,186 EUR", "85 USD", "600 EUR per month", "7,200 EUR"),
            ("الخلاصة لولي الأمر", "1,010 PLN"),
        ),
        (
            "italy",
            [
                {
                    "chunk_id": "it_p26",
                    "text": (
                        "حكومي: جامعة روما ال سابينزا 300 يورو في السنة، جامعة تورينو 500 يورو + 156 رسوم إقليمية، بوليتكنيكو ميلانو لحد 3,943 يورو.\n"
                        "خاص: جامعة بوكوني في ميلانو 17,000 يورو للبكالوريوس و 18,550 للماجستير.\n"
                        "اختبارات القبول: الهندسة (TOL بـ 35 يورو في بوليتكنيكو).\n"
                        "التأشيرة من القاهرة: التقديم عبر مراكز التقديم في الدقي والإسكندرية، والرسوم 50 يورو (حوالي 2,759 جنيه) + رسوم المركز.\n"
                        "إثبات مالي 10,179.85 يورو للسنة بكشف حساب 6 شهور."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 26, "country": "italy"},
                },
                {
                    "chunk_id": "it_p27",
                    "text": (
                        "المعيشة والسكن ميلانو الأغلى: سكن بوليتكنيكو من 395 لـ 705 يورو شهريا، والميزانية الشهرية الكاملة في ميلانو حوالي 1,700 يورو حسب تقدير بوكوني.\n"
                        "تأمين سفر طبي 30,000 يورو لكل المدة. بعد الوصول ممكن التسجيل الاختياري في النظام الصحي الوطني بـ 700 يورو.\n"
                        "بعد الوصول: طلب تصريح الإقامة خلال 8 أيام عمل من مكتب البريد (حوالي 116 يورو)."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 27, "country": "italy"},
                },
                {
                    "chunk_id": "it_p38",
                    "text": "التأشيرة: 50 يورو | الإثبات المالي للتأشيرة: 10,180 كشف+ يورو 6 شهور أ | خاص سنويا: 17,000 – 18,550 )يورو (بوكوني | الدولة: إيطاليا",
                    "metadata": {"source": "guide.pdf", "page": 38, "country": "italy"},
                },
            ],
            "تكاليف الدراسة في إيطاليا؟",
            "What are the study costs in Italy?",
            ("لا سابينزا 300 يورو", "17,000 يورو", "سكن بوليتكنيكو من 395", "116 يورو", "10,179.85", "50 يورو"),
            ("Sapienza University of Rome 300 EUR", "Bocconi University", "Politecnico dorm 395–705 EUR", "116 EUR", "10,179.85 EUR", "50 EUR"),
            ("1,010 PLN", ")يورو (بوكوني", "ال سابينزا"),
        ),
        (
            "hungary",
            [
                {
                    "chunk_id": "hu_p30",
                    "text": (
                        "حكومي: جامعة سيجد (2025/2026): بكالوريوس من 2,200 لـ 3,500 يورو للفصل. "
                        "جامعة ديبريسن: بيزنس 7,000 دولار في السنة، مع رسوم تقديم 150 وامتحان 350 دولار، والتأمين الصحي مدمج في المصاريف.\n"
                        "خاص: كلية IBS بودابست 4,000 يورو للفصل + 1,200 يورو رسوم تسجيل مرة واحدة لغير الأوروبي، والزم دفع السنة كاملة (9,200 يورو).\n"
                        "التأشيرة من القاهرة: الرسوم 110 يورو. خطة خاصة حوالي 325 يورو سنويا. إثبات حوالي 8,000 يورو للسنة، وكشف حساب 6 شهور."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 30, "country": "hungary"},
                },
                {
                    "chunk_id": "hu_p31",
                    "text": "المعيشة والسكن تقدير كورفينوس: من 500 لـ 1,100 يورو شهريا.",
                    "metadata": {"source": "guide.pdf", "page": 31, "country": "hungary"},
                },
                {
                    "chunk_id": "hu_p38",
                    "text": "التأشيرة: 110 يورو | الإثبات المالي للتأشيرة: ~( 8,000 )يورو | طب سنويا: 15,800 – 20,900 دولار/يورو | الدولة: المجر",
                    "metadata": {"source": "guide.pdf", "page": 38, "country": "hungary"},
                },
            ],
            "تكاليف الدراسة في المجر؟",
            "What are the study costs in Hungary?",
            ("سيجد", "ديبريسن", "IBS", "500–1,100", "110 يورو", "8,000 يورو"),
            ("Szeged", "Debrecen", "IBS Budapest", "500–1,100 EUR", "110 EUR", "8,000 EUR"),
            ("دولار/يورو", "والزم"),
        ),
        (
            "turkey",
            [
                {
                    "chunk_id": "tr_p34",
                    "text": (
                        "حكومي: جامعة الشرق الأوسط التقنية (METU) في أنقرة 1,200 دولار للفصل للهندسة والعلوم و 800 للعلوم الاجتماعية و 375 للدراسات العليا.\n"
                        "خاص (جامعات الوقف): ميديبول: طب 40,000، هندسة مدنية 5,000. بهتشه شهير (BAU): طب 28,000، هندسة 9,000. بيلكن ت 18,400، كوتش 38,000 والطب 59,000.\n"
                        "امتحان YÖS-TR الرسمي: رسومه 3,700 ليرة.\n"
                        "التأشيرة والإقامة: مع 30 دولار رسوم خدمة فوق رسوم التأشيرة.\n"
                        "بعد الوصول: طلب الإقامة عبر e-ikamet. رسوم البطاقة 964 ليرة والطالب معفي من الضريبة."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 34, "country": "turkey"},
                },
                {
                    "chunk_id": "tr_p38",
                    "text": (
                        "التأشيرة: + رسوم 30 دولار | الإثبات المالي للتأشيرة: كشف 6 شهور أو كفالة | "
                        "طب سنويا: 14,000 – 59,000 )دولار (خاص | خاص سنويا: 2,500 – 38,000 دوالر ا | "
                        ")حكومي (بيزنس / هندسة سنويا: 1,600 – 2,400 دوالر (METU) ا | الدولة: تركيا"
                    ),
                    "metadata": {"source": "guide.pdf", "page": 38, "country": "turkey"},
                },
            ],
            "تكاليف الدراسة في تركيا؟",
            "What are the study costs in Turkey?",
            ("METU", "ميديبول", "بهتشه شهير", "بيلكنت 18,400", "30 دولار", "كشف 6 شهور", "964 ليرة"),
            ("METU", "Medipol University", "Bahçeşehir University", "Bilkent 18,400", "30 USD", "6-month bank statement", "964 TRY"),
            ("بيلكن ت", "دوالر", ")دولار (خاص"),
        ),
        (
            "georgia",
            [
                {
                    "chunk_id": "ge_p36",
                    "text": (
                        "حكومي: جامعة تبليسي الطبية الحكومية: طب بالإنجليزي 8,000، أسنان 7,000. "
                        "جامعة إيليا الحكومية: هندسة حاسبات 5,000. جامعة باتومي الحكومية: طب بالإنجليزي 5,000. "
                        "جامعة كوتايسي الدولية:. إدارة 5,500 يورو (2025/2026).\n"
                        "خاص: جامعة جورجيا (UG): بيزنس 4,000، طب 6,500. جامعة القوقاز: بيزنس 5,500، طب 6,000. "
                        "جامعة أوروبا الشرقية: بيزنس 4,000، طب 5,500 شاملة التأمين.)(\n"
                        "خطوات القبول: التقديم للجامعة (رسوم من 80 يورو لـ 250 دوالر)، واعتراف EQE برسوم من 40 الري في شهر لـ 250 الري في يوم واحد.\n"
                        "التأشيرة والإقامة: تأشيرة هجرة نوع D3 (رسومها حوالي 20 دوالر). "
                        "أوراق D3: تأمين سفر يغطي حوادث فوق 30,000 الري.\n"
                        "بعد الوصول: تصريح إقامة للدراسة من وكالة الخدمات العامة بإثبات دخل برصيد شهري ال يقل عن ضعف الحد الأدنى للمعيشة، ورسوم 300 الري (30 يوم) أو 450 (20 يوم) أو 600 (10 أيام)."
                    ),
                    "metadata": {"source": "guide.pdf", "page": 36, "country": "georgia"},
                },
                {
                    "chunk_id": "ge_p37",
                    "text": "التأمين الصحي حوالي 15 لـ 25 دوالر شهريا.\nالمعيشة والسكن: تقدير جامعي من 320 لـ 690 دوالر شهريا، ومن 400 لـ 600 دوالر بيكفي.",
                    "metadata": {"source": "guide.pdf", "page": 37, "country": "georgia"},
                },
                {
                    "chunk_id": "ge_p38",
                    "text": "طب سنويا: 5,000 – 8,000 دوالر | خاص سنويا: 3,500 – 5,500 دوالر | التأشيرة: ~ 20 دوالر | الإثبات المالي للتأشيرة: كشف 3 شهور أو كفالة أ | معيشة شهريا إ: 320 – 690 دوالر | الدولة: جورجيا",
                    "metadata": {"source": "guide.pdf", "page": 38, "country": "georgia"},
                },
            ],
            "تكاليف الدراسة في جورجيا؟",
            "What are the study costs in Georgia?",
            ("تبليسي الطبية", "إيليا الحكومية", "كوتايسي الدولية", "أوروبا الشرقية", "300 لاري", "30,000 لاري", "40 لاري", "20 دولار", "رسوم الطب: 5,000–8,000 دولار سنويًا", "الجامعات الخاصة: 3,500–5,500 دولار سنويًا", "لا يوضح صراحةً ما إذا كان نطاق الخاص يستبعد برامج الطب", "جامعة جورجيا (UG، خاصة)"),
            ("Tbilisi State Medical University", "Ilia State University", "Kutaisi International University", "East European University", "300 GEL", "30,000 GEL", "40 GEL", "20 USD", "Medicine: 5,000–8,000 USD per year", "Private universities: 3,500–5,500 USD per year", "does not specify whether this private range excludes medicine", "University of Georgia (UG, private"),
            ("300 الري", "30,000 الري", "Polish Foreign Ministry", "1,010 PLN", "الق بول"),
        ),
    ],
)
def test_all_seven_countries_cost_formatting_ar_and_en(
    country_key, chunks, ar_query, en_query, ar_checks, en_checks, forbidden
):
    class Retriever:
        def search(self, query, limit, retrieval_limit, **kwargs):
            return chunks

    class StubLLM:
        def generate(self, prompt):
            return "غير محدد."

    generator = AnswerGenerator(Retriever(), PromptBuilder(), StubLLM())

    ar_answer = generator.generate(ar_query)["answer"]
    en_answer = generator.generate(en_query)["answer"]

    for token in forbidden:
        assert token not in ar_answer, f"{country_key} AR leaked {token!r}"
        assert token not in en_answer, f"{country_key} EN leaked {token!r}"
    for marker in ar_checks:
        assert marker in ar_answer, f"{country_key} AR missing {marker!r}"
    for marker in en_checks:
        assert marker in en_answer, f"{country_key} EN missing {marker!r}"
    if country_key == "georgia":
        ar_public_section = ar_answer.split("الجامعات الحكومية:", 1)[1].split(
            "نطاق رسوم دراسية لم يحدد الدليل نوع الجامعة فيها:", 1
        )[0]
        en_public_section = en_answer.split("Public universities:", 1)[1].split(
            "Tuition range with no university type specified in the Guide:", 1
        )[0]
        assert "رسوم الطب: 5,000–8,000 دولار سنويًا" not in ar_public_section
        assert "Medicine: 5,000–8,000 USD per year" not in en_public_section
    assert not re.search(r"[\u0600-\u06FF]", en_answer), f"{country_key} EN contains Arabic chars"
    assert not re.search(r"\b\d[\d,]*\s*الري\b", ar_answer)


def test_georgia_arabic_cost_cleanup_repairs_attached_ocr_and_punctuation():
    raw = "جامعة أوروبا الشرقية: بيزنس 4,000، طب 5,500 شاملة التأمين.)(اللغة والق بول الإنجليزي."

    cleaned = AnswerGenerator._clean_pdf_cost_text(raw)

    assert "شاملة التأمين. اللغة والقبول الإنجليزي." in cleaned
    assert "الق بول" not in cleaned
    assert ".)(" not in cleaned


def test_georgia_pdf_reversed_private_header_keeps_kutaisi_and_ug_in_their_categories():
    chunks = [
        {
            "chunk_id": "guide.pdf_p36_c1",
            "text": (
                "الجامعات والمصاريف (2026/2027)، بالدولار سنويًا\n"
                "حكومي: جامعة كوتايسي الدولية إدارة5,500 (يورو2025 / 2026.)\n"
                ":خاص\n"
                "(جامعة جورجياUG): بيزنس4,000، علوم حاسب وذكاء اصطناعي4,000، "
                "هندسة وصيدلة4,500، أمن سيبراني5,000، أسنان6,000، طب6,500."
            ),
            "metadata": {"source": "guide.pdf", "page": 36, "country": "georgia"},
        }
    ]

    class Retriever:
        def search(self, query, limit, retrieval_limit, **kwargs):
            return chunks

    class StubLLM:
        def generate(self, prompt):
            return "غير محدد."

    generator = AnswerGenerator(Retriever(), PromptBuilder(), StubLLM())
    ar_answer = generator.generate("تكاليف الدراسة في جورجيا؟", source="guide.pdf")["answer"]
    en_answer = generator.generate("What are the study costs in Georgia?", source="guide.pdf")["answer"]

    ar_public = ar_answer.split("الجامعات الحكومية:", 1)[1].split("الجامعات الخاصة:", 1)[0]
    ar_private = ar_answer.split("الجامعات الخاصة:", 1)[1]
    en_public = en_answer.split("Public universities:", 1)[1].split("Private universities:", 1)[0]
    en_private = en_answer.split("Private universities:", 1)[1]

    assert "كوتايسي" in ar_public
    assert "5,500" in ar_public and "يورو" in ar_public
    assert "كوتايسي" not in ar_private
    assert "جامعة جورجيا (UG، خاصة)" in ar_private
    assert "6,500" in ar_private
    assert "Kutaisi International University" in en_public
    assert "5,500 EUR" in en_public
    assert "Kutaisi" not in en_private
    assert "University of Georgia (UG, private, USD per year)" in en_private
    assert "Medicine 6,500 USD" in en_private
