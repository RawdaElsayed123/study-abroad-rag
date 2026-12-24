"""Checks for free answers to general questions (repair R5).

No topic rule covers these questions, so nothing checked the model's answer.
The helpers here keep its instructions inside the context window, find the
guide's own question that matches, and recognise answers the guide does not
support. They call no model themselves.
"""

import math
import re

from src.generation.guide_facts import _NAMED_PLACE
from src.query_normalization import normalize_query_text


# The model's window is 3,072 tokens for these prompts. Ollama silently drops the
# beginning of a longer prompt, and the beginning holds the instructions. The
# estimate was measured on 18 real prompts (within about 60 tokens).
MAX_PROMPT_TOKENS = 2940
# Similarity between a question and the guide's own questions. Measured over the
# whole guide: 33 unsupported questions reached 0.53 at most, supported ones
# started at 0.57.
SAME_QUESTION = 0.55

NOT_IN_GUIDE = {
    "en": "The guide does not contain enough information to answer this question.",
    "ar": "لا يذكر الدليل معلومات كافية للإجابة عن هذا السؤال.",
}

_COST_RULES = (
    "- Never present a category", "- For broad cost questions", "- Keep tuition, living", "- For comparisons",
    "- إذا كان السؤال عامًا عن التكلفة",
)
# Two rules said once, more briefly; the rule itself stays.
_NOTHING_ADDED = "- Do not add a threshold or a duration unless stated."
_COUNTRIES = ("ألمانيا", "إسبانيا", "إيطاليا", "المجر", "بولندا", "تركيا", "جورجيا")
_NOTHING_FOUND = re.compile(
    r"\bnot (?:explicitly |directly |specifically )?(?:stated|provided|mentioned|specified|available|found|given|covered)\b|"
    r"\bno (?:relevant |specific )?(?:information|mention)\b|\bdoes(?:n't| not) (?:state|mention|provide|contain|specify)\b|"
    r"(?:غير|ليس|ليست) (?:موجود|مذكور|متوفر|متاح|محدد)|لم (?:يتم ذكر|يذكر|ترد|يرد)|"
    r"لا (?:يوجد|توجد|تتوفر|يتوفر|يذكر|تذكر|يحتوي|تحتوي)[^.]{0,30}(?:معلوم|ذكر|المستند|الدليل)|مفيش معلوم|مش مذكور"
)
# Asking for the name of a business or a service provider ("the best bank",
# "which mobile company"), not merely mentioning one ("documents for the bank").
_BUSINESS = (
    r"(?:compan(?:y|ies)|operators?|networks?|carriers?|providers?|sims?|banks?|dentists?|doctors?|hospitals?|clinics?|gyms?|"
    r"restaurants?|airlines?|shops?|stores?|supermarkets?|apps?|barbers?|salons?|clubs?)"
)
_BUSINESS_AR = (
    r"(?:شركه|شركات|شبكه|شبكات|شريحه|خط|خطوط|بنك|بنوك|دكتور|دكاتره|طبيب|اطباء|مستشفي|مستشفيات|عياده|عيادات|جيم|مطعم|مطاعم|"
    r"طيران|محل|محلات|سوبر ماركت|تطبيق|حلاق|صالون|نادي|ناد|نوادي)"
)
_WORDS = r"(?:(?!(?:does|do|did|is|are|the|for|to|a|an|of|in|if|from|at|with|way|time|and|or)\b)[\w'-]+ ){0,3}"
_WORDS_AR = r"(?:(?!(?:من|في|عن|علي|الي|قبل|بعد|لو|طريقه|وقت|مع|هو|هي)\b)\w+ ){0,2}"
_ASKS_FOR_PROVIDER = re.compile(
    rf"\b(?:best|cheapest|nearest|closest|good|famous|popular|top|which|(?:recommend|suggest)(?: me)?(?: an?| the| some| any)?|"
    rf"(?:which|any|one) of the|names? of(?: the| an?| some| any)?) {_WORDS}{_BUSINESS}\b|"
    rf"\bwhat (?:[\w'-]+ )?{_BUSINESS}(?= (?:is|are|should|can|could|do|does|would|to|in|has|have|offers?)\b|\W*$)|"
    rf"\b{_BUSINESS} names?\b|"
    rf"(?:\b(?:و)?(?:احسن|افضل|انهي|ارخص|اقرب|اشهر|اي|ايه|ما|اسم|اسماء|اسامي)|رشح\w*|\bاذكر\w*|\bقول\w*) {_WORDS_AR}(?:ال|لل)?{_BUSINESS_AR}\b|"
    rf"\b{_BUSINESS_AR} (?:\w+ ){{0,2}}?(?:احسن|افضل|ارخص|كويس\w*|جيده?|مناسبه?)\b|"
    r"\b(?:شريحه|خط)\b.{0,25}(?:منين|من فين|من اين|انهي)\b"
)
# The name written on a contract or an account is a different question.
_NAME_ON_PAPER = re.compile(r"\b(?:اسم|name)\b.{0,30}\b(?:لازم|يكون|يجب|مكتوب|must|written|appear)\b")
_ORDINARY_NAMES = {
    "egypt", "egyptian", "egyptians", "germany", "german", "spain", "spanish", "italy", "italian", "hungary", "hungarian",
    "poland", "polish", "turkey", "turkish", "georgia", "georgian", "europe", "european", "arabic", "english", "arab",
    "central", "bank", "students", "student", "health", "insurance", "euros", "embassy",
}


def estimated_tokens(text: str) -> float:
    return (
        0.386 * len(re.findall(r"[\u0600-\u06ff]", text))
        + 1.519 * len(re.findall(r"\d", text))
        + 0.14 * len(re.findall(r"[A-Za-z]", text))
        + 2.159 * len(re.findall(r"[^\w\s]", text))
        + 0.475 * text.count("\n")
    )


def fits(prompt: str) -> bool:
    return estimated_tokens(prompt) <= MAX_PROMPT_TOKENS


def without_cost_rules(prompt: str) -> str:
    """Free about 180 tokens without losing evidence or an honesty rule.

    Also drops the file name repeated above every page; page numbers stay.
    """
    lines = []
    for line in prompt.split("\n"):
        if line.startswith((*_COST_RULES, "Document: ", "- Do not add a duration")):
            continue
        lines.append(_NOTHING_ADDED if line.startswith("- Do not add a threshold") else line)
    return "\n".join(lines)


def passage_prompt(question: str, matches: list[dict], language: str) -> str:
    """Ask about the matching section alone, without the general rules."""
    name = "English" if language == "en" else "Modern Standard Arabic"
    passage = "\n\n".join(section["text"] for section in matches)
    return f"""Passage from a guide for parents (in Arabic):
{passage}

Question: {question}

Using only this passage, answer the question in {name} in one to three short sentences. Keep every condition or exception the passage gives. If the passage does not answer the question, write only: Not stated.

Answer in {name} only:"""


def found_nothing(answer: str) -> bool:
    text = normalize_query_text(re.sub(r"^[\s\-•*]+|[\s.!]+$", "", answer or ""))
    if len(re.findall(r"\w", text)) < 3:
        return True
    return len(text) < 220 and bool(_NOTHING_FOUND.search(text))


def asks_for_a_provider(question: str) -> bool:
    text = normalize_query_text(question)
    return bool(_ASKS_FOR_PROVIDER.search(text)) and not _NAME_ON_PAPER.search(text)


def _names(text: str) -> set[str]:
    return {name.casefold() for name in re.findall(r"\b[A-ZÀ-Ž][A-Za-zÀ-ž]{2,}", text)}


def unsupported(question: str, answer: str, evidence: str, guide: str, language: str) -> bool:
    """True when the answer cannot have come from the guide.

    ``evidence`` is every retrieved page; ``guide`` is the whole document.
    """
    if found_nothing(answer):
        return True
    in_question = {word.casefold() for word in re.findall(r"[A-Za-zÀ-ž]{3,}", question)}
    if asks_for_a_provider(question):
        # Only a name from the retrieved pages answers this, and a university
        # is not a bank or a phone company.
        given = (_names(answer) & _names(evidence)) - in_question
        return not any(not _NAMED_PLACE.search(name) for name in given)
    if language == "ar":
        # Arabic answers keep the guide's Latin names; any other was made up.
        known = {word.casefold() for word in re.findall(r"[A-Za-zÀ-ž]{2,}", guide)}
        return bool(_names(answer) - known - in_question)
    return False


def passage_supports(question: str, answer: str, passage: str, language: str) -> bool:
    """Check an answer drawn from the guide's own section on the question.

    The section settles what is relevant, so advice without a name is fine;
    a name that the section does not contain is not.
    """
    if found_nothing(answer):
        return False
    known = {word.casefold() for word in re.findall(r"[A-Za-zÀ-ž]{2,}", f"{passage} {question}")}
    if language == "ar":
        return not _names(answer) - known
    if asks_for_a_provider(question):
        inside = re.sub(r"(?:^|[.!?:]\s+|\n\W*)[A-Z][\w'-]*", " ", answer)
        return not _names(inside) - known - _ORDINARY_NAMES
    return True


def covers_several_countries(matches: list[dict]) -> bool:
    text = normalize_query_text(" ".join(section["text"] for section in matches[:1]))
    return sum(normalize_query_text(country) in text for country in _COUNTRIES) > 1


def on_page(page, language: str) -> str:
    """The guide has a section on this, but no reliable summary of it."""
    if language == "en":
        return (f"The guide covers this question on page {page}, but I could not give a reliable short answer "
                f"from that section. Please read page {page} of the guide.")
    return (f"يتناول الدليل هذا السؤال في الصفحة {page}، لكن تعذر تلخيص هذا الجزء بشكل موثوق. "
            f"يرجى الرجوع إلى الصفحة {page} من الدليل.")


def guide_pages(retriever, retrieved_chunks: list[dict]) -> list[dict]:
    """Every indexed page of the documents these chunks came from."""
    sources = {(chunk.get("metadata") or {}).get("source") for chunk in retrieved_chunks}
    documents = getattr(getattr(retriever, "bm25_retriever", None), "documents", None) or []
    pages = [chunk for chunk in documents if (chunk.get("metadata") or {}).get("source") in sources]
    return pages or list(retrieved_chunks)


def sections(chunks: list[dict]) -> list[tuple[list[str], dict]]:
    """The guide's numbered questions in these pages, each with its answer."""
    found, seen = [], set()
    for chunk in chunks:
        for part in re.split(r"(?:^|\n)\d{1,2}\n–\n", chunk.get("text", ""))[1:]:
            heading = re.match(r"(?:[^؟?]{4,200}[؟?]\s*){1,4}", part)
            if not heading:
                continue
            key = re.sub(r"\s+", " ", heading[0]).strip()
            if key in seen or len(part) - len(heading[0]) < 40:
                continue
            seen.add(key)
            asked = [item.strip() for item in re.findall(r"[^؟?:]{4,}[؟?]", key)]
            found.append((asked, {"text": part.strip(), "metadata": dict(chunk.get("metadata") or {})}))
    return found


_EMBEDDED: dict[str, list[float]] = {}


def matching_sections(question: str, chunks: list[dict], embed) -> list[dict]:
    """The sections whose own question is the one asked, best first."""
    candidates = sections(chunks)
    headings = [heading for asked, _ in candidates for heading in asked]
    if not headings:
        return []
    missing = [text for text in dict.fromkeys([question, *headings]) if text not in _EMBEDDED]
    if missing:
        if len(_EMBEDDED) > 1000:
            _EMBEDDED.clear()
            missing = list(dict.fromkeys([question, *headings]))
        for text, vector in zip(missing, embed(missing)):
            length = math.sqrt(sum(value * value for value in vector)) or 1.0
            _EMBEDDED[text] = [value / length for value in vector]
    asked_vector = _EMBEDDED[question]
    scored = sorted((
        (max(sum(a * b for a, b in zip(asked_vector, _EMBEDDED[text])) for text in asked), index)
        for index, (asked, _) in enumerate(candidates) if asked
    ), reverse=True)
    best = scored[0][0]
    if best < SAME_QUESTION:
        return []
    return [candidates[index][1] for score, index in scored[:3] if score >= best - 0.08]
