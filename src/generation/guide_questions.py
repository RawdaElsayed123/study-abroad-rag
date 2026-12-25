"""The guide's own 46 questions, each with a reviewed answer and page numbers.

A visitor's wording is compared with ten stored phrasings of every question.
Choosing one automatically was right too rarely, so the nearest questions are
offered and the visitor picks one. The answer is then shown exactly as stored:
no language model writes or changes it. Answers that differ by country are kept
apart, so a question about one country gets that country only.

A question that names a country also gets the stored facts nearest to it. They
are the finished sentences of ``guide_facts``, again without a language model.
"""

import hashlib
import json
import logging
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from src.config import embedding_model_name
from src.generation.guide_facts import _NAMED_PLACE, detect_topics
from src.query_normalization import normalize_query_text


logger = logging.getLogger(__name__)
DATA = Path(__file__).with_name("guide_questions_data")
OFFERED = 3
# Below this nothing is offered and the question is answered the usual way.
MINIMUM_SIMILARITY = 0.55
# From here a question is taken to be the stored one; see ``asks_generally``.
SAME_QUESTION_SIMILARITY = 0.69
MAX_QUESTION_CHARS = 500
FACTS_SHOWN = 3
FACTS_PER_COMPARED_COUNTRY = 2
MINIMUM_FACT_SIMILARITY = 0.50
# Below this the page says that it found no direct answer, only what is nearest.
CLOSE_FACT_SIMILARITY = 0.60
_ENGLISH_NAMES = {
    "ألمانيا": "Germany", "إيطاليا": "Italy", "إسبانيا": "Spain", "المجر": "Hungary",
    "بولندا": "Poland", "تركيا": "Turkey", "جورجيا": "Georgia",
}


# Topics people ask about that the guide does not contain. The list is short on
# purpose: each entry was checked against the guide and every stored question, so
# that a question the guide does answer is never turned away.
_NOT_COVERED = (
    # label (Arabic, English), words that name the topic
    (("الدكتوراه", "PhD programmes"), r"\bph\.?d\b|\bdoctora(?:te|l)\b|دكتوراه"),
    (("الطقس", "the weather"), r"\bweather\b|\btemperatures?\b|\bclimate\b|\bالطقس\b|\bطقس\b|درجات? (?:ال)?حراره|\bالجو (?:في|هناك|عامل)"),
    (("مرتبات الخريجين", "graduate salaries"), r"\bsalar(?:y|ies)\b|\bراتب\b|\bرواتب\b|\bالرواتب\b|\bمرتبات\b"),
    (("رخصة القيادة", "driving licences"), r"\bdriv(?:ing|er'?s?) licen[cs]e\b|رخصه (?:ال)?(?:قياده|سواقه)"),
    (("الحصول على الجنسية", "getting citizenship"), r"\bcitizenship\b|\bnaturali[sz]ation\b|(?:اخد|ياخد|الحصول علي|احصل علي|يحصل علي) (?:ال)?جنسيه"),
    (("الأندية والأنشطة الرياضية", "sports clubs"), r"\bfootball\b|\bgyms?\b|\bsports? clubs?\b|كره (?:ال)?قدم|\bجيم\b|نادي رياضي|انديه رياضيه"),
    (("اصطحاب الحيوانات", "bringing pets"), r"\bpets?\b|\bmy (?:cat|dog)\b|\bكلبي\b|\bقطتي\b|حيوان(?:ات)? اليف"),
    (("خدمات الطلاب ذوي الإعاقة", "services for students with disabilities"), r"\bdisabilit(?:y|ies)\b|\bdisabled\b|\bالاعاقه\b|\bاعاقه\b|ذوي الهمم|\bمعاق"),
    (("نسب النجاح والتخرج", "graduation and pass rates"), r"\b(?:graduation|pass|success|dropout) rates?\b|\bpercentage of\b.*\b(?:graduate|pass)|نسبه (?:النجاح|التخرج|الناجحين|الخريجين)"),
    (("شركات الموبايل والإنترنت", "mobile and internet companies"), r"\bmobile (?:compan|operator|network|plan)|\bphone compan|\bsim cards?\b|شركه (?:ال)?(?:موبايل|محمول|اتصالات)|\bخط موبايل\b"),
    (("عمولة البنوك", "bank transfer commission"), r"\b(?:bank|transfer) (?:commission|charges?)\b|\bعموله\b"),
    (("منحة Stipendium Hungaricum", "the Stipendium Hungaricum scholarship"), r"stipendium"),
)
_OTHER_COUNTRY = re.compile(
    r"\b(?:france|canada|usa|united states|america|united kingdom|britain|england|australia|malaysia|russia|china|japan|netherlands|sweden|austria|cyprus|ukraine|romania|bulgaria|czech republic|switzerland|belgium|ireland|"
    r"[وفبل]?(?:فرنسا|كندا|امريكا|بريطانيا|انجلترا|استراليا|ماليزيا|روسيا|الصين|اليابان|هولندا|السويد|النمسا|قبرص|اوكرانيا|رومانيا|بلغاريا|التشيك|سويسرا|بلجيكا|ايرلندا))\b"
)
# A parent's salary certificate is in the guide; so are work permits.
_OTHER_SALARY = re.compile(
    r"certificate|proof|sponsor|father|parent|blue card|permit|minimum|"
    r"شهاده|اثبات|كفال|ولي الامر|والد|بطاقه|تصريح|حد ادني"
)


@lru_cache(maxsize=1)
def _stored() -> dict:
    return json.loads((DATA / "questions.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _phrasings() -> tuple[list[str], np.ndarray, np.ndarray]:
    """Every phrasing, the question it belongs to, and its stored vector."""
    pairs = [(text, item["id"]) for item in _stored()["questions"] for text in item["phrasings"]]
    texts = [text for text, _ in pairs]
    vectors = np.load(DATA / "vectors.npy").astype("float32")
    digest = hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()
    if digest != _stored()["phrasings_sha256"] or len(vectors) != len(texts):
        raise ValueError("The stored vectors do not belong to the stored phrasings.")
    return texts, np.array([number for _, number in pairs]), vectors


@lru_cache(maxsize=1)
def _facts() -> tuple[list[dict], np.ndarray]:
    """Every country fact with its Arabic and English vectors."""
    stored = json.loads((DATA / "facts.json").read_text(encoding="utf-8"))
    vectors = np.load(DATA / "fact_vectors.npy").astype("float32")
    texts = [text for fact in stored["facts"] for text in fact["text"]]
    digest = hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()
    if digest != stored["sha256"] or len(vectors) != len(texts):
        raise ValueError("The stored vectors do not belong to the stored facts.")
    return stored["facts"], vectors.reshape(len(stored["facts"]), 2, -1)


def available() -> bool:
    """The stored vectors are only comparable with the model that made them."""
    model = embedding_model_name().removesuffix(":latest")
    return model == _stored()["embedding_model"]


def _index(language: str) -> int:
    return 0 if language == "ar" else 1


def _public(item: dict, language: str) -> dict:
    return {"id": item["id"], "title": item["title"][_index(language)]}


def listing(language: str) -> list[dict]:
    """All questions under the guide's own headings, for browsing."""
    sections: dict[str, list[dict]] = {}
    for item in _stored()["questions"]:
        sections.setdefault(item["section"][_index(language)], []).append(_public(item, language))
    return [{"section": name, "questions": items} for name, items in sections.items()]


def not_covered(question: str, language: str, countries: list[str]) -> str | None:
    """A plain statement when the question is about a topic the guide lacks."""
    text = normalize_query_text(question or "").lower()
    label = next((
        label for label, pattern in _NOT_COVERED
        if re.search(pattern, text)
        and not (label[1] == "graduate salaries" and _OTHER_SALARY.search(text))
    ), None)
    if label is None and not countries and _OTHER_COUNTRY.search(text):
        return (
            "الدليل يغطي سبع دول فقط: ألمانيا وإيطاليا وإسبانيا والمجر وبولندا وتركيا وجورجيا. "
            "لا يذكر معلومات عن الدولة التي سألت عنها." if language == "ar"
            else "The guide covers only seven countries: Germany, Italy, Spain, Hungary, Poland, "
            "Turkey and Georgia. It has no information about the country you asked about."
        )
    if label is None:
        return None
    return (
        f"لا يذكر الدليل معلومات عن {label[0]}. يُرجى الرجوع إلى الجامعة أو جهة رسمية."
        if language == "ar" else
        f"The guide has no information about {label[1]}. Please ask the university or an official source."
    )


def nearest(question: str, language: str, embed) -> list[dict]:
    """Up to three stored questions close to ``question``, nearest first.

    ``embed`` turns one text into its vector. A question about one named
    university is left to the facts stored for that university.
    """
    question = " ".join((question or "").split())
    if (
        not question or len(question) > MAX_QUESTION_CHARS or not available()
        or _NAMED_PLACE.search(normalize_query_text(question))
    ):
        return []

    _, numbers, vectors = _phrasings()
    vector = np.asarray(embed(question), dtype="float32")
    length = float(np.linalg.norm(vector))
    if vector.shape != vectors.shape[1:] or not length:
        return []
    similar = vectors @ (vector / length)
    # The mean of the two closest phrasings: one lucky match is not enough.
    scores = {
        int(number): float(np.sort(similar[numbers == number])[-2:].mean())
        for number in np.unique(numbers)
    }
    ranked = sorted(scores, key=scores.get, reverse=True)
    logger.info("guide_questions best=%d similarity=%.3f", ranked[0], scores[ranked[0]])
    if scores[ranked[0]] < MINIMUM_SIMILARITY:
        return []
    items = {item["id"]: item for item in _stored()["questions"]}
    offered = [_public(items[number], language) for number in ranked[:OFFERED]]
    offered[0]["same"] = scores[ranked[0]] >= SAME_QUESTION_SIMILARITY
    return offered


def asks_generally(matches: list[dict]) -> bool:
    """True for a stored question whose answer is the same for every country.

    The country of an earlier question must not be read into it.
    """
    if not matches or not matches[0].get("same"):
        return False
    item = next(item for item in _stored()["questions"] if item["id"] == matches[0]["id"])
    return not any(part["country"] for part in item["parts"])


def nearest_facts(
    question: str, countries: list[str], language: str, embed, by_topic: bool = False
) -> list[dict]:
    """The stored facts nearest to ``question`` in the countries it is about.

    ``by_topic`` is for a short follow-up such as "and housing there?": it says
    too little to be close to any fact, but it does name its topic.
    """
    question = " ".join((question or "").split())
    countries = [country for country in countries if country in _ENGLISH_NAMES]
    if not question or not 1 <= len(countries) <= 3 or not available():
        return []

    facts, vectors = _facts()
    vector = np.asarray(embed(question[-MAX_QUESTION_CHARS:]), dtype="float32")
    length = float(np.linalg.norm(vector))
    if vector.shape != vectors.shape[2:] or not length:
        return []
    # Either language may be the closer one, whichever the question uses.
    similar = (vectors @ (vector / length)).max(axis=1)
    compared = len(countries) > 1
    shown = FACTS_PER_COMPARED_COUNTRY if compared else FACTS_SHOWN
    # The names of two countries blur a comparison, so its topic decides instead.
    topics = set(detect_topics(question)) if compared or by_topic else set()
    index = _index(language)
    result = []
    for country in countries:
        ranked = sorted(
            (
                n for n, fact in enumerate(facts)
                if fact["country"] == country
                and (not topics or topics & set(fact["topics"]))
            ),
            key=lambda n: -similar[n],
        )
        result += [
            {
                "country": country if index == 0 else _ENGLISH_NAMES[country],
                "label": facts[n]["label"][index],
                "text": facts[n]["text"][index],
                "page": facts[n]["page"],
                # A fact on the topic that was named is not a distant guess.
                "close": bool(topics or similar[n] >= CLOSE_FACT_SIMILARITY),
            }
            for n in ranked[:shown] if topics or similar[n] >= MINIMUM_FACT_SIMILARITY
        ]
    return result


def answer(number: int, language: str, countries: list[str]) -> dict | None:
    """The stored answer, limited to ``countries`` when the question varies by country."""
    item = next((item for item in _stored()["questions"] if item["id"] == number), None)
    if item is None:
        return None

    index = _index(language)
    stored_countries = {part["country"] for part in item["parts"] if part["country"]}
    asked = [country for country in countries if country in _ENGLISH_NAMES]
    lines, pages = [], []
    parts = item["parts"]
    if asked:
        # What was asked about comes straight after the opening.
        parts = [part for part in parts if part["country"] is None or part["country"] in asked]
        parts = sorted(parts, key=lambda part: (not part["lead"], part["country"] is None))
    for part in parts:
        country = part["country"]
        page = f"(ص. {part['page']})" if index == 0 else f"(p. {part['page']})"
        name = "" if not country else country if index == 0 else _ENGLISH_NAMES[country]
        text = f"{part['text'][index]} {page}"
        lines.append(text if part["lead"] else f"- **{name}:** {text}" if name else f"- {text}")
        if part["lead"]:
            lines.append("")
        pages.append(part["page"])

    missing = [country for country in asked if country not in stored_countries]
    if stored_countries and missing:
        names = [country if index == 0 else _ENGLISH_NAMES[country] for country in missing]
        lines.append(
            f"- لا يذكر الدليل هنا تفصيلًا خاصًا بـ{' و'.join(names)}." if index == 0
            else f"- The guide gives no separate detail here for {' or '.join(names)}."
        )
    return {
        "id": item["id"],
        "title": item["title"][index],
        "answer": "\n".join(lines).strip(),
        "pages": sorted(set(pages)),
    }
