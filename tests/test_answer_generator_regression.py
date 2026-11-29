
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
                "وفي ميونخ بتوصل 720."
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
    assert "720 EUR" in answer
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
