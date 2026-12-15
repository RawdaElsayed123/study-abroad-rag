import math
import logging
import requests
import time

from src.embeddings.base import BaseEmbeddingProvider
from src.config import (
    EMBEDDING_DIMENSIONS,
    embedding_batch_size,
    embedding_model_name,
    ollama_base_url,
)

logger = logging.getLogger(__name__)


class OllamaEmbeddingProvider(BaseEmbeddingProvider):

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        batch_size: int | None = None,
        expected_dimensions: int = EMBEDDING_DIMENSIONS,
        timeout: int = 120
    ):
        self.model = model or embedding_model_name()
        self.base_url = (base_url or ollama_base_url()).rstrip("/")
        self.batch_size = (
            embedding_batch_size()
            if batch_size is None
            else batch_size
        )
        self.expected_dimensions = expected_dimensions
        self.timeout = timeout

        if self.batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")
        if self.expected_dimensions <= 0:
            raise ValueError("expected_dimensions must be greater than zero")
        if self.timeout <= 0:
            raise ValueError("timeout must be greater than zero")

    def _request_embeddings(self, texts: list[str]) -> list[list[float]]:
        started = time.perf_counter()
        try:
            response = requests.post(
                f"{self.base_url}/api/embed",
                json={
                    "model": self.model,
                    "input": texts,
                    "keep_alive": "10m",
                },
                timeout=(10, self.timeout)
            )
            response.raise_for_status()
        except requests.Timeout as error:
            logger.error(
                "Ollama embedding timed out model=%s batch_size=%d "
                "elapsed_seconds=%.3f",
                self.model,
                len(texts),
                time.perf_counter() - started,
            )
            raise RuntimeError(
                f"Ollama embedding request for model '{self.model}' timed "
                f"out at {self.base_url}. Reduce the batch size or increase "
                "the request timeout."
            ) from error
        except requests.HTTPError as error:
            response = error.response
            if response is not None and response.status_code == 404:
                raise RuntimeError(
                    f"Ollama embedding model '{self.model}' was not found. "
                    f"Run 'ollama pull {self.model}' and retry."
                ) from error
            raise RuntimeError(
                f"Ollama embedding request failed for model '{self.model}': "
                f"{error}"
            ) from error
        except requests.RequestException as error:
            logger.exception(
                "Ollama embedding request failed model=%s batch_size=%d "
                "elapsed_seconds=%.3f",
                self.model,
                len(texts),
                time.perf_counter() - started,
            )
            raise RuntimeError(
                f"Unable to reach Ollama at {self.base_url} for embedding "
                f"model '{self.model}'. Check OLLAMA_BASE_URL and that "
                "Ollama is running."
            ) from error

        try:
            payload = response.json()
        except ValueError as error:
            raise RuntimeError(
                "Ollama returned invalid JSON for an embedding request."
            ) from error

        if not isinstance(payload, dict):
            raise RuntimeError("Ollama returned an invalid embedding response.")

        embeddings = payload.get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            actual_count = len(embeddings) if isinstance(embeddings, list) else 0
            raise RuntimeError(
                f"Ollama returned {actual_count} embeddings for "
                f"{len(texts)} input texts."
            )

        validated = []
        for index, vector in enumerate(embeddings):
            if (
                not isinstance(vector, list)
                or len(vector) != self.expected_dimensions
            ):
                actual_dimensions = len(vector) if isinstance(vector, list) else 0
                raise RuntimeError(
                    f"Embedding {index} has {actual_dimensions} dimensions; "
                    f"expected {self.expected_dimensions}."
                )

            if any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                for value in vector
            ):
                raise RuntimeError(
                    f"Embedding {index} contains a non-finite or "
                    "non-numeric value."
                )

            validated.append([float(value) for value in vector])

        logger.info(
            "Ollama embedding complete model=%s batch_size=%d "
            "elapsed_seconds=%.3f",
            self.model,
            len(texts),
            time.perf_counter() - started,
        )
        return validated

    def embed(self, text: str) -> list[float]:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Text cannot be empty")

        return self._request_embeddings([text])[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:

        if not texts:
            return []

        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("Texts cannot contain empty strings")

        embeddings = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            embeddings.extend(self._request_embeddings(batch))

        return embeddings