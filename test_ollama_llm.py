import pytest
import requests

from src.generation.ollama_llm import (
    OllamaGenerationTimeout,
    OllamaLLM,
)
from src.config import embedding_model_name


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


def test_generation_model_defaults_to_qwen2_5_3b_instruct(monkeypatch):
    monkeypatch.delenv("OLLAMA_GENERATION_MODEL", raising=False)

    assert OllamaLLM().model == "qwen2.5:3b-instruct"
    assert OllamaLLM().num_predict == 512


def test_generation_model_can_be_configured_with_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_GENERATION_MODEL", "qwen3:8b")

    assert OllamaLLM().model == "qwen3:8b"


def test_embedding_model_remains_bge_m3_by_default(monkeypatch):
    monkeypatch.delenv("OLLAMA_EMBEDDING_MODEL", raising=False)

    assert embedding_model_name() == "bge-m3"


def test_verify_model_available_accepts_installed_model(monkeypatch):
    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.get",
        lambda *args, **kwargs: FakeResponse({
            "models": [{"name": "qwen2.5:3b-instruct"}]
        })
    )

    OllamaLLM().verify_model_available()


def test_verify_model_available_reports_missing_model(monkeypatch):
    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.get",
        lambda *args, **kwargs: FakeResponse({
            "models": [{"name": "bge-m3"}]
        })
    )

    with pytest.raises(
        RuntimeError,
        match="ollama pull qwen2.5:3b-instruct",
    ):
        OllamaLLM().verify_model_available()


def test_verify_model_available_rejects_non_object_json(monkeypatch):
    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.get",
        lambda *args, **kwargs: FakeResponse([])
    )

    with pytest.raises(RuntimeError, match="invalid model list"):
        OllamaLLM().verify_model_available()


def test_verify_model_available_reports_connection_failure(monkeypatch):
    def fail_request(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.get",
        fail_request
    )

    with pytest.raises(RuntimeError, match="Start Ollama"):
        OllamaLLM().verify_model_available()


def test_generate_returns_successful_response(monkeypatch):
    def generate(url, json, timeout):
        assert url.endswith("/api/chat")
        assert json["model"] == "qwen2.5:3b-instruct"
        assert json["messages"] == [
            {"role": "user", "content": "Answer from the Guide."}
        ]
        assert json["options"]["num_predict"] == 512
        assert json["options"]["num_ctx"] == 2560
        assert json["keep_alive"] == "10m"
        return FakeResponse({
            "message": {
                "content": "A grounded answer.",
                "thinking": None,
            },
            "done_reason": "stop",
            "eval_count": 24,
        })

    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.post",
        generate,
    )

    assert OllamaLLM().generate("Answer from the Guide.") == (
        "A grounded answer."
    )


def test_generate_uses_larger_num_ctx_for_long_prompts(monkeypatch):
    seen_ctx = []

    def generate(url, json, timeout):
        seen_ctx.append(json["options"]["num_ctx"])
        return FakeResponse({
            "message": {"content": "A grounded answer."},
            "done_reason": "stop",
        })

    monkeypatch.setattr("src.generation.ollama_llm.requests.post", generate)
    OllamaLLM().generate("x" * 5000)

    assert seen_ctx == [3072]


def test_qwen3_keeps_answer_mode_prefix(monkeypatch):
    def generate(url, json, timeout):
        assert json["model"] == "qwen3:4b"
        assert json["messages"][-1] == {
            "role": "assistant",
            "content": "<think>\n\n</think>\n\n",
        }
        return FakeResponse({
            "message": {"content": "A grounded answer."},
            "done_reason": "stop",
        })

    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.post",
        generate,
    )

    assert OllamaLLM(model="qwen3:4b").generate(
        "Answer from the Guide."
    ) == "A grounded answer."


def test_generate_returns_final_answer_without_thinking_text(monkeypatch):
    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.post",
        lambda *args, **kwargs: FakeResponse({
            "message": {
                "content": (
                    "private reasoning that must not be shown"
                    "</think>\n\nA grounded answer."
                ),
                "thinking": None,
            },
            "done_reason": "stop",
            "eval_count": 110,
        }),
    )

    answer = OllamaLLM().generate("Answer from the Guide.")

    assert answer == "A grounded answer."


def test_language_correction_retains_original_source_evidence(monkeypatch):
    responses = iter([
        {
            "message": {"content": "التأمين الصحي يغطي 30000 يورو."},
            "done_reason": "stop",
        },
        {
            "message": {
                "content": "Health insurance provides 30,000 EUR coverage."
            },
            "done_reason": "stop",
        },
    ])
    requests_seen = []

    def generate(url, json, timeout):
        requests_seen.append(json["messages"][0]["content"])
        return FakeResponse(next(responses))

    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.post",
        generate,
    )

    source_prompt = (
        "USER QUESTION:\nWhat health insurance coverage is required?\n"
        "Source: health insurance must provide €30,000 coverage.\n"
        "FINAL ANSWER:"
    )

    answer = OllamaLLM().generate(source_prompt)

    assert answer == "Health insurance provides 30,000 EUR coverage."
    assert len(requests_seen) == 2
    assert source_prompt in requests_seen[1]
    assert "Preserve the exact scope, category, units and qualifiers" in (
        requests_seen[1]
    )


def test_generate_rejects_reasoning_truncated_before_final_answer(monkeypatch):
    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.post",
        lambda *args, **kwargs: FakeResponse({
            "message": {
                "content": "unfinished reasoning without a final marker",
                "thinking": None,
            },
            "done_reason": "length",
            "eval_count": 512,
        }),
    )

    with pytest.raises(RuntimeError, match="did not complete a final answer"):
        OllamaLLM().generate("Answer from the Guide.")


def test_generate_turns_timeout_into_actionable_error(monkeypatch):
    def timeout(*args, **kwargs):
        raise requests.Timeout("read timed out")

    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.post",
        timeout,
    )

    with pytest.raises(
        OllamaGenerationTimeout,
        match="timed out after 180 seconds",
    ):
        OllamaLLM().generate("Answer from the Guide.")


def test_generate_reports_ollama_connection_failure(monkeypatch):
    def connection_error(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.post",
        connection_error,
    )

    with pytest.raises(RuntimeError, match="Check that Ollama is running"):
        OllamaLLM().generate("Answer from the Guide.")


@pytest.mark.parametrize(
    "payload",
    [
        {"message": {"content": ""}},
        {"message": {"content": None}},
        [],
    ],
)
def test_generate_rejects_empty_or_malformed_responses(monkeypatch, payload):
    monkeypatch.setattr(
        "src.generation.ollama_llm.requests.post",
        lambda *args, **kwargs: FakeResponse(payload),
    )

    with pytest.raises(
        RuntimeError,
        match="did not complete a final answer|malformed",
    ):
        OllamaLLM().generate("Answer from the Guide.")


def test_arabic_answer_with_german_technical_terms_skips_language_rewrite(monkeypatch):
    calls = []

    def generate(url, json, timeout):
        calls.append(json["messages"][0]["content"])
        return FakeResponse({
            "message": {
                "content": (
                    "متطلبات ألمانيا: السنة التحضيرية (Studienkolleg) ثم "
                    "(Feststellungsprüfung)، والتقديم عبر uni-assist، "
                    "والحساب المغلق (Sperrkonto) عبر TLScontact مع VIDEX."
                )
            },
            "done_reason": "stop",
        })

    monkeypatch.setattr("src.generation.ollama_llm.requests.post", generate)

    prompt = (
        "USER QUESTION:\nما هي متطلبات الدراسة في ألمانيا؟\n"
        "FINAL ANSWER:"
    )
    answer = OllamaLLM().generate(prompt)

    assert len(calls) == 1
    assert "Sperrkonto" in answer
    assert "Studienkolleg" in answer
