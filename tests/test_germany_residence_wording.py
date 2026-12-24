"""Change E: the Germany arrival steps, as given in the table on page 15."""

import re
from pathlib import Path

import pytest

from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


ENGLISH = (
    "- After arrival, register your address with the municipality, then register with the "
    "immigration office (Ausländerbehörde), according to the table on page 15. The guide does "
    "not state the fee or deadline for this.\n"
    "- The guide also says this about arrival: public health insurance starts after university "
    "enrolment, and the blocked account is then withdrawn monthly. (p. 24)"
)
ARABIC = (
    "- بعد الوصول: سجّل عنوانك في البلدية، ثم سجّل في مكتب الأجانب (Ausländerbehörde)، وفقًا "
    "لجدول الصفحة 15. ولا يذكر الدليل رسوم ذلك أو مهلته.\n"
    "- ويذكر الدليل أيضًا عن فترة الوصول: يبدأ التأمين الصحي الحكومي بعد التسجيل في الجامعة، ويُسحب من "
    "الحساب المغلق شهريًا. (ص. 24)"
)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How do I get a residence permit after arrival in Germany?", ENGLISH),
        ("What do I do after I arrive in Germany?", ENGLISH),
        ("What do I have to do about my residence permit after I arrive in Germany?", ENGLISH),
        ("كيف أستخرج تصريح الإقامة بعد الوصول إلى ألمانيا؟", ARABIC),
        ("اعمل ايه بعد ما اوصل ألمانيا؟", ARABIC),
    ],
)
def test_approved_wording(generator, question, expected):  # noqa: F811
    assert _ask(generator, question) == expected


def test_steps_and_their_order_are_in_the_pdf_on_page_15():
    fitz = pytest.importorskip("fitz")
    guide = Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf"
    with fitz.open(guide) as document:
        page = re.sub(r"\s+", " ", document[14].get_text())
    row = page[page.index("Ausländerbehörde") - 60:page.index("Permesso di Soggiorno")]
    assert "التسجيل في مكتب األجانب" in row
    assert "بعد تسجيل العنوان في البلدية" in row
    # Neither a fee nor a deadline is given for Germany.
    assert not re.search(r"\d|رسوم|خالل", row)
