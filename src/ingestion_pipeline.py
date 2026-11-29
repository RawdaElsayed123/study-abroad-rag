from pathlib import Path
import hashlib
import math
import os
import unicodedata

from src.pdf_loader import load_pdf
from src.chunker import create_chunks
from src.embeddings.embedding_service import EmbeddingService
from src.vector_store.qdrant_store import QdrantStore


class IngestionPipeline:

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: QdrantStore,
        documents_root: str | Path | None = None
    ):
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        configured_root = (
            documents_root
            or os.getenv("RAG_DOCUMENTS_ROOT")
            or Path.cwd()
        )
        self.documents_root = Path(configured_root).expanduser().resolve()

    def ingest_pdf(self, file_path: str) -> dict:

        source = Path(file_path).name
        document_path = self._document_path(
            file_path,
            self.documents_root
        )
        document_id = self._document_id(
            file_path,
            self.documents_root
        )

        # 1. Extract text from PDF
        pages = load_pdf(file_path)

        # 2. Split extracted text into chunks
        chunks = create_chunks(
            pages,
            source,
            document_id=document_id
        )
        for chunk in chunks:
            chunk["metadata"]["document_path"] = document_path

        if not chunks:
            return {
                "source": source,
                "pages": len(pages),
                "chunks": 0,
                "status": "No text found"
            }

        # 3. Generate embeddings
        texts = [
            chunk["text"]
            for chunk in chunks
        ]

        embeddings = self.embedding_service.generate_embeddings(texts)

        if len(embeddings) != len(chunks):
            raise RuntimeError(
                f"Generated {len(embeddings)} embeddings for "
                f"{len(chunks)} chunks; refusing to replace stored source."
            )

        expected_dimensions = self.vector_store.vector_size
        for index, embedding in enumerate(embeddings):
            if len(embedding) != expected_dimensions:
                raise ValueError(
                    f"Embedding {index} has {len(embedding)} dimensions; "
                    f"expected {expected_dimensions}."
                )
            if any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                for value in embedding
            ):
                raise ValueError(
                    f"Embedding {index} contains a non-finite or "
                    "non-numeric value."
                )

        # 4. Store chunks and embeddings in Qdrant
        self.vector_store.replace_source(
            source,
            chunks,
            embeddings,
            document_id=document_id,
            document_path=document_path
        )

        return {
            "source": source,
            "pages": len(pages),
            "chunks": len(chunks),
            "status": "Success"
        }

    @staticmethod
    def _document_path(
        file_path: str,
        documents_root: str | Path
    ) -> str:
        resolved_file = Path(file_path).expanduser().resolve()
        resolved_root = Path(documents_root).expanduser().resolve()

        try:
            relative_path = resolved_file.relative_to(resolved_root)
        except ValueError as error:
            raise ValueError(
                f"PDF path '{resolved_file}' is outside the configured "
                f"documents root '{resolved_root}'. Set RAG_DOCUMENTS_ROOT "
                "or pass documents_root when creating IngestionPipeline."
            ) from error

        if not relative_path.parts:
            raise ValueError(
                "The PDF path must identify a file inside the documents root."
            )

        return unicodedata.normalize("NFC", relative_path.as_posix())

    @staticmethod
    def _document_id(
        file_path: str,
        documents_root: str | Path | None = None
    ) -> str:
        configured_root = (
            documents_root
            or os.getenv("RAG_DOCUMENTS_ROOT")
            or Path.cwd()
        )
        document_path = IngestionPipeline._document_path(
            file_path,
            configured_root
        )
        digest = hashlib.sha256(
            f"document-path-v1:{document_path}".encode("utf-8")
        ).hexdigest()
        return f"doc_{digest}"
