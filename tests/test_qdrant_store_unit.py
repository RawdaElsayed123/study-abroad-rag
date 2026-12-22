from types import SimpleNamespace

import pytest
from qdrant_client import models

from src.vector_store.qdrant_store import QdrantStore


class InMemoryQdrant:
    def __init__(self):
        self.points = {}
        self.operations = []
        self.fail_next_delete_after_removing = False

    def scroll(self, collection_name, scroll_filter=None, **kwargs):
        records = list(self.points.values())
        if scroll_filter is not None:
            condition = scroll_filter.must[0]
            records = [
                record for record in records
                if record.payload is None
                or record.payload.get(condition.key) == condition.match.value
            ]
        return records, None

    def upsert(self, collection_name, points, wait=True):
        self.operations.append("upsert")
        for point in points:
            self.points[point.id] = SimpleNamespace(
                id=point.id,
                vector=point.vector,
                payload=point.payload
            )

    def delete(self, collection_name, points_selector, wait=True):
        self.operations.append("delete")
        if isinstance(points_selector, models.PointIdsList):
            point_ids = points_selector.points
        else:
            condition = points_selector.filter.must[0]
            point_ids = [
                record.id
                for record in self.points.values()
                if (record.payload or {}).get(condition.key) == condition.match.value
            ]

        for point_id in point_ids:
            self.points.pop(point_id, None)

        if self.fail_next_delete_after_removing:
            self.fail_next_delete_after_removing = False
            raise RuntimeError("simulated delete failure")


def _chunk(text, document_id="doc-a", document_path=None):
    metadata = {
        "source": "guide.pdf",
        "page": 1,
        "chunk_index": 1,
    }
    if document_id is not None:
        metadata["document_id"] = document_id
    if document_path is not None:
        metadata["document_path"] = document_path

    return {
        "chunk_id": f"guide_{text.replace(' ', '_')}",
        "text": text,
        "metadata": metadata,
    }


@pytest.fixture
def store():
    instance = QdrantStore(vector_size=2)
    instance.client = InMemoryQdrant()
    return instance


def test_replace_source_inserts_new_version_before_removing_old(store):
    store.add_chunks([_chunk("old")], [[1.0, 0.0]])
    store.client.operations.clear()

    store.replace_source(
        "guide.pdf",
        [_chunk("new", document_path="guide.pdf")],
        [[0.0, 1.0]],
        document_id="doc-a",
        document_path="guide.pdf"
    )

    assert store.client.operations[0] == "upsert"
    assert store.client.operations[1] == "delete"
    chunks = store.get_all_chunks()
    assert len(chunks) == 1
    assert chunks[0]["text"] == "new"
    assert chunks[0]["metadata"]["document_id"] == "doc-a"


def test_create_collection_rejects_existing_vector_size_mismatch(store):
    store.client = SimpleNamespace(
        get_collections=lambda: SimpleNamespace(
            collections=[SimpleNamespace(name=store.collection_name)]
        ),
        get_collection=lambda **kwargs: SimpleNamespace(
            config=SimpleNamespace(
                params=SimpleNamespace(
                    vectors=models.VectorParams(
                        size=3,
                        distance=models.Distance.COSINE
                    )
                )
            ),
            payload_schema={"text": object()},
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="uses vectors of size 3.*requires 2"
    ):
        store.create_collection()


def test_search_skips_malformed_payloads_and_preserves_valid_results(
    store,
    monkeypatch,
    caplog
):
    points = [
        SimpleNamespace(id="none", payload=None, score=0.9),
        SimpleNamespace(
            id="no-text",
            payload={"chunk_id": "no-text"},
            score=0.8
        ),
        SimpleNamespace(
            id="missing-chunk-id",
            payload={"text": "valid text without metadata"},
            score=0.7
        ),
        SimpleNamespace(
            id="valid",
            payload={
                "chunk_id": "valid-chunk",
                "text": "valid text with metadata",
                "source": "guide.pdf",
                "page": 4,
            },
            score=0.6
        ),
    ]
    monkeypatch.setattr(
        store.client,
        "query_points",
        lambda **kwargs: SimpleNamespace(points=points),
        raising=False
    )

    results = store.search([1.0, 0.0], limit=4)

    assert results == [
        {
            "chunk_id": "missing-chunk-id",
            "text": "valid text without metadata",
            "metadata": {},
            "score": 0.7,
        },
        {
            "chunk_id": "valid-chunk",
            "text": "valid text with metadata",
            "metadata": {"source": "guide.pdf", "page": 4},
            "score": 0.6,
        },
    ]
    assert "missing or invalid payload" in caplog.text
    assert "missing or invalid text" in caplog.text
    assert "using its point ID" in caplog.text


def test_dense_search_applies_exact_source_filter(store, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        store.client,
        "query_points",
        lambda **kwargs: (
            captured.update(kwargs)
            or SimpleNamespace(points=[])
        ),
        raising=False
    )

    store.search([1.0, 0.0], source="guide.pdf")

    source_condition = captured["query_filter"].must[0]
    assert source_condition.key == "source"
    assert source_condition.match.value == "guide.pdf"


def test_text_search_combines_text_and_source_filters(store, monkeypatch):
    captured = {}

    def scroll(**kwargs):
        captured.update(kwargs)
        return [], None

    monkeypatch.setattr(store.client, "scroll", scroll)

    store.search_by_text("Germany", source="guide.pdf")

    conditions = captured["scroll_filter"].must
    assert {condition.key for condition in conditions} == {"text", "source"}
    source_condition = next(
        condition for condition in conditions if condition.key == "source"
    )
    assert source_condition.match.value == "guide.pdf"


def test_get_all_chunks_skips_malformed_payloads_and_keeps_empty_metadata(
    store,
    caplog
):
    store.client.points = {
        "none": SimpleNamespace(id="none", payload=None),
        "missing-text": SimpleNamespace(
            id="missing-text",
            payload={"chunk_id": "missing-text"}
        ),
        "valid": SimpleNamespace(
            id="valid",
            payload={"chunk_id": "valid-chunk", "text": "valid text"}
        ),
    }

    chunks = store.get_all_chunks()

    assert chunks == [
        {
            "chunk_id": "valid-chunk",
            "text": "valid text",
            "metadata": {},
        }
    ]
    assert "missing or invalid payload" in caplog.text
    assert "missing or invalid text" in caplog.text


def test_replace_source_replaces_unambiguous_legacy_records(store):
    store.add_chunks([_chunk("legacy", document_id=None)], [[1.0, 0.0]])

    store.replace_source(
        "guide.pdf",
        [_chunk("new", document_path="guide.pdf")],
        [[0.0, 1.0]],
        document_id="doc-a",
        document_path="guide.pdf"
    )

    chunks = store.get_all_chunks()
    assert len(chunks) == 1
    assert chunks[0]["text"] == "new"
    assert chunks[0]["metadata"]["document_id"] == "doc-a"


def test_same_basename_replacement_preserves_other_document(store):
    store.add_chunks(
        [
            _chunk(
                "first old",
                document_id="doc-first",
                document_path="first/guide.pdf"
            ),
            _chunk(
                "second old",
                document_id="doc-second",
                document_path="second/guide.pdf"
            ),
        ],
        [[1.0, 0.0], [0.0, 1.0]]
    )

    store.replace_source(
        "guide.pdf",
        [_chunk(
            "first new",
            document_id="doc-first",
            document_path="first/guide.pdf"
        )],
        [[0.5, 0.5]],
        document_id="doc-first",
        document_path="first/guide.pdf"
    )

    chunks_by_text = {
        chunk["text"]: chunk
        for chunk in store.get_all_chunks()
    }
    assert set(chunks_by_text) == {"first new", "second old"}
    assert (
        chunks_by_text["second old"]["metadata"]["document_id"]
        == "doc-second"
    )


def test_ambiguous_pathless_legacy_records_are_preserved(store):
    store.add_chunks(
        [
            _chunk("legacy", document_id=None),
            _chunk(
                "known other",
                document_id="doc-other",
                document_path="other/guide.pdf"
            ),
        ],
        [[1.0, 0.0], [0.0, 1.0]]
    )

    store.replace_source(
        "guide.pdf",
        [_chunk(
            "new target",
            document_id="doc-target",
            document_path="target/guide.pdf"
        )],
        [[0.5, 0.5]],
        document_id="doc-target",
        document_path="target/guide.pdf"
    )

    chunks_by_text = {
        chunk["text"]: chunk
        for chunk in store.get_all_chunks()
    }
    assert set(chunks_by_text) == {
        "legacy",
        "known other",
        "new target"
    }


def test_replace_source_handles_points_without_payload(store):
    store.add_chunks([_chunk("old")], [[1.0, 0.0]])
    store.client.points["missing-payload"] = SimpleNamespace(
        id="missing-payload",
        vector=[0.0, 1.0],
        payload=None
    )

    store.replace_source(
        "guide.pdf",
        [_chunk("new")],
        [[0.0, 1.0]],
        document_id="doc-a"
    )

    assert store.client.points["missing-payload"].payload is None
    assert any(
        point.payload is not None and point.payload.get("text") == "new"
        for point in store.client.points.values()
    )


def test_insert_failure_preserves_existing_source(store, monkeypatch):
    store.add_chunks([_chunk("old")], [[1.0, 0.0]])

    def fail_upsert(collection_name, points, wait=True):
        raise RuntimeError("simulated insert failure")

    monkeypatch.setattr(store.client, "upsert", fail_upsert)

    with pytest.raises(RuntimeError, match="simulated insert failure"):
        store.replace_source(
            "guide.pdf",
            [_chunk("new")],
            [[0.0, 1.0]],
            document_id="doc-a"
        )

    assert [item["text"] for item in store.get_all_chunks()] == ["old"]


def test_delete_failure_restores_old_source_and_removes_new(store):
    store.add_chunks([_chunk("old")], [[1.0, 0.0]])
    store.client.fail_next_delete_after_removing = True

    with pytest.raises(RuntimeError, match="simulated delete failure"):
        store.replace_source(
            "guide.pdf",
            [_chunk("new")],
            [[0.0, 1.0]],
            document_id="doc-a"
        )

    chunks = store.get_all_chunks()
    assert len(chunks) == 1
    assert chunks[0]["text"] == "old"


def test_delete_failure_reports_incomplete_rollback_when_cleanup_fails(
    store,
    monkeypatch
):
    store.add_chunks([_chunk("old")], [[1.0, 0.0]])
    store.client.fail_next_delete_after_removing = True
    original_delete = store.client.delete
    delete_calls = 0

    def fail_rollback_cleanup(collection_name, points_selector, wait=True):
        nonlocal delete_calls
        delete_calls += 1
        if delete_calls == 2:
            raise RuntimeError("simulated cleanup failure")
        return original_delete(
            collection_name,
            points_selector,
            wait=wait
        )

    monkeypatch.setattr(store.client, "delete", fail_rollback_cleanup)

    with pytest.raises(
        RuntimeError,
        match="rollback was incomplete: new-point cleanup failed"
    ):
        store.replace_source(
            "guide.pdf",
            [_chunk("new")],
            [[0.0, 1.0]],
            document_id="doc-a"
        )

    assert any(
        point.payload is not None and point.payload.get("text") == "old"
        for point in store.client.points.values()
    )


def test_qdrant_is_published_and_contacted_on_ipv4_loopback_only():
    import inspect
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    compose = (root / "compose.yaml").read_text(encoding="utf-8")
    published = re.findall(r'^\s+- "([^"]*633\d)"\s*$', compose, re.MULTILINE)
    assert published == ["127.0.0.1:6333:6333", "127.0.0.1:6334:6334"]
    url = inspect.signature(QdrantStore.__init__).parameters["url"].default
    assert url == "http://127.0.0.1:6333"
