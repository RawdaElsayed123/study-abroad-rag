import re

from src.query_normalization import (
    PROFILE_COUNTRY_ALIASES,
    normalize_query_text,
)


PROFILE_FIELDS = (
    "target_country",
    "study_level",
    "major",
    "academic_score",
    "budget",
    "currency",
    "language_level",
    "language_certificate",
    "study_year",
)

COUNTRY_ALIASES = PROFILE_COUNTRY_ALIASES

_CURRENCY_ALIASES = {
    "EUR": ("eur", "€", "euro", "euros", "يورو"),
    "USD": ("usd", "$", "dollar", "dollars", "دولار"),
    "GBP": ("gbp", "£", "pound", "pounds", "جنيه إسترليني"),
    "PLN": ("pln", "zł", "zl", "zloty", "zlotys", "زلوتي"),
    "TRY": ("try", "₺", "lira", "liras", "ليرة تركية"),
    "GEL": ("gel", "lari", "لاري"),
    "HUF": ("huf", "forint", "فورنت"),
    "CAD": ("cad", "canadian dollar", "دولار كندي"),
    "AUD": ("aud", "australian dollar", "دولار أسترالي"),
}


def _normalize(text: str) -> str:
    return normalize_query_text(text)


def _clean_value(value: str, limit: int = 100) -> str:
    value = re.sub(r"[\x00-\x1f\x7f]", " ", value)
    return re.sub(r"\s+", " ", value).strip(" \t\r\n.,;:!?؟،؛")[:limit]


def normalize_student_profile(profile: object) -> dict[str, str]:
    if not isinstance(profile, dict):
        return {}

    normalized: dict[str, str] = {}
    for field in PROFILE_FIELDS:
        value = profile.get(field)
        if not isinstance(value, str):
            continue
        value = _clean_value(value)
        if value:
            normalized[field] = value

    country = normalized.get("target_country")
    if country:
        country_matches = _country_mentions(country)
        if len({item[2] for item in country_matches}) == 1:
            normalized["target_country"] = country_matches[-1][2]
        else:
            normalized.pop("target_country", None)

    level = _study_level(normalized.get("study_level", ""))
    if level:
        normalized["study_level"] = level
    elif "study_level" in normalized:
        normalized.pop("study_level")

    currency = _currency(normalized.get("currency", ""))
    if currency:
        normalized["currency"] = currency
    elif "currency" in normalized:
        normalized.pop("currency")

    return normalized


def _country_mentions(text: str) -> list[tuple[int, int, str]]:
    normalized = _normalize(text)
    mentions = []
    for country, aliases in COUNTRY_ALIASES.items():
        for alias in aliases:
            alias = _normalize(alias)
            for match in re.finditer(
                rf"(?<!\w){re.escape(alias)}(?!\w)",
                normalized,
            ):
                mentions.append((match.start(), match.end(), country))
    return sorted(mentions)


def _study_level(text: str) -> str | None:
    normalized = _normalize(text)
    matches = (
        ("Bachelor's", r"\b(?:bachelor(?:'s)?|undergraduate)\b|بكالوريوس"),
        ("Master's", r"\b(?:master(?:'s)?|postgraduate)\b|ماجستير"),
        ("Doctorate", r"\b(?:doctorate|doctoral|phd)\b|دكتوراه"),
    )
    found = [
        (match.start(), level)
        for level, pattern in matches
        for match in re.finditer(pattern, normalized)
    ]
    return max(found)[1] if found else None


def _currency(text: str) -> str | None:
    normalized = _normalize(text)
    for code, aliases in _CURRENCY_ALIASES.items():
        if any(_normalize(alias) in normalized for alias in aliases):
            return code
    return None


def _extract_country(text: str) -> str | None:
    mentions = _country_mentions(text)
    countries = {item[2] for item in mentions}
    if len(countries) == 1:
        return mentions[-1][2]
    normalized = _normalize(text)
    for marker in ("instead of", "rather than", "بدل"):
        marker_index = normalized.find(marker)
        if marker_index >= 0:
            preceding = _country_mentions(normalized[:marker_index])
            if preceding:
                return preceding[-1][2]
    for marker in (" but ", " لكن "):
        marker_index = normalized.find(marker)
        if marker_index >= 0:
            following = _country_mentions(normalized[marker_index + len(marker):])
            if following:
                return following[-1][2]
    for marker in ("actually", "i meant", "اقصد", "قصدي"):
        marker_index = normalized.find(marker)
        if marker_index >= 0:
            following = _country_mentions(normalized[marker_index + len(marker):])
            if following:
                return following[-1][2]
    correction_markers = (
        "sorry",
    )
    if len(countries) > 1 and any(marker in normalized for marker in correction_markers):
        return mentions[-1][2]
    return None


def _extract_major(text: str) -> str | None:
    normalized = _normalize(text)
    patterns = (
        r"\b(?:my\s+)?major\s+(?:is|in)\s+([^,.;!?؟]+)",
        r"\b(?:majoring|speciali[sz]ing|speciali[sz]ation)\s+in\s+([^,.;!?؟]+)",
        r"\bfield of study\s*(?:is|:)?\s*([^,.;!?؟]+)",
        r"\b(?:study|studying)\s+(?:(?:a|an)\s+)?([^,.;!?؟]+)",
        r"(?:تخصصي|تخصص|مجال الدراسه(?:\s+هو)?)\s+([^,،.;!?؟]+)",
        r"(?:ادرس|هدرس|بدراسه)\s+([^,،.;!?؟]+)",
    )
    candidate = None
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            candidate = match.group(1)
            break
    if not candidate:
        return None

    for aliases in COUNTRY_ALIASES.values():
        for alias in aliases:
            country_match = re.search(
                rf"(?<!\w){re.escape(_normalize(alias))}(?!\w)",
                candidate,
            )
            if country_match:
                candidate = candidate[:country_match.start()]
                break
    candidate = re.sub(
        r"\b(?:bachelor(?:'s)?|undergraduate|master(?:'s)?|postgraduate|"
        r"doctorate|doctoral|phd|degree)\b|بكالوريوس|ماجستير|دكتوراه",
        " ",
        candidate,
    )
    candidate = re.sub(
        r"^(?:in|at|for|a|an|the|في|بال|ب|هو)\s+|"
        r"\s+(?:in|at|في|بال|ب)$",
        " ",
        candidate,
    )
    candidate = _clean_value(candidate, 80)
    if not candidate or _normalize(candidate) in {
        "study",
        "studies",
        "cost",
        "costs",
        "tuition",
        "living costs",
        "abroad",
        "in",
        "at",
        "for",
        "في",
        "بال",
        "ب",
    }:
        return None
    return candidate


def _extract_academic_score(text: str) -> str | None:
    normalized = _normalize(text)
    match = re.search(
        r"(?:grade|score|average|gpa|percentage|mark|marks|"
        r"مجموعي?|درجتي|نسبتي|النسبه)\s*(?:(?:is|of|:|=)\s*)?"
        r"(\d{1,3}(?:[.,]\d+)?(?:\s*(?:/\s*\d{1,3}|out of\s*\d{1,3}|من\s*\d{1,3}))?"
        r"\s*(?:%|٪|percent|percentage)?)",
        normalized,
    )
    return _clean_value(match.group(1)) if match else None


def _extract_budget(text: str) -> tuple[str | None, str | None]:
    normalized = _normalize(text)
    marker = re.search(
        r"(?:budget(?:\s+(?:is|of))?|spending limit|can spend|"
        r"ميزانيتي|ميزانيه|المبلغ المتاح)\s*[:=]?\s*",
        normalized,
    )
    if not marker:
        return None, None

    window = normalized[marker.end():marker.end() + 100]
    amount = re.search(
        r"\d+(?:[,\s]\d{3})*(?:\.\d+)?|\d+(?:[.,]\d+)?",
        window,
    )
    currency = _currency(window)
    if not amount:
        return None, currency
    amount_value = re.sub(r"\s+", "", amount.group(0))
    return amount_value, currency


def _extract_language(text: str) -> tuple[str | None, str | None]:
    normalized = _normalize(text)
    certificates = (
        ("IELTS", r"\bielts\b\s*(?:score)?\s*[:=]?\s*(\d(?:\.\d)?)?"),
        ("TOEFL", r"\btoefl\b\s*(?:score)?\s*[:=]?\s*(\d{2,3})?"),
        ("PTE", r"\bpte\b\s*(?:score)?\s*[:=]?\s*(\d{2,3})?"),
    )
    for name, pattern in certificates:
        match = re.search(pattern, normalized)
        if match:
            score = match.group(1)
            return None, f"{name} {score}".strip()

    match = re.search(
        r"\b([a-c][12])\b|"
        r"\b(beginner|elementary|intermediate|upper-intermediate|advanced|fluent)\b|"
        r"(مبتدئ|مبتدئه|متوسط|متقدمه|متقدم|طليق)",
        normalized,
    )
    if match:
        return _clean_value(match.group(0).upper()), None
    return None, None


def _extract_study_year(text: str) -> str | None:
    normalized = _normalize(text)
    years = list(
        re.finditer(r"(?<!\d)20\d{2}(?:\s*[/\-]\s*(?:20)?\d{2})?(?!\d)", normalized)
    )
    year_cues = (
        r"target(?:ing)?(?:\s+(?:study\s+)?year)?",
        r"start(?:ing)?\s+in",
        r"academic\s+year(?:\s+of)?",
        r"entry\s+year",
        r"year\s+of\s+study",
        r"سنه الدراسه",
        r"(?:العام الدراسي|للعام الدراسي)",
        r"سنه",
        r"عام",
    )
    for year in reversed(years):
        prefix = normalized[max(0, year.start() - 60):year.start()].strip()
        if any(re.search(rf"(?:{cue})\s*[:=]?\s*$", prefix) for cue in year_cues):
            return re.sub(r"\s+", "", year.group(0))
    return None


def update_student_profile(
    text: str,
    profile: object = None,
) -> dict[str, str]:
    updated = normalize_student_profile(profile)
    if not isinstance(text, str) or not text.strip():
        return updated

    country = _extract_country(text)
    if country:
        updated["target_country"] = country

    level = _study_level(text)
    if level:
        updated["study_level"] = level

    major = _extract_major(text)
    if major:
        updated["major"] = major

    score = _extract_academic_score(text)
    if score:
        updated["academic_score"] = score

    budget, currency = _extract_budget(text)
    if budget:
        updated["budget"] = budget
        if currency:
            updated["currency"] = currency
        else:
            updated.pop("currency", None)
    elif currency:
        updated["currency"] = currency

    language_level, language_certificate = _extract_language(text)
    if language_level:
        updated["language_level"] = language_level
    if language_certificate:
        updated["language_certificate"] = language_certificate

    study_year = _extract_study_year(text)
    if study_year:
        updated["study_year"] = study_year

    return updated


def student_profile_for_question(
    question: str,
    current_profile: object = None,
    clarification: object = None,
) -> dict[str, str]:
    normalized_question = _normalize(question).strip()
    profile = (
        {}
        if normalized_question.startswith(("new question", "سؤال جديد"))
        else normalize_student_profile(current_profile)
    )
    profile = update_student_profile(question, profile)

    clarification_profile = normalize_student_profile(clarification)
    explicit_profile = update_student_profile(question)
    for field, value in clarification_profile.items():
        if field not in explicit_profile:
            profile[field] = value
    return profile


def summarize_student_profile(profile: object) -> str:
    values = normalize_student_profile(profile)
    labels = (
        ("target_country", "target country"),
        ("study_level", "study level"),
        ("major", "major"),
        ("academic_score", "academic score"),
        ("budget", "budget"),
        ("currency", "budget currency"),
        ("language_level", "language level"),
        ("language_certificate", "language certificate"),
        ("study_year", "target study year"),
    )
    return "; ".join(
        f"{label}: {values[field]}"
        for field, label in labels
        if values.get(field)
    )
