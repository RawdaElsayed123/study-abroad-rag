import pytest

from src.chunker import split_text, create_chunks


def test_split_text_returns_empty_for_empty_input():
    assert split_text("") == []
    assert split_text("   ") == []


def test_split_text_respects_chunk_size():
    text = " ".join(["كلمة"] * 100)

    chunks = split_text(
        text,
        chunk_size=50,
        chunk_overlap=10
    )

    assert chunks
    assert all(len(chunk) <= 50 for chunk in chunks)


def test_split_text_does_not_split_words():
    text = " ".join(["abcdefgh"] * 20)

    chunks = split_text(
        text,
        chunk_size=20,
        chunk_overlap=5
    )

    for chunk in chunks:
        assert all(word == "abcdefgh" for word in chunk.split())


def test_split_text_rejects_invalid_overlap():
    with pytest.raises(ValueError):
        split_text("hello world", chunk_size=10, chunk_overlap=10)


def test_create_chunks_preserves_country_rows():
    pages = [
        {
            "page": 1,
            "text": (
                "معلومات عامة عن الدراسة\n"
                "الدولة: ألمانيا | معيشة شهريا: 850 – 1,100 يورو\n"
                "معلومات إضافية"
            )
        }
    ]

    chunks = create_chunks(pages, "guide.pdf")

    country_chunks = [
        chunk for chunk in chunks
        if "الدولة:" in chunk["text"]
    ]

    assert len(country_chunks) == 1
    assert "ألمانيا" in country_chunks[0]["text"]
    assert "850 – 1,100 يورو" in country_chunks[0]["text"]


def test_create_chunks_generates_unique_ids():
    pages = [
        {"page": 1, "text": "معلومات عن ألمانيا " * 100},
        {"page": 2, "text": "معلومات عن إسبانيا " * 100},
    ]

    chunks = create_chunks(pages, "guide.pdf")

    ids = [chunk["chunk_id"] for chunk in chunks]

    assert len(ids) == len(set(ids))
def test_split_text_preserves_content_and_respects_character_overlap():
    text = " ".join(f"word{i}" for i in range(1000))
    original_words = text.split()

    chunk_size = 1800
    chunk_overlap = 300

    chunks = split_text(
        text,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )

    assert len(chunks) > 1
    assert all(len(chunk) <= chunk_size for chunk in chunks)

    reconstructed = chunks[0].split()

    for first, second in zip(chunks, chunks[1:]):
        first_words = first.split()
        second_words = second.split()

        overlap = 0

        for n in range(1, min(len(first_words), len(second_words)) + 1):
            if first_words[-n:] == second_words[:n]:
                overlap = n

        overlap_length = len(" ".join(second_words[:overlap]))

        assert overlap_length <= chunk_overlap

        reconstructed.extend(second_words[overlap:])

    assert reconstructed == original_words
