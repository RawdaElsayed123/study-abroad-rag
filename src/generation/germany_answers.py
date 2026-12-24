"""Five exact Germany questions on admission and tuition (repair group C).

Germany's other admission and tuition questions keep their own formatter. These
five are answered from the verified guide facts, before a question is split into
parts. If the question does not match exactly, or a fact is missing from the
retrieved pages, the caller continues as before. No model is involved.
"""

import re

from src.generation.guide_facts import _matched_rules, _render, detect_topics, is_egyptian
from src.query_normalization import normalize_query_text


GERMANY = "ألمانيا"

# How each fact starts in the verified English facts: (topic, start).
_ENTRY = ("admission", "An Egyptian secondary certificate with")
_DIRECT = ("admission", "Direct admission requires one successfully")
_TRACKS = ("admission", "Tracks by school stream")
_PREPARATORY = ("admission", "The public preparatory year has no tuition")
_UNI_ASSIST = ("admission", "Most universities take applications through uni-assist")
_GERMAN = ("language", "Public bachelor's programmes are almost entirely in German")
_PUBLIC = ("tuition", "Public universities: most states charge no tuition")
_BADEN = ("tuition", "Exception, Baden-Württemberg")
_BAVARIA = ("tuition", "Exception, Bavarian universities")
_TUM = ("tuition", "Technical University of Munich")

_FACTS = {
    "entry": (_ENTRY, _DIRECT, _GERMAN, _TRACKS, _PREPARATORY, _UNI_ASSIST),
    "below_minimum": (_ENTRY, _DIRECT),
    "public_tuition": (_PUBLIC, _BADEN, _BAVARIA, _TUM),
    "german_level": (_GERMAN,),
    "one_year": (_DIRECT, _ENTRY),
}
# English, standard Arabic, Egyptian. The first fact listed above supports each.
_OPENINGS = {
    "entry": (
        "With an Egyptian Thanaweya certificate there are two routes: a score of 60% or higher gives access to the preparatory year (Studienkolleg), "
        "while direct admission needs one successful year at an Egyptian university first.",
        "بالثانوية العامة المصرية هناك طريقان: مجموع 60% فأكثر يتيح دخول السنة التحضيرية (Studienkolleg)، أما القبول المباشر فيتطلب أولًا سنة ناجحة في جامعة مصرية.",
        "بالثانوية العامة المصرية فيه طريقين: مجموع 60% أو أكتر بيدخل السنة التحضيرية (Studienkolleg)، والقبول المباشر محتاج الأول سنة ناجحة في جامعة مصرية.",
    ),
    "below_minimum": (
        "No. The preparatory year (Studienkolleg) requires at least 60% in the Egyptian secondary certificate.",
        "لا، السنة التحضيرية (Studienkolleg) تتطلب مجموع 60% على الأقل في الثانوية العامة المصرية.",
        "لأ، السنة التحضيرية (Studienkolleg) محتاجة مجموع 60% على الأقل في الثانوية العامة المصرية.",
    ),
    "german_level": (
        "B2 when applying; to enrol, most universities require DSH-2 or C1.",
        "المطلوب B2 وقت التقديم، وتطلب أغلب الجامعات DSH-2 أو C1 للتسجيل الفعلي.",
        "المطلوب B2 وقت التقديم، وأغلب الجامعات بتطلب DSH-2 أو C1 للتسجيل الفعلي.",
    ),
    "one_year": (
        "Yes, if you completed that year successfully: one successful year at an Egyptian university after secondary school allows direct admission, without the Studienkolleg.",
        "نعم، إذا أتممت هذه السنة بنجاح: سنة دراسية ناجحة في جامعة مصرية بعد الثانوية تتيح القبول المباشر دون السنة التحضيرية.",
        "أيوه، لو خلصت السنة دي بنجاح: سنة ناجحة في جامعة مصرية بعد الثانوية بتدي قبول مباشر من غير السنة التحضيرية.",
    ),
}

# Negations, choices and open questions have no safe yes or no.
_UNSAFE = re.compile(
    r"\bnot\b|n't\b|\bcannot\b|\bor\b|\b(?:how|what|why|which|when|where)\b|"
    r"\b(?:مش|ليس|لم|لن|ولا|ام|او|ازاي|كيف|ايه|ليه|لماذا|كام|كم|امتي|متي)\b|\bما\w+ش\b"
)
_CERTIFICATE = r"thanaweya|secondary|high[- ]school|ثانوي"
_PREP = r"studienkolleg|preparatory|تحضيري"
_CAN = r"\bcan\b|\bcould\b|\bmay\b|\bis\b.{0,40}\benough\b|\bهل\b|ينفع|يقدر|اقدر|ممكن|يمكن|يكفي|كفايه"
_EGYPTIAN_UNIVERSITY = (
    r"(?:cairo|ain shams|alexandria|mansoura|helwan|assiut|zagazig|tanta|egyptian) universit|universit\w* (?:in|of) (?:egypt|cairo|alexandria)|"
    r"جامعه (?:ال)?(?:القاهره|قاهره|عين شمس|اسكندريه|منصوره|حلوان|اسيوط|زقازيق|طنطا|مصريه)|جامعه في مصر"
)
_OTHER_SUBJECT = (
    r"\bvisa|\bcosts?\b|\bfees?\b|\bhow much\b|\btuition|\bmaster|\bdeadline|\bwhen\b|\bdocuments?\b|\bscholarship|"
    r"فيزا|تاشير|تكلف|رسوم|مصاريف|بكام|ماجستير|موعد|مواعيد|امتي|متي|اوراق|مستندات|منحه|منح\b"
)


def _has(pattern: str, question: str) -> bool:
    return bool(re.search(pattern, question))


def question_kind(query: str) -> str | None:
    """Which of the five questions this is, or None."""
    if not (query or "").strip():
        return None
    question = normalize_query_text(query.strip().splitlines()[0])
    percentages = [float(n) for n in re.findall(r"(\d{1,3}(?:\.\d+)?) ?(?:%|percent|في الميه|بالميه|في المايه|بالمايه)", question)]

    if (
        _has(r"^(?:what (?:do|does|would|will) .{1,30}\bneed\b|what (?:is|are) (?:needed|required)|ايه (?:ال)?مطلوب|ما المطلوب|محتاج ايه)", question)
        and _has(r"get into|be admitted|enter|admission|يدخل|ادخل|لدخول|للقبول|الالتحاق", question)
        and _has(r"universit|جامع", question) and _has(_CERTIFICATE, question)
        and not percentages and not _has(_OTHER_SUBJECT + "|" + _PREP, question)
    ):
        return "entry"
    if (
        len(percentages) == 1 and percentages[0] < 60
        and _has(_PREP, question) and _has(_CAN, question) and _has(_CERTIFICATE, question)
        and not _UNSAFE.search(question) and not _has(_OTHER_SUBJECT + "|" + _EGYPTIAN_UNIVERSITY, question)
    ):
        return "below_minimum"
    if (
        _has(_PREP, question) and _has(_CAN, question) and _has(_EGYPTIAN_UNIVERSITY, question)
        and _has(r"(?:finish|complet|pass)\w* (?:\w+ ){0,2}(?:one|1|first|a) (?:\w+ ){0,2}year|(?:خلص|نجح|اتم|انهي|اكمل)\w* (?:\w+ ){0,2}(?:سنه|عام)", question)
        and _has(r"\bskip\b|\bavoid\b|\bwithout\b|\bdirectly\b|exempt|من غير|بدون|دون|اعفا|يعفي|مباشر", question)
        and not percentages and not _UNSAFE.search(question) and not _has(_OTHER_SUBJECT + r"|\bfail|رسب|سقط|\bhalf\b|نص", question)
    ):
        return "one_year"
    if (
        _has(r"german (?:language )?level|level of german|(?:مستوي|درجه) (?:اللغه )?الالماني", question)
        and _has(r"bachelor|undergraduate|بكالوريوس", question)
        and _has(r"\bappl(?:y|ying|ication)|التقديم|اقدم|يقدم", question) and _has(r"\benrol|\bregist|للتسجيل|التسجيل|اسجل", question)
        and not _has(_OTHER_SUBJECT, question)
    ):
        return "german_level"
    if (
        detect_topics(question) == ["tuition"]
        and _has(r"^(?:how much|what|ما|كم|كام|بكام|مصاريف|رسوم)\b|\b(?:كام|بكام)$|بكام[؟?]?$|كام[؟?]?$", question)
        and _has(r"\b(?:public|state) universit|الجامعات الحكوميه|جامعات حكوميه|جامعه حكوميه|الجامعه الحكوميه", question)
        and not _has(
            r"private|خاص|\bmaster|\bbachelor|ماجستير|بكالوريوس|medic|\bطب\b|\bالطب\b|engineer|هندس|business|بيزنس|law\b|first year|اول سنه|"
            r"السنه الاولي|total|اجمالي|living|معيشه|سكن|munich|ميونخ|bavari|بافاريا|baden|بادن|\bwhy\b|compar|قارن|refund|استرداد|deadline|language|لغه",
            question)
    ):
        return "public_tuition"
    return None


def germany_answer(query: str, language: str, search) -> dict | None:
    """The verified answer, or None to continue with the usual path."""
    kind = question_kind(query)
    if kind is None:
        return None
    chunks = search(query)
    index = 0 if language == "en" else 1
    lines, used, first_page = [], [], None
    matched = {}
    for topic, start in _FACTS[kind]:
        if topic not in matched:
            matched[topic] = _matched_rules(GERMANY, topic, chunks)
        rule = next((item for item in matched[topic] if item["text"][0].startswith(start)), None)
        page = rule and rule["chunk"] and (rule["chunk"].get("metadata") or {}).get("page")
        if not page:
            return None
        first_page = first_page or page
        lines.append(f"- {_render(rule, index)} ({'ص' if index else 'p'}. {page})")
        if not any(rule["chunk"] is chunk for chunk in used):
            used.append(rule["chunk"])
    if kind in {"entry", "below_minimum"} and "60%" not in lines[0]:
        # The opening states this figure, so the guide has to.
        return None
    answer = "\n".join(lines)
    if kind in _OPENINGS:
        first_line = query.strip().splitlines()[0]
        opening = _OPENINGS[kind][0 if not index else 2 if is_egyptian(first_line) else 1]
        answer = f"{opening} ({'ص' if index else 'p'}. {first_page})\n\n{answer}"
    return {"answer": answer, "chunks": used}
