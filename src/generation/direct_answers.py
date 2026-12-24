"""Verified yes/no openings (repair P2).

Each rule pairs one exact question with the one guide fact that settles it. The
opening is used only when that fact is really in the answer below it, and it
cites the same page. Anything less certain keeps its previous answer. No model
is involved, and the facts below the opening are never changed.
"""

import re

from src.generation.guide_facts import is_egyptian
from src.query_normalization import normalize_query_text


# Negative wording can reverse the meaning, and a choice ("this or that") has
# no yes or no.
_UNSAFE = re.compile(
    r"\bnot\b|n't\b|\bcannot\b|\billegal|\bforbid|\bprohibit|\bbanned\b|\bor\b|"
    r"\bمش\b|\bليس\b|\bلن\b|\bلم\b|\bما\w+ش\b|ممنوع|محظور|\bولا\b|\bام\b|\bاو\b"
)
# "How", "what", "why": not a yes/no question either.
_OPEN_QUESTION = re.compile(
    r"\b(?:how|what|why|which|when|where|who)\b|\b(?:ازاي|كيف|ايه|ليه|لماذا|لم|امتي|متي|كام|بكام|كم|فين|اين|مين|انهي)\b|^ما |\bما ه[يو]\b|الفرق"
)
_CAN = r"\bcan\b|\bcould\b|\bmay\b|\bpossible\b|\ballowed\b|\blegal\b|\bهل\b|ينفع|اقدر|يقدر|ممكن|يمكن|مسموح|يسمح|يصح|احق|يحق"
_WORK = r"\bwork|\bjobs?\b|عمل|شغل|شتغل"
_VISA = r"\bvisas?\b|فيزا|تاشير"
_ENOUGH = r"\benough\b|\bsufficient|\baccept|\bis .{0,40}\bok\b|كفايه|كافي|يكفي|تكفي|ينفع|مقبول|تقبل"


def _under_18(question: str) -> bool:
    ages = [int(a or b or c) for a, b, c in re.findall(
        r"\b(?:is|am|aged?|turned) (\d{1,2})\b(?! ?(?:%|euro|eur))|\b(\d{1,2})[- ]?(?:years?[- ]old|سنه|عام)|(?:عنده|عندها|عمره|عمرها) (\d{1,2})\b", question)]
    if ages:
        return all(age < 18 for age in ages)
    return bool(re.search(r"under 18|\bminors?\b|قاصر|(?:اقل من|تحت) 18", question))


def _insurance_below_30000(question: str) -> bool:
    if re.search(r"zloty|\bpln\b|dollar|usd|\$|زلوتي|دولار|جنيه|egp", question):
        return False
    amounts = [int(n.replace(",", "")) for n in re.findall(r"\d{1,3}(?:,\d{3})+|\d{4,6}", question)]
    amounts += [int(n) * 1000 for n in re.findall(r"\b(\d{1,3}) ?(?:الف|thousand|k\b)", question)]
    return len(amounts) == 1 and amounts[0] < 30000


# country; what the question must contain; what it may not contain; the fact
# that must be in the answer; opening in English, standard Arabic and Egyptian.
_RULES = (
    ("ألمانيا", (r"scholarship|منحه", r"blocked account|sperrkonto|حساب (?:ال)?مغلق|الحساب المغلق", r"instead|replace|alternative|بدل|بديل"),
     r"partial|جزئي", r"official scholarship letter|خطاب منحة رسمية",
     "Yes. The guide accepts an official scholarship letter as an alternative to the blocked account.",
     "نعم، يذكر الدليل خطاب المنحة الرسمية بديلًا للحساب المغلق.",
     "أيوه، الدليل بيقول إن خطاب المنحة الرسمية بديل للحساب المغلق."),
    ("ألمانيا", (_under_18, _VISA, r"\bfull\b|\b75\b|كامل", r"\bfees?\b|\bpay|\bcost|رسوم|دفع|يورو"),
     r"discount|reduc|\bless\b|\bhalf\b|خصم|تخفيض|\bنص\b|نصف", r"37\.5",
     "No. Applicants under 18 pay 37.5 EUR, not the full 75 EUR.",
     "لا، من هم أقل من 18 سنة يدفعون 37.5 يورو وليس 75 يورو كاملة.",
     "لأ، الأقل من 18 سنة بيدفع 37.5 يورو مش الـ75 يورو كاملة."),
    ("إسبانيا", (r"\b(?:a1|a2|b1)\b", _ENOUGH),
     r"\b(?:b2|c1)\b|\benglish\b|انجليزي|residen|اقام|" + _VISA, r"B1 is not enough|B1 لا يكفي",
     "No. Spanish-taught programmes require B2 (DELE or SIELE); B1 is not enough.",
     "لا، البرامج الإسبانية تتطلب مستوى B2 بشهادة DELE أو SIELE، ومستوى B1 لا يكفي.",
     "لأ، البرامج الإسبانية محتاجة B2 بشهادة DELE أو SIELE، وB1 مش كفاية."),
    ("إسبانيا", (r"\b(?:can|may|could|allowed to|permitted to)\b.{0,20}\bwork\b|\bwork(?:ing)? (?:is |be )?(?:allowed|permitted)|(?:يسمح|مسموح|يمكن|ينفع|اقدر|يقدر|ممكن).{0,15}(?:بالعمل|\bالعمل|الشغل|بالشغل|اشتغل|يشتغل)|(?:العمل|الشغل) مسموح", r"(?:during|while|on) .{0,30}(?:job[- ]?search|looking for)|(?:خلال|اثناء).{0,30}(?:بحث|تدوير)", r"graduat|job[- ]?search|تخرج|اقام"),
     r"contract|عقد", r"working is not allowed during it|بدون عمل خلالها",
     "No. Working is not allowed during the 24-month job-search residence. With a job contract, a direct switch to a work residence is possible.",
     "لا، العمل غير مسموح خلال إقامة البحث عن عمل ومدتها 24 شهرًا. ويمكن التحويل المباشر إلى إقامة عمل بعقد.",
     "لأ، الشغل مش مسموح خلال إقامة البحث عن عمل ومدتها 24 شهر. وممكن التحويل المباشر لإقامة عمل بعقد."),
    ("إسبانيا", (r"\bprice|\bcost|how much|بكام|كام|سعر|تكلف|كم ", r"insurance|تامين"),
     r"housing|tuition|living|\brent|سكن|معيش|مصاريف", r"company authorised in Spain|شركة معتمدة في إسبانيا",
     "The guide does not state a price for this insurance. It gives only the condition: a company authorised in Spain, with cover similar to the public system, for the whole stay.",
     "لا يذكر الدليل سعر هذا التأمين، بل شرطه فقط: من شركة معتمدة في إسبانيا وبتغطية شبيهة بالنظام العام لكل المدة.",
     "الدليل مش ذاكر سعر التأمين ده، ذاكر شرطه بس: من شركة معتمدة في إسبانيا وبتغطية شبيهة بالنظام العام لكل المدة."),
    ("المجر", (_WORK, r"full[- ]?time|دوام كامل|وقت كامل|فول تايم", r"summer|holiday|vacation|outside (?:the )?(?:study|term|semester)|صيف|اجازه|خارج فتره الدراسه"),
     r"\d|\bneed|\brequire|permit\b|\blimit|salary|محتاج|لازم|تصريح|graduat|تخرج|more than|اكتر من|اكثر من|\ball (?:summer|year)|طول", r"full-time for up to 90|دوامًا كاملًا حتى 90",
     "Yes, for up to 90 days per year outside the study period, with a valid student card.",
     "نعم، حتى 90 يومًا في السنة خارج فترة الدراسة، ببطاقة طالب سارية.",
     "أيوه، لحد 90 يوم في السنة برة فترة الدراسة، بكارنيه طالب ساري."),
    ("المجر", (_VISA + r"|refus|reject|رفض", _CAN, r"\bappeal|\bobject\b|\bcontest\b|\bchallenge\b|اعترض|اعتراض|تظلم|اتظلم|طعن"),
     None, r"appealed.{0,40}8 days|appeal.{0,60}8 days|التظلم من الرفض لدى السفارة خلال 8 أيام",
     "Yes. A refusal can be appealed to the embassy within 8 days.",
     "نعم، يمكن التظلم من الرفض لدى السفارة خلال 8 أيام.",
     "أيوه، ممكن تتظلم من الرفض في السفارة خلال 8 أيام."),
    ("بولندا", (r"\bcopy\b|photocop|\bscan|صوره|نسخه", r"(?:acceptance|admission) letter|letter of (?:acceptance|admission)|خطاب (?:ال)?قبول", _CAN + "|" + _ENOUGH),
     r"\bneed|محتاج|لازم|شخصيه|original|الاصل|اصلي|ترجم|translat", r"copies (?:are )?not accepted|no copies|لا تُقبل الصور",
     "No. The original acceptance letter is required; copies are not accepted.",
     "لا، المطلوب خطاب القبول الأصلي، والصور غير مقبولة.",
     "لأ، لازم خطاب القبول الأصلي، والصور مش مقبولة."),
    ("بولندا", (_insurance_below_30000, r"insurance|تامين", _ENOUGH),
     r"month|شهري", r"travel (?:medical )?insurance.{0,30}30,000|تأمين سفر بقيمة 30,000",
     "No. The visa requires travel insurance of 30,000 EUR, valid in Schengen, from a company on the Polish Foreign Ministry's list.",
     "لا، التأشيرة تتطلب تأمين سفر بقيمة 30,000 يورو ساريًا في شنغن من شركة على قائمة الخارجية البولندية.",
     "لأ، الفيزا محتاجة تأمين سفر بـ30,000 يورو ساري في شنجن من شركة على قائمة الخارجية البولندية."),
    ("تركيا", (_WORK, r"first[- ]year|سنه اولي|السنه الاولي|اول سنه", r"bachelor|undergraduate|بكالوريوس"),
     r"\bafter\b|complet|finish|master|بعد|خلص|اتمام|ماجستير", r"after completing the first year|بعد إتمام السنة الأولى",
     "No. Student residence alone does not allow work, and bachelor's students can apply for a part-time work permit only after completing the first year.",
     "لا، إقامة الطالب وحدها لا تسمح بالعمل، ولا يمكن لطالب البكالوريوس التقديم على تصريح عمل جزئي إلا بعد إتمام السنة الأولى.",
     "لأ، إقامة الطالب لوحدها مش بتسمح بالشغل، وطالب البكالوريوس يقدر يقدم على تصريح عمل جزئي بعد إتمام السنة الأولى بس."),
    ("تركيا", (r"\be-?visa|electronic visa|online visa|(?:فيزا|تاشيره) (?:ال)?(?:الكتروني|اون ?لاين)|(?:ال)?(?:فيزا|تاشيره) الالكتروني", r"\bstud|درس|دراس|طالب", _CAN + "|" + _ENOUGH),
     r"touris|سياح|\bneed|محتاج|لازم|student visa|(?:فيزا|تاشيره) (?:ال)?(?:طالب|دراس)", r"e-visa is for tourism only|التأشيرة الإلكترونية للسياحة فقط",
     "No. The e-visa is for tourism only; Egyptians need a student visa.",
     "لا، التأشيرة الإلكترونية للسياحة فقط، ويحتاج المصري إلى تأشيرة طالب.",
     "لأ، الفيزا الإلكترونية للسياحة بس، والمصري محتاج فيزا طالب."),
    ("تركيا", (r"\bfail|سقط|رسب|ما ?نجح", r"english|turkish|language|انجليزي|لغه|تركي", r"\b(?:lose|losing|lost)\b.{0,25}\b(?:place|seat|admission|offer|acceptance)|(?:يضيع|هيضيع|اخسر|هخسر|افقد|يفقد|هيخسر).{0,20}(?:مكان|قبول|مقعد)"),
     r"preparatory|hazirlik|hazırlık|تحضيري", r"do not pass enter a preparatory year|من لا ينجح يدخل سنة تحضيرية",
     "No. Students who do not pass enter a preparatory year (Hazırlık), charged at full fees in private universities.",
     "لا، من لا ينجح يدخل سنة تحضيرية (Hazırlık) برسوم كاملة في الجامعات الخاصة.",
     "لأ، اللي ما ينجحش بيدخل سنة تحضيرية (Hazırlık) بمصاريف كاملة في الجامعات الخاصة."),
    ("إيطاليا", (_VISA, r"(?:without|من غير|بدون).{0,30}(?:accommodation|housing|\broom|سكن)", r"\bcan\b|\bmay\b|possible|allowed|ينفع|اقدر|ممكن|يمكن|يصح"),
     r"refus|reject|رفض|dorm|جامعي", r"confirmed accommodation is a visa (?:condition|requirement)|accommodation is a (?:condition|requirement)|السكن المؤكد شرط للتأشيرة",
     "No. Confirmed accommodation is a condition for the visa, so it must be booked before applying.",
     "لا، السكن المؤكد شرط للتأشيرة، لذلك يجب حجزه قبل التقديم.",
     "لأ، السكن المؤكد شرط للفيزا، فلازم يتحجز قبل التقديم."),
    ("إيطاليا", (r"\b(?:one|two|three|1|2|3) skills?\b|مهارتين|مهاره واحده|(?:ثلاث|3) مهارات", r"english|انجليزي", _ENOUGH, _VISA + r"|embassy|سفاره"),
     None, r"all four skills|المهارات الأربع",
     "No. For English-taught programmes, the embassy accepts only a B2 certificate covering all four skills.",
     "لا، للبرامج الإنجليزية تقبل السفارة فقط شهادة B2 في المهارات الأربع.",
     "لأ، للبرامج الإنجليزية السفارة بتقبل بس شهادة B2 في المهارات الأربع."),
    ("إيطاليا", (r"\bfail|سقط|رسب", r"\ball\b|\bevery\b|كل المواد|كل الامتحانات|جميع|كل حاجه", r"residen|permit|اقام", r"renew|extend|تجدد|تجديد"),
     r"one exam|two exams|امتحان واحد|ماده واحده|refus|reject|cancel|رفض|لغي|الغا|\bexcept\b|\bbut\b|\bالا\b|ما ?عدا", r"passing at least one exam|at least one (?:passed )?exam|النجاح في امتحان واحد على الأقل",
     "No. Renewal requires passing at least one exam.",
     "لا، يشترط التجديد النجاح في امتحان واحد على الأقل.",
     "لأ، التجديد شرطه إن الطالب ينجح في امتحان واحد على الأقل."),
)


def _present(cue, question: str) -> bool:
    return cue(question) if callable(cue) else bool(re.search(cue, question))


def verified_opening(query: str, answer: str, countries: list[str], language: str) -> str | None:
    """A direct first sentence for this question, or None when unsure."""
    if len(countries) != 1 or not (query or "").strip():
        return None
    first_line = query.strip().splitlines()[0]
    question = normalize_query_text(first_line)
    if _UNSAFE.search(question):
        return None
    matched = [
        rule for rule in _RULES
        if rule[0] == countries[0]
        and all(_present(cue, question) for cue in rule[1])
        and not (rule[2] and re.search(rule[2], question))
    ]
    if len(matched) != 1:
        return None
    _, _, _, fact, english, standard, egyptian = matched[0]
    if english.startswith(("Yes", "No.")):
        asked = question
        if "appealed" in english:
            # "Can I appeal, and within how long?": the opening gives both.
            asked = re.sub(r"\bhow (?:long|many days)\b|قد ايه|كام يوم|كم يوما?", " ", question)
        if _OPEN_QUESTION.search(asked):
            return None
    colloquial = is_egyptian(first_line) or bool(re.search(r"\bه[تي](?!يه)\w{3,}|\bهن(?:دفع|قدم|حتاج)", question))
    for line in answer.splitlines():
        page = re.search(r"\((?:p|ص)\. \d+\)\s*$", line)
        if page and re.search(fact, line, re.IGNORECASE):
            opening = english if language == "en" else egyptian if colloquial else standard
            return f"{opening} {page[0].strip()}"
    return None
