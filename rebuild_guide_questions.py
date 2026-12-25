"""Rebuild the search files of the guide's stored questions and country facts.

Run it with Ollama on, after changing an answer or phrasing in
src/generation/guide_questions_data/questions.json, or a rule in
src/generation/guide_facts.py. Then run the tests.
"""

import hashlib
import json
from pathlib import Path

import numpy as np

from src.config import embedding_model_name, ollama_base_url
from src.embeddings.embedding_service import EmbeddingService
from src.embeddings.ollama_provider import OllamaEmbeddingProvider
from src.generation import guide_facts
from src.generation.guide_questions import DATA


GUIDE_COPY = Path(__file__).parent / "tests" / "guide_index_snapshot.json"


def country_facts() -> list[dict]:
    """Every country rule as a finished sentence, with the page it was found on."""
    chunks = json.loads(GUIDE_COPY.read_text(encoding="utf-8"))
    pages = [(chunk["metadata"]["page"], guide_facts._compact(chunk["text"])) for chunk in chunks]
    facts = []
    for country, rules in guide_facts.RULES.items():
        for topics, _, pattern, english, arabic in rules:
            if pattern is None:
                continue
            for page, text in pages:
                hit = guide_facts._compile(pattern).search(text)
                if hit and guide_facts._ranges_are_ordered(english, hit.groups()):
                    values = tuple(guide_facts._format_number(value) for value in hit.groups())
                    rule = {"text": (english, arabic), "values": values}
                    label = guide_facts.TOPIC_LABELS[topics.split()[0]]
                    fact = {
                        "country": country,
                        "topics": topics.split(),
                        "label": [label[1], label[0]],
                        "page": page,
                        "text": [guide_facts._render(rule, 1), guide_facts._render(rule, 0)],
                    }
                    if all(fact["text"] != known["text"] or country != known["country"] for known in facts):
                        facts.append(fact)
                    break
    return facts


def _digest(texts: list[str]) -> str:
    return hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()


def _save(name: str, data: dict) -> None:
    (DATA / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def main(embed=None) -> None:
    model = embedding_model_name().removesuffix(":latest")
    if embed is None:
        embed = EmbeddingService(
            provider=OllamaEmbeddingProvider(model=embedding_model_name(), base_url=ollama_base_url())
        ).generate_embeddings

    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    phrasings = [text for item in questions["questions"] for text in item["phrasings"]]
    facts = country_facts()
    labelled = [f"{fact['label'][n]}: {fact['text'][n]}" for fact in facts for n in (0, 1)]

    # Both are computed before anything is written.
    vectors = []
    for texts in (phrasings, labelled):
        values = np.asarray(embed(texts), dtype="float32")
        vectors.append((values / np.linalg.norm(values, axis=1, keepdims=True)).astype("float16"))

    questions.update(embedding_model=model, phrasings_sha256=_digest(phrasings))
    _save("questions.json", questions)
    _save("facts.json", {
        "sha256": _digest([text for fact in facts for text in fact["text"]]),
        "facts": facts,
    })
    np.save(DATA / "vectors.npy", vectors[0])
    np.save(DATA / "fact_vectors.npy", vectors[1])
    print(f"Rebuilt {len(phrasings)} phrasings and {len(facts)} facts. Now run the tests.")


if __name__ == "__main__":
    main()
