import pytest

from src.api import main as api
from src.generation.answer_generator import AnswerGenerator
from src.student_profile import (
    student_profile_for_question,
    update_student_profile,
)


class ProfileRetriever:
    def __init__(self):
        self.calls = []

    def search(self, query, limit, retrieval_limit, source=None, progress_callback=None):
        self.calls.append(query)
        return [
            {
                "chunk_id": f"profile-{len(self.calls)}",
                "text": (
                    "Germany tuition is supported by this guide excerpt. "
                    "Monthly living costs are also described in the guide."
                ),
                "metadata": {
                    "source": source or "guide.pdf",
                    "page": 12,
                    "country": "ألمانيا",
                },
            }
        ]


class ProfilePromptBuilder:
    def build(self, query, retrieved_chunks):
        return f"Question: {query}\nEvidence: {retrieved_chunks[0]['text']}"


class ProfileLLM:
    def generate(self, prompt):
        return "Grounded evidence answer."


@pytest.fixture
def answer_generator():
    return AnswerGenerator(
        retriever=ProfileRetriever(),
        prompt_builder=ProfilePromptBuilder(),
        llm=ProfileLLM(),
    )


def test_extracts_only_explicit_student_profile_values():
    profile = update_student_profile(
        "I want to study a Bachelor's degree in Germany, "
        "my major is Computer Science, my score is 92%, "
        "budget is 12,000 EUR, IELTS 7.0, "
        "targeting academic year 2027/2028."
    )

    assert profile == {
        "target_country": "Germany",
        "study_level": "Bachelor's",
        "major": "computer science",
        "academic_score": "92%",
        "budget": "12,000",
        "currency": "EUR",
        "language_certificate": "IELTS 7.0",
        "study_year": "2027/2028",
    }


def test_extracts_egyptian_arabic_profile_without_inference():
    profile = update_student_profile(
        "عايزة أدرس بكالوريوس في ألمانيا، تخصصي طب، "
        "مجموعي ٩٢٪، ميزانيتي ١٢٠٠٠ يورو، ومستوى الإنجليزي B2، "
        "وسنة الدراسة 2027."
    )

    assert profile == {
        "target_country": "Germany",
        "study_level": "Bachelor's",
        "major": "طب",
        "academic_score": "٩٢٪",
        "budget": "١٢٠٠٠",
        "currency": "EUR",
        "language_level": "B2",
        "study_year": "2027",
    }


def test_extracts_modern_standard_arabic_profile():
    profile = update_student_profile(
        "أدرس الماجستير في إيطاليا، تخصصي الهندسة، درجتي 85%، "
        "ميزانيتي 9,000 يورو، ومستوى اللغة B2 للعام الدراسي 2028."
    )

    assert profile == {
        "target_country": "Italy",
        "study_level": "Master's",
        "major": "الهندسه",
        "academic_score": "85%",
        "budget": "9,000",
        "currency": "EUR",
        "language_level": "B2",
        "study_year": "2028",
    }


def test_corrected_country_and_budget_replace_previous_values():
    profile = update_student_profile(
        "Actually, Spain instead of Germany; my new budget is 15,000 USD.",
        {
            "target_country": "Germany",
            "budget": "12000",
            "currency": "EUR",
        },
    )

    assert profile["target_country"] == "Spain"
    assert profile["budget"] == "15,000"
    assert profile["currency"] == "USD"


def test_explicit_currency_correction_preserves_the_amount():
    profile = update_student_profile(
        "My budget currency should be GBP.",
        {"budget": "15,000", "currency": "USD"},
    )

    assert profile == {"budget": "15,000", "currency": "GBP"}


def test_uncertain_or_unmentioned_profile_fields_are_not_invented():
    profile = update_student_profile(
        "I may study in Germany and got a 90% offer for 2027."
    )

    assert profile == {"target_country": "Germany"}
    assert update_student_profile("I'm considering studying abroad.") == {}


def test_comparison_does_not_choose_a_single_profile_country():
    assert update_student_profile("Compare Germany and Spain for tuition.") == {}


def test_profiles_are_isolated_when_updated_independently():
    germany_profile = update_student_profile("I want to study in Germany.")
    hungary_profile = update_student_profile(
        "My budget is 8,000 EUR.",
        update_student_profile("I want to study in Hungary."),
    )

    assert germany_profile == {"target_country": "Germany"}
    assert hungary_profile == {
        "target_country": "Hungary",
        "budget": "8,000",
        "currency": "EUR",
    }


def test_new_independent_question_resets_old_profile_and_uses_current_facts():
    profile = student_profile_for_question(
        "New question: What are admission requirements for a Master's in Spain?",
        {
            "target_country": "Germany",
            "study_level": "Bachelor's",
            "major": "Computer Science",
            "academic_score": "92%",
        },
    )

    assert profile == {
        "target_country": "Spain",
        "study_level": "Master's",
    }


def test_current_explicit_information_takes_priority_over_clarification():
    profile = student_profile_for_question(
        "What are the requirements for a Master's in Spain?",
        {"target_country": "Germany", "study_level": "Bachelor's"},
        {"target_country": "Italy", "study_level": "Bachelor's"},
    )

    assert profile["target_country"] == "Spain"
    assert profile["study_level"] == "Master's"


def test_profile_summary_does_not_override_question_language_or_intent(
    answer_generator,
):
    query = (
        "طب شروط العمل؟\n"
        "Student profile context (provided by the user; not guide evidence): "
        "target country: Germany; budget: 12,000; budget currency: EUR."
    )

    assert answer_generator._query_language(query) == "ar"
    assert answer_generator._classify_question(query) == "work"


def test_api_and_answer_generator_use_profile_for_multi_intent_follow_up(
    monkeypatch,
    answer_generator,
):
    profile = update_student_profile(
        "I want to study a Bachelor's degree in Germany, "
        "major in Computer Science, score 92%, budget 12,000 EUR."
    )
    monkeypatch.setattr(api.rag_app, "answer_generator", answer_generator)
    monkeypatch.setattr(
        api.rag_app,
        "ask",
        lambda query, source=None, progress_callback=None: answer_generator.generate(
            query,
            source=source,
            progress_callback=progress_callback,
        ),
    )

    result = api._ask_question_result(
        api.QuestionRequest(
            question="What about tuition and living costs?",
            source="guide.pdf",
            conversation_context=["I want to study in Germany."],
            student_profile=profile,
        )
    )

    assert all(
        "Germany" in query
        and "major: computer science" in query
        and "academic score: 92%" in query
        and "budget: 12,000" in query
        for query in answer_generator.retriever.calls
    )
    assert len(answer_generator.retriever.calls) == 2
    assert "Study costs:" in result["answer"]
    assert "Living costs:" in result["answer"]


def test_current_explicit_country_overrides_profile_country(
    monkeypatch,
    answer_generator,
):
    captured = {}

    def ask(query, source=None):
        captured["query"] = query
        return {"answer": "Grounded answer."}

    monkeypatch.setattr(api.rag_app, "answer_generator", answer_generator)
    monkeypatch.setattr(api.rag_app, "ask", ask)

    api._ask_question_result(
        api.QuestionRequest(
            question="What are the tuition costs in Spain?",
            student_profile={"target_country": "Germany"},
        )
    )

    assert "Spain" in captured["query"]
    assert "Germany" not in captured["query"]


def test_profile_country_satisfies_existing_country_clarification(
    answer_generator,
    monkeypatch,
):
    monkeypatch.setattr(api.rag_app, "answer_generator", answer_generator)

    result = api.clarify_question(
        api.ClarificationRequest(
            question="How much is tuition?",
            student_profile={"target_country": "Germany"},
        )
    )

    assert result["needs_clarification"] is False


def test_old_api_request_without_profile_remains_supported(monkeypatch):
    captured = []
    monkeypatch.setattr(
        api.rag_app,
        "ask",
        lambda query: captured.append(query) or {"answer": "Legacy answer"},
    )

    result = api._ask_question_result(
        api.QuestionRequest(question="What are the language requirements?")
    )

    assert result["answer"] == "Legacy answer"
    assert captured == ["What are the language requirements?"]
