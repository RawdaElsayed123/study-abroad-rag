"""Load the approved, tested copy of the guide into an empty Qdrant.

Run once after installation. The PDF itself is not processed: today's
extraction code splits it differently from the copy the answers were tested on.
"""

import json
from pathlib import Path

from src.application import RAGApplication


APPROVED_COPY = Path(__file__).parent / "tests" / "guide_index_snapshot.json"


def _comparable(chunks: list[dict]) -> list[tuple]:
    return sorted(
        (chunk["chunk_id"], chunk["text"], sorted(chunk["metadata"].items()))
        for chunk in chunks
    )


def main() -> None:
    approved = json.loads(APPROVED_COPY.read_text(encoding="utf-8"))
    app = RAGApplication()
    app.initialize()
    if app.documents_count:
        raise SystemExit(
            f"Qdrant already holds {app.documents_count} sections. Nothing was changed."
        )

    vectors = app.embedding_service.generate_embeddings(
        [chunk["text"] for chunk in approved]
    )
    app.vector_store.add_chunks(approved, vectors)

    if _comparable(app.vector_store.get_all_chunks()) != _comparable(approved):
        raise SystemExit("The loaded sections differ from the approved copy. Do not use this index.")
    print(f"Loaded and checked {len(approved)} guide sections. Restart the API if it is running.")


if __name__ == "__main__":
    main()
