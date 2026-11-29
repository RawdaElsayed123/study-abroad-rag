from types import SimpleNamespace

from src.pdf_text_reconstructor import (
    _extract_table_text,
    _reorder_line,
    reconstruct_page_text,
)


def _word(text, x):
    return (x, 0, x + len(text), 10, text, 0, 0, 0)


def test_reorder_line_preserves_english_left_to_right():
    words = [
        _word("The", 0),
        _word("student", 30),
        _word("visa", 80),
        _word("is", 120),
        _word("valid.", 145),
    ]

    assert _reorder_line(words) == "The student visa is valid."


def test_reorder_line_preserves_arabic_logical_order():
    words = [
        _word("الشهرية", 0),
        _word("المعيشة", 65),
        _word("تكلفة", 130),
    ]

    assert _reorder_line(words) == "تكلفة المعيشة الشهرية"


def test_reorder_line_keeps_latin_and_numeric_runs_intact():
    words = [
        _word("https://uni.example", 0),
        _word("2025/2026", 120),
        _word("الجامعية", 220),
        _word("الدراسة", 300),
    ]

    assert _reorder_line(words) == (
        "الدراسة الجامعية https://uni.example 2025/2026"
    )


def test_extract_table_text_uses_generic_fallback(monkeypatch):
    monkeypatch.setattr(
        "src.pdf_text_reconstructor._cell_text",
        lambda page, cell: cell
    )

    class Row:
        def __init__(self, cells):
            self.cells = cells

    class Table:
        rows = [
            Row(["Country", "Annual fees"]),
            Row(["Spain", "1,200 EUR"]),
        ]

    result = _extract_table_text(None, Table())

    assert result == "Country: Spain | Annual fees: 1,200 EUR"


def test_extract_table_text_preserves_headerless_label_value_rows(monkeypatch):
    monkeypatch.setattr(
        "src.pdf_text_reconstructor._cell_text",
        lambda page, cell: cell
    )

    class Row:
        def __init__(self, cells):
            self.cells = cells

    class Table:
        rows = [
            Row([
                "Business/engineering fees: 3,600–8,000 EUR",
                "",
                "Public tuition",
                ""
            ]),
            Row(["", "", "", ""]),
            Row([
                "English IELTS 5.5–6.0",
                "",
                "Study language",
                ""
            ]),
            Row(["", "", "", ""]),
            Row([
                "Direct admission with an exam or interview",
                "",
                "Egyptian secondary school",
                ""
            ]),
            Row(["", "", "", ""]),
            Row([
                "Bank statement or documented sponsorship",
                "",
                "Financial proof",
                ""
            ]),
            Row(["", "", "", ""]),
        ]

    result = _extract_table_text(None, Table())
    rows = result.splitlines()

    assert len(rows) == 4
    assert "Business/engineering fees: 3,600–8,000 EUR" in rows[0]
    assert "Public tuition" in rows[0]
    assert "English IELTS 5.5–6.0" in rows[1]
    assert "Study language" in rows[1]
    assert "Direct admission with an exam or interview" in rows[2]
    assert "Egyptian secondary school" in rows[2]
    assert "Bank statement or documented sponsorship" in rows[3]
    assert "Financial proof" in rows[3]
    assert "Public tuition:" not in result


def test_reconstruct_page_text_interleaves_multiple_tables(monkeypatch):
    class FakeTable:
        def __init__(self, bbox, text):
            self.bbox = bbox
            self.text = text

    class FakePage:
        def __init__(self):
            self.words = [
                (10, 5, 40, 15, "Before", 0, 0, 0),
                (10, 20, 45, 30, "TableOneCell", 1, 0, 0),
                (10, 40, 45, 50, "Between", 2, 0, 0),
                (10, 60, 45, 70, "TableTwoCell", 3, 0, 0),
                (10, 80, 35, 90, "After", 4, 0, 0),
            ]
            self.tables = [
                FakeTable((0, 15, 100, 35), "First table"),
                FakeTable((0, 55, 100, 75), "Second table"),
            ]

        def get_text(self, kind):
            assert kind == "words"
            return self.words

        def find_tables(self):
            return SimpleNamespace(tables=self.tables)

    monkeypatch.setattr(
        "src.pdf_text_reconstructor._extract_table_text",
        lambda page, table: table.text
    )

    result = reconstruct_page_text(FakePage())

    assert result.splitlines() == [
        "Before",
        "",
        "First table",
        "",
        "Between",
        "",
        "Second table",
        "",
        "After",
    ]


def test_extract_table_text_keeps_known_guide_header_repair(monkeypatch):
    monkeypatch.setattr(
        "src.pdf_text_reconstructor._cell_text",
        lambda page, cell: cell
    )

    class Row:
        def __init__(self, cells):
            self.cells = cells

    header = [""] * 13
    header[5] = "معيشة شهريا"
    header[7] = "خاص سنويا"
    header[8] = "رسوم حكومي"
    header[12] = "الدولة"
    continuation = [""] * 13
    continuation[9] = "سنويًا"
    country_row = [""] * 13
    country_row[5] = "850 - 1,100 يورو"
    country_row[8] = "100 - 450 يورو"
    country_row[12] = "ألمانيا"

    class Table:
        rows = [
            Row([""] * 13),
            Row(header),
            Row(continuation),
            Row([""] * 13),
            Row(country_row),
        ]

    result = _extract_table_text(None, Table())

    assert "الدولة: ألمانيا" in result
    assert "حكومي سنويا (بيزنس / هندسة): 100 - 450 يورو" in result
