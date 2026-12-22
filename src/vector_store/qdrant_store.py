
import logging
from qdrant_client import QdrantClient, models
from uuid import uuid4, uuid5, NAMESPACE_DNS


logger = logging.getLogger(__name__)


class QdrantStore:

    def __init__(
        self,
        collection_name: str = "rag_documents",
        # Not "localhost": Qdrant listens on IPv4 loopback only, and Windows
        # tries IPv6 first, adding two seconds to every connection.
        url: str = "http://127.0.0.1:6333",
        vector_size: int = 1024
    ):
        self.collection_name = collection_name
        self.vector_size = vector_size

        self.client = QdrantClient(url=url)

    @staticmethod
    def _point_id(chunk_id: str, generation_id: str | None = None) -> str:
        identity = (
            f"{generation_id}:{chunk_id}"
            if generation_id
            else chunk_id
        )
        return str(uuid5(NAMESPACE_DNS, identity))

    @staticmethod
    def _metadata(payload: dict) -> dict:
        return {
            key: value
            for key, value in payload.items()
            if key not in {"chunk_id", "text"}
        }

    def _point_to_chunk(self, point) -> dict | None:
        payload = getattr(point, "payload", None)
        point_id = getattr(point, "id", "unknown")

        if not isinstance(payload, dict):
            logger.warning(
                "Skipping Qdrant point %s with missing or invalid payload",
                point_id
            )
            return None

        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            logger.warning(
                "Skipping Qdrant point %s with missing or invalid text",
                point_id
            )
            return None

        chunk_id = payload.get("chunk_id")
        if not isinstance(chunk_id, str) or not chunk_id:
            chunk_id = str(point_id)
            logger.warning(
                "Qdrant point %s has no valid chunk_id; using its point ID",
                point_id
            )

        return {
            "chunk_id": chunk_id,
            "text": text,
            "metadata": self._metadata(payload)
        }

    def create_collection(self) -> None:

        collections = self.client.get_collections().collections

        collection_exists = any(
            collection.name == self.collection_name
            for collection in collections
        )

        if not collection_exists:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self.vector_size,
                    distance=models.Distance.COSINE
                )
            )

        # Create text index for full-text search
        collection_info = self.client.get_collection(
            collection_name=self.collection_name
        )

        vectors = collection_info.config.params.vectors
        if not isinstance(vectors, models.VectorParams):
            raise RuntimeError(
                f"Qdrant collection '{self.collection_name}' must use a "
                "single unnamed dense vector."
            )
        if vectors.size != self.vector_size:
            raise RuntimeError(
                f"Qdrant collection '{self.collection_name}' uses vectors "
                f"of size {vectors.size}, but this application requires "
                f"{self.vector_size}."
            )

        payload_indexes = collection_info.payload_schema or {}

        if "text" not in payload_indexes:
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="text",
                field_schema=models.TextIndexParams(
                    type=models.TextIndexType.TEXT,
                    tokenizer=models.TokenizerType.WORD,
                    min_token_len=2,
                    max_token_len=20,
                    lowercase=True
                ),
                wait=True
            )

    def add_chunks(
        self,
        chunks: list[dict],
        embeddings: list[list[float]],
        generation_id: str | None = None
    ) -> None:

        if len(chunks) != len(embeddings):
            raise ValueError(
                "Number of chunks must match number of embeddings"
            )

        if not chunks:
            return

        points = []

        for chunk, embedding in zip(chunks, embeddings):

            if len(embedding) != self.vector_size:
                raise ValueError(
                    f"Expected vector size {self.vector_size}, "
                    f"got {len(embedding)}"
                )

            point_id = self._point_id(
                chunk["chunk_id"],
                generation_id
            )

            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=embedding,
                    payload={
                        "chunk_id": chunk["chunk_id"],
                        "text": chunk["text"],
                        **chunk["metadata"]
                    }
                )
            )

        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True
        )

    def replace_source(
        self,
        source: str,
        chunks: list[dict],
        embeddings: list[list[float]],
        document_id: str | None = None,
        document_path: str | None = None
    ) -> None:

        if len(chunks) != len(embeddings):
            raise ValueError(
                "Number of chunks must match number of embeddings"
            )

        # Validate all new data before modifying Qdrant.
        for chunk, embedding in zip(chunks, embeddings):

            if len(embedding) != self.vector_size:
                raise ValueError(
                    f"Expected vector size {self.vector_size}, "
                    f"got {len(embedding)}"
                )

            if chunk["metadata"]["source"] != source:
                raise ValueError(
                    "All chunks must belong to the specified source"
                )

            if (
                document_id is not None
                and chunk["metadata"].get("document_id") != document_id
            ):
                raise ValueError(
                    "All chunks must belong to the specified document_id"
                )

            if (
                document_path is not None
                and chunk["metadata"].get("document_path") != document_path
            ):
                raise ValueError(
                    "All chunks must belong to the specified document_path"
                )

            if not chunk.get("chunk_id") or not chunk.get("text"):
                raise ValueError(
                    "Every chunk must have a chunk_id and text"
                )

        # Source is retained as the display filename. It also lets us find
        # legacy payloads that predate stable document IDs.
        source_points = []
        offset = None

        while True:
            records, offset = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="source",
                            match=models.MatchValue(value=source)
                        )
                    ]
                ),
                limit=100,
                offset=offset,
                with_payload=True,
                with_vectors=True
            )

            source_points.extend(records)

            if offset is None:
                break

        source_records = []
        for point in source_points:
            payload = point.payload or {}
            if payload.get("source") == source:
                source_records.append((point, payload))

        if document_id is None:
            old_points = [point for point, _ in source_records]
        else:
            other_document_exists = any(
                (
                    payload.get("document_id") is not None
                    and payload.get("document_id") != document_id
                )
                or (
                    document_path is not None
                    and payload.get("document_path") is not None
                    and payload.get("document_path") != document_path
                )
                for _, payload in source_records
            )

            old_points = []
            for point, payload in source_records:
                stored_document_id = payload.get("document_id")
                stored_document_path = payload.get("document_path")

                if stored_document_id == document_id:
                    old_points.append(point)
                elif (
                    stored_document_path is not None
                    and document_path is not None
                    and stored_document_path == document_path
                ):
                    old_points.append(point)
                elif (
                    stored_document_id is None
                    and stored_document_path is None
                    and not other_document_exists
                ):
                    # The old source-only format keyed documents by filename.
                    # Adopt those records only when no same-name document
                    # with a distinct identity makes the match ambiguous.
                    old_points.append(point)

        generation_id = uuid4().hex
        new_point_ids = [
            self._point_id(chunk["chunk_id"], generation_id)
            for chunk in chunks
        ]

        try:
            if chunks:
                self.add_chunks(
                    chunks,
                    embeddings,
                    generation_id=generation_id
                )
        except Exception as insertion_error:
            if new_point_ids:
                try:
                    self._delete_point_ids(new_point_ids)
                except Exception as cleanup_error:
                    raise RuntimeError(
                        "New source insertion failed and partial points "
                        f"could not be cleaned up: {cleanup_error}"
                    ) from insertion_error
            raise

        old_point_ids = [point.id for point in old_points]
        try:
            if old_point_ids:
                self._delete_point_ids(old_point_ids)
        except Exception as deletion_error:
            rollback_errors = []

            if new_point_ids:
                try:
                    self._delete_point_ids(new_point_ids)
                except Exception as cleanup_error:
                    rollback_errors.append(
                        f"new-point cleanup failed: {cleanup_error}"
                    )

            if old_points:
                try:
                    self.client.upsert(
                        collection_name=self.collection_name,
                        points=[
                            models.PointStruct(
                                id=point.id,
                                vector=point.vector,
                                payload=point.payload
                            )
                            for point in old_points
                        ],
                        wait=True
                    )
                except Exception as restore_error:
                    rollback_errors.append(
                        f"old-point restoration failed: {restore_error}"
                    )

            if rollback_errors:
                raise RuntimeError(
                    "Source replacement failed and rollback was incomplete: "
                    + "; ".join(rollback_errors)
                ) from deletion_error
            raise

    def _delete_point_ids(self, point_ids: list) -> None:
        for start in range(0, len(point_ids), 500):
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.PointIdsList(
                    points=point_ids[start:start + 500]
                ),
                wait=True
            )

    def search(
        self,
        query_embedding: list[float],
        limit: int = 5,
        source: str | None = None
    ) -> list[dict]:

        if len(query_embedding) != self.vector_size:
            raise ValueError(
                f"Expected vector size {self.vector_size}, "
                f"got {len(query_embedding)}"
            )

        if limit <= 0:
            raise ValueError("Limit must be greater than zero")

        results = self.client.query_points(
            collection_name=self.collection_name,
            query=query_embedding,
            limit=limit,
            with_payload=True,
            query_filter=(
                models.Filter(
                    must=[
                        models.FieldCondition(
                            key="source",
                            match=models.MatchValue(value=source)
                        )
                    ]
                )
                if source is not None
                else None
            )
        ).points

        chunks = []
        for point in results:
            chunk = self._point_to_chunk(point)
            if chunk is not None:
                chunk["score"] = point.score
                chunks.append(chunk)
        return chunks

    def search_by_text(
        self,
        text: str,
        limit: int = 10,
        source: str | None = None
    ) -> list[dict]:

        if not text.strip():
            raise ValueError("Search text cannot be empty")

        if limit <= 0:
            raise ValueError("Limit must be greater than zero")

        conditions = [
            models.FieldCondition(
                key="text",
                match=models.MatchText(text=text)
            )
        ]
        if source is not None:
            conditions.append(
                models.FieldCondition(
                    key="source",
                    match=models.MatchValue(value=source)
                )
            )

        results, _ = self.client.scroll(
            collection_name=self.collection_name,
            scroll_filter=models.Filter(must=conditions),
            limit=limit,
            with_payload=True,
            with_vectors=False
        )

        chunks = []
        for point in results:
            chunk = self._point_to_chunk(point)
            if chunk is not None:
                chunks.append(chunk)
        return chunks

    def get_all_chunks(self) -> list[dict]:

        all_chunks = []

        records, next_offset = self.client.scroll(
            collection_name=self.collection_name,
            limit=100,
            with_payload=True,
            with_vectors=False
        )

        while True:

            for point in records:
                chunk = self._point_to_chunk(point)
                if chunk is not None:
                    all_chunks.append(chunk)

            if next_offset is None:
                break

            records, next_offset = self.client.scroll(
                collection_name=self.collection_name,
                limit=100,
                offset=next_offset,
                with_payload=True,
                with_vectors=False
            )

        return all_chunks
