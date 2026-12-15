import re
import unicodedata


COUNTRY_ALIASES = {
    "ألمانيا": [
        "ألمانيا", "المانيا", "الألمانية", "الالمانية", "ألماني", "الماني",
        "الألماني", "الالماني", "germany", "german", "deutschland",
        "almania", "elmania", "germeny", "germnay", "المانيه",
    ],
    "إسبانيا": [
        "إسبانيا", "اسبانيا", "الإسبانية", "الاسبانية", "إسباني", "اسباني",
        "spain", "spanish", "españa", "espana", "espania", "spane", "اسپانيا", "سبانيا",
    ],
    "إيطاليا": [
        "إيطاليا", "ايطاليا", "الإيطالية", "الايطالية", "إيطالي", "ايطالي",
        "italy", "italian", "italia", "itally", "milan", "ميلانو", "ايطاليه",
    ],
    "المجر": [
        "المجر", "للمجر", "هنغاريا", "مجري", "مجرية", "hungary", "hungarian",
        "hungaria", "hungria", "hungery", "هنجاريا", "مجارستان",
    ],
    "بولندا": [
        "بولندا", "البولندية", "بولندي", "poland", "polish", "polen",
        "polonia", "polend", "بولنده",
    ],
    "تركيا": [
        "تركيا", "التركية", "تركي", "turkey", "turkish", "türkiye",
        "turkiye", "turkia", "تركيه",
    ],
    "جورجيا": [
        "جورجيا", "الجورجية", "جورجي", "georgia", "georgian",
        "georgiya", "georga", "sakartvelo", "جرجيا", "جورجيه",
    ],
}

COUNTRY_NAMES_EN = {
    "ألمانيا": "Germany",
    "إسبانيا": "Spain",
    "إيطاليا": "Italy",
    "المجر": "Hungary",
    "بولندا": "Poland",
    "تركيا": "Turkey",
    "جورجيا": "Georgia",
}

PROFILE_COUNTRY_NAMES = {
    "Germany": "ألمانيا",
    "Spain": "إسبانيا",
    "Italy": "إيطاليا",
    "Hungary": "المجر",
    "Poland": "بولندا",
    "Turkey": "تركيا",
    "Georgia": "جورجيا",
}

PROFILE_COUNTRY_ALIASES = {
    english_name: tuple(COUNTRY_ALIASES[arabic_name])
    for english_name, arabic_name in PROFILE_COUNTRY_NAMES.items()
}

_SAFE_VARIANTS = {
    "tution": "tuition",
    "tutition": "tuition",
    "accomodation": "accommodation",
    "acommodation": "accommodation",
    "requirments": "requirements",
    "reqirements": "requirements",
    "requiremnts": "requirements",
    "requiements": "requirements",
    "admisson": "admission",
    "admisison": "admission",
    "insurence": "insurance",
    "langauge": "language",
    "languge": "language",
    "studing": "studying",
    "scholorship": "scholarship",
    "documants": "documents",
    "appartments": "apartments",
    "germeny": "Germany",
    "germnay": "Germany",
    "almania": "Germany",
    "elmania": "Germany",
    "espania": "Spain",
    "spane": "Spain",
    "itally": "Italy",
    "hungery": "Hungary",
    "polend": "Poland",
    "georga": "Georgia",
    "المانيه": "ألمانيا",
    "اسپانيا": "إسبانيا",
    "سبانيا": "إسبانيا",
    "ايطاليه": "إيطاليا",
    "هنجاريا": "المجر",
    "بولنده": "بولندا",
    "تركيه": "تركيا",
    "جرجيا": "جورجيا",
    "جورجيه": "جورجيا",
    "متطلبت": "متطلبات",
    "ماجستر": "ماجستير",
    "بكالوريس": "بكالوريوس",
    "تيوشن": "tuition",
    "اكوموديشن": "accommodation",
    "اكيوموديشن": "accommodation",
    "انشورنس": "insurance",
}


def _normalize_arabic_script(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", text)
    text = re.sub(r"[أإآٱ]", "ا", text)
    return (
        text.replace("ى", "ي")
        .replace("ؤ", "و")
        .replace("ئ", "ي")
        .replace("ة", "ه")
    )


def normalize_for_matching(text: str) -> str:
    return _normalize_arabic_script(text).casefold()


def _replace_variants(text: str, variants: list[tuple[str, str]]) -> str:
    for variant, canonical in variants:
        text = re.sub(
            rf"(?<!\w){re.escape(variant)}(?!\w)",
            lambda _match: canonical,
            text,
            flags=re.IGNORECASE,
        )
    return text


_NORMALIZED_VARIANTS = sorted(
    (
        (normalize_for_matching(variant), normalize_for_matching(canonical))
        for variant, canonical in _SAFE_VARIANTS.items()
    ),
    key=lambda item: len(item[0]),
    reverse=True,
)

_RETRIEVAL_VARIANTS = sorted(
    _SAFE_VARIANTS.items(),
    key=lambda item: len(item[0]),
    reverse=True,
)


def normalize_query_text(text: str) -> str:
    normalized = normalize_for_matching(text)
    return _replace_variants(normalized, _NORMALIZED_VARIANTS)


def contains_country_alias(normalized_text: str, normalized_alias: str) -> bool:
    if re.search(r"[a-z0-9]", normalized_alias):
        return bool(
            re.search(
                rf"(?<!\w){re.escape(normalized_alias)}(?!\w)",
                normalized_text,
            )
        )
    return normalized_alias in normalized_text


def prepare_retrieval_query(text: str) -> str:
    prepared = _replace_variants(text or "", _RETRIEVAL_VARIANTS)
    return _normalize_arabic_script(prepared)
