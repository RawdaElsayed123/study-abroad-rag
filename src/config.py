import os


DEFAULT_GENERATION_MODEL = "qwen2.5:3b-instruct"
DEFAULT_EMBEDDING_MODEL = "bge-m3"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_EMBEDDING_BATCH_SIZE = 16
DEFAULT_MAX_GENERATION_CONTEXT_CHUNKS = 4
# The only indexed document that user-facing questions may search. The vector
# collection can also hold unrelated files, which must never reach an answer.
OFFICIAL_GUIDE_SOURCE = "guide.pdf"
EMBEDDING_DIMENSIONS = 1024


def _environment_value(name: str, default: str) -> str:
    value = os.getenv(name)

    if value is None:
        return default

    value = value.strip()

    if not value:
        raise ValueError(f"{name} cannot be empty")

    return value


def generation_model_name() -> str:
    return _environment_value(
        "OLLAMA_GENERATION_MODEL",
        DEFAULT_GENERATION_MODEL
    )


def embedding_model_name() -> str:
    return _environment_value(
        "OLLAMA_EMBEDDING_MODEL",
        DEFAULT_EMBEDDING_MODEL
    )


def ollama_base_url() -> str:
    return _environment_value(
        "OLLAMA_BASE_URL",
        DEFAULT_OLLAMA_BASE_URL
    ).rstrip("/")


def embedding_batch_size() -> int:
    value = os.getenv("OLLAMA_EMBED_BATCH_SIZE")

    if value is None:
        return DEFAULT_EMBEDDING_BATCH_SIZE

    try:
        batch_size = int(value)
    except ValueError as error:
        raise ValueError(
            "OLLAMA_EMBED_BATCH_SIZE must be a positive integer"
        ) from error

    if batch_size <= 0:
        raise ValueError(
            "OLLAMA_EMBED_BATCH_SIZE must be a positive integer"
        )

    return batch_size


def generation_context_chunk_limit() -> int:
    value = os.getenv("RAG_MAX_CONTEXT_CHUNKS")
    if value is None:
        return DEFAULT_MAX_GENERATION_CONTEXT_CHUNKS

    try:
        chunk_limit = int(value)
    except ValueError as error:
        raise ValueError(
            "RAG_MAX_CONTEXT_CHUNKS must be a positive integer"
        ) from error

    if chunk_limit <= 0:
        raise ValueError(
            "RAG_MAX_CONTEXT_CHUNKS must be a positive integer"
        )

    return chunk_limit
