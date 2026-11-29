import logging
import time
from collections.abc import Callable

from src.embeddings.embedding_service import EmbeddingService
from src.vector_store.qdrant_store import QdrantStore


logger = logging.getLogger(__name__)


class DenseRetriever:

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: QdrantStore
    ):

        self.embedding_service = embedding_service
        self.vector_store = vector_store

    def search(
        self,
        query: str,
        limit: int = 5,
        source: str | None = None,
        progress_callback: Callable[[str], None] | None = None,
    ) -> list[dict]:

        if not query.strip():
            raise ValueError("Query cannot be empty")

        if limit <= 0:
            raise ValueError("Limit must be greater than zero")

        # 1. Convert query into embedding
        if progress_callback is not None:
            progress_callback("embedding")
        embedding_started = time.perf_counter()
        try:
            query_embedding = self.embedding_service.generate_embedding(
                query
            )
        finally:
            logger.info(
                "retrieval_stage=embedding elapsed_seconds=%.3f",
                time.perf_counter() - embedding_started,
            )

        # 2. Search in Qdrant
        if progress_callback is not None:
            progress_callback("dense_retrieval")
        dense_started = time.perf_counter()
        try:
            if source is None:
                results = self.vector_store.search(
                    query_embedding=query_embedding,
                    limit=limit
                )
            else:
                results = self.vector_store.search(
                    query_embedding=query_embedding,
                    limit=limit,
                    source=source
                )
        finally:
            logger.info(
                "retrieval_stage=dense_search elapsed_seconds=%.3f",
                time.perf_counter() - dense_started,
            )

        return results