from unittest.mock import Mock

import pytest

from src.api import main as api


@pytest.fixture
def generator():
    return api.rag_app.answer_generator


@pytest.mark.parametrize(
    ("question", "history", "expected_country", "expected_level"),
    [
        (
            "وماذا عن متطلبات اللغة؟",
            ["ما شروط القبول في ألمانيا؟"],
            "ألمانيا",
            None,
        ),
        (
            "طب واللغة المطلوبة؟",
            ["عايزة أدرس بكالوريوس في ألمانيا."],
            "ألمانيا",
            "بكالوريوس",
        ),
        (
            "What about language requirements?",
            ["What are the admission requirements in Germany?"],
            "Germany",
            None,
        ),
        (
            "And accommodation?",
            ["How much does studying in Hungary cost?"],
            "Hungary",
            None,
        ),
        (
            "And after graduation?",
            ["Can I work while studying in Poland?"],
            "Poland",
            None,
        ),
    ],
)
def test_follow_up_retains_country_and_relevant_level(
    generator,
    question,
    history,
    expected_country,
    expected_level,
):
    resolved, clarification = api._contextualize_question(
        question,
        history,
        generator,
    )

    assert clarification is None
    assert resolved.startswith(question + "\n")
    assert expected_country in resolved
    if expected_level:
        assert expected_level in resolved


def test_explicit_country_change_does_not_retain_previous_country(generator):
    question = "What documents are needed in Spain?"

    resolved, clarification = api._contextualize_question(
        question,
        ["I want to study a Bachelor's degree in Germany."],
        generator,
    )

    assert clarification is None
    assert resolved == question
    assert "Germany" not in resolved
    assert "Bachelor" not in resolved


def test_comparison_follow_up_keeps_both_countries_and_prior_topic(generator):
    question = "Compare it with Poland."

    resolved, clarification = api._contextualize_question(
        question,
        ["How much does living cost in Hungary?"],
        generator,
    )

    assert clarification is None
    assert resolved.startswith(question + "\n")
    countries = generator._detect_countries(resolved)
    assert countries == ["المجر", "بولندا"]
    assert "living costs" in resolved


@pytest.mark.parametrize(
    ("question", "history", "expected_country"),
    [
        ("طب شروط العمل؟", ["عايز أدرس في ألمانيا"], "ألمانيا"),
        (
            "Can I work while studying?",
            ["Study costs in Germany"],
            "Germany",
        ),
    ],
)
def test_work_topic_change_keeps_country_without_inheriting_old_topic(
    generator,
    question,
    history,
    expected_country,
):
    resolved, clarification = api._contextualize_question(
        question,
        history,
        generator,
    )

    assert clarification is None
    assert expected_country in resolved
    assert generator._classify_question(question) == "work"
    assert "Comparison topic:" not in resolved
    assert "Follow-up topic:" not in resolved
    assert "موضوع المقارنة:" not in resolved
    assert "موضوع المتابعة:" not in resolved


@pytest.mark.parametrize(
    ("question", "history", "current_country", "prior_country", "follow_up_label"),
    [
        (
            "طب لو إسبانيا؟",
            ["تكاليف الدراسة في ألمانيا"],
            "إسبانيا",
            "ألمانيا",
            "موضوع المتابعة: تكاليف الدراسة.",
        ),
        (
            "What about Spain?",
            ["Study costs in Germany"],
            "Spain",
            "Germany",
            "Follow-up topic: study costs.",
        ),
    ],
)
def test_cost_follow_up_to_explicit_country_is_not_labeled_comparison(
    generator,
    question,
    history,
    current_country,
    prior_country,
    follow_up_label,
):
    resolved, clarification = api._contextualize_question(question, history, generator)

    assert clarification is None
    assert current_country in resolved
    assert prior_country not in resolved
    assert follow_up_label in resolved
    assert "موضوع المقارنة:" not in resolved
    assert "Comparison topic:" not in resolved


def test_country_comparison_keeps_both_countries_and_explicit_comparison_topic(
    generator,
):
    resolved, clarification = api._contextualize_question(
        "قارنها بإسبانيا",
        ["متطلبات الدراسة في ألمانيا"],
        generator,
    )

    assert clarification is None
    assert "سياق الدولة المقصودة: ألمانيا، إسبانيا." in resolved
    assert "موضوع المقارنة: متطلبات الدراسة." in resolved
    assert "موضوع المتابعة:" not in resolved


def test_independent_hungary_question_does_not_inherit_germany(generator):
    question = "New question: How much does studying in Hungary cost?"

    resolved, clarification = api._contextualize_question(
        question,
        ["Study costs in Germany"],
        generator,
    )

    assert clarification is None
    assert resolved == question
    assert "Germany" not in resolved


def test_ambiguous_follow_up_requests_country_clarification(generator):
    resolved, clarification = api._contextualize_question(
        "What about language requirements?",
        ["Compare study costs in Germany and Spain."],
        generator,
    )

    assert resolved == "What about language requirements?"
    assert clarification == "Which country should I use for this follow-up?"


def test_follow_up_without_a_confident_topic_requests_clarification(generator):
    resolved, clarification = api._contextualize_question(
        "What about it?",
        ["What are the admission requirements in Germany?"],
        generator,
    )

    assert resolved == "What about it?"
    assert clarification == "What would you like to know about this country?"


def test_new_independent_question_does_not_inherit_previous_context(generator):
    question = "New question: how does studying in Italy work?"

    resolved, clarification = api._contextualize_question(
        question,
        ["What are the admission requirements in Germany?"],
        generator,
    )

    assert resolved == question
    assert clarification is None


@pytest.mark.parametrize("history", [None, []])
def test_empty_or_missing_history_preserves_original_question(generator, history):
    question = "What about language requirements?"

    resolved, clarification = api._contextualize_question(
        question,
        history,
        generator,
    )

    assert resolved == question
    assert clarification is None


@pytest.mark.parametrize(
    "question",
    [
        "What is the Egyptian high-school admission route for studying in Germany?",
        "How does Egyptian secondary-school admission work in Spain?",
        "What secondary-school admission conditions does the guide list for Italy?",
        "Does Hungary set a national minimum high-school score for admission?",
        "How does the guide say Egyptian secondary certificates are recognized for Poland?",
        "What admission routes can Turkish universities use for Egyptian applicants?",
        "What does the guide say about Egyptian secondary-school admission in Georgia?",
    ],
)
def test_direct_english_admission_question_reaches_rag_without_clarification(
    generator,
    monkeypatch,
    question,
):
    calls = []

    def ask(query, source=None):
        calls.append(query)
        return {
            "answer": "Grounded answer",
            "sources": [],
            "retrieved_chunks": [],
            "budget_estimates": None,
            "tuition_estimate": None,
        }

    monkeypatch.setattr(api.rag_app, "ask", ask)
    resolved, clarification = api._contextualize_question(
        question,
        None,
        generator,
    )
    result = api._ask_question_result(api.QuestionRequest(question=question))

    assert clarification is None
    assert resolved == question
    assert result["answer"] == "Grounded answer"
    assert calls == [question]
    assert generator._classify_question(question) == "admission"


@pytest.mark.parametrize(
    "question",
    [
        "قارن قواعد عمل الطلاب في ألمانيا وإسبانيا.",
        "قارن ساعات العمل المسموح بها للطلاب في إيطاليا والمجر.",
        "قارن الحاجة إلى تصريح عمل للطلاب في بولندا وتركيا.",
    ],
)
def test_arabic_work_comparison_is_classified_and_reaches_rag(
    generator,
    monkeypatch,
    question,
):
    calls = []

    def ask(query, source=None):
        calls.append((query, source))
        return {
            "answer": "Grounded answer",
            "sources": [],
            "retrieved_chunks": [],
        }

    monkeypatch.setattr(api.rag_app, "ask", ask)
    result = api._ask_question_result(api.QuestionRequest(question=question))

    assert result["answer"] == "Grounded answer"
    assert calls == [(question, None)]
    assert generator._classify_question(question) == "work"


@pytest.mark.parametrize(
    ("question", "history", "country_label"),
    [
        (
            "What about the monthly student budget?",
            ["I want to study in Poland."],
            "Study country context: Poland.",
        ),
        (
            "وماذا عن ميزانية الطالب الشهرية؟",
            ["أريد الدراسة في بولندا."],
            "سياق الدولة المقصودة: بولندا.",
        ),
    ],
)
def test_poland_monthly_budget_follow_up_retains_country(
    generator,
    question,
    history,
    country_label,
):
    resolved, clarification = api._contextualize_question(
        question,
        history,
        generator,
    )

    assert clarification is None
    assert country_label in resolved
    assert generator._classify_question(question) == "monthly_living"


def test_context_is_bounded_to_recent_messages_and_characters(generator):
    history = [
        "Germany should not be retained from this old message.",
        "An unrelated message " + ("x" * 700),
        "Another unrelated message",
        "A fourth unrelated message",
        "A fifth unrelated message",
    ]

    assert len(api._conversation_context_messages(history)) == 4
    resolved, clarification = api._contextualize_question(
        "What about language requirements?",
        history,
        generator,
    )

    assert resolved == "What about language requirements?"
    assert clarification == "Which country should I use for this follow-up?"


def test_latest_explicit_country_and_level_override_older_context(generator):
    question = "What documents are required for a Master's in Spain?"

    resolved, clarification = api._contextualize_question(
        question,
        ["I want to study a Bachelor's degree in Germany."],
        generator,
    )

    assert clarification is None
    assert resolved == question
    assert "Germany" not in resolved
    assert "Bachelor" not in resolved


def test_ask_endpoint_accepts_context_and_keeps_response_shape(monkeypatch):
    captured = {}

    def ask(query, source=None):
        captured["query"] = query
        captured["source"] = source
        return {
            "answer": "Grounded answer",
            "sources": [],
            "retrieved_chunks": [],
        }

    monkeypatch.setattr(api.rag_app, "ask", ask)
    response = api._ask_question_result(
        api.QuestionRequest(
            question="What about language requirements?",
            source="guide.pdf",
            conversation_context=[
                "What are the admission requirements in Germany?"
            ],
        )
    )

    assert response["answer"] == "Grounded answer"
    assert set(response) == {
        "answer",
        "sources",
        "retrieved_chunks",
        "budget_estimates",
        "tuition_estimate",
    }
    assert captured["source"] == "guide.pdf"
    assert captured["query"].startswith("What about language requirements?\n")
    assert "Germany" in captured["query"]


def test_context_request_forwards_source_and_progress_callback(monkeypatch):
    captured = {}

    def ask(query, source=None, progress_callback=None):
        captured["query"] = query
        captured["source"] = source
        progress_callback("generation")
        return {"answer": "Grounded answer"}

    monkeypatch.setattr(api.rag_app, "ask", ask)
    callback = Mock()
    request = api.QuestionRequest(
        question="And after graduation?",
        source="guide.pdf",
        conversation_context=["Can I work while studying in Poland?"],
    )

    result = api._ask_question_result(request, progress_callback=callback)

    assert result["answer"] == "Grounded answer"
    assert captured["source"] == "guide.pdf"
    assert "Poland" in captured["query"]
    callback.assert_called_once_with("generation")


def test_legacy_api_request_without_context_uses_original_query(monkeypatch):
    captured = []
    monkeypatch.setattr(
        api.rag_app,
        "ask",
        lambda query: captured.append(query) or {"answer": "Legacy answer"},
    )

    response = api._ask_question_result(
        api.QuestionRequest(question="What about language requirements?")
    )

    assert response["answer"] == "Legacy answer"
    assert captured == ["What about language requirements?"]


def test_clarification_endpoint_uses_unambiguous_context(generator):
    resolved = api.clarify_question(
        api.ClarificationRequest(
            question="What about language requirements?",
            conversation_context=[
                "What are the admission requirements in Germany?"
            ],
        )
    )

    assert resolved["needs_clarification"] is False


def test_clarification_endpoint_requests_country_for_work_without_context(generator):
    resolved = api.clarify_question(
        api.ClarificationRequest(question="Can I work while studying?")
    )

    assert resolved["needs_clarification"] is True


def test_clarification_endpoint_does_not_inherit_ambiguous_or_new_question_context(
    generator,
):
    ambiguous = api.clarify_question(
        api.ClarificationRequest(
            question="What about language requirements?",
            conversation_context=[
                "Compare study costs in Germany and Spain."
            ],
        )
    )
    independent = api.clarify_question(
        api.ClarificationRequest(
            question="New question: what documents do I need?",
            conversation_context=[
                "What are the admission requirements in Germany?"
            ],
        )
    )

    assert ambiguous["needs_clarification"] is True
    assert independent["needs_clarification"] is True


def test_ambiguous_context_returns_clarification_without_retrieval(monkeypatch):
    def unexpected_ask(*_args, **_kwargs):
        pytest.fail("RAG must not run for an ambiguous follow-up")

    monkeypatch.setattr(
        api.rag_app,
        "ask",
        unexpected_ask,
    )
    response = api._ask_question_result(
        api.QuestionRequest(
            question="What about language requirements?",
            conversation_context=[
                "Compare study costs in Germany and Spain."
            ],
        )
    )

    assert response["answer"] == "Which country should I use for this follow-up?"
    assert response["sources"] == []
    assert response["retrieved_chunks"] == []


@pytest.mark.parametrize(
    ("question", "history", "expected_topic", "expected_country"),
    [
        (
            "And what papers should I prepare?",
            ["I am applying to study in Spain."],
            "documents",
            "Spain",
        ),
        (
            "طيب أجهز ورق إيه للقنصلية؟",
            ["أنا بفكر أدرس في إسبانيا."],
            "documents",
            "إسبانيا",
        ),
        (
            "And how do I apply for residence after I arrive?",
            ["I am planning to study in Turkey."],
            # Not "visa": residence after arrival is a separate procedure, as
            # test_post_arrival_residence_query_retrieves_residence_section_only
            # requires for this same question.
            "residence_permit",
            "Turkey",
        ),
        (
            "طيب الإقامة بطلعها بعد ما أوصل إزاي؟",
            ["أنا بفكر أدرس في تركيا."],
            "residence_permit",
            "تركيا",
        ),
    ],
)
def test_papers_and_post_arrival_residence_follow_ups_do_not_trigger_clarification(
    generator,
    question,
    history,
    expected_topic,
    expected_country,
):
    resolved, clarification = api._contextualize_question(
        question,
        history,
        generator,
    )

    assert clarification is None
    assert expected_country in resolved
    assert generator._classify_question(question) == expected_topic


def test_post_graduation_residence_remains_classified_as_work(generator):
    assert generator._classify_question("والإقامة بعد التخرج في تركيا؟") == "work"
