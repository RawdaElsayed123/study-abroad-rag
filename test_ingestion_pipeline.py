import uuid
import pytest

from reportlab.pdfgen import canvas

from src.embeddings.base import BaseEmbeddingProvider
from src.embeddings.embedding_service import EmbeddingService
from src.vector_store.qdrant_store import QdrantStore
from src.ingestion_pipeline import IngestionPipeline

pytestmark = pytest.mark.integration


# Mock Embedding Provider
class MockEmbeddingProvider(BaseEmbeddingProvider):

    def embed(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [
            [0.1, 0.2, 0.3]
            for _ in texts
        ]


@pytest.fixture
def pipeline(tmp_path):

    collection_name = f"rag_ingestion_test_{uuid.uuid4().hex[:8]}"

    provider = MockEmbeddingProvider()
    embedding_service = EmbeddingService(provider)

    vector_store = QdrantStore(
        collection_name=collection_name,
        vector_size=3
    )

    vector_store.create_collection()

    ingestion_pipeline = IngestionPipeline(
        embedding_service=embedding_service,
        vector_store=vector_store,
        documents_root=tmp_path
    )

    yield ingestion_pipeline, vector_store

    vector_store.client.delete_collection(
        collection_name=collection_name
    )

    vector_store.client.close()


@pytest.fixture
def sample_pdf(tmp_path):

    pdf_path = tmp_path / "sample.pdf"

    pdf = canvas.Canvas(str(pdf_path))

    pdf.drawString(
        100,
        750,
        "Scholarships help students study abroad."
    )

    pdf.drawString(
        100,
        720,
        "Students must prepare the required documents."
    )

    pdf.save()

    return str(pdf_path)


@pytest.fixture
def empty_pdf(tmp_path):

    pdf_path = tmp_path / "empty.pdf"

    pdf = canvas.Canvas(str(pdf_path))
    pdf.save()

    return str(pdf_path)


def test_ingest_pdf_returns_success(
    pipeline,
    sample_pdf
):

    ingestion_pipeline, _ = pipeline

    result = ingestion_pipeline.ingest_pdf(sample_pdf)

    assert result["status"] == "Success"
    assert result["source"] == "sample.pdf"
    assert result["pages"] == 1
    assert result["chunks"] > 0


def test_ingest_pdf_stores_chunks(
    pipeline,
    sample_pdf
):

    ingestion_pipeline, vector_store = pipeline

    result = ingestion_pipeline.ingest_pdf(sample_pdf)

    count = vector_store.client.count(
        collection_name=vector_store.collection_name,
        exact=True
    )

    assert count.count == result["chunks"]


def test_ingest_empty_pdf(
    pipeline,
    empty_pdf
):

    ingestion_pipeline, vector_store = pipeline

    result = ingestion_pipeline.ingest_pdf(empty_pdf)

    assert result["status"] == "No text found"
    assert result["chunks"] == 0

    count = vector_store.client.count(
        collection_name=vector_store.collection_name,
        exact=True
    )

    assert count.count == 0


def test_ingest_pdf_file_not_found(pipeline, tmp_path):

    ingestion_pipeline, _ = pipeline

    with pytest.raises(FileNotFoundError):
        ingestion_pipeline.ingest_pdf(str(tmp_path / "nonexistent.pdf"))

def test_reingesting_pdf_replaces_old_chunks(
    pipeline,
    sample_pdf,
):
    ingestion_pipeline, vector_store = pipeline

    # First ingestion
    first_result = ingestion_pipeline.ingest_pdf(sample_pdf)

    first_count = vector_store.client.count(
        collection_name=vector_store.collection_name,
        exact=True
    ).count

    assert first_count == first_result["chunks"]

    # Update the same file path so it retains the same document identity.
    pdf = canvas.Canvas(sample_pdf)

    pdf.drawString(
        100,
        750,
        "Updated document with completely new content."
    )

    pdf.save()

    # Second ingestion
    second_result = ingestion_pipeline.ingest_pdf(sample_pdf)

    stored_chunks = vector_store.get_all_chunks()

    # Only the updated source chunks should remain
    assert len(stored_chunks) == second_result["chunks"]

    assert all(
        chunk["metadata"]["source"] == "sample.pdf"
        for chunk in stored_chunks
    )

    assert all(
        "Updated document" in chunk["text"]
        for chunk in stored_chunks
    )


def test_embedding_failure_preserves_old_chunks(
    pipeline,
    sample_pdf,
    monkeypatch
):
    ingestion_pipeline, vector_store = pipeline

    # First ingestion succeeds.
    ingestion_pipeline.ingest_pdf(sample_pdf)

    old_chunks = vector_store.get_all_chunks()

    assert len(old_chunks) > 0

    # Simulate embedding failure during re-ingestion.
    def failing_embeddings(texts):
        raise RuntimeError("Simulated embedding failure")

    monkeypatch.setattr(
        ingestion_pipeline.embedding_service,
        "generate_embeddings",
        failing_embeddings
    )

    with pytest.raises(RuntimeError):
        ingestion_pipeline.ingest_pdf(sample_pdf)

    # Old chunks must remain unchanged.
    current_chunks = vector_store.get_all_chunks()

    old_by_id = {
        chunk["chunk_id"]: chunk
        for chunk in old_chunks
    }

    current_by_id = {
        chunk["chunk_id"]: chunk
        for chunk in current_chunks
    }

    assert current_by_id == old_by_id



def test_qdrant_failure_preserves_old_chunks(
    pipeline,
    sample_pdf,
    monkeypatch
):
    ingestion_pipeline, vector_store = pipeline

    # First ingestion succeeds.
    ingestion_pipeline.ingest_pdf(sample_pdf)

    old_chunks = vector_store.get_all_chunks()
    assert len(old_chunks) > 0

    # Simulate Qdrant failure.
    def failing_replace_source(
        source,
        chunks,
        embeddings,
        document_id=None,
        document_path=None
    ):
        raise RuntimeError("Simulated Qdrant failure")

    monkeypatch.setattr(
        vector_store,
        "replace_source",
        failing_replace_source
    )

    with pytest.raises(RuntimeError, match="Simulated Qdrant failure"):
        ingestion_pipeline.ingest_pdf(sample_pdf)

    # Old chunks must remain unchanged.
    current_chunks = vector_store.get_all_chunks()

    assert current_chunks == old_chunks
