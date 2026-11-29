
def split_text(
    text: str,
    chunk_size: int = 1800,
    chunk_overlap: int = 300
) -> list[str]:

    if chunk_size <= 0 or chunk_overlap < 0:
        raise ValueError("Invalid chunk size or overlap")

    if chunk_overlap >= chunk_size:
        raise ValueError("Overlap must be smaller than chunk_size")

    text = text.strip()

    if not text:
        return []

    words = text.split()

    chunks = []
    start = 0

    while start < len(words):

        end = start
        current_length = 0

        while end < len(words):

            word_length = len(words[end])
            extra_length = word_length + (1 if end > start else 0)

            if current_length + extra_length > chunk_size:
                break

            current_length += extra_length
            end += 1

        if end == start:
            raise ValueError("A single word exceeds chunk_size")

        chunks.append(" ".join(words[start:end]))

        if end >= len(words):
            break

        # Calculate overlap using characters, not words.
        next_start = end
        overlap_length = 0

        while next_start > start + 1:
            word_length = len(words[next_start - 1])
            extra_length = word_length + (1 if overlap_length else 0)

            if overlap_length + extra_length > chunk_overlap:
                break

            overlap_length += extra_length
            next_start -= 1

        start = next_start

    return chunks


def create_chunks(
    pages: list[dict],
    source: str,
    document_id: str | None = None
) -> list[dict]:

    all_chunks = []

    for page in pages:

        text = page["text"].strip()

        # Detect structured country rows in tables.
        lines = text.splitlines()

        country_rows = []
        normal_lines = []

        for line in lines:

            if "الدولة:" in line:
                country_rows.append(line.strip())

            elif line.strip():
                normal_lines.append(line.strip())

        # Split normal text.
        text_chunks = split_text(
            "\n".join(normal_lines)
        )

        # Keep each country row in its own chunk.
        text_chunks.extend(country_rows)

        for index, chunk in enumerate(text_chunks, start=1):

            all_chunks.append({
                "chunk_id": (
                    f"{document_id or source}_p{page['page']}_c{index}"
                ),
                "text": chunk,
                "metadata": {
                    "source": source,
                    "page": page["page"],
                    "chunk_index": index,
                    **(
                        {"document_id": document_id}
                        if document_id
                        else {}
                    )
                }
            })

    return all_chunks
