import pytest

from src.generation.answer_generator import AnswerGenerator


class MultiIntentRetriever:
    def __init__(self):
        self.calls = []

    def search(self, query, limit, retrieval_limit, source=None, progress_callback=None):
        self.calls.append(
            {
                "query": query,
                "source": source,
                "limit": limit,
                "retrieval_limit": retrieval_limit,
            }
        )
        if "scholarship" in query.casefold():
            return []

        countries = [
            country
            for country in ("Germany", "Spain", "Hungary", "Poland")
            if country.casefold() in query.casefold()
        ]
        chunks = []
        for country in countries:
            facts = (
                f"{country} tuition fees: €100 per semester.\n"
                f"{country} living costs: €800 monthly.\n"
                f"{country} students may work 140 days per year.\n"
                f"{country} required documents include a passport.\n"
                f"{country} visa requirements include a student visa.\n"
                f"{country} health insurance coverage is required.\n"
                f"{country} admission requirements include a secondary certificate."
            )
            chunks.append(
                {
                    "chunk_id": f"{country.casefold()}-guide",
                    "text": facts,
                    "metadata": {
                        "source": source or "guide.pdf",
                        "page": 24,
                        "country": country,
                    },
                }
            )
        return chunks


class MultiIntentPromptBuilder:
    def build(self, query, retrieved_chunks):
        evidence = "\n".join(chunk["text"] for chunk in retrieved_chunks)
        return f"Question: {query}\nEvidence:\n{evidence}"


class GroundedFakeLLM:
    def generate(self, prompt):
        return "Grounded evidence answer."


@pytest.fixture
def generator():
    return AnswerGenerator(
        retriever=MultiIntentRetriever(),
        prompt_builder=MultiIntentPromptBuilder(),
        llm=GroundedFakeLLM(),
    )


def _intent_topics(generator, query):
    return [topic for topic, _ in generator._multi_intent_parts(query)]


def test_arabic_three_intents_are_retrieved_as_separate_topics(generator):
    query = (
        "عايزة أعرف تكاليف الدراسة في ألمانيا، وهل أقدر أشتغل جنب الدراسة، "
        "وإيه الأوراق المطلوبة؟"
    )

    assert set(_intent_topics(generator, query)) == {
        "study_cost",
        "work",
        "documents",
    }

    result = generator.generate(query, source="guide.pdf")

    assert len(generator.retriever.calls) == 3
    assert all("ألمانيا" in call["query"] for call in generator.retriever.calls)
    assert all(call["source"] == "guide.pdf" for call in generator.retriever.calls)
    assert "تكاليف الدراسة:" in result["answer"]
    assert "العمل:" in result["answer"]
    assert "الأوراق المطلوبة:" in result["answer"]


def test_english_multi_intent_question_detects_all_requested_topics(generator):
    query = (
        "What are the tuition fees in Spain, living costs, visa requirements, "
        "and student work rules?"
    )

    assert set(_intent_topics(generator, query)) == {
        "study_cost",
        "monthly_living",
        "visa",
        "work",
    }

    generator.generate(query)

    assert len(generator.retriever.calls) == 4
    assert all("Spain" in call["query"] for call in generator.retriever.calls)


def test_cost_only_question_retrieves_tuition_and_living_costs_separately(generator):
    query = "What are the tuition fees and living costs in Hungary?"

    assert set(_intent_topics(generator, query)) == {
        "study_cost",
        "monthly_living",
    }

    generator.generate(query)

    queries = [call["query"].casefold() for call in generator.retriever.calls]
    assert len(queries) == 2
    assert any("tuition fees" in item for item in queries)
    assert any("monthly living costs" in item for item in queries)
    assert all("Hungary" in call["query"] for call in generator.retriever.calls)


def test_two_country_comparison_preserves_both_countries_for_each_topic(generator):
    query = (
        "Compare Germany and Spain by study costs and work requirements."
    )

    assert set(_intent_topics(generator, query)) == {"study_cost", "work"}

    generator.generate(query)

    # Evidence is retrieved for one country at a time (see
    # test_single_topic_comparison_retrieves_each_country_separately), so both
    # topics must reach both countries without ever sharing a search.
    queries = [call["query"] for call in generator.retriever.calls]
    assert len(queries) == 4
    assert all(("Germany" in query) != ("Spain" in query) for query in queries)
    for country in ("Germany", "Spain"):
        assert any("study costs" in q and country in q for q in queries)
        assert any("work" in q and country in q for q in queries)


def test_single_country_multi_intent_does_not_retrieve_other_country_evidence(generator):
    result = generator.generate(
        "Study costs and work requirements in Germany."
    )

    assert len(generator.retriever.calls) == 2
    assert all(
        "Germany" in call["query"] and "Spain" not in call["query"]
        for call in generator.retriever.calls
    )
    assert all(
        chunk["metadata"]["country"] == "Germany"
        for chunk in result["retrieved_chunks"]
    )


def test_unsupported_part_is_reported_without_invented_evidence(generator):
    result = generator.generate(
        "Tuition fees and scholarship opportunities in Spain."
    )

    assert "Study costs:" in result["answer"]
    assert "Requested information:" in result["answer"]
    assert "No relevant information was found" in result["answer"]


def test_single_intent_keeps_the_existing_single_retrieval_path(generator):
    query = "What are the language requirements in Germany?"

    assert generator._multi_intent_parts(query) == []
    generator.generate(query)

    assert len(generator.retriever.calls) == 1
    assert generator.retriever.calls[0]["query"] == query


def test_follow_up_context_country_is_used_for_each_intent(generator):
    query = (
        "What about study costs and work?\n"
        "Study country context: Germany."
    )

    assert set(_intent_topics(generator, query)) == {"study_cost", "work"}

    generator.generate(query)

    assert len(generator.retriever.calls) == 2
    assert all("Germany" in call["query"] for call in generator.retriever.calls)


def test_arabic_cost_living_and_insurance_question_detects_each_intent(generator):
    query = "محتاج أعرف مصاريف المعيشة والدراسة والتأمين في المجر."

    assert set(_intent_topics(generator, query)) == {
        "monthly_living",
        "study_cost",
        "health_insurance",
    }

    generator.generate(query)

    assert len(generator.retriever.calls) == 3
    assert all("المجر" in call["query"] for call in generator.retriever.calls)


def test_arabic_bachelors_work_and_admission_question_keeps_all_intents(generator):
    query = (
        "هل أقدر أدرس بكالوريوس في بولندا وأشتغل أثناء الدراسة؟ "
        "وإيه شروط القبول؟"
    )

    assert set(_intent_topics(generator, query)) == {
        "study_requirements",
        "work",
        "admission",
    }

    generator.generate(query)

    assert len(generator.retriever.calls) == 3
    assert all("بولندا" in call["query"] for call in generator.retriever.calls)


def test_comparison_with_trailing_period_does_not_emit_punctuation_only_intent(generator):
    query = "Compare student work rules in Spain and Italy."

    parts = generator._multi_intent_parts(query)

    assert parts == []


def test_leading_conditional_clause_stays_single_intent(generator):
    assert (
        generator._multi_intent_parts(
            "لو أنا ثانوية عامة مصرية، أقدر أدرس في ألمانيا ازاي؟"
        )
        == []
    )
    assert set(
        _intent_topics(
            generator,
            "لو أنا ثانوية عامة مصرية، إيه شروط القبول وإيه تكاليف المعيشة في ألمانيا؟",
        )
    ) == {"admission", "monthly_living"}
