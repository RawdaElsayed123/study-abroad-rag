import json
from pathlib import Path

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest
import ui
from src.student_profile import student_profile_for_question

UI_PATH = Path(__file__).resolve().parents[1] / "ui.py"


class FakeResponse:
    def __init__(self, payload, status_code=200, events=None):
        self.payload = payload
        self.status_code = status_code
        self.events = events or []

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def json(self):
        return self.payload

    def iter_lines(self, decode_unicode=False):
        for event in self.events:
            line = f"data: {json.dumps(event, ensure_ascii=False)}"
            yield line if decode_unicode else line.encode("utf-8")


def _indexed_documents():
    return [{"source": "guide.pdf", "chunks": 66, "pages": list(range(1, 41))}]


def _configure_api(monkeypatch, documents=None, source_filtering=True):
    st.cache_data.clear()
    documents = _indexed_documents() if documents is None else documents

    def get(url, **kwargs):
        if url.endswith("/health"):
            return FakeResponse({"status": "healthy", "initialized": True,
                                 "documents_count": 72,
                                 "source_filtering": source_filtering})
        if url.endswith("/documents"):
            return FakeResponse({"documents": documents, "chunks_loaded": 72})
        raise AssertionError(f"Unexpected GET {url}")

    def post(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": False,
                                 "needs_currency": False})
        raise AssertionError(f"Unexpected POST {url}")

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)


def _answer_event(answer="A country-aware answer."):
    return FakeResponse({}, events=[{"type": "result", "data": {
        "answer": answer,
        "sources": [{"source": "guide.pdf", "page": 3}],
        "retrieved_chunks": [{"chunk_id": "private-chunk-id",
                              "text": "Private source excerpt",
                              "score": 0.91,
                              "metadata": {"source": "guide.pdf", "page": 3}},
                             ],
    }}])


def test_home_is_bilingual_and_keeps_original_world_map(monkeypatch):
    st.cache_data.clear()
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs:
                        (_ for _ in ()).throw(requests.ConnectionError("offline")))
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.run()
    assert not app.exception
    assert any("Build your next chapter beyond borders." in x.value for x in app.markdown)
    assert any("world-map" in x.value for x in app.markdown)
    assert not app.chat_input


def test_ask_map_marks_all_supported_countries_and_animates_full_route():
    illustration = ui._world_map_illustration(ui.TEXT["en"], "en", "assistant")
    countries = ("Germany", "Spain", "Italy", "Hungary", "Poland", "Turkey", "Georgia")
    assert illustration.count('class="destination-marker"') == 7
    assert 'class="map-destination-key"' in illustration
    destination_key = illustration.split('class="map-destination-key"', 1)[1].split("</div>", 1)[0]
    assert destination_key.count("<span>") == 7
    for country in countries:
        assert f'data-country="{country}"' in illustration
        assert country in illustration
    assert ui.TEXT["en"]["map_label"] in illustration
    arabic_illustration = ui._world_map_illustration(ui.TEXT["ar"], "ar", "assistant")
    assert 'data-country="Georgia"' in arabic_illustration
    assert "جورجيا" in arabic_illustration
    assert 'direction="rtl"' in arabic_illustration
    assert 'id="destination-route"' in illustration
    assert '<animateMotion dur="34s"' in illustration
    assert 'path="M359 158' in illustration and "449 151" in illustration


def test_ask_map_css_keeps_mobile_map_and_respects_reduced_motion(monkeypatch):
    _configure_api(monkeypatch)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    css = "\n".join(item.value for item in app.markdown)
    assert ".assistant-map-stage" in css
    assert ".map-destination-key" in css
    assert "@media (max-width: 560px)" in css
    assert ".assistant-map-stage .journey-plane { display: none; }" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert ".journey-plane { display: none; }" in css


@pytest.mark.parametrize("language, heading, paragraph", [
    ("en", "### About Study Abroad",
     "Study Abroad is a guidance platform for students exploring "
     "international study options."),
    ("ar", "### عن Study Abroad",
     "Study Abroad منصة إرشادية للطلاب الذين يستكشفون خيارات الدراسة الدولية."),
])
def test_home_about_section_has_no_placeholder_text(
        monkeypatch, language, heading, paragraph):
    _configure_api(monkeypatch)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = language
    app.run()
    assert not app.exception
    shown = [x.value for x in [*app.markdown, *app.text, *app.caption]]
    assert heading in shown
    assert paragraph in shown
    visible = "\n".join(shown)
    for temporary in ("[Company Name]", "Replace this paragraph",
                      "Editable placeholder", "before launch",
                      "[اسم الشركة]", "استبدل هذه الفقرة", "نص مؤقت",
                      "قبل الإطلاق"):
        assert temporary not in visible


def test_home_has_destinations_and_only_two_pages(monkeypatch):
    _configure_api(monkeypatch)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.run()
    visible = "\n".join([x.value for x in app.markdown]
                         + [x.value for x in app.text]
                         + [x.value for x in app.caption])
    for country in ("Germany", "Spain", "Italy", "Hungary", "Poland", "Turkey", "Georgia"):
        assert country in visible
    assert list(app.radio[0].options) == ["Home", "Ask Study Abroad"]
    assert "unrelated_document.pdf" not in visible


def test_home_cta_opens_ask_page(monkeypatch):
    _configure_api(monkeypatch)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.run()
    next(x for x in app.button if x.label == "Ask Study Abroad").click().run()
    assert not app.exception
    assert app.session_state["active_section"] == "assistant"
    assert app.chat_input
    assert any("Ask Study Abroad" in x.value for x in app.markdown)


def test_public_chat_shows_answer_but_hides_source_details(monkeypatch):
    _configure_api(monkeypatch)
    submitted = {}

    def post(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": False})
        assert url.endswith("/ask/stream") and kwargs["stream"] is True
        submitted.update(kwargs["json"])
        return _answer_event()

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("What should I know?").run()
    assert not app.exception
    assert submitted == {"question": "What should I know?", "source": "guide.pdf"}
    assert app.session_state.messages[-1]["content"] == "A country-aware answer."
    visible = "\n".join([x.value for x in app.markdown]
                         + [x.value for x in app.text]
                         + [x.value for x in app.caption])
    for private in ("guide.pdf", "Private source excerpt", "private-chunk-id", "0.91", "Page 3"):
        assert private not in visible


def test_conversation_history_persists_and_new_conversation_clears_it(monkeypatch):
    _configure_api(monkeypatch)
    def post(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": False})
        return _answer_event("A new answer.")
    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.session_state["messages"] = [
        {"role": "user", "content": "Earlier question"},
        {"role": "assistant", "content": "Earlier answer"},
    ]
    app.run()
    app.chat_input[0].set_value("What about the next step?").run()
    assert not app.exception
    assert app.session_state.messages[0]["content"] == "Earlier question"
    assert app.session_state.messages[1]["content"] == "Earlier answer"
    assert app.session_state.messages[-1]["content"] == "A new answer."
    next(x for x in app.button if x.label == "Start a new conversation").click().run()
    assert app.session_state.messages == []


def test_follow_up_payload_is_original_question_plus_bounded_user_context():
    messages = []
    for index in range(6):
        messages.extend([
            {"role": "user", "content": f"Earlier question {index}"},
            {"role": "assistant", "content": f"Assistant answer {index}"},
        ])
    messages[-2] = {
        "role": "user",
        "content": "عايزة أدرس بكالوريوس في ألمانيا.",
        "clarification": {
            "country": "Germany",
            "study_level": "Bachelor's",
        },
    }

    payload = ui._ask_request_data(
        "طب إيه الأوراق المطلوبة؟",
        "guide.pdf",
        messages,
        "طب إيه الأوراق المطلوبة؟",
        {
            "target_country": "Germany",
            "study_level": "Bachelor's",
            "major": "Computer Science",
        },
    )

    assert payload["question"] == "طب إيه الأوراق المطلوبة؟"
    assert payload["source"] == "guide.pdf"
    assert len(payload["conversation_context"]) == 4
    assert all("Assistant answer" not in item for item in payload["conversation_context"])
    assert "Germany" in payload["conversation_context"][-1]
    assert "Bachelor's" in payload["conversation_context"][-1]
    assert payload["student_profile"] == {
        "target_country": "Germany",
        "study_level": "Bachelor's",
        "major": "Computer Science",
    }


def test_new_question_or_empty_session_sends_no_conversation_context():
    previous_messages = [
        {"role": "user", "content": "What are the requirements in Germany?"},
        {"role": "assistant", "content": "Earlier answer"},
    ]

    independent = ui._ask_request_data(
        "New question: how does studying in Italy work?",
        "guide.pdf",
        previous_messages,
        "New question: how does studying in Italy work?",
    )
    fresh_session = ui._ask_request_data(
        "What are the requirements?",
        "guide.pdf",
        [],
        "What are the requirements?",
    )

    assert "conversation_context" not in independent
    assert "conversation_context" not in fresh_session


def test_new_question_payload_excludes_previous_student_profile():
    question = (
        "New question: What are admission requirements for a Master's in Spain?"
    )
    profile = student_profile_for_question(
        question,
        {
            "target_country": "Germany",
            "study_level": "Bachelor's",
            "major": "Computer Science",
            "academic_score": "92%",
            "budget": "12,000",
            "currency": "EUR",
        },
    )

    payload = ui._ask_request_data(
        question,
        "guide.pdf",
        [{"role": "user", "content": "I want to study in Germany."}],
        question,
        profile,
    )

    assert "conversation_context" not in payload
    assert payload["student_profile"] == {
        "target_country": "Spain",
        "study_level": "Master's",
    }


def test_language_toggle_switches_direction(monkeypatch):
    _configure_api(monkeypatch)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    assert any("direction: ltr" in x.value for x in app.markdown)
    app.session_state["language"] = "ar"
    app.run()
    assert any("direction: rtl" in x.value for x in app.markdown)


def test_missing_guide_disables_questions(monkeypatch):
    _configure_api(monkeypatch, [{"source": "another.pdf", "chunks": 4, "pages": [1]}])
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs:
                        (_ for _ in ()).throw(AssertionError("unexpected query")))
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    assert not app.exception
    assert not app.chat_input
    assert any("not available right now" in x.value for x in app.error)


def test_chat_waits_for_source_filtering(monkeypatch):
    _configure_api(monkeypatch, source_filtering=False)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    assert not app.exception
    assert not app.chat_input
    assert any("being updated" in x.value for x in app.warning)


def test_answer_without_sources_is_rendered_and_timeout_hides_backend_detail(monkeypatch):
    _configure_api(monkeypatch)
    monkeypatch.setattr(requests, "post", lambda url, **kwargs:
                        FakeResponse({"needs_clarification": False})
                        if url.endswith("/clarify") else _answer_event("No relevant information was found."))
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("A question").run()
    assert any("No relevant information was found." in x.value for x in app.markdown)

    def timeout(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": False})
        return FakeResponse({}, events=[{"type": "error", "status_code": 504,
                                         "detail": "private model timeout detail"}])
    monkeypatch.setattr(requests, "post", timeout)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("Another question").run()
    assert any("taking longer than expected" in x.value for x in app.error)
    assert not any("private model timeout detail" in x.value for x in app.markdown)


def test_ambiguous_cost_clarifies_country_scope_level_and_optional_currency(monkeypatch):
    _configure_api(monkeypatch)
    submitted = []

    def post(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": True, "needs_currency": True})
        submitted.append(kwargs["json"])
        return _answer_event()
    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("How much money do I need?").run()
    assert not submitted
    assert any("Which country are you planning" in x.value for x in app.info)
    assert not any(x.label == "Preferred currency (optional)" for x in app.selectbox)
    next(x for x in app.selectbox if x.label == "Study destination").set_value("Spain")
    next(x for x in app.button if x.label == "Continue").click().run()
    assert not submitted
    categories = next(x for x in app.multiselect if x.label == "Cost categories")
    categories.set_value(["Tuition fees", "Living and housing"])
    next(x for x in app.button if x.label == "Continue").click().run()
    assert not submitted
    next(x for x in app.button if x.label == "Continue").click().run()
    assert not submitted
    assert any("Choose a study level" in item.value for item in app.error)
    next(x for x in app.selectbox if x.label == "Study level").set_value("Bachelor's")
    next(x for x in app.button if x.label == "Continue").click().run()
    assert not submitted
    next(x for x in app.selectbox if x.label == "Preferred currency (optional)").set_value("USD")
    next(x for x in app.button if x.label == "Continue").click().run()
    assert not app.exception
    assert len(submitted) == 1
    assert "How much money do I need?" in submitted[0]["question"]
    assert "Study country: Spain" in submitted[0]["question"]
    assert "tuition fees, living and housing" in submitted[0]["question"]
    assert "Study level: Bachelor's" in submitted[0]["question"]
    assert "Preferred currency: USD" in submitted[0]["question"]
    assert app.session_state.messages[0]["content"] == "How much money do I need?"


def test_generic_documents_get_country_choice_without_currency(monkeypatch):
    _configure_api(monkeypatch)
    posted = []
    def post(url, **kwargs):
        posted.append(url)
        return FakeResponse({"needs_clarification": True, "needs_currency": False})
    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("What documents do I need?").run()
    assert posted == ["http://127.0.0.1:8000/clarify"]
    assert any(x.label == "Study destination" for x in app.selectbox)
    assert not any(x.label == "Preferred currency (optional)" for x in app.selectbox)


def test_arabic_general_cost_question_preserves_country_then_category_context(monkeypatch):
    _configure_api(monkeypatch)
    submitted = []

    def post(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": False, "needs_currency": False})
        submitted.append(kwargs["json"])
        return _answer_event()

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "ar"
    app.session_state["active_section"] = "assistant"
    app.run()
    question = "\u062a\u0643\u0644\u0641\u0629 \u0627\u0644\u0633\u0646\u0629 \u0627\u0644\u0623\u0648\u0644\u0649\u061f"
    app.chat_input[0].set_value(question).run()
    assert not submitted
    assert any(ui.TEXT["ar"]["clarify_country"] in item.value for item in app.info)
    assert any(item.label == ui.TEXT["ar"]["country_label"] for item in app.selectbox)
    next(item for item in app.selectbox if item.label == ui.TEXT["ar"]["country_label"]).set_value("المجر")
    next(item for item in app.button if item.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    assert any(ui.TEXT["ar"]["clarify_cost_categories"] in item.value for item in app.info)
    next(item for item in app.multiselect if item.label == ui.TEXT["ar"]["cost_category_label"]).set_value(
        [ui.TEXT["ar"]["cost_category_options"][-1]]
    )
    next(item for item in app.button if item.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    next(item for item in app.selectbox if item.label == ui.TEXT["ar"]["study_level_label"]).set_value(
        ui.TEXT["ar"]["study_level_options"][1]
    )
    next(item for item in app.button if item.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    next(item for item in app.selectbox if item.label == ui.TEXT["ar"]["currency_label"]).set_value(
        ui.TEXT["ar"]["skip_currency"]
    )
    next(item for item in app.button if item.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not app.exception
    assert len(submitted) == 1
    assert question in submitted[0]["question"]
    assert "الدولة المقصودة: المجر" in submitted[0]["question"]
    assert "كل فئات التكاليف المتاحة" in submitted[0]["question"]


def test_explicit_country_does_not_prompt_even_if_clarify_api_disagrees(monkeypatch):
    _configure_api(monkeypatch)
    submitted = []

    calls = []
    def post(url, **kwargs):
        calls.append(url)
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": True, "needs_currency": True})
        submitted.append(kwargs["json"])
        return _answer_event()

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("What are tuition fees for a Bachelor's in Italy?").run()
    assert not any(item.label == "Study destination" for item in app.selectbox)
    assert len(submitted) == 1
    assert submitted[0]["question"] == "What are tuition fees for a Bachelor's in Italy?"
    assert calls == ["http://127.0.0.1:8000/ask/stream"]


def test_admin_sources_appear_only_after_api_authorizes(monkeypatch):
    monkeypatch.setenv("STUDY_ABROAD_ADMIN_UI_ENABLED", "true")
    st.cache_data.clear()
    calls = []
    def get(url, **kwargs):
        if url.endswith("/health"):
            return FakeResponse({"initialized": True, "source_filtering": True})
        if url.endswith("/documents"):
            return FakeResponse({"documents": _indexed_documents()})
        if url.endswith("/admin/diagnostics"):
            calls.append(kwargs["headers"]["Authorization"])
            return FakeResponse({"records": [{
                "question": "Visa in Poland?", "answer": "Grounded answer",
                "sources": [{"source": "guide.pdf", "page": 32}],
                "retrieved_chunks": [{"text": "Private excerpt", "score": 0.91,
                                      "metadata": {"source": "guide.pdf", "page": 32,
                                                   "country": "Poland"}}],
            }]})
        raise AssertionError(f"Unexpected GET {url}")
    monkeypatch.setattr(requests, "get", get)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.run()
    assert not calls
    assert not any("Private excerpt" in x.value for x in app.text)
    app.text_input[0].set_value("test-admin-secret")
    next(x for x in app.button if x.label == "Sign in").click().run()
    assert not app.exception
    assert calls == ["Bearer test-admin-secret"]
    assert any("Private excerpt" in x.value for x in app.text)
    assert any("0.91" in x.value for x in app.caption)


def test_admin_review_is_hidden_when_not_enabled(monkeypatch):
    monkeypatch.delenv("STUDY_ABROAD_ADMIN_UI_ENABLED", raising=False)
    _configure_api(monkeypatch)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.run()
    assert not app.text_input
    assert not any("Administrator diagnostics" in item.value for item in app.markdown)


def test_msa_and_egyptian_clarification_prompts():
    msa = "\u0645\u0627 \u062a\u0643\u0644\u0641\u0629 \u0627\u0644\u062f\u0631\u0627\u0633\u0629\u061f"
    egyptian = "\u0627\u0644\u062f\u0631\u0627\u0633\u0629 \u062a\u0643\u0644\u0641 \u0643\u0627\u0645\u061f"
    assert ui._clarification_prompt(msa, ui.TEXT["ar"], "ar") == ui.TEXT["ar"]["clarify_country"]
    assert ui._clarification_prompt(egyptian, ui.TEXT["ar"], "ar") == (
        "\u0646\u0627\u0648\u064a \u062a\u062f\u0631\u0633 \u0641\u064a \u0623\u0646\u0647\u064a \u062f\u0648\u0644\u0629\u061f"
    )


def test_arabic_broad_financial_questions_trigger_cost_clarification_and_retain_steps(monkeypatch):
    for query in (
        "محتاج فلوس كام؟",
        "كم المبلغ المطلوب للدراسة؟",
        "كم محتاج فلوس للدراسة بره؟",
        "تكلفة الدراسة في الخارج كام؟",
        "محتاج ميزانية قد إيه للدراسة؟",
    ):
        assert ui._is_cost_question(query), f"Expected cost detection for {query}"

    _configure_api(monkeypatch)
    submitted = []

    def post(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": True, "needs_currency": True})
        submitted.append(kwargs["json"])
        return _answer_event("إجابة مفصلة عن التكاليف.")

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "ar"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("كم محتاج فلوس للدراسة بره؟").run()
    assert not submitted
    next(x for x in app.selectbox if x.label == ui.TEXT["ar"]["country_label"]).set_value("إسبانيا")
    next(x for x in app.button if x.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    next(x for x in app.multiselect if x.label == ui.TEXT["ar"]["cost_category_label"]).set_value(
        [ui.TEXT["ar"]["cost_category_options"][0]]
    )
    next(x for x in app.button if x.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    next(x for x in app.selectbox if x.label == ui.TEXT["ar"]["study_level_label"]).set_value(
        ui.TEXT["ar"]["study_level_options"][1]
    )
    next(x for x in app.button if x.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    next(x for x in app.selectbox if x.label == ui.TEXT["ar"]["currency_label"]).set_value(
        ui.TEXT["ar"]["skip_currency"]
    )
    next(x for x in app.button if x.label == ui.TEXT["ar"]["continue_button"]).click().run()

    assert not app.exception
    assert len(submitted) == 1
    assert "الدولة المقصودة: إسبانيا" in submitted[0]["question"]
    assert "فئات التكاليف المطلوبة: الرسوم الدراسية" in submitted[0]["question"]
    assert "المرحلة الدراسية: بكالوريوس" in submitted[0]["question"]


def test_direct_spain_bachelor_tuition_bypasses_clarification(monkeypatch):
    _configure_api(monkeypatch)
    submitted = []

    def post(url, **kwargs):
        if url.endswith("/clarify"):
            raise AssertionError("Explicit direct question must not call /clarify")
        submitted.append(kwargs["json"])
        return _answer_event("Tuition in Madrid is 6,822-8,186 EUR per year.")

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("What are tuition fees in Spain for bachelor's students?").run()
    assert not app.exception
    assert len(submitted) == 1
    assert submitted[0]["question"] == "What are tuition fees in Spain for bachelor's students?"


def test_arabic_hungary_tuition_eur_clarification_preserves_payload(monkeypatch):
    _configure_api(monkeypatch)
    submitted = []

    def post(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": True, "needs_currency": True})
        submitted.append(kwargs["json"])
        return _answer_event("الرسوم الدراسية في المجر وفقًا للدليل: جامعة سيجد 2,200–3,500 يورو للفصل.")

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "ar"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("محتاج فلوس كام عشان أدرس بره؟").run()
    assert not submitted
    next(x for x in app.selectbox if x.label == ui.TEXT["ar"]["country_label"]).set_value("المجر")
    next(x for x in app.button if x.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    next(x for x in app.multiselect if x.label == ui.TEXT["ar"]["cost_category_label"]).set_value(
        [ui.TEXT["ar"]["cost_category_options"][0]]
    )
    next(x for x in app.button if x.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    next(x for x in app.selectbox if x.label == ui.TEXT["ar"]["study_level_label"]).set_value(
        ui.TEXT["ar"]["study_level_options"][1]
    )
    next(x for x in app.button if x.label == ui.TEXT["ar"]["continue_button"]).click().run()
    assert not submitted
    next(x for x in app.selectbox if x.label == ui.TEXT["ar"]["currency_label"]).set_value("EUR")
    next(x for x in app.button if x.label == ui.TEXT["ar"]["continue_button"]).click().run()

    assert not app.exception
    assert len(submitted) == 1
    clarified_q = submitted[0]["question"]
    assert "محتاج فلوس كام عشان أدرس بره؟" in clarified_q
    assert "الدولة المقصودة: المجر." in clarified_q
    assert "فئات التكاليف المطلوبة: الرسوم الدراسية." in clarified_q
    assert "المرحلة الدراسية: بكالوريوس." in clarified_q
    assert "العملة المفضلة: EUR" in clarified_q


@pytest.mark.parametrize(
    "question",
    [
        "How much are tuition fees in Spain?",
        "How much does medicine cost in Hungary?",
        "How much do I need per month to live in Poland?",
        "How much money must I show in the bank for Italy?",
        "الطب في جورجيا بكام؟",
        "السكن في تركيا بكام؟",
        "هصرف كام في الشهر في ألمانيا؟",
        "الفيزا بتاعة المجر بتاخد قد ايه؟",
    ],
)
def test_clear_question_is_submitted_without_any_clarification(monkeypatch, question):
    _configure_api(monkeypatch)
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs["json"]["question"]))
        return _answer_event()

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value(question).run()

    assert not app.exception
    assert calls == [("http://127.0.0.1:8000/ask/stream", question)]


def test_clear_question_without_a_country_asks_only_for_the_country(monkeypatch):
    _configure_api(monkeypatch)
    submitted = []

    def post(url, **kwargs):
        if url.endswith("/clarify"):
            return FakeResponse({"needs_clarification": True, "needs_currency": True})
        submitted.append(kwargs["json"]["question"])
        return _answer_event()

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("How much are tuition fees?").run()
    next(x for x in app.selectbox if x.label == "Study destination").set_value("Spain")
    next(x for x in app.button if x.label == "Continue").click().run()

    assert not app.exception
    assert len(submitted) == 1
    assert submitted[0].startswith("How much are tuition fees?")
    assert "Study country: Spain." in submitted[0]


@pytest.mark.parametrize("fails", [False, True])
def test_answer_is_shown_outside_the_collapsed_status_box(monkeypatch, fails):
    _configure_api(monkeypatch)

    def post(url, **kwargs):
        if fails:
            raise requests.Timeout
        return _answer_event("VISIBLE ANSWER")

    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("Can I work while studying in Italy?").run()

    expected = ui.TEXT["en"]["generation_timeout"] if fails else "VISIBLE ANSWER"
    reply = app.chat_message[-1]
    shown = [item.value for item in (*reply.markdown, *reply.error)]
    hidden = [
        item.value
        for status in app.status
        for item in (*status.markdown, *status.error)
    ]
    assert expected in shown
    assert expected not in hidden
