
import re
import pymupdf


ARABIC_PATTERN = re.compile(r"[\u0600-\u06FF]")
LATIN_PATTERN = re.compile(r"[a-zA-Z]")
NUMBER_PATTERN = re.compile(r"^[0-9٠-٩]+([.,/-][0-9٠-٩]+)*$")

OPENING_PUNCTUATION = {"(", "[", "{", "«", '"'}
CLOSING_PUNCTUATION = {
    ")", "]", "}", "»", '"', ".", ",", "،",
    "؛", ":", "!", "?", "؟", "%"
}


def _contains_arabic(text: str) -> bool:
    return bool(ARABIC_PATTERN.search(text))


def _contains_latin(text: str) -> bool:
    return bool(LATIN_PATTERN.search(text))


def _is_number(text: str) -> bool:
    return bool(NUMBER_PATTERN.fullmatch(text))


def _join_tokens(tokens: list[str]) -> str:
    result = []

    for token in tokens:
        token = token.strip()

        if not token:
            continue

        if token in CLOSING_PUNCTUATION:
            if result:
                result[-1] += token
            else:
                result.append(token)

        elif token in OPENING_PUNCTUATION:
            result.append(token)

        elif result and result[-1] in OPENING_PUNCTUATION:
            result[-1] += token

        else:
            result.append(token)

    return " ".join(result)


def _group_words_by_y(words: list[tuple], tolerance: float = 3.0):
    """Group words by their visual baseline instead of line number."""

    sorted_words = sorted(
        words,
        key=lambda word: (word[1], word[0])
    )

    lines = []

    for word in sorted_words:
        y = word[1]
        matching_line = None

        for line in reversed(lines):
            if abs(line["y"] - y) <= tolerance:
                matching_line = line
                break

            if y - line["y"] > tolerance:
                break

        if matching_line is None:
            lines.append({"y": y, "words": [word]})
        else:
            matching_line["words"].append(word)
            line["y"] = sum(
                item[1] for item in line["words"]
            ) / len(line["words"])

    return sorted(lines, key=lambda line: line["y"])


def _reorder_line(words: list[tuple]) -> str:
    """
    Reconstruct directional runs from their visual left-to-right positions.

    Arabic runs are reversed into logical order, while Latin and numeric
    runs retain their left-to-right order.
    """

    if not words:
        return ""

    visual_tokens = [
        word[4].strip()
        for word in sorted(words, key=lambda word: word[0])
        if word[4].strip()
    ]

    runs = []
    for token in visual_tokens:
        if _contains_arabic(token) and not _contains_latin(token):
            direction = "rtl"
        elif _contains_latin(token) or _is_number(token):
            direction = "ltr"
        elif runs:
            direction = runs[-1][0]
        else:
            direction = "ltr"

        if runs and runs[-1][0] == direction:
            runs[-1][1].append(token)
        else:
            runs.append((direction, [token]))

    logical_tokens = []
    for direction, tokens in reversed(runs):
        if direction == "rtl":
            logical_tokens.extend(reversed(tokens))
        else:
            logical_tokens.extend(tokens)

    return _join_tokens(logical_tokens)


def _reconstruct_words(words: list[tuple]) -> str:
    if not words:
        return ""

    blocks = {}

    for word in words:
        blocks.setdefault(word[5], []).append(word)

    reconstructed_blocks = []

    for block_number in sorted(blocks):
        block_words = blocks[block_number]
        lines = _group_words_by_y(block_words)

        block_lines = []

        for line in lines:
            line_text = _reorder_line(line["words"])

            if line_text:
                block_lines.append(line_text)

        if block_lines:
            reconstructed_blocks.append("\n".join(block_lines))

    return "\n\n".join(reconstructed_blocks)


def _cell_text(page, cell) -> str:
    """Extract a table cell while preserving its visual line order."""

    if cell is None:
        return ""

    rect = pymupdf.Rect(cell)
    words = page.get_text("words", clip=rect)

    if not words:
        return ""

    lines = _group_words_by_y(words)

    output = []

    for line in lines:
        line_text = _reorder_line(line["words"])

        if line_text:
            output.append(line_text)

    return " ".join(output).strip()


def _cell_width(cell) -> float:
    if cell is None:
        return 0

    return cell[2] - cell[0]


def _cell_overlap(cell_a, cell_b) -> float:
    if cell_a is None or cell_b is None:
        return 0

    left = max(cell_a[0], cell_b[0])
    right = min(cell_a[2], cell_b[2])

    return max(0, right - left)


def _extract_table_text(page, table) -> str:
    """
    Extract table rows, using the guide-specific header repair only for its
    identifiable country-comparison table.
    """

    rows = table.rows

    if not rows:
        return ""

    extracted_rows = []

    for row in rows:
        values = []

        for cell in row.cells:
            if cell is None:
                values.append("")
                continue

            values.append(_cell_text(page, cell))

        extracted_rows.append(values)

    is_guide_comparison = False
    if len(extracted_rows) >= 5 and len(extracted_rows[1]) > 10:
        header_text = " ".join(extracted_rows[1]).lower()
        is_guide_comparison = (
            "الدولة" in header_text
            and "معيشة شهريا" in header_text
            and "خاص سنويا" in header_text
        )

    if not is_guide_comparison:
        first_populated_row = next(
            (index for index, row in enumerate(extracted_rows) if any(row)),
            None
        )
        header_index = None
        if first_populated_row is not None:
            candidate = extracted_rows[first_populated_row]
            populated_cells = [value for value in candidate if value]
            if (
                len(populated_cells) >= 2
                and all(len(value) <= 40 for value in populated_cells)
            ):
                header_index = first_populated_row

        if header_index is None:
            data_rows = extracted_rows
            headers = []
        else:
            headers = extracted_rows[header_index]
            data_rows = extracted_rows[header_index + 1:]

        output_rows = []
        for row in data_rows:
            values = []
            for index, value in enumerate(row):
                if not value:
                    continue

                header = headers[index] if index < len(headers) else ""
                values.append(f"{header}: {value}" if header else value)

            if values:
                output_rows.append(" | ".join(values))

        return "\n".join(output_rows)

    # This guide's comparison table splits the government tuition header
    # across a continuation row and several merged cells.
    headers = extracted_rows[1].copy()
    subheader = extracted_rows[2]

    for index, value in enumerate(subheader):
        if value and index < len(headers):
            headers[index] = f"{headers[index]} {value}".strip()

    if len(headers) > 10:
        headers[8] = "حكومي سنويا (بيزنس / هندسة)"
        headers[9] = ""
        headers[10] = ""

    output_rows = []

    for row in extracted_rows[4:]:
        values = []

        for index, value in enumerate(row):
            if not value:
                continue

            header = (
                headers[index]
                if index < len(headers)
                else ""
            )

            if header:
                values.append(f"{header}: {value}")
            else:
                values.append(value)

        if values:
            output_rows.append(" | ".join(values))

    return "\n".join(output_rows)


def reconstruct_page_text(page) -> str:
    """
    Extract normal text and structured tables.
    Keep original table text if structured extraction fails.
    """

    words = page.get_text("words")

    if not words:
        return ""

    try:
        tables = page.find_tables().tables
    except Exception:
        tables = []

    table_rectangles = []
    structured_tables = []

    for table in tables:
        table_text = _extract_table_text(page, table)

        if table_text.strip():
            table_rectangles.append(table.bbox)
            structured_tables.append(table_text)

    normal_words = []

    for word in words:
        center_x = (word[0] + word[2]) / 2
        center_y = (word[1] + word[3]) / 2

        inside_table = any(
            rect[0] <= center_x <= rect[2]
            and rect[1] <= center_y <= rect[3]
            for rect in table_rectangles
        )

        if not inside_table:
            normal_words.append(word)

    normal_blocks = {}
    for word in normal_words:
        normal_blocks.setdefault(word[5], []).append(word)

    ordered_blocks = []
    for block_number in sorted(normal_blocks):
        block_words = normal_blocks[block_number]
        block_text = _reconstruct_words(block_words)
        if block_text:
            ordered_blocks.append({
                "top": min(word[1] for word in block_words),
                "text": block_text
            })

    table_insertions = {}
    for rect, table_text in zip(table_rectangles, structured_tables):
        insertion_index = next(
            (
                index
                for index, block in enumerate(ordered_blocks)
                if block["top"] >= rect[3]
            ),
            len(ordered_blocks)
        )
        table_insertions.setdefault(insertion_index, []).append(
            (rect[1], table_text)
        )

    ordered_text = []
    for index in range(len(ordered_blocks) + 1):
        ordered_text.extend(
            text
            for _, text in sorted(table_insertions.get(index, []))
        )
        if index < len(ordered_blocks):
            ordered_text.append(ordered_blocks[index]["text"])

    return "\n\n".join(ordered_text)
