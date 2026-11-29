import json
from pathlib import Path

import requests
import streamlit as st
from streamlit.testing.v1 import AppTest


UI_PATH = Path(__file__).resolve().parents[1] / "ui.py"


class FakeResponse:
    def __init__(self, payload, status_code=200, events=None):
        self.payload = payload
        self.status_code = status_code
        self.events = events or []

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(
                f"HTTP {self.status_code}",
                response=self,
            )

    def json(self):
        return self.payload

    def iter_lines(self, decode_unicode=False):
        for event in self.events:
            line = f"data: {json.dumps(event, ensure_ascii=False)}"
            yield line if decode_unicode else line.encode("utf-8")


def _configure_api(monkeypatch, documents, source_filtering=True):
    st.cache_data.clear()

    def get(url, **kwargs):
        if url.endswith("/health"):
            return FakeResponse({
                "status": "healthy",
                "initialized": True,
                "documents_count": 72,
                "source_filtering": source_filtering,
            })
        return FakeResponse({"documents": documents, "chunks_loaded": 72})

    monkeypatch.setattr(requests, "get", get)


def _indexed_documents():
    return [
        {
            "source": "guide.pdf",
            "document_path": None,
            "chunks": 66,
            "pages": list(range(1, 41)),
        },
        {
            "source": "Rawda_Resume_.pdf",
            "document_path": "tmp/streamlit_uploads/Rawda_Resume_.pdf",
            "chunks": 3,
            "pages": [1, 2],
        },
    ]


def test_home_renders_bilingually_when_api_is_unavailable(monkeypatch):
    st.cache_data.clear()

    def unavailable(*args, **kwargs):
        raise requests.ConnectionError("no test API")

    monkeypatch.setattr(requests, "get", unavailable)

    app = AppTest.from_file(str(UI_PATH)).run()

    assert not app.exception
    assert any("رحلتك نحو عالم من الفرص تبدأ من هنا" in item.value
               for item in app.markdown)
    assert any("RAG غير متاحة" in item.value for item in app.error)
    assert not app.chat_input


def test_home_shows_verified_guide_card_and_premium_brand(monkeypatch):
    _configure_api(monkeypatch, _indexed_documents())

    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.run()

    assert not app.exception
    assert any(
        "Your Journey to a World of Opportunities Starts Here."
        in item.value
        for item in app.markdown
    )
    assert any("STUDY ABROAD" in item.value for item in app.markdown)
    assert any("guide.pdf" in item.value for item in app.subheader)
    assert not any(
        "Rawda_Resume_.pdf" in item.value
        for item in app.markdown
    )


def test_home_cta_navigates_to_the_guide_assistant(monkeypatch):
    _configure_api(monkeypatch, _indexed_documents())

    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.run()
    cta = next(button for button in app.button if button.label == "Ask Your Guide")
    cta.click().run()

    assert not app.exception
    assert app.session_state["active_section"] == "assistant"
    assert app.chat_input
    assert any("Your Study Abroad Guide" in item.value for item in app.markdown)


def test_chat_scopes_requests_to_guide_and_renders_actual_citations(
    monkeypatch
):
    _configure_api(monkeypatch, _indexed_documents())
    submitted = {}

    def ask(url, **kwargs):
        assert url.endswith("/ask/stream")
        assert kwargs["stream"] is True
        submitted.update(kwargs["json"])
        return FakeResponse({}, events=[
            {
                "type": "progress",
                "stage": "generation",
            },
            {
                "type": "result",
                "data": {
                    "answer": "A grounded response from the Guide.",
                    "sources": [{"source": "guide.pdf", "page": 3}],
                    "retrieved_chunks": [{
                        "chunk_id": "chunk-1",
                        "text": "Relevant passage from the Guide.",
                        "metadata": {"source": "guide.pdf", "page": 3},
                    }],
                },
            },
        ])

    monkeypatch.setattr(requests, "post", ask)

    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("What does the Guide say?").run()

    assert not app.exception
    assert submitted == {
        "question": "What does the Guide say?",
        "source": "guide.pdf",
    }
    assert any(
        "A grounded response from the Guide." in item.value
        for item in app.markdown
    )
    assert any(
        "guide.pdf" in item.value and "Page 3" in item.value
        for item in app.markdown
    )
    assert any(
        "Relevant passage from the Guide." in item.value
        for item in app.text
    )


def test_missing_guide_displays_diagnostic_without_querying_other_sources(
    monkeypatch
):
    _configure_api(monkeypatch, [{
        "source": "another.pdf",
        "chunks": 4,
        "pages": [1, 2],
    }])

    def unexpected_query(*args, **kwargs):
        raise AssertionError("The assistant must not query another source")

    monkeypatch.setattr(requests, "post", unexpected_query)

    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()

    assert not app.exception
    assert app.chat_input[0].disabled
    assert any(
        "could not be uniquely verified" in item.value
        for item in app.error
    )
    assert any(
        "rather than using another indexed source" in item.value
        for item in app.caption
    )


def test_ambiguous_guide_records_are_not_selected(monkeypatch):
    _configure_api(monkeypatch, [
        {
            "source": "guide.pdf",
            "document_path": "one/guide.pdf",
            "chunks": 66,
            "pages": list(range(1, 41)),
        },
        {
            "source": "knowledge/documents/guide.pdf",
            "document_path": "knowledge/documents/guide.pdf",
            "chunks": 66,
            "pages": list(range(1, 41)),
        },
    ])

    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()

    assert not app.exception
    assert app.chat_input[0].disabled
    assert any(
        "could not be uniquely verified" in item.value
        for item in app.error
    )


def test_chat_is_disabled_until_api_confirms_source_filtering(monkeypatch):
    _configure_api(
        monkeypatch,
        _indexed_documents(),
        source_filtering=False,
    )
    monkeypatch.setattr(
        requests,
        "post",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("The unscoped API must not receive questions")
        ),
    )

    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()

    assert not app.exception
    assert app.chat_input[0].disabled
    assert any(
        "Restart the API to enable Guide-only retrieval"
        in item.value
        for item in app.warning
    )


def test_no_evidence_response_is_presented_as_a_clear_no_answer(
    monkeypatch
):
    _configure_api(monkeypatch, _indexed_documents())
    monkeypatch.setattr(
        requests,
        "post",
        lambda *args, **kwargs: FakeResponse({}, events=[{
            "type": "result",
            "data": {
                "answer": "No relevant information was found.",
                "sources": [],
                "retrieved_chunks": [],
            },
        }]),
    )

    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("A question absent from the Guide").run()

    assert not app.exception
    assert any(
        "couldn't find evidence" in item.value
        for item in app.info
    )


def test_chat_shows_generation_timeout_without_fake_answer(monkeypatch):
    _configure_api(monkeypatch, _indexed_documents())

    def ask(*args, **kwargs):
        return FakeResponse({}, events=[{
            "type": "error",
            "status_code": 504,
            "detail": "Ollama generation timed out.",
        }])

    monkeypatch.setattr(requests, "post", ask)
    app = AppTest.from_file(str(UI_PATH))
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    app.chat_input[0].set_value("What does the Guide say?").run()

    assert not app.exception
    assert any("did not finish generating" in item.value for item in app.error)
    assert not any(
        "Ollama generation timed out." in item.value
        for item in app.markdown
    )
