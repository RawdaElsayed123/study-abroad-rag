"""Two exact overview questions answered from one guide page each (group E).

"Which of the seven countries is cheapest for medicine?" uses page 5 and "Is
Italy good for studying?" uses page 27, the guide's own summary for parents.
Both used to be written by the model, without a page. The whole question has to
match, and the page has to be among those already retrieved for it; otherwise
the caller goes on to the model as before.
"""

import re

from src.generation.guide_facts import _compact, _compile, _format_number, is_egyptian
from src.query_normalization import normalize_query_text


_CHEAPEST_MEDICINE = re.compile(
    r"^(?:(?:انهي|اي|ما(?: هي)?) (?:ال)?(?:دوله|بلد)(?: (?:من|بين) (?:ال)?(?:دول )?(?:ال)?سبعه)? (?:هي )?(?:ال)?ارخص (?:في |ل)?(?:دراسه )?(?:ال|لل)?طب|"
    r"(?:ما(?: هي)?|ايه) ارخص (?:دوله|بلد)(?: (?:من|بين) (?:ال)?(?:دول )?(?:ال)?سبعه)? (?:في |ل)?(?:دراسه )?(?:ال|لل)?طب|"
    r"which (?:country|of the seven countries|of the seven)(?: of the seven)? is (?:the )?(?:cheapest|least expensive) (?:for (?:studying )?|to study )medicine|"
    r"what is the cheapest (?:country|of the seven countries) (?:for (?:studying )?|to study )medicine)\W*$"
)
_ITALY_OVERALL = re.compile(
    r"^(?:(?:هل|هي) )?ايطاليا (?:(?:بلد|دوله) )?(?:حلوه|كويسه|جيده) (?:لل|في ال)دراسه\W*$|"
    r"^is italy (?:a )?(?:good|nice)(?: (?:country|place|choice))? (?:for studying|to study in|for study)\W*$"
)

# In the guide's own words; "#" is a number. All of them must be on the page.
_PAGE_5 = (
    "الأقل تكلفة: جورجيا (من # لـ # دولار سنويا) وبولندا والمجر (من # لـ # دولار/يورو سنويا) بامتحانات قبول في البيولوجي والكيمياء",
    "تركيا الخاص من حوالي # لـ # دولار حسب الجامعة",
    "ألمانيا وإيطاليا وإسبانيا حكومي صعبة جدا للطب (لغة البلد + امتحان قومي",
)
_PAGE_27 = (
    "إيطاليا من أقل الوجهات الأوروبية في مصاريف الجامعة الحكومية للمصريين",
    "لازم تختار الجامعة بذكاء لأن الفرق بين # و # يورو هو اختيار جامعة مش اختيار دولة",
    "الإثبات المالي والسكن المؤكد هما أصعب جزء في ملف التأشيرة",
    "ممتازة للهندسة والعمارة والتصميم والماجستير بالإنجليزي",
)


def overview_kind(query: str, countries: list[str]) -> str | None:
    if not (query or "").strip():
        return None
    question = re.sub(r"\s+", " ", normalize_query_text(query.strip().splitlines()[0])).strip()
    if not countries and _CHEAPEST_MEDICINE.search(question):
        return "medicine"
    if countries == ["إيطاليا"] and _ITALY_OVERALL.search(question):
        return "italy"
    return None


def _from_page(chunks: list[dict], page: int, patterns: tuple):
    """Every figure on the page, or None unless all the statements are there."""
    for chunk in chunks:
        if (chunk.get("metadata") or {}).get("page") != page:
            continue
        text = _compact(chunk.get("text", ""))
        found = [_compile(pattern).search(text) for pattern in patterns]
        if all(found):
            return [value for match in found for value in match.groups()], chunk
    return None


def overview_answer(query: str, countries: list[str], chunks: list[dict], language: str) -> dict | None:
    kind = overview_kind(query, countries)
    if kind is None:
        return None
    found = _from_page(chunks, *((5, _PAGE_5) if kind == "medicine" else (27, _PAGE_27)))
    if found is None:
        return None
    values, chunk = found
    amounts = [float(value) for value in values]
    if amounts[0::2] != [min(pair) for pair in zip(amounts[0::2], amounts[1::2])]:
        # Extraction shuffled a range.
        return None
    first_line = query.strip().splitlines()[0]
    english = language == "en"
    egyptian = not english and (is_egyptian(first_line) or bool(re.search(r"حلو[ةه]|كويس[ةه]", first_line)))
    shown = [_format_number(value) for value in values]
    if kind == "medicine":
        if amounts[1] >= min(amounts[2:]):
            return None
        a, b, c, d, e, f = shown
        if english:
            lines = (
                f"The guide lists Georgia as the cheapest for medicine: {a}–{b} USD per year (p. 5).", "",
                f"- Poland and Hungary: {c}–{d} USD/EUR per year, with entrance exams in biology and chemistry. (p. 5)",
                f"- Turkey, private universities: about {e}–{f} USD, depending on the university. (p. 5)",
                "- Germany, Italy and Spain: medicine is at public universities and very hard to enter (the country's language and a national exam). "
                "The page lists no separate medicine fees for them. (p. 5)")
        elif egyptian:
            lines = (
                f"الدليل ذاكر جورجيا على إنها الأرخص في دراسة الطب: من {a} لـ{b} دولار في السنة (ص. 5).", "",
                f"- بولندا والمجر: من {c} لـ{d} دولار/يورو في السنة، بامتحانات قبول في البيولوجي والكيميا. (ص. 5)",
                f"- تركيا، الجامعات الخاصة: من حوالي {e} لـ{f} دولار حسب الجامعة. (ص. 5)",
                "- ألمانيا وإيطاليا وإسبانيا: الطب في الجامعات الحكومية وصعب جدًا (لغة البلد وامتحان قومي)، والصفحة مش ذاكرة رسوم منفصلة للطب فيهم. (ص. 5)")
        else:
            lines = (
                f"يذكر الدليل جورجيا بوصفها الأرخص في دراسة الطب: من {a} إلى {b} دولار سنويًا (ص. 5).", "",
                f"- بولندا والمجر: من {c} إلى {d} دولار/يورو سنويًا، بامتحانات قبول في الأحياء والكيمياء. (ص. 5)",
                f"- تركيا، الجامعات الخاصة: من نحو {e} إلى {f} دولار حسب الجامعة. (ص. 5)",
                "- ألمانيا وإيطاليا وإسبانيا: الطب في الجامعات الحكومية وصعب جدًا (لغة البلد وامتحان قومي)، ولا تذكر الصفحة رسومًا منفصلة للطب فيها. (ص. 5)")
    else:
        low, high = shown
        if english:
            lines = (
                "This is how the guide sums up studying in Italy:", "",
                "- Italy is among the lowest-cost European destinations for Egyptians at public universities. (p. 27)",
                f"- Choose the university carefully: fees range over {low}–{high} EUR, and the difference depends on the university. (p. 27)",
                "- Proof of funds and confirmed accommodation are the hardest parts of the visa file. (p. 27)",
                "- The guide describes it as excellent for engineering, architecture, design and master's programmes in English. (p. 27)")
        elif egyptian:
            lines = (
                "ده ملخص الدليل عن الدراسة في إيطاليا:", "",
                "- إيطاليا من أقل الوجهات الأوروبية في مصاريف الجامعة الحكومية للمصريين. (ص. 27)",
                f"- لازم تختار الجامعة بعناية: المصاريف {low}–{high} يورو، والفرق حسب الجامعة. (ص. 27)",
                "- الإثبات المالي والسكن المؤكد أصعب جزء في ملف التأشيرة. (ص. 27)",
                "- الدليل بيوصفها بإنها ممتازة للهندسة والعمارة والتصميم والماجستير بالإنجليزي. (ص. 27)")
        else:
            lines = (
                "هذا ملخص الدليل عن الدراسة في إيطاليا:", "",
                "- إيطاليا من أقل الوجهات الأوروبية في مصاريف الجامعة الحكومية للمصريين. (ص. 27)",
                f"- يجب اختيار الجامعة بعناية: الرسوم {low}–{high} يورو، والفرق حسب الجامعة. (ص. 27)",
                "- الإثبات المالي والسكن المؤكد هما أصعب جزء في ملف التأشيرة. (ص. 27)",
                "- يصفها الدليل بأنها ممتازة للهندسة والعمارة والتصميم والماجستير بالإنجليزية. (ص. 27)")
    return {"answer": "\n".join(lines), "chunks": [chunk]}
