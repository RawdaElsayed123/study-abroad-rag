import asyncio
import copy
import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4
from contextlib import asynccontextmanager

import pymupdf
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from src.application import RAGApplication
from src.config import OFFICIAL_GUIDE_SOURCE
from src.generation.guide_facts import (
    asks_after_graduation,
    detect_topics,
    is_specific_question,
    names_subject_or_level,
    place_countries,
    without_places,
)
from src.generation import guide_questions
from src.generation.ollama_llm import OllamaGenerationTimeout
from src.student_profile import (
    normalize_student_profile,
    summarize_student_profile,
    update_student_profile,
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
rag_app = RAGApplication()
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
UPLOAD_LOCK = threading.Lock()
DIAGNOSTICS_LOCK = threading.Lock()
DIAGNOSTIC_RECORDS = deque(maxlen=100)


@asynccontextmanager
async def lifespan(app: FastAPI):
    rag_app.initialize()
    try:
        rag_app.embedding_service.generate_embedding("study abroad warmup")
    except Exception:
        logger.warning("Embedding warmup skipped during startup", exc_info=True)
    yield


app = FastAPI(
    title="RAG System API",
    description="Document Question Answering API",
    version="1.0.0",
    lifespan=lifespan
)


class QuestionRequest(BaseModel):
    question: str
    source: str | None = None
    conversation_context: list[str] | None = None
    student_profile: dict[str, str] | None = None


class GuideMatchRequest(BaseModel):
    question: str
    language: str = "ar"
    conversation_context: list[str] | None = None


class GuideAnswerRequest(BaseModel):
    id: int
    language: str = "ar"
    # The visitor's own words, used only to see which countries they named.
    question: str = ""
    # The countries of the conversation, when the question names none.
    countries: list[str] = []


class ClarificationRequest(BaseModel):
    question: str
    conversation_context: list[str] | None = None
    student_profile: dict[str, str] | None = None


MAX_CONVERSATION_CONTEXT_MESSAGES = 4
MAX_CONVERSATION_CONTEXT_CHARS = 500
COUNTRY_DEPENDENT_TOPICS = {
    "admission",
    "budget",
    "documents",
    "financial_proof",
    "health_insurance",
    "housing",
    "language",
    "monthly_living",
    "preparatory",
    "private_tuition",
    "public_tuition",
    "residence_permit",
    "study_cost",
    "study_requirements",
    "visa",
    "work",
}
CONVERSATION_TOPIC_LABELS = {
    "admission": ("admission requirements", "متطلبات القبول"),
    "budget": ("study budget", "ميزانية الدراسة"),
    "documents": ("required documents", "الأوراق المطلوبة"),
    "financial_proof": ("financial proof", "إثبات القدرة المالية"),
    "health_insurance": ("health insurance", "التأمين الصحي"),
    "housing": ("housing and accommodation", "السكن والإقامة"),
    "language": ("language requirements", "متطلبات اللغة"),
    "monthly_living": ("monthly living costs", "تكاليف المعيشة الشهرية"),
    "preparatory": ("preparatory study", "السنة التحضيرية"),
    "private_tuition": ("private university tuition", "رسوم الجامعات الخاصة"),
    "public_tuition": ("public university tuition", "رسوم الجامعات الحكومية"),
    "residence_permit": ("residence permit after arrival", "تصريح الإقامة بعد الوصول"),
    "study_cost": ("study costs", "تكاليف الدراسة"),
    "study_requirements": ("study requirements", "متطلبات الدراسة"),
    "visa": ("visa requirements", "متطلبات التأشيرة"),
    "work": ("work during or after studies", "العمل أثناء الدراسة أو بعدها"),
}


def _conversation_context_messages(
    conversation_context: list[str] | None,
) -> list[str]:
    if not conversation_context:
        return []
    return [
        message.strip()[:MAX_CONVERSATION_CONTEXT_CHARS]
        for message in conversation_context[-MAX_CONVERSATION_CONTEXT_MESSAGES:]
        if isinstance(message, str) and message.strip()
    ]


def _is_follow_up_question(question: str, generator) -> bool:
    normalized = generator._normalize_arabic_query(question).casefold()
    if normalized.strip().startswith(("and ", "then ", "also ")):
        return True
    markers = (
        "what about",
        "and what",
        "and after",
        "compare it",
        "compare them",
        "compare that",
        "طب",
        "طيب",
        "ماذا عن",
        "وماذا عن",
        "وبعد",
        "وال",
        "قارنها",
        "قارنهم",
        "قارن ذلك",
    )
    return any(marker in normalized for marker in markers)


# Words of a follow-up that only changes a detail: "And in Munich?", "how much is
# it if I want it in 10 days?".
_DETAIL_WORDS = re.compile(
    r"\b(?:and|then|also|so|what|about|how|much|long|is|it|that|does|do|will|would|take|cost|costs|price|if|i|we|want|need|get|"
    r"in|for|at|the|a|to|of|city|university|days?|weeks?|months?|\d+|"
    r"و?(?:ماذا|عن|في|لو|بكام|كام|كم|قد|ايه|هو|هي|ده|دي)|طب|طيب|فين|مدينه|المدينه|و?جامعه|بتاخد|ياخد|سعره|سعرها|تكلفته|تكلفتها|"
    r"عايز\w*|عاوز\w*|خلال|يوم|ايام|اسبوع|اسابيع|شهر|شهور)\b"
)
_SUBJECT_WORDS = re.compile(
    r"\b(?:medicine|dentistry|pharmacy|engineering|business|computer science|architecture|law|bachelor'?s?|master'?s?|degree|"
    r"و?(?:لل|ال)?(?:طب|اسنان|صيدله|هندسه|بيزنس|عماره|حقوق|بكالوريوس|ماجستير))(?!\w)"
)
_ASKS_PRICE = re.compile(r"\bhow much\b|\bcosts?\b|\bprice\b|بكام|\bكام\b|سعر|تكلفت")
_ASKS_DURATION = re.compile(r"\bhow long\b|قد ايه|بتاخد|ياخد")
_PRICED_TOPICS = {
    "health_insurance", "housing", "monthly_living", "private_tuition",
    "public_tuition", "residence_permit", "study_cost", "visa",
}
_TIMED_TOPICS = {"residence_permit", "visa"}
_TUITION_TOPICS = {"private_tuition", "public_tuition", "study_cost"}


def _only_changes_a_detail(question: str, topic: str, generator) -> bool:
    """True when a follow-up keeps the earlier topic and names no other subject."""
    normalized = generator._normalize_arabic_query(question).casefold()
    words = re.sub(r"[^\w\s']", " ", normalized)
    rest = without_places(words)
    detail = rest != words
    if topic in _TUITION_TOPICS and names_subject_or_level(question):
        rest = _SUBJECT_WORDS.sub(" ", rest)
        detail = True
    detail = (
        detail
        or topic in _PRICED_TOPICS and bool(_ASKS_PRICE.search(normalized))
        or topic in _TIMED_TOPICS and bool(_ASKS_DURATION.search(normalized))
    )
    return detail and not _DETAIL_WORDS.sub(" ", rest).split()


def _is_comparison_question(question: str, generator) -> bool:
    normalized = generator._normalize_arabic_query(question).casefold()
    markers = (
        "compare",
        "comparison",
        "which is cheaper",
        "which one is cheaper",
        "قارن",
        "ايهما",
        "مين ارخص",
        "انهي ارخص",
        "الاقل تكلفه",
    )
    return any(marker in normalized for marker in markers)


def _is_comparison_cost_question(question: str, generator) -> bool:
    normalized = generator._normalize_arabic_query(question).casefold()
    return any(
        marker in normalized
        for marker in (
            "cheaper",
            "cheapest",
            "less expensive",
            "more expensive",
            "ارخص",
            "الاقل تكلفه",
            "اعلي تكلفه",
        )
    )


def _references_prior_comparison(question: str, generator) -> bool:
    normalized = generator._normalize_arabic_query(question).casefold()
    return any(
        marker in normalized
        for marker in (
            "compare it",
            "compare them",
            "compare that",
            "قارنها",
            "قارنهم",
            "قارن ذلك",
        )
    )


def _starts_new_question(question: str, generator) -> bool:
    normalized = generator._normalize_arabic_query(question).strip().casefold()
    return normalized.startswith(("new question", "سؤال جديد"))


def _study_level_in_context(text: str, generator) -> str | None:
    normalized = generator._normalize_arabic_query(text).casefold()
    levels = (
        ("Bachelor's", ("bachelor", "undergraduate", "بكالوريوس")),
        ("Master's", ("master", "postgraduate", "ماجستير")),
        ("Doctorate", ("doctorate", "doctoral", "phd", "دكتوراه")),
    )
    for level, markers in levels:
        if any(marker in normalized for marker in markers):
            return level
    return None


def _contextual_topic(question: str, generator) -> str:
    topic = generator._classify_question(question)
    if topic != "general":
        return topic

    normalized = generator._normalize_arabic_query(question).casefold()
    topic_cues = (
        ("housing", ("accommodation", "housing", "rent", "السكن", "الايجار")),
        (
            "work",
            (
                "after graduation",
                "after graduating",
                "post-graduation",
                "post graduation",
                "بعد التخرج",
                "بعد ما اتخرج",
            ),
        ),
    )
    for candidate, markers in topic_cues:
        if any(marker in normalized for marker in markers):
            return candidate
    return topic


def _latest_context_topic(history: list[str], generator) -> str | None:
    for message in reversed(history):
        topic = _contextual_topic(message, generator)
        if topic in CONVERSATION_TOPIC_LABELS:
            return topic
    return None


def _latest_context_country_turn(history: list[str], generator):
    for message in reversed(history):
        countries = generator._detect_countries(message)
        if countries:
            return message, countries
    return None


def _effective_student_profile(
    question: str,
    history: list[str],
    supplied_profile: object,
) -> dict[str, str]:
    profile: dict[str, str] = {}
    for message in history:
        profile = update_student_profile(message, profile)
    profile.update(normalize_student_profile(supplied_profile))
    return update_student_profile(question, profile)


def _contextualize_question(
    question: str,
    conversation_context: list[str] | None,
    generator,
    student_profile: object = None,
) -> tuple[str, str | None]:
    history = _conversation_context_messages(conversation_context)
    if _starts_new_question(question, generator):
        return question, None
    provided_profile = normalize_student_profile(student_profile)
    if not history and not provided_profile:
        return question, None
    profile = _effective_student_profile(question, history, student_profile)

    current_countries = generator._detect_countries(question)
    current_topic = _contextual_topic(question, generator)
    comparison = _is_comparison_question(question, generator)
    if history and re.fullmatch(r"\s*طب[،,]?\s+(?:بكام|كام)\s*[؟?]*\s*", question):
        # "So how much?" after an earlier question, not "medicine, how much?".
        question = question.replace("طب", "طيب", 1)
        current_topic = _contextual_topic(question, generator)
    if current_topic == "general" and comparison and _is_comparison_cost_question(
        question, generator
    ):
        current_topic = "study_cost"
    follow_up = _is_follow_up_question(question, generator)
    if current_countries and current_topic == "general" and not comparison:
        # "Are there scholarships in Poland?" is complete on its own; only a
        # bare "Poland" or "what about Poland?" still needs a topic.
        complete = (
            not follow_up
            and question.rstrip().endswith(("?", "؟"))
            and len(question.split()) >= 4
        )
        if complete or is_specific_question(question):
            return question, None
    if not current_countries and current_topic not in COUNTRY_DEPENDENT_TOPICS:
        if not follow_up and not comparison:
            return question, None

    prior_country_turn = _latest_context_country_turn(history, generator)
    if prior_country_turn is None and profile.get("target_country"):
        profile_countries = generator._detect_countries(profile["target_country"])
        if profile_countries:
            prior_country_turn = ("Student profile context", profile_countries)

    comparison_reference = _references_prior_comparison(question, generator)
    resolved_countries = list(current_countries)
    inherited_topic = None

    if current_countries:
        if comparison and comparison_reference and len(current_countries) == 1:
            if prior_country_turn and len(prior_country_turn[1]) == 1:
                previous_country = prior_country_turn[1][0]
                if previous_country not in resolved_countries:
                    resolved_countries.insert(0, previous_country)
            else:
                return question, (
                    "Which country are you comparing with "
                    f"{generator.COUNTRY_NAMES_EN.get(current_countries[0], current_countries[0])}?"
                    if generator._query_language(question) == "en"
                    else "ما الدولة التي تريد مقارنتها بهذه الدولة؟"
                )
        elif not comparison and current_topic == "general" and follow_up:
            inherited_topic = _latest_context_topic(history, generator)
            if inherited_topic is None:
                country_names = [
                    generator.COUNTRY_NAMES_EN.get(country, country)
                    for country in current_countries
                ]
                country_label = " and ".join(country_names)
                return question, (
                    f"What would you like to know about {country_label}?"
                    if generator._query_language(question) == "en"
                    else "ما الجانب الذي تريد معرفته عن الدولة؟"
                )
    elif prior_country_turn:
        prior_countries = prior_country_turn[1]
        if comparison:
            if len(prior_countries) < 2:
                return question, (
                    "Which other country should I compare it with?"
                    if generator._query_language(question) == "en"
                    else "ما الدولة الأخرى التي تريد المقارنة بها؟"
                )
            resolved_countries = prior_countries
        elif len(prior_countries) == 1:
            resolved_countries = prior_countries
        else:
            return question, (
                "Which country should I use for this follow-up?"
                if generator._query_language(question) == "en"
                else "تقصد أي دولة في سؤالك؟"
            )
    elif current_topic in COUNTRY_DEPENDENT_TOPICS or follow_up or comparison:
        return question, (
            "Which country should I use for this follow-up?"
            if generator._query_language(question) == "en"
            else "تقصد أي دولة في سؤالك؟"
        )

    if (
        current_topic == "general"
        and inherited_topic is None
        and follow_up
        and not comparison
    ):
        earlier_topic = _latest_context_topic(history, generator)
        if earlier_topic and _only_changes_a_detail(question, earlier_topic, generator):
            inherited_topic = earlier_topic

    if current_topic == "general":
        if inherited_topic is None and (not comparison or not comparison_reference):
            language = generator._query_language(question)
            if comparison:
                return question, (
                    "What aspect would you like to compare?"
                    if language == "en"
                    else "ما الجانب الذي تريد المقارنة فيه؟"
                )
            return question, (
                "What would you like to know about this country?"
                if language == "en"
                else "ما الموضوع الذي تريد الاستفسار عنه؟"
            )
        if inherited_topic is None:
            inherited_topic = _latest_context_topic(history, generator)
        if inherited_topic is None:
            return question, (
                "What would you like to compare?"
                if generator._query_language(question) == "en"
                else "ما الجانب الذي تريد المقارنة فيه؟"
            )

    language = generator._query_language(question)
    include_country_context = not current_countries or (
        comparison and len(resolved_countries) > len(current_countries)
    )
    country_names = [
        (
            generator.COUNTRY_NAMES_EN.get(country, country)
            if language == "en"
            else country
        )
        for country in resolved_countries
    ] if include_country_context else []
    context_lines = []
    if country_names:
        if language == "en":
            context_lines.append("Study country context: " + ", ".join(country_names) + ".")
        else:
            context_lines.append("سياق الدولة المقصودة: " + "، ".join(country_names) + ".")

    if not current_countries or follow_up:
        level = None
        for message in reversed(history):
            level = _study_level_in_context(message, generator)
            if level is not None:
                break
        if level:
            if language == "en":
                context_lines.append(f"Study level context: {level}.")
            else:
                localized_level = {
                    "Bachelor's": "بكالوريوس",
                    "Master's": "ماجستير",
                    "Doctorate": "دكتوراه",
                }[level]
                context_lines.append(f"المرحلة الدراسية: {localized_level}.")

    if inherited_topic:
        topic_label = CONVERSATION_TOPIC_LABELS[inherited_topic][
            0 if language == "en" else 1
        ]
        if inherited_topic == "work":
            source_message = next((
                message for message in reversed(history)
                if _contextual_topic(message, generator) == "work"
            ), "")
            if asks_after_graduation(source_message):
                topic_label = (
                    "work after graduation" if language == "en" else "العمل بعد التخرج"
                )
        context_lines.append(
            f"{'Comparison' if comparison else 'Follow-up'} topic: {topic_label}."
            if language == "en"
            else (
                f"موضوع المقارنة: {topic_label}."
                if comparison
                else f"موضوع المتابعة: {topic_label}."
            )
        )

    profile_summary = summarize_student_profile(profile)
    if profile_summary and (
        not current_countries or follow_up or comparison
    ) and (
        current_topic in COUNTRY_DEPENDENT_TOPICS or follow_up or comparison
    ):
        context_lines.append(
            "Student profile context (provided by the user; not guide evidence): "
            + profile_summary
        )

    if not context_lines:
        return question, None
    return question + "\n" + "\n".join(context_lines), None


def _configured_admin_password() -> str:
    return os.getenv("STUDY_ABROAD_ADMIN_PASSWORD", "").strip()


def _require_admin(authorization: str | None) -> None:
    expected = _configured_admin_password()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Administrator access is not configured.",
        )

    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.casefold() != "bearer" or not hmac.compare_digest(
        # Bytes, because comparing non-ASCII text raises instead of failing.
        supplied.encode("utf-8"),
        expected.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=403,
            detail="Administrator authentication is required.",
        )


@app.get("/")
def home():
    return {
        "message": "RAG API is running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "initialized": rag_app.initialized,
        "documents_count": rag_app.documents_count,
        "source_filtering": True,
        "guide_questions": guide_questions.available(),
    }


@app.get("/guide-questions")
def list_guide_questions(language: str = "ar"):
    return {"sections": guide_questions.listing(language)}


class _ModelNeeded(BaseException):
    """Not an Exception, so the generator's own fallbacks cannot catch it."""


class _NoModel:
    """Stands in for the language model where only stored facts may answer."""

    opening = False

    def generate(self, prompt: str) -> str:
        if self.opening:
            # The generator then returns its facts without an extra sentence.
            raise RuntimeError("no opening sentence")
        raise _ModelNeeded


MAX_STORED_ANSWER_ITEMS = 4
_NOT_IN_GUIDE = re.compile(
    r"\s*(?:the guide (?:does not|gives no|states no)|لا يذكر الدليل|لا يوجد تقدير رسمي)",
    re.IGNORECASE,
)


def _stored_fact_answer(question: str, history: list[str]) -> str | None:
    """The usual answer when it is short, needs no model, and either cites its
    page or says plainly that the guide does not cover the question."""
    model = _NoModel()
    generator = copy.copy(rag_app.answer_generator)
    generator.llm = model
    add_opening = generator._with_opening

    def with_opening(*args, **kwargs):
        model.opening = True
        try:
            return add_opening(*args, **kwargs)
        finally:
            model.opening = False

    generator._with_opening = with_opening
    try:
        contextual, clarification = _contextualize_question(question, history, generator)
        if clarification is not None:
            return None
        answer = generator.generate(
            query=contextual, source=OFFICIAL_GUIDE_SOURCE
        )["answer"].strip()
    except _ModelNeeded:
        return None
    except Exception:
        logger.exception("Could not look for a stored answer")
        return None
    cites_page = re.search(r"\((?:pp?\.|pages?|ص\.|ص|صفحة|صفحات)\s*\d", answer)
    items = len(re.findall(r"(?m)^\s*[-•] ", answer))
    supported = cites_page or _NOT_IN_GUIDE.match(answer)
    return answer if supported and items <= MAX_STORED_ANSWER_ITEMS else None


@app.post("/guide-questions/match")
def match_guide_questions(request: GuideMatchRequest):
    generator = rag_app.answer_generator
    # Both comparisons usually read the same text, so it is embedded once.
    embed = lru_cache(maxsize=2)(rag_app.embedding_service.generate_embedding)
    question = request.question
    countries = generator._detect_countries(question) or place_countries(question)
    history = _conversation_context_messages(request.conversation_context)
    new_topic = False
    if history and _is_follow_up_question(question, generator):
        # "And the master's there?" means little without the question before it.
        earlier = _latest_context_country_turn(history, generator)
        if not countries:
            countries = earlier[1] if earlier else place_countries(history[-1])
        topics = set(detect_topics(question))
        new_topic = bool(topics) and not topics & set(detect_topics(history[-1]))
        if not new_topic:
            question = f"{history[-1]} {question}"
    try:
        matches = guide_questions.nearest(question, request.language, embed)
        facts = guide_questions.nearest_facts(
            question, countries, request.language, embed, by_topic=new_topic
        )
    except Exception:
        # The visitor still gets the usual answer.
        logger.exception("Could not compare the question with the guide's questions")
        return {"matches": [], "facts": [], "answer": None, "countries": []}
    if not countries and guide_questions.asks_generally(matches):
        history = []
    stored = guide_questions.not_covered(
        request.question, request.language, countries
    ) or _stored_fact_answer(request.question, history)
    if stored:
        facts = []
    if stored or facts:
        with DIAGNOSTICS_LOCK:
            DIAGNOSTIC_RECORDS.append({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "question": request.question,
                "answer": stored or "\n".join(fact["text"] for fact in facts),
                "sources": [
                    {"source": OFFICIAL_GUIDE_SOURCE, "page": page}
                    for page in sorted({fact["page"] for fact in facts})
                ],
                "retrieved_chunks": [],
            })
    return {
        "matches": matches, "facts": facts, "answer": stored, "countries": countries,
    }


@app.post("/guide-questions/answer")
def answer_guide_question(request: GuideAnswerRequest):
    countries = rag_app.answer_generator._detect_countries(request.question)
    result = guide_questions.answer(
        request.id,
        request.language,
        countries or place_countries(request.question) or request.countries,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Unknown guide question.")
    with DIAGNOSTICS_LOCK:
        DIAGNOSTIC_RECORDS.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "question": request.question or result["title"],
            "answer": result["answer"],
            "sources": [
                {"source": OFFICIAL_GUIDE_SOURCE, "page": page}
                for page in result["pages"]
            ],
            "retrieved_chunks": [],
        })
    return result


@app.get("/documents")
def list_documents():
    try:
        chunks = rag_app.vector_store.get_all_chunks()
    except Exception as error:
        logger.exception("Could not list indexed documents")
        raise HTTPException(
            status_code=503,
            detail="The document index is temporarily unavailable."
        ) from error

    documents = {}
    for chunk in chunks:
        metadata = chunk.get("metadata")
        if not isinstance(metadata, dict):
            continue

        source = metadata.get("source")
        if source != OFFICIAL_GUIDE_SOURCE:
            # Other indexed files are private; do not reveal that they exist.
            continue
        document_path = metadata.get("document_path")
        document_id = metadata.get("document_id")
        identity = document_id or document_path or source or chunk.get("chunk_id")
        if identity is None:
            continue

        document = documents.setdefault(
            identity,
            {
                "source": source,
                "document_path": document_path,
                "chunks": 0,
                "pages": set(),
            }
        )
        document["chunks"] += 1
        page = metadata.get("page")
        if isinstance(page, int) and not isinstance(page, bool):
            document["pages"].add(page)

    result = [
        {
            "source": document["source"],
            "chunks": document["chunks"],
            "pages": sorted(document["pages"]),
        }
        for document in documents.values()
    ]
    result.sort(key=lambda document: (document["source"] or "").casefold())

    return {
        "documents": result,
        "chunks_loaded": sum(document["chunks"] for document in result),
    }


@app.post("/clarify")
def clarify_question(request: ClarificationRequest):
    generator = rag_app.answer_generator
    topic = generator._classify_question(request.question)
    countries = generator._detect_countries(request.question)
    normalized = generator._normalize_arabic_query(request.question)
    history = _conversation_context_messages(request.conversation_context)
    profile = _effective_student_profile(
        request.question,
        history,
        request.student_profile,
    )
    prior_country_turn = _latest_context_country_turn(history, generator)
    if prior_country_turn is None and profile.get("target_country"):
        profile_countries = generator._detect_countries(profile["target_country"])
        if profile_countries:
            prior_country_turn = ("Student profile context", profile_countries)
    context_resolves_country = (
        prior_country_turn is not None
        and not _starts_new_question(request.question, generator)
        and (
            len(prior_country_turn[1]) == 1
            or (
                _is_comparison_question(request.question, generator)
                and len(prior_country_turn[1]) > 1
            )
        )
    )
    cost_topics = {
        "study_cost",
        "budget",
        "public_tuition",
        "private_tuition",
        "monthly_living",
        "housing",
        "financial_proof",
    }
    has_country_specific_instrument = any(
        term in normalized
        for term in ("sperrkonto", "blocked account", "الحساب المغلق", "حساب مغلق")
    )
    needs_clarification = (
        not countries
        and not context_resolves_country
        and not has_country_specific_instrument
        and topic in {
            *cost_topics,
            "documents",
            "visa",
            "residence_permit",
            "study_requirements",
            "admission",
            "health_insurance",
            "language",
            "work",
        }
    )
    return {
        "needs_clarification": needs_clarification,
        "needs_currency": needs_clarification and topic in cost_topics,
    }


def _safe_upload_filename(filename: str | None) -> str:
    normalized = (filename or "").replace("\\", "/")
    filename = Path(normalized).name
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename).strip(" .")

    if not filename or len(filename) > 180:
        raise HTTPException(
            status_code=400,
            detail="Provide a PDF with a valid filename."
        )
    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF files can be uploaded."
        )

    return filename


def _read_upload_manifest(path: Path) -> dict:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("Ignoring unreadable uploaded-document manifest")
        return {}
    return manifest if isinstance(manifest, dict) else {}


def _atomic_write(path: Path, content: bytes) -> None:
    staging_path = path.with_name(f".{uuid4().hex}.tmp")
    try:
        staging_path.write_bytes(content)
        os.replace(staging_path, path)
    finally:
        if staging_path.exists():
            staging_path.unlink()


def _ingest_uploaded_pdf(filename: str, content: bytes) -> dict:
    with UPLOAD_LOCK:
        documents_root = rag_app.ingestion_pipeline.documents_root
        upload_root = documents_root / "tmp" / "streamlit_uploads"
        destination = upload_root / filename
        document_path = destination.relative_to(documents_root).as_posix()
        manifest_path = upload_root / ".indexed-documents.json"

        try:
            upload_root.mkdir(parents=True, exist_ok=True)
            indexed_chunks = rag_app.vector_store.get_all_chunks()
        except Exception as error:
            logger.exception("Could not check the existing document index")
            raise HTTPException(
                status_code=503,
                detail="The document index is temporarily unavailable."
            ) from error

        matching_chunks = [
            chunk for chunk in indexed_chunks
            if chunk.get("metadata", {}).get("document_path") == document_path
        ]
        content_hash = hashlib.sha256(content).hexdigest()
        manifest = _read_upload_manifest(manifest_path)

        if (
            manifest.get(filename) == content_hash
            and matching_chunks
        ):
            try:
                if (
                    not destination.is_file()
                    or hashlib.sha256(destination.read_bytes()).hexdigest()
                    != content_hash
                ):
                    _atomic_write(destination, content)
            except OSError as error:
                logger.exception("Could not restore the indexed upload copy")
                raise HTTPException(
                    status_code=500,
                    detail="The indexed PDF copy could not be restored."
                ) from error

            return {
                "source": filename,
                "pages": len({
                    chunk.get("metadata", {}).get("page")
                    for chunk in matching_chunks
                    if chunk.get("metadata", {}).get("page") is not None
                }),
                "chunks": len(matching_chunks),
                "status": "Already indexed",
            }

        try:
            _atomic_write(destination, content)
        except OSError as error:
            logger.exception("Could not save uploaded PDF")
            raise HTTPException(
                status_code=500,
                detail="The uploaded PDF could not be saved."
            ) from error

        try:
            result = rag_app.ingest_pdf(str(destination))
        except (RuntimeError, ValueError) as error:
            logger.exception("PDF ingestion failed")
            raise HTTPException(
                status_code=503,
                detail=(
                    "PDF ingestion failed. Check the Ollama and Qdrant "
                    "services; the previous indexed version is retained "
                    "when replacement fails."
                )
            ) from error
        except Exception as error:
            logger.exception("Unexpected PDF ingestion failure")
            raise HTTPException(
                status_code=500,
                detail="PDF ingestion failed unexpectedly."
            ) from error

        if result.get("status") == "Success":
            manifest[filename] = content_hash
            try:
                _atomic_write(
                    manifest_path,
                    json.dumps(manifest, ensure_ascii=False).encode("utf-8")
                )
            except OSError:
                logger.warning(
                    "Could not save the upload deduplication manifest",
                    exc_info=True
                )

        return result


@app.post("/ingest")
async def ingest_pdf(
    file: UploadFile = File(...),
    authorization: str | None = Header(default=None),
):
    # An upload can replace the official guide, so this comes before anything
    # else, including checks that would reveal the application's state.
    _require_admin(authorization)
    if not rag_app.initialized:
        raise HTTPException(
            status_code=503,
            detail="The RAG application is not initialized."
        )

    filename = _safe_upload_filename(file.filename)
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded PDF is empty."
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The PDF exceeds the 50 MB upload limit."
        )

    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            page_count = document.page_count
            needs_password = document.needs_pass
    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a readable PDF."
        ) from error

    if needs_password:
        raise HTTPException(
            status_code=400,
            detail="Password-protected PDFs are not supported."
        )
    if page_count == 0:
        raise HTTPException(
            status_code=400,
            detail="The uploaded PDF contains no pages."
        )

    return await run_in_threadpool(
        _ingest_uploaded_pdf,
        filename,
        content
    )


def _ask_question_result(
    request: QuestionRequest,
    progress_callback=None,
) -> dict:
    started = time.perf_counter()
    logger.info(
        "ask_request_started source=%s question_chars=%d",
        request.source or "all",
        len(request.question),
    )
    try:
        contextual_question, clarification = _contextualize_question(
            request.question,
            request.conversation_context,
            rag_app.answer_generator,
            request.student_profile,
        )
        if clarification is not None:
            result = {
                "answer": clarification,
                "sources": [],
                "retrieved_chunks": [],
            }
        elif progress_callback is None:
            if request.source is None:
                result = rag_app.ask(contextual_question)
            else:
                result = rag_app.ask(
                    contextual_question,
                    source=request.source
                )
        else:
            result = rag_app.ask(
                contextual_question,
                source=request.source,
                progress_callback=progress_callback,
            )
        diagnostic = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "question": request.question,
            "answer": result.get("answer", ""),
            "sources": result.get("sources", []),
            "retrieved_chunks": result.get("retrieved_chunks", []),
        }
        with DIAGNOSTICS_LOCK:
            DIAGNOSTIC_RECORDS.append(diagnostic)
        return {
            "answer": result["answer"],
            # Keep the existing response fields, but never send evidence to
            # an unauthenticated answer client.
            "sources": [],
            "retrieved_chunks": [],
            "budget_estimates": result.get("budget_estimates"),
            "tuition_estimate": result.get("tuition_estimate")
        }
    except OllamaGenerationTimeout as error:
        raise HTTPException(
            status_code=504,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        ) from error
    finally:
        logger.info(
            "ask_request_complete elapsed_seconds=%.3f source=%s",
            time.perf_counter() - started,
            request.source or "all",
        )


@app.get("/admin/diagnostics")
def get_admin_diagnostics(
    authorization: str | None = Header(default=None),
):
    _require_admin(authorization)
    with DIAGNOSTICS_LOCK:
        records = list(reversed(DIAGNOSTIC_RECORDS))
    return {"records": records}


@app.post("/ask")
def ask_question(request: QuestionRequest):
    return _ask_question_result(request)


@app.post("/ask/stream")
async def ask_question_stream(request: QuestionRequest):
    loop = asyncio.get_running_loop()
    progress_events = asyncio.Queue()

    def report_progress(stage: str) -> None:
        loop.call_soon_threadsafe(progress_events.put_nowait, stage)

    task = asyncio.create_task(
        run_in_threadpool(
            _ask_question_result,
            request,
            report_progress,
        )
    )

    async def stream_events():
        yield f"data: {json.dumps({'type': 'progress', 'stage': 'request_received'})}\n\n"

        while not task.done():
            try:
                stage = await asyncio.wait_for(
                    progress_events.get(),
                    timeout=0.25,
                )
                yield (
                    "data: "
                    + json.dumps(
                        {"type": "progress", "stage": stage},
                        ensure_ascii=False,
                    )
                    + "\n\n"
                )
            except asyncio.TimeoutError:
                continue

        while not progress_events.empty():
            stage = progress_events.get_nowait()
            yield (
                "data: "
                + json.dumps(
                    {"type": "progress", "stage": stage},
                    ensure_ascii=False,
                )
                + "\n\n"
            )

        try:
            result = task.result()
        except HTTPException as error:
            event = {
                "type": "error",
                "status_code": error.status_code,
                "detail": error.detail,
            }
        except Exception:
            logger.exception("Unexpected streamed question failure")
            event = {
                "type": "error",
                "detail": "The answer service failed unexpectedly.",
            }
        else:
            event = {"type": "result", "data": result}

        yield (
            "data: "
            + json.dumps(event, ensure_ascii=False)
            + "\n\n"
        )

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
