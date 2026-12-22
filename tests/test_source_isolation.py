"""User-facing search must never leave the official study abroad guide."""

import pytest
from fastapi.testclient import TestClient

import src.api.main as api
from src.application import RAGApplication
from src.config import OFFICIAL_GUIDE_SOURCE
from src.retrieval.hybrid_retriever import HybridRetriever
from src.retrieval.reranker import RRFFusion


def _chunk(chunk_id, text, source, page=1):
    return {
        "chunk_id": chunk_id,
        "text": text,
        "metadata": {"source": source, "page": page},
        "score": 1.0,
    }


GUIDE = _chunk("guide", "Germany student work rules", OFFICIAL_GUIDE_SOURCE)
RESUME = _chunk("resume", "Work experience in Germany", "private_resume.pdf")
TEST_FILE = _chunk("test", "Germany test content", "test")


class LeakySearch:
    """Ignores the source filter, as a misconfigured store would."""

    documents = [GUIDE, RESUME, TEST_FILE]

    def __init__(self):
        self.sources = []

    def search(self, query, limit, source=None, **kwargs):
        self.sources.append(source)
        return list(self.documents)

    def search_by_text(self, text, limit, source=None):
        self.sources.append(source)
        return list(self.documents)


def _retriever(search):
    return HybridRetriever(
        search, search, RRFFusion(), search, required_source=OFFICIAL_GUIDE_SOURCE
    )


@pytest.mark.parametrize("source", [None, OFFICIAL_GUIDE_SOURCE])
@pytest.mark.parametrize("query", ["work in Germany", "work experience"])
def test_every_search_is_filtered_and_other_documents_are_dropped(source, query):
    search = LeakySearch()

    results = _retriever(search).search(query, source=source)

    assert [result["chunk_id"] for result in results] == ["guide"]
    assert set(search.sources) == {OFFICIAL_GUIDE_SOURCE}


@pytest.mark.parametrize("source", ["private_resume.pdf", "test", "GUIDE.PDF"])
def test_other_sources_are_refused_before_searching(source):
    search = LeakySearch()

    with pytest.raises(ValueError):
        _retriever(search).search("work", source=source)

    assert search.sources == []


def test_application_wires_the_guide_boundary_and_refuses_other_sources():
    app = RAGApplication()
    app.initialized = True

    assert app.hybrid_retriever.required_source == OFFICIAL_GUIDE_SOURCE
    with pytest.raises(ValueError):
        app.ask("What work experience is listed?", source="private_resume.pdf")


def test_api_refuses_other_sources_and_does_not_list_them(monkeypatch):
    monkeypatch.setattr(api.rag_app, "initialized", True)
    monkeypatch.setattr(
        api.rag_app.vector_store,
        "get_all_chunks",
        lambda: [GUIDE, RESUME, TEST_FILE],
    )
    client = TestClient(api.app)

    response = client.post(
        "/ask", json={"question": "What jobs?", "source": "private_resume.pdf"}
    )
    listing = client.get("/documents")

    assert response.status_code == 400
    assert "resume" not in response.text
    assert listing.json() == {
        "documents": [{"source": OFFICIAL_GUIDE_SOURCE, "chunks": 1, "pages": [1]}],
        "chunks_loaded": 1,
    }
