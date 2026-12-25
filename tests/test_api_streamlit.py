import hashlib
import json
from pathlib import Path
from unittest.mock import Mock

import pymupdf
import pytest
from fastapi.testclient import TestClient

from src.api import main as api
from src.generation.ollama_llm import OllamaGenerationTimeout


@pytest.fixture
def client():
    return TestClient(api.app)


@pytest.fixture(autouse=True)
def clear_admin_diagnostics(monkeypatch):
    with api.DIAGNOSTICS_LOCK:
        api.DIAGNOSTIC_RECORDS.clear()
    monkeypatch.delenv("STUDY_ABROAD_ADMIN_PASSWORD", raising=False)


def test_health_advertises_guide_source_filtering(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["source_filtering"] is True


@pytest.fixture
def admin_headers(monkeypatch):
    monkeypatch.setenv("STUDY_ABROAD_ADMIN_PASSWORD", "test-admin-secret")
    return {"Authorization": "Bearer test-admin-secret"}


@pytest.fixture
def pdf_bytes():
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "A short research guide")
    content = document.tobytes()
    document.close()
    return content


def test_ingest_endpoint_uses_existing_application_pipeline(
    client,
    admin_headers,
    monkeypatch,
    tmp_path,
    pdf_bytes
):
    monkeypatch.setattr(api.rag_app, "initialized", True)
    monkeypatch.setattr(
        api.rag_app.ingestion_pipeline,
        "documents_root",
        tmp_path
    )
    monkeypatch.setattr(
        api.rag_app.vector_store,
        "get_all_chunks",
        lambda: []
    )
    ingest = Mock(return_value={
        "source": "guide.pdf",
        "pages": 1,
        "chunks": 1,
        "status": "Success",
    })
    monkeypatch.setattr(api.rag_app, "ingest_pdf", ingest)

    response = client.post(
        "/ingest",
        headers=admin_headers,
        files={"file": ("guide.pdf", pdf_bytes, "application/pdf")}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "Success"
    ingested_path = ingest.call_args.args[0]
    assert ingested_path.endswith(r"tmp\streamlit_uploads\guide.pdf")
    assert Path(ingested_path).read_bytes() == pdf_bytes


def test_ingest_endpoint_skips_identical_indexed_upload(
    client,
    admin_headers,
    monkeypatch,
    tmp_path,
    pdf_bytes
):
    monkeypatch.setattr(api.rag_app, "initialized", True)
    monkeypatch.setattr(
        api.rag_app.ingestion_pipeline,
        "documents_root",
        tmp_path
    )
    upload_path = tmp_path / "tmp" / "streamlit_uploads" / "guide.pdf"
    upload_path.parent.mkdir(parents=True)
    upload_path.write_bytes(pdf_bytes)
    manifest_path = upload_path.parent / ".indexed-documents.json"
    manifest_path.write_text(
        json.dumps({"guide.pdf": hashlib.sha256(pdf_bytes).hexdigest()}),
        encoding="utf-8"
    )
    monkeypatch.setattr(
        api.rag_app.vector_store,
        "get_all_chunks",
        lambda: [{
            "chunk_id": "guide-1",
            "text": "indexed",
            "metadata": {
                "document_path": "tmp/streamlit_uploads/guide.pdf",
                "source": "guide.pdf",
                "page": 1,
            },
        }]
    )
    ingest = Mock()
    monkeypatch.setattr(api.rag_app, "ingest_pdf", ingest)

    response = client.post(
        "/ingest",
        headers=admin_headers,
        files={"file": ("guide.pdf", pdf_bytes, "application/pdf")}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "Already indexed"
    assert response.json()["chunks"] == 1
    ingest.assert_not_called()


def test_failed_replacement_is_retried_on_next_upload(
    client,
    admin_headers,
    monkeypatch,
    tmp_path,
    pdf_bytes
):
    replacement = pymupdf.open()
    replacement.new_page().insert_text((72, 72), "A revised guide")
    replacement_bytes = replacement.tobytes()
    replacement.close()

    monkeypatch.setattr(api.rag_app, "initialized", True)
    monkeypatch.setattr(
        api.rag_app.ingestion_pipeline,
        "documents_root",
        tmp_path
    )
    upload_path = tmp_path / "tmp" / "streamlit_uploads" / "guide.pdf"
    upload_path.parent.mkdir(parents=True)
    upload_path.write_bytes(pdf_bytes)
    manifest_path = upload_path.parent / ".indexed-documents.json"
    old_hash = hashlib.sha256(pdf_bytes).hexdigest()
    manifest_path.write_text(
        json.dumps({"guide.pdf": old_hash}),
        encoding="utf-8"
    )
    monkeypatch.setattr(
        api.rag_app.vector_store,
        "get_all_chunks",
        lambda: [{
            "chunk_id": "guide-1",
            "text": "old indexed text",
            "metadata": {
                "document_path": "tmp/streamlit_uploads/guide.pdf",
                "source": "guide.pdf",
                "page": 1,
            },
        }]
    )
    ingest = Mock(side_effect=[
        RuntimeError("temporary service failure"),
        {
            "source": "guide.pdf",
            "pages": 1,
            "chunks": 1,
            "status": "Success",
        },
    ])
    monkeypatch.setattr(api.rag_app, "ingest_pdf", ingest)

    failed = client.post(
        "/ingest",
        headers=admin_headers,
        files={
            "file": (
                "guide.pdf",
                replacement_bytes,
                "application/pdf"
            )
        }
    )
    retried = client.post(
        "/ingest",
        headers=admin_headers,
        files={
            "file": (
                "guide.pdf",
                replacement_bytes,
                "application/pdf"
            )
        }
    )

    assert failed.status_code == 503
    assert retried.status_code == 200
    assert retried.json()["status"] == "Success"
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == {
        "guide.pdf": hashlib.sha256(replacement_bytes).hexdigest()
    }
    assert ingest.call_count == 2


@pytest.mark.parametrize(
    ("filename", "content", "message"),
    [
        ("guide.txt", b"not a pdf", "Only PDF"),
        ("guide.pdf", b"not a pdf", "readable PDF"),
    ],
)
def test_ingest_endpoint_rejects_invalid_files(
    client,
    admin_headers,
    monkeypatch,
    filename,
    content,
    message
):
    monkeypatch.setattr(api.rag_app, "initialized", True)

    response = client.post(
        "/ingest",
        headers=admin_headers,
        files={"file": (filename, content, "application/pdf")}
    )

    assert response.status_code == 400
    assert message in response.json()["detail"]


@pytest.mark.parametrize("filename", ["guide.pdf", "other.pdf"])
@pytest.mark.parametrize(
    ("password", "authorization", "status"),
    [
        ("test-admin-secret", None, 403),
        ("test-admin-secret", "", 403),
        ("test-admin-secret", "Bearer", 403),
        ("test-admin-secret", "Bearer wrong", 403),
        ("test-admin-secret", "Basic test-admin-secret", 403),
        ("test-admin-secret", "Bearer test-admin-secre\u00e9", 403),
        # Without a configured password nobody is an administrator.
        (None, None, 503),
        (None, "Bearer ", 503),
        ("   ", "Bearer    ", 503),
    ],
)
def test_unauthorized_upload_cannot_touch_the_guide(
    client, monkeypatch, tmp_path, pdf_bytes, filename, password, authorization, status
):
    if password is not None:
        monkeypatch.setenv("STUDY_ABROAD_ADMIN_PASSWORD", password)
    monkeypatch.setattr(api.rag_app, "initialized", True)
    monkeypatch.setattr(api.rag_app.ingestion_pipeline, "documents_root", tmp_path)
    ingest = Mock()
    store = Mock()
    monkeypatch.setattr(api.rag_app, "ingest_pdf", ingest)
    monkeypatch.setattr(api.rag_app, "vector_store", store)
    headers = (
        {} if authorization is None
        else {"Authorization": authorization.encode("latin-1")}
    )

    response = client.post(
        "/ingest",
        headers=headers,
        files={"file": (filename, pdf_bytes, "application/pdf")},
    )

    assert response.status_code == status
    ingest.assert_not_called()
    assert store.mock_calls == []
    assert list(tmp_path.iterdir()) == []


def test_only_ingest_can_change_data_and_it_requires_an_administrator():
    """A new writing route must be reviewed and added here deliberately."""
    routes = {
        (method, path)
        for path, methods in api.app.openapi()["paths"].items()
        for method in methods
    }
    assert routes == {
        ("get", "/"), ("get", "/health"), ("get", "/documents"),
        ("get", "/admin/diagnostics"), ("post", "/clarify"),
        ("post", "/ask"), ("post", "/ask/stream"), ("post", "/ingest"),
        # Read stored answers only.
        ("get", "/guide-questions"), ("post", "/guide-questions/match"),
        ("post", "/guide-questions/answer"),
    }


def test_documents_endpoint_groups_chunks_by_document_identity(
    client,
    monkeypatch
):
    monkeypatch.setattr(
        api.rag_app.vector_store,
        "get_all_chunks",
        lambda: [
            {
                "chunk_id": "a",
                "text": "first",
                "metadata": {
                    "document_id": "doc-a",
                    "document_path": "one/guide.pdf",
                    "source": "guide.pdf",
                    "page": 1,
                },
            },
            {
                "chunk_id": "b",
                "text": "second",
                "metadata": {
                    "document_id": "doc-a",
                    "document_path": "one/guide.pdf",
                    "source": "guide.pdf",
                    "page": 2,
                },
            },
            {
                "chunk_id": "c",
                "text": "other",
                "metadata": {
                    "document_id": "doc-b",
                    "document_path": "two/guide.pdf",
                    "source": "guide.pdf",
                    "page": 1,
                },
            },
        ]
    )

    response = client.get("/documents")

    assert response.status_code == 200
    assert response.json() == {
        "documents": [
            {
                "source": "guide.pdf",
                "chunks": 2,
                "pages": [1, 2],
            },
            {
                "source": "guide.pdf",
                "chunks": 1,
                "pages": [1],
            },
        ],
        "chunks_loaded": 3,
    }


def test_public_ask_endpoint_never_returns_source_excerpts(client, monkeypatch):
    monkeypatch.setattr(api.rag_app, "ask", lambda query: {
        "answer": "Grounded answer",
        "sources": [{"source": "guide.pdf", "page": 3}],
        "retrieved_chunks": [{
            "chunk_id": "chunk-1",
            "text": "Relevant excerpt",
            "metadata": {"source": "guide.pdf", "page": 3},
        }],
        "budget_estimates": None,
        "tuition_estimate": None,
    })

    response = client.post("/ask", json={"question": "What is in the guide?"})

    assert response.status_code == 200
    assert response.json()["answer"] == "Grounded answer"
    assert response.json()["sources"] == []
    assert response.json()["retrieved_chunks"] == []


def test_ask_endpoint_passes_optional_source_scope(client, monkeypatch):
    ask = Mock(return_value={
        "answer": "Guide-grounded answer",
        "sources": [{"source": "guide.pdf", "page": 2}],
        "retrieved_chunks": [],
    })
    monkeypatch.setattr(api.rag_app, "ask", ask)

    response = client.post(
        "/ask",
        json={
            "question": "What does the Guide say?",
            "source": "guide.pdf",
        }
    )

    assert response.status_code == 200
    assert response.json()["retrieved_chunks"] == []
    ask.assert_called_once_with(
        "What does the Guide say?",
        source="guide.pdf"
    )


def test_ask_endpoint_returns_gateway_timeout_for_ollama_timeout(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        api.rag_app,
        "ask",
        Mock(side_effect=OllamaGenerationTimeout(
            "Ollama generation timed out after 180 seconds."
        )),
    )

    response = client.post(
        "/ask",
        json={"question": "Question", "source": "guide.pdf"},
    )

    assert response.status_code == 504
    assert "timed out" in response.json()["detail"]


def test_streamed_ask_reports_progress_and_keeps_source_scope(
    client,
    monkeypatch,
):
    def ask(query, source=None, progress_callback=None):
        assert source == "guide.pdf"
        progress_callback("bm25_retrieval")
        progress_callback("generation")
        return {
            "answer": "Grounded answer",
            "sources": [{"source": "guide.pdf", "page": 4}],
            "retrieved_chunks": [],
        }

    monkeypatch.setattr(api.rag_app, "ask", ask)

    response = client.post(
        "/ask/stream",
        json={
            "question": "What does the Guide say?",
            "source": "guide.pdf",
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert '"stage": "bm25_retrieval"' in response.text
    assert '"stage": "generation"' in response.text
    assert '"answer": "Grounded answer"' in response.text
    assert '"retrieved_chunks": []' in response.text
    assert '"type": "result"' in response.text


def test_admin_diagnostics_rejects_unauthenticated_access(client, monkeypatch):
    monkeypatch.setenv("STUDY_ABROAD_ADMIN_PASSWORD", "test-admin-secret")

    response = client.get("/admin/diagnostics")

    assert response.status_code == 403
    assert "records" not in response.json()


def test_admin_diagnostics_requires_configuration(client):
    response = client.get(
        "/admin/diagnostics",
        headers={"Authorization": "Bearer anything"},
    )

    assert response.status_code == 503
    assert "records" not in response.json()


def test_admin_diagnostics_returns_evidence_only_with_valid_password(
    client,
    monkeypatch,
):
    monkeypatch.setenv("STUDY_ABROAD_ADMIN_PASSWORD", "test-admin-secret")
    monkeypatch.setattr(api.rag_app, "ask", lambda query: {
        "answer": "Grounded answer",
        "sources": [{"source": "guide.pdf", "page": 3}],
        "retrieved_chunks": [{
            "chunk_id": "chunk-private",
            "text": "Private source excerpt",
            "score": 0.91,
            "metadata": {
                "source": "guide.pdf",
                "page": 3,
                "document_path": "knowledge/documents/guide.pdf",
            },
        }],
    })

    public_response = client.post("/ask", json={"question": "Question"})
    denied_response = client.get(
        "/admin/diagnostics",
        headers={"Authorization": "Bearer wrong-password"},
    )
    admin_response = client.get(
        "/admin/diagnostics",
        headers={"Authorization": "Bearer test-admin-secret"},
    )

    assert public_response.status_code == 200
    assert public_response.json()["sources"] == []
    assert public_response.json()["retrieved_chunks"] == []
    assert denied_response.status_code == 403
    assert admin_response.status_code == 200
    record = admin_response.json()["records"][0]
    assert record["question"] == "Question"
    assert record["answer"] == "Grounded answer"
    assert record["retrieved_chunks"][0]["text"] == "Private source excerpt"
    assert record["retrieved_chunks"][0]["metadata"]["document_path"] == (
        "knowledge/documents/guide.pdf"
    )


@pytest.mark.parametrize(
    ("question", "expected", "expected_currency"),
    [
        ("What is the cost of studying abroad?", True, True),
        ("What documents do I need?", True, False),
        ("What are the visa requirements?", True, False),
        ("محتاج فلوس كام؟", True, True),
        ("كم المبلغ المطلوب للدراسة؟", True, True),
        ("كم محتاج فلوس للدراسة بره؟", True, True),
        ("تكلفة الدراسة في الخارج كام؟", True, True),
        ("محتاج ميزانية قد إيه للدراسة؟", True, True),
        ("How much does studying in Spain cost?", False, False),
        ("What are tuition fees in Spain for bachelor's students?", False, False),
        ("What documents do I need for Italy?", False, False),
    ],
)
def test_clarification_endpoint_uses_country_and_topic_routing(
    client,
    question,
    expected,
    expected_currency,
):
    response = client.post("/clarify", json={"question": question})

    assert response.status_code == 200
    assert response.json()["needs_clarification"] is expected
    assert response.json()["needs_currency"] is expected_currency
    assert "sources" not in response.json()


def test_streamed_ask_emits_timeout_error_after_generation_failure(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        api.rag_app,
        "ask",
        Mock(side_effect=OllamaGenerationTimeout(
            "Ollama generation timed out after 180 seconds."
        )),
    )

    response = client.post(
        "/ask/stream",
        json={
            "question": "What does the Guide say?",
            "source": "guide.pdf",
        },
    )

    events = [
        json.loads(line[len("data:"):].strip())
        for line in response.text.splitlines()
        if line.startswith("data:")
    ]

    assert response.status_code == 200
    assert any(event.get("type") == "progress" for event in events)
    assert events[-1] == {
        "type": "error",
        "status_code": 504,
        "detail": "Ollama generation timed out after 180 seconds.",
    }
