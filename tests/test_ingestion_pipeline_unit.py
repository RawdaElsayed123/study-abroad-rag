from pathlib import Path

import pytest

from src.ingestion_pipeline import IngestionPipeline


class FakeEmbeddingService:
    def __init__(self, embeddings):
        self.embeddings = embeddings

    def generate_embeddings(self, texts):
        return self.embeddings


class FakeVectorStore:
    vector_size = 2

    def __init__(self):
        self.replace_called = False
        self.replacements = []

    def replace_source(
        self,
        source,
        chunks,
        embeddings,
        document_id=None,
        document_path=None
    ):
        self.replace_called = True
        self.replacements.append({
            "source": source,
            "document_id": document_id,
            "document_path": document_path,
            "chunks": chunks,
        })


@pytest.fixture
def ingestion_data(monkeypatch):
    monkeypatch.setattr(
        "src.ingestion_pipeline.load_pdf",
        lambda path: [{"page": 1, "text": "Some text"}]
    )
    monkeypatch.setattr(
        "src.ingestion_pipeline.create_chunks",
        lambda pages, source, document_id=None: [{
            "chunk_id": "doc_p1_c1",
            "text": "Some text",
            "metadata": {
                "source": source,
                "page": 1,
                "chunk_index": 1,
                "document_id": document_id,
            },
        }]
    )


def test_ingestion_rejects_embedding_count_mismatch(
    ingestion_data
):
    store = FakeVectorStore()
    pipeline = IngestionPipeline(
        FakeEmbeddingService([]),
        store
    )

    with pytest.raises(RuntimeError, match="refusing to replace"):
        pipeline.ingest_pdf("doc.pdf")

    assert not store.replace_called


@pytest.mark.parametrize(
    "embeddings, message",
    [
        ([[1.0]], "expected 2"),
        ([[float("nan"), 1.0]], "non-finite"),
    ]
)
def test_ingestion_rejects_invalid_embeddings_before_storage(
    ingestion_data,
    embeddings,
    message
):
    store = FakeVectorStore()
    pipeline = IngestionPipeline(
        FakeEmbeddingService(embeddings),
        store
    )

    with pytest.raises(ValueError, match=message):
        pipeline.ingest_pdf("doc.pdf")

    assert not store.replace_called


def test_empty_pdf_does_not_replace_existing_source(
    monkeypatch,
    tmp_path
):
    monkeypatch.setattr(
        "src.ingestion_pipeline.load_pdf",
        lambda path: [{"page": 1, "text": ""}]
    )
    monkeypatch.setattr(
        "src.ingestion_pipeline.create_chunks",
        lambda pages, source, document_id=None: []
    )
    store = FakeVectorStore()
    existing_record = {"source": "doc.pdf", "text": "previous content"}
    store.replacements.append(existing_record)
    pipeline = IngestionPipeline(
        FakeEmbeddingService([]),
        store,
        documents_root=tmp_path
    )

    result = pipeline.ingest_pdf(str(tmp_path / "doc.pdf"))

    assert result["status"] == "No text found"
    assert store.replacements == [existing_record]


def test_same_basename_files_receive_distinct_stable_ids(
    monkeypatch,
    tmp_path
):
    first_path = tmp_path / "documents" / "first" / "guide.pdf"
    second_path = tmp_path / "documents" / "second" / "guide.pdf"
    first_path.parent.mkdir(parents=True)
    second_path.parent.mkdir(parents=True)
    first_path.touch()
    second_path.touch()

    monkeypatch.setattr(
        "src.ingestion_pipeline.load_pdf",
        lambda path: [{"page": 1, "text": "Some text"}]
    )

    def create_chunks(pages, source, document_id=None):
        return [{
            "chunk_id": f"{document_id}_p1_c1",
            "text": "Some text",
            "metadata": {
                "source": source,
                "page": 1,
                "chunk_index": 1,
                "document_id": document_id,
            },
        }]

    monkeypatch.setattr(
        "src.ingestion_pipeline.create_chunks",
        create_chunks
    )
    store = FakeVectorStore()
    pipeline = IngestionPipeline(
        FakeEmbeddingService([[1.0, 0.0]]),
        store,
        documents_root=tmp_path / "documents"
    )

    pipeline.ingest_pdf(str(first_path))
    pipeline.ingest_pdf(str(second_path))

    first_id, second_id = [
        item["document_id"] for item in store.replacements
    ]
    assert first_id != second_id
    documents_root = tmp_path / "documents"
    assert first_id == IngestionPipeline._document_id(
        str(first_path),
        documents_root
    )
    assert second_id == IngestionPipeline._document_id(
        str(second_path),
        documents_root
    )
    assert store.replacements[0]["document_path"] == "first/guide.pdf"
    assert store.replacements[0]["source"] == "guide.pdf"


def test_document_id_is_stable_when_documents_root_moves(tmp_path):
    first_root = tmp_path / "machine-one" / "project" / "documents"
    second_root = tmp_path / "machine-two" / "project" / "documents"
    relative_path = Path("regional") / "guide.pdf"
    first_file = first_root / relative_path
    second_file = second_root / relative_path
    first_file.parent.mkdir(parents=True)
    second_file.parent.mkdir(parents=True)
    first_file.touch()
    second_file.touch()

    first_document_path = IngestionPipeline._document_path(
        str(first_file),
        first_root
    )
    second_document_path = IngestionPipeline._document_path(
        str(second_file),
        second_root
    )

    assert first_document_path == second_document_path == "regional/guide.pdf"
    assert (
        IngestionPipeline._document_id(str(first_file), first_root)
        == IngestionPipeline._document_id(str(second_file), second_root)
    )


def test_document_path_must_be_inside_configured_root(tmp_path):
    documents_root = tmp_path / "documents"
    outside_file = tmp_path / "outside.pdf"
    documents_root.mkdir()
    outside_file.touch()

    with pytest.raises(ValueError, match="outside the configured documents root"):
        IngestionPipeline._document_path(str(outside_file), documents_root)
