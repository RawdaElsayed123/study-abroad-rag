import hashlib
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable

from src.embeddings.embedding_service import EmbeddingService
from src.query_normalization import prepare_retrieval_query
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
        self._embedding_cache: OrderedDict[str, tuple[float, ...]] = OrderedDict()
        self._embedding_cache_lock = threading.Lock()
        self._embedding_cache_limit = 64

    def _query_embedding(self, query: str) -> tuple[list[float], bool]:
        cache_key = hashlib.sha256(query.encode("utf-8")).hexdigest()
        with self._embedding_cache_lock:
            cached = self._embedding_cache.get(cache_key)
            if cached is not None:
                self._embedding_cache.move_to_end(cache_key)
                return list(cached), True

        embedding = self.embedding_service.generate_embedding(query)
        cached_embedding = tuple(float(value) for value in embedding)
        with self._embedding_cache_lock:
            self._embedding_cache[cache_key] = cached_embedding
            self._embedding_cache.move_to_end(cache_key)
            while len(self._embedding_cache) > self._embedding_cache_limit:
                self._embedding_cache.popitem(last=False)
        return list(cached_embedding), False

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
        cache_hit = False
        try:
            query_embedding, cache_hit = self._query_embedding(
                prepare_retrieval_query(query)
            )
        finally:
            logger.info(
                "retrieval_stage=embedding elapsed_seconds=%.3f cache_hit=%s",
                time.perf_counter() - embedding_started,
                cache_hit,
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
