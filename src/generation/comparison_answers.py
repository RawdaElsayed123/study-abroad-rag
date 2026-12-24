"""Verified conclusions for three exact comparisons (repair group D).

Each is written only for its own pair of countries and its own question, and
only when every figure in it was found in the retrieved pages. All other
comparisons keep the plain list of facts. No model is involved.
"""

import re

from src.generation.guide_facts import (
    _NAMED_PLACE,
    _compile,
    _compact,
    _focus,
    _format_number,
    detect_topics,
    is_egyptian,
)
from src.query_normalization import normalize_query_text


_COMPARES = re.compile(
    r"\bcompar|\bdifferen|\bversus\b|\bvs\b|\bbetter\b|\bbest\b|\beasier\b|\bmore flexib|\bcheaper\b|\bless expensive\b|"
    r"قارن|مقارن|الفرق|فرق بين|احسن|افضل|اسهل|ايهما|ارخص|مرونه"
)
_PAY = re.compile(r"salar|\bpaid\b|\bpay\b|\bwage|\bearn|مرتب|راتب|اجر\b|اجور|بيدفع")
# "visa" may only be the setting of the question, not a second thing to compare.
_FUNDS_ONLY = re.compile(
    r"(?:in terms of|regarding|concerning|when it comes to|as for|in|of|the|on|compare) (?:visa )?(?:proof of (?:funds|financ\w*)|financial (?:proof|requirements?))|"
    r"(?:من حيث|بخصوص|بالنسبه (?:ل|الي)|في|بين|قارن) ?(?:ال)?(?:اثبات|ل?اثبات) ?(?:ال)?(?:القدره الماليه|مالي)|الاثبات المالي"
)
_MORE_THAN_FUNDS = re.compile(
    r"\band (?:the )?(?:proof|financial|visa|fees?|documents?|insurance|living)|(?:funds|proof|requirements?),? and (?!turkey|germany)|\bfees?\b|\bdocuments?\b|\bhow long\b|insurance|"
    r"و(?:ال)?(?:اثبات|رسوم|اوراق|مستندات|تامين|مده|تاشيره (?!تركيا|المانيا)|معيشه)|رسوم|الاوراق|المستندات|تامين|\bمده\b"
)

# Searched for in the guide's own words; "#" is a number.
_TURKEY_MEDICINE = (
    "تركيا جدول مقارنة الدول طب سنويا دولار خاص معيشة حسب المدينة والسكن",
    "حسب المدينة والسكن طب سنويا: # – # دولار خاص", 38,
)
_TURKEY_STATEMENT = (
    # No country names: they would limit the search to those chapters.
    "كشف حساب لآخر 3 لـ 6 شهور أو خطاب كفالة من ولي الأمر من غير مبلغ محدد رسميا",
    "تركيا وجورجيا: كشف حساب لآخر # لـ # شهور أو خطاب كفالة من ولي الأمر، من غير مبلغ محدد رسميا", 9,
)


def comparison_kind(query: str, countries: list[str]) -> str | None:
    """Which of the three comparisons this is, or None."""
    if not (query or "").strip() or len(countries) != 2:
        return None
    question = normalize_query_text(query.strip().splitlines()[0])
    pair, topics, focus = set(countries), detect_topics(query), _focus(query)
    if not _COMPARES.search(question):
        return None
    if pair == {"بولندا", "المجر"}:
        if topics == ["work"] and "during" in focus and "after" not in focus and not _PAY.search(question):
            return "work"
    elif pair == {"جورجيا", "تركيا"}:
        subjects = focus & {"med", "dent", "pharm", "eng", "cs", "biz", "arch", "law"}
        if topics == ["tuition"] and subjects == {"med"} and not focus & {"pub", "mast"} and not _NAMED_PLACE.search(question):
            return "medicine"
    elif pair == {"ألمانيا", "تركيا"}:
        if (
            "funds" in topics and set(topics) <= {"funds", "visa"}
            and _FUNDS_ONLY.search(question) and not _MORE_THAN_FUNDS.search(question)
        ):
            return "funds"
    return None


def _line(answer: str, pattern: str):
    """The verified fact with these figures, and its page."""
    for line in answer.splitlines():
        found = re.search(pattern, line)
        page = re.search(r"\((?:p|ص)\. (\d+)\)\s*$", line)
        if found and page:
            return found.groups(), page[1]
    return None


def _in_guide(evidence: tuple, search):
    text, pattern, page = evidence
    for chunk in search(text):
        if (chunk.get("metadata") or {}).get("page") != page:
            continue
        found = _compile(pattern).search(_compact(chunk.get("text", "")))
        if found:
            low, high = found.groups()
            if float(low) < float(high):
                return _format_number(low), _format_number(high), chunk
    return None


def comparison_conclusion(kind: str, query: str, answers: dict[str, str], language: str, search) -> tuple[str, list[dict]] | None:
    """The conclusion and any extra page it rests on, or None without the evidence.

    ``answers`` maps each country to the verified facts listed below it.
    """
    english = language == "en"
    egyptian = not english and is_egyptian(query.strip().splitlines()[0])
    if kind == "work":
        poland = _line(answers.get("بولندا", ""), r"needs no work permit.*no official limit on hours|لا يحتاج تصريح عمل.*لا يوجد حد رسمي للساعات")
        hungary = _line(answers.get("المجر", ""), r"(\d+) hours per week.*full-time for up to (\d+) days|(\d+) ساعة أسبوعيًا.*دوامًا كاملًا حتى (\d+) يومًا")
        if not poland or not hungary:
            return None
        hours, days = [value for value in hungary[0] if value]
        if english:
            return (
                f"Poland offers more flexibility for working while studying: a full-time student needs no work permit and there is no official limit on hours (p. {poland[1]}). "
                f"Hungary sets limits: {hours} hours per week during the study period, and full-time work for up to {days} days per year outside it (p. {hungary[1]}).", [])
        if egyptian:
            return (
                f"بولندا فيها مرونة أكتر للشغل وانت بتدرس: الطالب المنتظم مش محتاج تصريح عمل، ومفيش حد رسمي للساعات (ص. {poland[1]}). "
                f"أما المجر ففيها حدود: {hours} ساعة في الأسبوع أثناء الدراسة، ودوام كامل لحد {days} يوم في السنة برة فترة الدراسة (ص. {hungary[1]}).", [])
        return (
            f"بولندا أكثر مرونة للعمل أثناء الدراسة: لا يحتاج الطالب المنتظم تصريح عمل، ولا يوجد حد رسمي للساعات (ص. {poland[1]}). "
            f"أما المجر فتضع حدودًا: {hours} ساعة أسبوعيًا أثناء فترة الدراسة، ودوام كامل حتى {days} يومًا في السنة خارجها (ص. {hungary[1]}).", [])
    if kind == "medicine":
        georgia = _line(answers.get("جورجيا", ""), r"Medicine overall: ([\d,]+)–([\d,]+) USD per year|نطاق الطب إجمالًا: من ([\d,]+) إلى ([\d,]+) دولار سنويًا")
        turkey = _in_guide(_TURKEY_MEDICINE, search) if georgia else None
        if not georgia or not turkey:
            return None
        low, high = [value for value in georgia[0] if value]
        if float(high.replace(",", "")) >= float(turkey[0].replace(",", "")):
            return None
        page = _TURKEY_MEDICINE[2]
        if english:
            return (
                f"By the guide's figures, Georgia is cheaper for medicine: {low}–{high} USD per year (p. {georgia[1]}), against {turkey[0]}–{turkey[1]} USD per year in Turkey (p. {page}). "
                "The Turkish range covers private universities only.", [turkey[2]])
        if egyptian:
            return (
                f"حسب أرقام الدليل، جورجيا أرخص في دراسة الطب: من {low} لـ{high} دولار في السنة (ص. {georgia[1]})، مقابل من {turkey[0]} لـ{turkey[1]} دولار في السنة في تركيا (ص. {page}). "
                "ونطاق تركيا للجامعات الخاصة بس.", [turkey[2]])
        return (
            f"حسب أرقام الدليل، جورجيا أرخص في دراسة الطب: من {low} إلى {high} دولار سنويًا (ص. {georgia[1]})، مقابل {turkey[0]} إلى {turkey[1]} دولار سنويًا في تركيا (ص. {page}). "
            "ونطاق تركيا يخص الجامعات الخاصة فقط.", [turkey[2]])
    if kind == "funds":
        germany = _line(answers.get("ألمانيا", ""), r"Sperrkonto\) of ([\d,]+) EUR for the year.*sponsorship commitment.*scholarship letter|Sperrkonto\) بمبلغ ([\d,]+) يورو للسنة.*تعهد كفالة.*خطاب منحة رسمية")
        turkey = _line(answers.get("تركيا", ""), r"(\d+)-month bank statement or a sponsorship letter|كشف حساب (\d+) أشهر أو خطاب كفالة")
        table = _in_guide(_TURKEY_STATEMENT, search) if germany and turkey else None
        if not germany or not turkey or not table:
            return None
        amount = next(value for value in germany[0] if value)
        months = next(value for value in turkey[0] if value)
        page = _TURKEY_STATEMENT[2]
        if english:
            return (
                f"The main difference is a fixed amount. Germany asks for {amount} EUR for the year in a blocked account, or instead a sponsorship commitment from a resident of Germany or an official scholarship letter (p. {germany[1]}). "
                f"Turkey sets no official amount (p. {page}): a {months}-month bank statement or a sponsorship letter from a parent (p. {turkey[1]}). "
                f"On the length of the Turkish statement the guide's pages differ: page {page} says {table[0]} to {table[1]} months (p. {page}).", [table[2]])
        if egyptian:
            return (
                f"الفرق الأساسي في المبلغ المحدد: ألمانيا بتطلب {amount} يورو للسنة في حساب مغلق، أو بداله تعهد كفالة من مقيم في ألمانيا أو خطاب منحة رسمية (ص. {germany[1]}). "
                f"تركيا مش محددة مبلغ رسمي (ص. {page})، والمطلوب كشف حساب {months} شهور أو خطاب كفالة من ولي الأمر (ص. {turkey[1]}). "
                f"وصفحات الدليل مختلفة في مدة كشف حساب تركيا: صفحة {page} بتقول من {table[0]} لـ{table[1]} شهور (ص. {page}).", [table[2]])
        return (
            f"الفرق الأساسي هو المبلغ المحدد: تطلب ألمانيا {amount} يورو للسنة في حساب مغلق، أو بدلًا منه تعهد كفالة من مقيم في ألمانيا أو خطاب منحة رسمية (ص. {germany[1]}). "
            f"أما تركيا فلا تحدد مبلغًا رسميًا (ص. {page})، والمطلوب كشف حساب {months} أشهر أو خطاب كفالة من ولي الأمر (ص. {turkey[1]}). "
            f"وتختلف صفحات الدليل في مدة كشف الحساب لتركيا: تذكر الصفحة {page} من {table[0]} إلى {table[1]} أشهر (ص. {page}).", [table[2]])
    return None
