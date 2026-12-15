import pytest
import requests

from src.embeddings.ollama_provider import OllamaEmbeddingProvider


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError(f"HTTP {self.status_code}")
            error.response = self
            raise error

    def json(self):
        return self.payload


def _vector(value, dimensions=2):
    return [value] * dimensions


def test_embed_batch_sends_bounded_batches(monkeypatch):
    requests_seen = []

    def fake_post(url, json, timeout):
        requests_seen.append(json["input"])
        return FakeResponse({
            "embeddings": [
                _vector(index)
                for index, _ in enumerate(json["input"])
            ]
        })

    monkeypatch.setattr(
        "src.embeddings.ollama_provider.requests.post",
        fake_post
    )
    provider = OllamaEmbeddingProvider(
        batch_size=2,
        expected_dimensions=2
    )

    result = provider.embed_batch(["one", "two", "three", "four", "five"])

    assert requests_seen == [["one", "two"], ["three", "four"], ["five"]]
    assert len(result) == 5


def test_embed_batch_sends_keep_alive_to_avoid_cold_reload(monkeypatch):
    payloads = []

    def fake_post(url, json, timeout):
        payloads.append(json)
        return FakeResponse({
            "embeddings": [_vector(1.0) for _ in json["input"]]
        })

    monkeypatch.setattr("src.embeddings.ollama_provider.requests.post", fake_post)
    provider = OllamaEmbeddingProvider(expected_dimensions=2)

    provider.embed("What are tuition fees in Spain for bachelor's students?")

    assert payloads[0]["keep_alive"] == "10m"


def test_embed_batch_rejects_response_count_mismatch(monkeypatch):
    monkeypatch.setattr(
        "src.embeddings.ollama_provider.requests.post",
        lambda *args, **kwargs: FakeResponse({
            "embeddings": [_vector(1)]
        })
    )
    provider = OllamaEmbeddingProvider(expected_dimensions=2)

    with pytest.raises(RuntimeError, match="1 embeddings for 2 input texts"):
        provider.embed_batch(["one", "two"])


def test_embed_batch_rejects_wrong_vector_dimensions(monkeypatch):
    monkeypatch.setattr(
        "src.embeddings.ollama_provider.requests.post",
        lambda *args, **kwargs: FakeResponse({
            "embeddings": [[1.0, 2.0, 3.0]]
        })
    )
    provider = OllamaEmbeddingProvider(expected_dimensions=2)

    with pytest.raises(RuntimeError, match="expected 2"):
        provider.embed("one")


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), "1", True])
def test_embed_batch_rejects_invalid_vector_values(monkeypatch, invalid):
    monkeypatch.setattr(
        "src.embeddings.ollama_provider.requests.post",
        lambda *args, **kwargs: FakeResponse({
            "embeddings": [[invalid, 2.0]]
        })
    )
    provider = OllamaEmbeddingProvider(expected_dimensions=2)

    with pytest.raises(RuntimeError, match="non-finite or non-numeric"):
        provider.embed("one")


def test_embedding_timeout_has_actionable_error(monkeypatch):
    def fail_request(*args, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(
        "src.embeddings.ollama_provider.requests.post",
        fail_request
    )
    provider = OllamaEmbeddingProvider(expected_dimensions=2)

    with pytest.raises(RuntimeError, match="Reduce the batch size"):
        provider.embed("one")


def test_missing_embedding_model_has_pull_guidance(monkeypatch):
    monkeypatch.setattr(
        "src.embeddings.ollama_provider.requests.post",
        lambda *args, **kwargs: FakeResponse({}, status_code=404)
    )
    provider = OllamaEmbeddingProvider(
        model="bge-m3",
        expected_dimensions=2
    )

    with pytest.raises(RuntimeError, match="ollama pull bge-m3"):
        provider.embed("one")


def test_embedding_connection_failure_has_actionable_error(monkeypatch):
    def fail_request(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(
        "src.embeddings.ollama_provider.requests.post",
        fail_request
    )
    provider = OllamaEmbeddingProvider(expected_dimensions=2)

    with pytest.raises(RuntimeError, match="Check OLLAMA_BASE_URL"):
        provider.embed("one")
