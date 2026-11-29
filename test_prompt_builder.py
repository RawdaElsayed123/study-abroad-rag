from src.generation.prompt_builder import PromptBuilder


import pytest


def test_prompt_builder_includes_question_and_source_context():
    prompt = PromptBuilder().build(
        query="What is Hybrid Search?",
        retrieved_chunks=[
            {
                "chunk_id": "chunk_001",
                "text": "Hybrid Search combines BM25 and Dense Retrieval.",
                "metadata": {
                    "source": "rag_guide.pdf",
                    "page": 5
                },
            }
        ],
    )

    assert "Document: rag_guide.pdf" in prompt
    assert "Page: 5" in prompt
    assert "Hybrid Search combines BM25 and Dense Retrieval." in prompt
    assert "USER QUESTION:\nWhat is Hybrid Search?" in prompt


def test_broad_cost_prompt_preserves_cost_categories_and_examples():
    prompt = PromptBuilder().build(
        query="How much does studying in Germany cost?",
        retrieved_chunks=[
            {
                "text": (
                    "Public universities: most states do not charge tuition; "
                    "semester contribution is about €100–€450 per semester."
                ),
                "metadata": {"source": "guide.pdf", "page": 24},
            },
            {
                "text": (
                    "Exceptions: Baden-Württemberg charges €1,500 per "
                    "semester for non-EU students; some Bavarian universities "
                    "charge €500–€3,000 per semester."
                ),
                "metadata": {"source": "guide.pdf", "page": 24},
            },
            {
                "text": (
                    "Private universities cost approximately €9,000–€14,000 "
                    "per year. A private Business program in Munich costs "
                    "€6,960 per semester."
                ),
                "metadata": {"source": "guide.pdf", "page": 24},
            },
        ],
    )

    assert "Never present a category-specific amount as a country's general study cost." in prompt
    assert "For broad cost questions, summarize all relevant categories" in prompt
    assert "do not stop after saying no total is provided" in prompt
    assert "Do not add a threshold such as \"at least\" or \"up to\"" in prompt
    assert "Do not merge separate categories, exceptions, or individual examples" in prompt
    assert "Public universities" in prompt
    assert "Private universities" in prompt
    assert "€9,000–€14,000 per year" in prompt
    assert "€6,960 per semester" in prompt
    assert "Document: guide.pdf\nPage: 24" in prompt


def test_prompt_requires_question_relevant_evidence():
    prompt = PromptBuilder().build(
        query="What health insurance coverage is required?",
        retrieved_chunks=[
            {
                "text": "Health insurance requires €30,000 coverage.",
                "metadata": {"source": "guide.pdf", "page": 24},
            }
        ],
    )

    assert "Use only excerpts relevant to the question" in prompt
    assert "a shared country or document" in prompt
    assert "When relevant evidence is present, state it directly" in prompt


def test_prompt_does_not_invent_health_insurance_coverage_period():
    prompt = PromptBuilder().build(
        query="What health insurance coverage is required?",
        retrieved_chunks=[
            {
                "text": (
                    "Health insurance must provide €30,000 coverage."
                ),
                "metadata": {"source": "guide.pdf", "page": 25},
            }
        ],
    )

    assert "Do not add a duration such as \"per year\"" in prompt
    assert "preserve terms such as \"coverage\" without inventing a time period" in prompt
    assert "€30,000 coverage" in prompt


def test_prompt_builder_sets_response_language_before_user_question():
    english_prompt = PromptBuilder().build(
        query="What are the requirements?",
        retrieved_chunks=[{"text": "متطلبات الدراسة", "metadata": {"source": "guide.pdf", "page": 24}}],
    )
    arabic_prompt = PromptBuilder().build(
        query="ما هي متطلبات الدراسة؟",
        retrieved_chunks=[{"text": "متطلبات الدراسة", "metadata": {"source": "guide.pdf", "page": 24}}],
    )

    assert "Response language: English only." in english_prompt
    assert "Response language: Arabic only." in arabic_prompt


@pytest.mark.parametrize(
    ("query", "chunks", "message"),
    [
        ("", [{"text": "context", "metadata": {}}], "Query cannot be empty"),
        ("What is RAG?", [], "Retrieved chunks cannot be empty"),
    ],
)
def test_prompt_builder_rejects_missing_query_or_context(
    query,
    chunks,
    message,
):
    with pytest.raises(ValueError, match=message):
        PromptBuilder().build(query=query, retrieved_chunks=chunks)