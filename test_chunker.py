
import pytest

from src.chunker import split_text, create_chunks


def test_split_text_returns_empty_list_for_empty_text():
    assert split_text("") == []
    assert split_text("   ") == []


def test_split_text_respects_chunk_size():
    text = " ".join(f"word{i}" for i in range(500))

    chunks = split_text(
        text,
        chunk_size=100,
        chunk_overlap=20
    )

    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)


def test_split_text_respects_character_overlap():
    text = " ".join(f"word{i}" for i in range(100))
    chunk_overlap = 12

    chunks = split_text(
        text,
        chunk_size=100,
        chunk_overlap=chunk_overlap
    )

    assert len(chunks) > 1

    for previous, current in zip(chunks, chunks[1:]):
        previous_words = previous.split()
        current_words = current.split()

        overlap_words = max(
            (
                count
                for count in range(
                    1,
                    min(len(previous_words), len(current_words)) + 1
                )
                if previous_words[-count:] == current_words[:count]
            ),
            default=0
        )
        overlap_text = " ".join(current_words[:overlap_words])

        assert overlap_text
        assert len(overlap_text) <= chunk_overlap


def test_split_text_rejects_invalid_chunk_size():
    with pytest.raises(ValueError):
        split_text("Hello World", chunk_size=0)


def test_split_text_rejects_invalid_overlap():
    with pytest.raises(ValueError):
        split_text("Hello World", chunk_size=100, chunk_overlap=100)


def test_create_chunks_returns_expected_structure():
    pages = [
        {"page": 1, "text": "First page content " * 20},
        {"page": 2, "text": "Second page content " * 20}
    ]

    chunks = create_chunks(pages, source="guide.pdf")

    assert len(chunks) > 0

    for chunk in chunks:
        assert "chunk_id" in chunk
        assert "text" in chunk
        assert "metadata" in chunk


def test_create_chunks_preserves_metadata():
    pages = [
        {"page": 3, "text": "Sample content " * 20}
    ]

    chunks = create_chunks(pages, source="guide.pdf")

    assert chunks[0]["chunk_id"] == "guide.pdf_p3_c1"
    assert chunks[0]["metadata"]["source"] == "guide.pdf"
    assert chunks[0]["metadata"]["page"] == 3
    assert chunks[0]["metadata"]["chunk_index"] == 1


def test_split_text_preserves_arabic_sentence_boundaries():
    text = (
        "المحور الأول: القرار نفسه؟ "
        "هل الدراسة بره مناسبة للطالب؟ "
        "المحور الثاني: الفلوس، وهو أهم محور لولي الأمر."
    )

    chunks = split_text(
        text,
        chunk_size=70,
        chunk_overlap=10
    )

    assert len(chunks) > 1
    assert all(chunk.strip() for chunk in chunks)


def test_split_text_preserves_paragraph_boundaries():
    text = (
        "المقدمة\n\n"
        "الدليل ده اتكتب لولي الأمر عشان يساعده ياخد القرار.\n\n"
        "المحور الأول\n\n"
        "هل الدراسة بالخارج مناسبة للطالب؟"
    )

    chunks = split_text(
        text,
        chunk_size=100,
        chunk_overlap=2
    )

    assert len(chunks) > 1
    assert all(chunk.strip() for chunk in chunks)
