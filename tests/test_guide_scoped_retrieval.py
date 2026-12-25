from src.retrieval.bm25_retriever import BM25Retriever


def test_bm25_source_scope_excludes_other_indexed_documents():
    retriever = BM25Retriever()
    retriever.index_documents([
        {
            "chunk_id": "guide-1",
            "text": "Tuition fees are listed in the Study Abroad Guide.",
            "metadata": {"source": "guide.pdf", "page": 7},
        },
        {
            "chunk_id": "resume-1",
            "text": "Tuition experience is not part of this resume.",
            "metadata": {"source": "unrelated_document.pdf", "page": 1},
        },
        {
            "chunk_id": "other-1",
            "text": "A general note with no matching term.",
            "metadata": {"source": "another.pdf", "page": 1},
        },
    ])

    results = retriever.search(
        "tuition",
        limit=5,
        source="guide.pdf"
    )

    assert results
    assert {item["metadata"]["source"] for item in results} == {"guide.pdf"}
    assert {item["chunk_id"] for item in results} == {"guide-1"}
