import json
import os
import re
from urllib.parse import urlparse

import requests
import streamlit as st

from src.generation.guide_facts import is_specific_question
from src.student_profile import (
    normalize_student_profile,
    student_profile_for_question,
)


API_URL = (
    os.getenv("RAG_API_URL", "http://127.0.0.1:8000").strip().rstrip("/")
    or "http://127.0.0.1:8000"
)


def _ensure_loopback_no_proxy(api_url: str) -> None:
    hostname = (urlparse(api_url).hostname or "").strip().casefold()
    if hostname not in {"127.0.0.1", "localhost", "::1"}:
        return
    for env_key in ("NO_PROXY", "no_proxy"):
        existing = [item.strip() for item in os.getenv(env_key, "").split(",") if item.strip()]
        lowered = {item.casefold() for item in existing}
        for loopback in ("localhost", "127.0.0.1", "::1"):
            if loopback not in lowered:
                existing.append(loopback)
                lowered.add(loopback)
        os.environ[env_key] = ",".join(existing)


_ensure_loopback_no_proxy(API_URL)
GUIDE_FILENAME = "guide.pdf"
COUNTRIES = (
    ("Germany", "ألمانيا"),
    ("Spain", "إسبانيا"),
    ("Italy", "إيطاليا"),
    ("Hungary", "المجر"),
    ("Poland", "بولندا"),
    ("Turkey", "تركيا"),
    ("Georgia", "جورجيا"),
)
CURRENCIES = ("EUR", "USD", "PLN")

TEXT = {
    "en": {
        "brand": "STUDY ABROAD",
        "brand_tagline": "Your Gateway to the World",
        "navigation": "Explore",
        "home": "Home",
        "assistant": "Ask Study Abroad",
        "library": "The Guide",
        "language": "Language / اللغة",
        "api_ready": "RAG service connected",
        "api_offline": "RAG service unavailable",
        "api_uninitialized": "RAG service is not ready",
        "api_source_filter_unsupported": "Study information is being updated. Please try again shortly.",
        "guide_verified": "Study information available",
        "guide_unavailable": "Study information status unavailable",
        "guide_missing": (
            "Study-abroad information is not available right now."
        ),
        "guide_missing_detail": (
            "Please try again later or contact the platform administrator."
        ),
        "documents_unavailable": (
            "The indexed document list could not be checked. Try again when "
            "the RAG service is available."
        ),
        "api_unavailable": "The guidance service is temporarily unavailable.",
        "api_uninitialized": (
            "The API is online, but the RAG application has not finished "
            "initializing."
        ),
        "service_unavailable": "The guidance service is temporarily unavailable.",
        "request_failed": "The request could not be completed. Please try again.",
        "generation_timeout": "Your answer is taking longer than expected. Please try again.",
        "stage_request_received": "Understanding your question...",
        "stage_bm25_retrieval": "Checking relevant study information...",
        "stage_embedding": "Checking relevant study information...",
        "stage_dense_retrieval": "Checking relevant study information...",
        "stage_country_retrieval": "Checking country-specific information...",
        "stage_hybrid_fusion": "Reviewing the relevant information...",
        "stage_context_construction": "Preparing a clear answer...",
        "stage_prompt_construction": "Preparing a clear answer...",
        "stage_generation": "Preparing a clear answer...",
        "stage_answer_ready": "Answer ready",
        "stage_failed": "The request could not be completed",
        "invalid_response": "The guidance service returned an invalid response.",
        "hero_eyebrow": "STUDY ABROAD, MADE CLEARER",
        "hero_title": "Build your next chapter beyond borders.",
        "hero_subtitle": (
            "Explore study destinations with clear, country-aware guidance "
            "on applications, documents, costs, and visas."
        ),
        "ask_cta": "Ask Study Abroad",
        "powered_by": "Study Abroad Assistant",
        "grounded_note": (
            "Guidance is based on the study information currently available "
            "to this platform."
        ),
        "map_label": "Study destinations around the world",
        "map_caption": "Curiosity has no borders.",
        "home_card_grounded_title": "Country-aware guidance",
        "home_card_grounded_body": (
            "Explore practical information about studying, applying, and "
            "preparing for your chosen destination."
        ),
        "home_card_bilingual_title": "Made for both languages",
        "home_card_bilingual_body": (
            "Ask in Arabic or English, with a reading layout that follows "
            "your language."
        ),
        "home_card_source_title": "Clear, useful answers",
        "home_card_source_body": (
            "Get focused answers about admissions, documents, costs, and "
            "visa requirements."
        ),
        "home_company_heading": "About Study Abroad",
        "home_company_body": (
            "Study Abroad is a guidance platform for students exploring "
            "international study options."
        ),
        "countries_heading": "Explore supported destinations",
        "countries_intro": "Study information is available for these destinations:",
        "home_guide_heading": "About Study Abroad",
        "latest_answer": "Latest answer",
        "searching_guide": "Searching the guide...",
        "did_you_mean": "Did you mean one of these questions?",
        "nearest_facts": "This is what the guide says closest to your question:",
        "no_direct_answer": "I found no direct answer in the guide. The nearest it says is:",
        "nearest_facts_note": "If your answer is not here, the guide may not mention it.",
        "not_it": "Not what you meant? Choose one of these:",
        "page_short": "p.",
        "answer_as_asked": "None of these. Answer my question as I wrote it",
        "browse_guide": "Browse the guide's questions",
        "browse_section": "Topic",
        "browse_question": "Question",
        "browse_show": "Show the answer",
        "assistant_heading": "Ask Study Abroad",
        "assistant_caption": (
            "Ask about study destinations, admissions, documents, costs, "
            "and visas."
        ),
        "welcome": (
            "Welcome! Tell me what you would like to know about studying abroad."
        ),
        "chat_placeholder": "Ask about studying abroad...",
        "thinking": "Preparing your answer...",
        "suggested_heading": "Questions to get started",
        "suggestions": [
            "What are tuition and living costs in Spain?",
            "What documents are required for Italy?",
            "What are the visa requirements for Poland?",
        ],
        "no_answer": (
            "There isn't enough information available to answer that yet. "
            "Try asking about another study-abroad topic."
        ),
        "clear_chat": "Start a new conversation",
        "library_heading": "Study Abroad",
        "library_caption": "",
        "indexed": "Available",
        "not_verified": "Not verified",
        "indexed_chunks": "Indexed chunks",
        "pages": "PDF pages",
        "source_path": "",
        "document_metadata": "",
        "diagnostic_heading": "Study Abroad Assistant",
        "assistant_prompt": "Ask about studying abroad.",
        "clarify_country": "Which country are you planning to study in?",
        "country_label": "Study destination",
        "country_prompt": "Choose a country",
        "clarify_cost_categories": "What would you like to include in the cost estimate?",
        "cost_category_label": "Cost categories",
        "cost_category_options": [
            "Tuition fees", "Living and housing", "Visa and insurance",
            "Financial proof", "Additional expenses", "All available costs",
        ],
        "clarify_study_level": "Which study level should the tuition information cover?",
        "study_level_label": "Study level",
        "study_level_options": ["Choose a study level", "Bachelor's", "Master's", "Doctorate", "Not decided yet"],
        "study_level_required": "Choose a study level or select not decided yet.",
        "clarify_currency": "Would you like amounts in a particular currency? This is optional.",
        "skip_currency": "Use the currency stated in the guide",
        "currency_label": "Preferred currency (optional)",
        "currency_from_guide": "Use the currency stated in the information",
        "currency_note": "Amounts will not be converted if the requested currency is not supported.",
        "continue_button": "Continue",
        "clarification_required": "Choose a country to continue.",
        "cost_category_required": "Choose at least one cost category, or choose all available costs.",
        "admin_diagnostics": "Administrator diagnostics",
        "admin_password": "Administrator password",
        "admin_sign_in": "Sign in",
        "admin_sign_out": "Sign out",
        "admin_invalid": "Administrator access could not be verified.",
        "admin_unavailable": "Administrator diagnostics are unavailable.",
        "admin_empty": "No recent answers are available.",
        "admin_question": "Question",
        "admin_answer": "Answer",
        "admin_sources": "Retrieved evidence",
        "admin_page": "Page",
        "admin_score": "Retrieval score",
    },
    "ar": {
        "brand": "STUDY ABROAD",
        "brand_tagline": "بوابتك إلى العالم",
        "navigation": "اكتشف",
        "home": "الرئيسية",
        "assistant": "اسأل Study Abroad",
        "library": "الدليل",
        "language": "Language / اللغة",
        "api_ready": "خدمة RAG متصلة",
        "api_offline": "خدمة الإرشاد غير متاحة مؤقتًا.",
        "api_uninitialized": "خدمة الإرشاد ما زالت قيد التشغيل.",
        "guide_verified": "معلومات الدراسة متاحة",
        "guide_unavailable": "حالة معلومات الدراسة غير متاحة",
        "guide_missing": "معلومات الدراسة غير متاحة حاليًا.",
        "guide_missing_detail": "يُرجى المحاولة لاحقًا أو التواصل مع مسؤول المنصة.",
        "documents_unavailable": (
            "تعذر التحقق من قائمة المستندات المفهرسة. حاول مجددًا عند "
            "توفر خدمة RAG."
        ),
        "api_unavailable": "خدمة الإرشاد غير متاحة مؤقتًا.",
        "api_uninitialized": (
            "واجهة API متصلة، لكن تطبيق RAG لم يكتمل تهيئته بعد."
        ),
        "api_source_filter_unsupported": "يتم تحديث معلومات الدراسة حاليًا. يُرجى المحاولة بعد قليل.",
        "service_unavailable": "خدمة الإرشاد غير متاحة مؤقتًا.",
        "request_failed": "تعذر إكمال الطلب. حاول مرة أخرى.",
        "generation_timeout": "استغرق إعداد الإجابة وقتًا أطول من المتوقع. يُرجى المحاولة مرة أخرى.",
        "stage_request_received": "جارٍ فهم سؤالك...",
        "stage_bm25_retrieval": "جارٍ مراجعة معلومات الدراسة المناسبة...",
        "stage_embedding": "جارٍ مراجعة معلومات الدراسة المناسبة...",
        "stage_dense_retrieval": "جارٍ مراجعة معلومات الدراسة المناسبة...",
        "stage_country_retrieval": "جارٍ مراجعة المعلومات الخاصة بالدولة...",
        "stage_hybrid_fusion": "جارٍ إعداد إجابة واضحة...",
        "stage_context_construction": "جارٍ إعداد إجابة واضحة...",
        "stage_prompt_construction": "جارٍ إعداد إجابة واضحة...",
        "stage_generation": "جارٍ إعداد إجابة واضحة...",
        "stage_answer_ready": "اكتملت الإجابة",
        "stage_failed": "تعذر إكمال الطلب",
        "invalid_response": "أعادت خدمة الإرشاد استجابة غير صالحة.",
        "hero_eyebrow": "الدراسة بالخارج، بخطوات أوضح",
        "hero_title": "ابدأ فصلًا جديدًا من رحلتك الدراسية.",
        "hero_subtitle": "استكشف وجهات الدراسة بإرشادات واضحة تراعي متطلبات كل دولة، من التقديم والمستندات إلى التكاليف والتأشيرات.",
        "ask_cta": "اسأل Study Abroad",
        "powered_by": "مساعد Study Abroad",
        "grounded_note": "تستند الإرشادات إلى معلومات الدراسة المتاحة حاليًا على المنصة.",
        "map_label": "وجهات دراسية حول العالم",
        "map_caption": "الفضول لا تحدّه الحدود.",
        "home_card_grounded_title": "إرشادات تراعي كل دولة",
        "home_card_grounded_body": "استكشف معلومات عملية عن الدراسة والتقديم والاستعداد للوجهة التي تختارها.",
        "home_card_bilingual_title": "العربية والإنجليزية",
        "home_card_bilingual_body": "اسأل بالعربية أو الإنجليزية، وتابع القراءة بتنسيق يناسب لغتك.",
        "home_card_source_title": "إجابات واضحة ومفيدة",
        "home_card_source_body": "احصل على إجابات مركزة عن القبول والمستندات والتكاليف ومتطلبات التأشيرة.",
        "home_company_heading": "عن Study Abroad",
        "home_guide_heading": "عن Study Abroad",
        "searching_guide": "جارٍ البحث في الدليل...",
        "did_you_mean": "هل تقصد أحد هذه الأسئلة؟",
        "nearest_facts": "هذا أقرب ما يذكره الدليل عن سؤالك:",
        "no_direct_answer": "لم أجد في الدليل إجابة مباشرة عن سؤالك. أقرب ما يذكره:",
        "nearest_facts_note": "إذا لم تجد إجابتك هنا فقد لا يكون الدليل ذكرها.",
        "not_it": "ليس هذا ما تقصده؟ اختر أحد هذه الأسئلة:",
        "page_short": "ص.",
        "answer_as_asked": "لا، أجب عن سؤالي كما كتبته",
        "browse_guide": "تصفح أسئلة الدليل",
        "browse_section": "الموضوع",
        "browse_question": "السؤال",
        "browse_show": "اعرض الإجابة",
        "home_company_body": "Study Abroad منصة إرشادية للطلاب الذين يستكشفون خيارات الدراسة الدولية.",
        "countries_heading": "استكشف الوجهات المتاحة",
        "countries_intro": "تتوفر معلومات الدراسة لهذه الوجهات:",
        "clarify_country": "ما الدولة التي تخطط للدراسة فيها؟",
        "country_label": "وجهة الدراسة",
        "country_prompt": "اختر دولة",
        "clarify_cost_categories": "ما الجوانب التي تريد أن يشملها تقدير التكاليف؟",
        "cost_category_label": "فئات التكاليف",
        "cost_category_options": [
            "الرسوم الدراسية", "المعيشة والسكن", "التأشيرة والتأمين",
            "إثبات القدرة المالية", "المصاريف الإضافية", "كل التكاليف المتاحة",
        ],
        "clarify_study_level": "ما المرحلة الدراسية التي تريد معرفة رسومها؟",
        "study_level_label": "المرحلة الدراسية",
        "study_level_options": ["اختر المرحلة الدراسية", "بكالوريوس", "ماجستير", "دكتوراه", "لم أحدد بعد"],
        "study_level_required": "اختر المرحلة الدراسية أو حدّد أنك لم تقرر بعد.",
        "clarify_currency": "هل تفضّل عرض المبالغ بعملة معينة؟ هذا السؤال اختياري.",
        "skip_currency": "استخدم العملة المذكورة في الدليل",
        "currency_label": "العملة المفضلة (اختياري)",
        "currency_from_guide": "استخدم العملة المذكورة في المعلومات",
        "currency_note": "لن تُحوّل المبالغ إذا لم تكن العملة المطلوبة مدعومة.",
        "continue_button": "متابعة",
        "clarification_required": "اختر دولة للمتابعة.",
        "cost_category_required": "اختر فئة تكلفة واحدة على الأقل، أو اختر كل التكاليف المتاحة.",
        "admin_diagnostics": "مراجعة المشرف",
        "admin_password": "كلمة مرور المشرف",
        "admin_sign_in": "دخول",
        "admin_sign_out": "خروج",
        "admin_invalid": "تعذر التحقق من صلاحية المشرف.",
        "admin_unavailable": "بيانات المشرف غير متاحة حاليًا.",
        "admin_empty": "لا توجد إجابات حديثة للمراجعة.",
        "admin_question": "السؤال",
        "admin_answer": "الإجابة",
        "admin_sources": "الأدلة المسترجعة",
        "admin_page": "الصفحة",
        "admin_score": "درجة الاسترجاع",
        "latest_answer": "أحدث إجابة",
        "assistant_heading": "اسأل Study Abroad",
        "assistant_caption": "اسأل عن وجهات الدراسة والقبول والمستندات والتكاليف والتأشيرات.",
        "welcome": "أهلًا بك! ما الذي تود معرفته عن الدراسة بالخارج؟",
        "chat_placeholder": "اكتب سؤالك عن الدراسة بالخارج...",
        "thinking": "جارٍ إعداد إجابتك...",
        "suggested_heading": "أسئلة يمكنك البدء بها",
        "suggestions": [
            "تكاليف الدراسة والمعيشة في إسبانيا؟",
            "ما الأوراق المطلوبة للدراسة في إيطاليا؟",
            "ما متطلبات التأشيرة في بولندا؟",
        ],
        "sources": "مصادر من الدليل",
        "page": "صفحة",
        "excerpt": "مقتطف مسترجع",
        "no_answer": "لا تتوفر معلومات كافية للإجابة عن هذا السؤال حاليًا. جرّب السؤال عن موضوع آخر متعلق بالدراسة بالخارج.",
        "clear_chat": "بدء محادثة جديدة",
        "library_heading": "دليل الدراسة بالخارج",
        "library_caption": (
            "الدليل المفهرس الحالي هو المصدر الوحيد لهذا المساعد. "
            "تبقى السجلات المفهرسة الأخرى كما هي ولا تُستخدم في البحث هنا."
        ),
        "indexed": "مفهرس ومتاح",
        "not_verified": "لم يتم التحقق",
        "indexed_chunks": "مقاطع مفهرسة",
        "pages": "صفحات PDF",
        "source_path": "مسار المستند",
        "document_metadata": "بيانات الفهرسة المتاحة",
        "diagnostic_heading": "التحقق من مصدر المعرفة",
        "assistant_prompt": "افتح المساعد لطرح سؤال عن الدليل.",
    },
}


@st.cache_data(ttl=10, show_spinner=False)
def _get_health(api_url: str) -> dict:
    try:
        response = requests.get(f"{api_url}/health", timeout=(2, 5))
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        return {"online": False, "ready": False}

    if not isinstance(payload, dict):
        return {"online": False, "ready": False}

    return {
        "online": True,
        "ready": payload.get("initialized") is True,
        "source_filtering": payload.get("source_filtering") is True,
        "chunks_loaded": payload.get("documents_count"),
        "guide_questions": payload.get("guide_questions") is True,
    }


@st.cache_data(ttl=15, show_spinner=False)
def _get_documents(api_url: str) -> list[dict] | None:
    try:
        response = requests.get(f"{api_url}/documents", timeout=(2, 10))
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        return None

    if not isinstance(payload, dict):
        return None
    documents = payload.get("documents")
    return documents if isinstance(documents, list) else None


def _document_filename(source: object) -> str:
    if not isinstance(source, str):
        return ""
    return source.replace("\\", "/").rsplit("/", 1)[-1]


def _find_guide(documents: list[dict] | None) -> dict | None:
    if documents is None:
        return None
    matches = [
        document
        for document in documents
        if (
            isinstance(document, dict)
            and _document_filename(document.get("source")).casefold()
            == GUIDE_FILENAME
        )
    ]
    return matches[0] if len(matches) == 1 else None


def _api_error_message(error: Exception, text: dict) -> str:
    response = getattr(error, "response", None)
    if response is None:
        if isinstance(error, requests.Timeout):
            return text["generation_timeout"]
        return text["api_unavailable"]

    if response.status_code == 504:
        return text["generation_timeout"]
    if response.status_code == 503:
        return text["service_unavailable"]
    if response.status_code in {400, 413, 422}:
        try:
            detail = response.json().get("detail")
        except (AttributeError, ValueError):
            detail = None
        if isinstance(detail, str):
            return detail
    return text["request_failed"]


def _render_diagnostic(
    text: dict,
    health: dict,
    documents: list[dict] | None,
    guide: dict | None,
) -> None:
    if not health["online"]:
        st.error(text["api_unavailable"])
    elif not health["ready"]:
        st.warning(text["api_uninitialized"])
    elif not health.get("source_filtering", False):
        st.warning(text["api_source_filter_unsupported"])
    elif documents is None:
        st.warning(text["documents_unavailable"])
    elif guide is None:
        st.error(text["guide_missing"])
        st.caption(text["guide_missing_detail"])


def _render_admin_diagnostics(text: dict) -> None:
    if os.getenv("STUDY_ABROAD_ADMIN_UI_ENABLED", "").strip().casefold() != "true":
        st.session_state["admin_authorized"] = False
        st.session_state["admin_records"] = []
        return
    with st.sidebar.expander(text["admin_diagnostics"]):
        if st.session_state.get("admin_authorized"):
            if st.button(text["admin_sign_out"], key="admin_sign_out"):
                st.session_state["admin_authorized"] = False
                st.session_state["admin_records"] = []
                st.rerun()
            return

        with st.form("admin_diagnostics_login", clear_on_submit=True):
            password = st.text_input(
                text["admin_password"],
                type="password",
                key="admin_password_entry",
            )
            submitted = st.form_submit_button(text["admin_sign_in"])

        if not submitted:
            return
        try:
            response = requests.get(
                f"{API_URL}/admin/diagnostics",
                headers={"Authorization": f"Bearer {password}"},
                timeout=(2, 10),
            )
            if response.status_code == 403:
                st.error(text["admin_invalid"])
                return
            response.raise_for_status()
            payload = response.json()
            records = payload.get("records") if isinstance(payload, dict) else None
            if not isinstance(records, list):
                st.error(text["admin_unavailable"])
                return
        except (requests.RequestException, ValueError):
            st.error(text["admin_unavailable"])
            return

        st.session_state["admin_records"] = records
        st.session_state["admin_authorized"] = True
        st.rerun()


def _render_admin_records(text: dict) -> None:
    if (
        os.getenv("STUDY_ABROAD_ADMIN_UI_ENABLED", "").strip().casefold() != "true"
        or not st.session_state.get("admin_authorized")
    ):
        return
    st.markdown(f"### {text['admin_diagnostics']}")
    records = st.session_state.get("admin_records", [])
    if not records:
        st.caption(text["admin_empty"])
        return
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        label = str(record.get("question") or text["admin_question"])
        with st.expander(f"{index + 1}. {label}"):
            st.markdown(f"**{text['admin_question']}**")
            st.text(str(record.get("question", "")))
            st.markdown(f"**{text['admin_answer']}**")
            st.text(str(record.get("answer", "")))
            st.markdown(f"**{text['admin_sources']}**")
            for source in record.get("sources", []):
                if isinstance(source, dict):
                    st.caption(
                        f"{source.get('source', '')} · "
                        f"{text['admin_page']} {source.get('page', '')}"
                    )
            for chunk in record.get("retrieved_chunks", []):
                if not isinstance(chunk, dict):
                    continue
                metadata = chunk.get("metadata")
                metadata = metadata if isinstance(metadata, dict) else {}
                st.caption(
                    f"{text['admin_score']}: {chunk.get('score', metadata.get('score', '—'))} · "
                    f"{metadata.get('country', '')}"
                )
                st.text(str(chunk.get("text", "")))
                st.json(metadata)


def _question_language(question: str, selected_language: str) -> str:
    return "ar" if any("\u0600" <= character <= "\u06ff" for character in question) else selected_language


def _has_explicit_country(question: str) -> bool:
    return _country_in_question(question) is not None


def _normalize_arabic(text: str) -> str:
    text = (text or "").casefold()
    text = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", text)
    text = re.sub(r"[أإآٱ]", "ا", text)
    text = text.replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي").replace("ة", "ه")
    return re.sub(r"\s+", " ", text).strip()


def _country_in_question(question: str) -> str | None:
    normalized = question.casefold()
    normalized_ar = _normalize_arabic(question)
    arabic_aliases = {
        "Germany": ("ألمانيا", "المانيا"),
        "Spain": ("إسبانيا", "اسبانيا"),
        "Italy": ("إيطاليا", "ايطاليا"),
        "Hungary": ("المجر", "هنغاريا"),
        "Poland": ("بولندا",),
        "Turkey": ("تركيا",),
        "Georgia": ("جورجيا",),
    }
    for english, _ in COUNTRIES:
        if re.search(rf"(?<![a-z]){re.escape(english.casefold())}(?![a-z])", normalized):
            return english
        if any(_normalize_arabic(alias) in normalized_ar for alias in arabic_aliases[english]):
            return english
    return None


def _is_new_question(question: str) -> bool:
    normalized = _normalize_arabic(question).casefold().strip()
    return normalized.startswith(("new question", "سؤال جديد"))


def _conversation_context_messages(
    messages: list[dict],
    current_question: str,
) -> list[str]:
    if _is_new_question(current_question):
        return []

    context = []
    for message in messages:
        if message.get("role") != "user":
            continue
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            continue

        details = []
        clarification = message.get("clarification")
        if isinstance(clarification, dict):
            country = clarification.get("country")
            if isinstance(country, str) and country.strip():
                details.append(f"Study country: {country.strip()}.")
            level = clarification.get("study_level")
            if isinstance(level, str) and level.strip():
                details.append(f"Study level: {level.strip()}.")

        entry = content.strip()[:350]
        if details:
            entry = " ".join((entry, *details))
        context.append(entry[:500])
    return context[-4:]


def _student_profile_for_question(
    question: str,
    clarification: dict | None = None,
) -> dict[str, str]:
    profile = student_profile_for_question(
        question,
        st.session_state.get("student_profile"),
        {
            "target_country": clarification.get("country"),
            "study_level": clarification.get("study_level"),
        }
        if clarification
        else None,
    )
    st.session_state["student_profile"] = profile
    return profile


def _study_level_in_context(context: list[str]) -> str | None:
    for message in reversed(context):
        level = _study_level_in_question(message)
        if level:
            return level
    return None


def _ask_request_data(
    question: str,
    source: str,
    messages: list[dict],
    original_question: str,
    student_profile: dict[str, str] | None = None,
) -> dict:
    request_data = {"question": question, "source": source}
    context = _conversation_context_messages(messages, original_question)
    if context:
        request_data["conversation_context"] = context
    profile = normalize_student_profile(student_profile)
    if profile:
        request_data["student_profile"] = profile
    return request_data


def _is_cost_question(question: str) -> bool:
    normalized = _normalize_arabic(question)
    english_cues = (
        "cost", "costs", "price", "prices", "tuition", "fee", "fees",
        "money", "budget", "financial", "living expense", "living cost",
        "how much", "expensive", "afford",
    )
    arabic_cues = (
        "تكلف", "يكلف", "هيكلف", "هتكلف", "مصاريف", "مصروف", "هصرف", "اصرف",
        "فلوس", "مبلغ", "رسوم", "سعر", "اسعار", "ميزانيه", "مالي",
        "معيشه", "المعيشه", "بكام", "بكم", "قد ايه",
    )
    return any(cue in normalized for cue in (*english_cues, *arabic_cues))


def _is_country_dependent_question(question: str) -> bool:
    normalized = _normalize_arabic(question)
    english_cues = (
        "document", "paperwork", "requirement", "visa", "admission", "admit",
        "application", "apply", "eligib", "insurance", "housing", "accommodation",
        "residence permit", "student permit", "study in", "study requirement",
        "work", "working", "employment", "after graduation",
    )
    arabic_cues = (
        "ورق", "اوراق", "مستند", "متطلب", "شروط", "قبول", "تقديم",
        "فيزا", "تاشيره", "اقامه", "سكن", "تامين", "دراسه", "ادرس",
        "عمل", "شغل", "التخرج",
    )
    return _is_cost_question(question) or any(
        cue in normalized for cue in (*english_cues, *arabic_cues)
    )


def _cost_categories_in_question(question: str) -> list[str]:
    normalized = _normalize_arabic(question)
    categories = []
    cues = {
        "tuition": (
            "tuition", "university fee", "study fee",
            "رسوم الدراسه", "الرسوم الدراسيه", "مصاريف الجامعه", "رسوم الجامعه",
            "مصاريف الجامعات", "رسوم الجامعات", "الجامعات الحكوميه", "الجامعات الخاصه",
        ),
        "living": ("living", "accommodation", "housing", "rent", "المعيشه", "معيشه", "السكن", "سكن", "الايجار"),
        "visa_insurance": ("visa", "insurance", "تاشيره", "فيزا", "التامين", "تامين"),
        "financial_proof": (
            "financial proof", "proof of funds", "bank statement",
            "اثبات القدره الماليه", "اثبات مالي", "الاثبات المالي", "كشف حساب", "الحساب المغلق", "حساب مغلق",
        ),
        "additional": ("additional expense", "extra cost", "application fee", "مصروف اضافي", "مصاريف اضافيه", "رسوم التقديم"),
    }
    for category, words in cues.items():
        if any(word in normalized for word in words):
            categories.append(category)
    return categories


def _asks_for_all_costs(question: str) -> bool:
    normalized = _normalize_arabic(question)
    return bool(
        re.search(r"\ball\s+(?:[\w-]+\s+){0,2}(?:costs?|expenses?|fees?|budget)\b", normalized)
        or re.search(r"\b(?:total|complete|full|every)\s+(?:study\s+)?(?:budget|cost|costs|expense|expenses)\b", normalized)
        or re.search(r"(?:كل|جميع|كامل|كافه)\s+(?:[\u0600-\u06FF]+\s+){0,2}(?:التكاليف|المصاريف|الرسوم|النفقات|الميزانيه)", normalized)
        or re.search(r"الميزانيه\s+كامله", normalized)
    )


def _study_level_in_question(question: str) -> str | None:
    normalized = question.casefold()
    levels = (
        ("Bachelor's", ("bachelor", "undergraduate", "بكالوريوس", "بكالوريوس")),
        ("Master's", ("master", "postgraduate", "ماجستير")),
        ("Doctorate", ("doctorate", "doctoral", "phd", "دكتوراه")),
    )
    for level, cues in levels:
        if any(cue in normalized for cue in cues):
            return level
    return None


def _has_explicit_currency(question: str) -> bool:
    normalized = question.casefold()
    cues = ("eur", "euro", "€", "usd", "dollar", "$", "pln", "zloty", "زلوتي", "يورو", "دولار")
    return any(cue in normalized for cue in cues)


def _next_clarification_step(pending: dict) -> str | None:
    if not pending.get("country"):
        return "country"
    if pending.get("needs_cost_categories") and not pending.get("cost_categories"):
        return "cost_categories"
    if pending.get("needs_study_level") and not pending.get("study_level"):
        return "study_level"
    if pending.get("needs_currency") and not pending.get("currency_done"):
        return "currency"
    return None


def _is_egyptian_arabic(question: str) -> bool:
    return any(marker in question for marker in ("كام", "محتاج", "عايز", "عاوز", "إيه", "ايه", "بكام"))


def _country_name(country_code: str, language: str) -> str:
    for english, arabic in COUNTRIES:
        if english == country_code:
            return arabic if language == "ar" else english
    return country_code


def _clarification_prompt(
    question: str,
    text: dict,
    language: str | None = None,
    step: str = "country",
) -> str:
    if _is_egyptian_arabic(question):
        if step == "country":
            return "ناوي تدرس في أنهي دولة؟"
        if step == "cost_categories":
            return "تحب تعرف إيه من التكاليف؟"
        if step == "study_level":
            return "هتدرس بكالوريوس ولا ماجستير ولا دكتوراه؟"
        return "تحب المبالغ تبقى بعملة معينة؟ ده اختياري."
    language = language or _question_language(question, "en")
    labels = {
        "country": "clarify_country",
        "cost_categories": "clarify_cost_categories",
        "study_level": "clarify_study_level",
        "currency": "clarify_currency",
    }
    return text[labels[step]]


def _clarify_question(
    question: str,
    conversation_context: list[str] | None = None,
    student_profile: dict[str, str] | None = None,
) -> dict:
    request_data = {"question": question}
    if conversation_context:
        request_data["conversation_context"] = conversation_context
    profile = normalize_student_profile(student_profile)
    if profile:
        request_data["student_profile"] = profile
    response = requests.post(
        f"{API_URL}/clarify",
        json=request_data,
        timeout=(2, 5),
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError("Invalid clarification response")
    return result


def _build_clarified_question(
    original: str,
    country: str | None,
    currency: str | None,
    language: str,
    cost_categories: list[str] | None = None,
    study_level: str | None = None,
) -> str:
    details = []
    if country:
        country_name = _country_name(country, language)
        details.append(
            f"الدولة المقصودة: {country_name}." if language == "ar"
            else f"Study country: {country_name}."
        )
    if cost_categories:
        category_names = {
            "tuition": ("الرسوم الدراسية", "tuition fees"),
            "living": ("المعيشة والسكن", "living and housing"),
            "visa_insurance": ("التأشيرة والتأمين", "visa and insurance"),
            "financial_proof": ("إثبات القدرة المالية", "financial proof"),
            "additional": ("المصاريف الإضافية", "additional expenses"),
        }
        if "all" in cost_categories:
            label = "كل فئات التكاليف المتاحة" if language == "ar" else "all available cost categories"
        else:
            names = [category_names[key][0 if language == "ar" else 1] for key in cost_categories]
            label = "، ".join(names) if language == "ar" else ", ".join(names)
        details.append(
            f"فئات التكاليف المطلوبة: {label}." if language == "ar"
            else f"Requested cost categories: {label}."
        )
    if study_level and study_level != "Not decided yet":
        localized_level = study_level
        if language == "ar":
            localized_level = {
                "Bachelor's": "بكالوريوس",
                "Master's": "ماجستير",
                "Doctorate": "دكتوراه",
            }.get(study_level, study_level)
        details.append(
            f"المرحلة الدراسية: {localized_level}." if language == "ar"
            else f"Study level: {localized_level}."
        )
    if currency:
        details.append(
            f"العملة المفضلة: {currency}، إذا كانت مذكورة في المصدر فقط."
            if language == "ar"
            else f"Preferred currency: {currency}, only if stated in the information."
        )
    if not details:
        return original
    instruction = "\n".join(details)
    if language == "ar":
        return f"{original}\n{instruction}"
    return f"{original}\n{instruction}"


def _world_map_illustration(text: dict, language: str = "en", location: str = "home") -> str:
    destinations = {
        "Germany": (385, 137, 327, 111),
        "Spain": (359, 158, 307, 184),
        "Italy": (389, 169, 371, 204),
        "Hungary": (405, 150, 437, 174),
        "Poland": (403, 133, 429, 108),
        "Turkey": (428, 165, 451, 195),
        "Georgia": (449, 151, 475, 145),
    }
    markers = []
    label_direction = (
        'direction="rtl" unicode-bidi="plaintext" text-anchor="end"'
        if language == "ar"
        else 'direction="ltr" text-anchor="start"'
    )
    for country, arabic in COUNTRIES:
        x, y, label_x, label_y = destinations[country]
        label = arabic if language == "ar" else country
        markers.append(
            f'''<g class="destination-marker" data-country="{country}">
              <title>{label}</title>
              <path class="marker-pin" d="M{x} {y + 8} C{x - 1} {y + 4} {x - 8} {y - 2} {x - 8} {y - 7} A8 8 0 1 1 {x + 8} {y - 7} C{x + 8} {y - 2} {x + 1} {y + 4} {x} {y + 8}Z"/>
              <circle class="marker-core" cx="{x}" cy="{y - 7}" r="2.6"/>
              <path class="marker-leader" d="M{x} {y} Q{(x + label_x) // 2} {(y + label_y) // 2} {label_x - 3} {label_y - 3}"/>
              <text class="marker-label" x="{label_x}" y="{label_y}" {label_direction}>{label}</text>
            </g>'''
        )
    marker_markup = "\n".join(markers)
    destination_key = ""
    if location == "assistant":
        destination_key = (
            '<div class="map-destination-key" aria-label="Supported study destinations">'
            + "".join(
                f'<span>{arabic if language == "ar" else country}</span>'
                for country, arabic in COUNTRIES
            )
            + "</div>"
        )
    return f"""
    <div class="map-stage {'assistant-map-stage' if location == 'assistant' else ''}" dir="ltr" role="img"
         aria-label="{text['map_label']}: {', '.join(arabic if language == 'ar' else english for english, arabic in COUNTRIES)}">
      <div class="map-orbit orbit-one"></div>
      <div class="map-orbit orbit-two"></div>
      <div class="map-heading"><span>✦</span> {text['map_label']}</div>
      <svg class="world-map" viewBox="0 0 720 430" aria-hidden="true">
        <defs>
          <linearGradient id="land" x1="0" x2="1" y1="0" y2="1">
            <stop offset="0" stop-color="#70b7e9" stop-opacity=".48"/>
            <stop offset="1" stop-color="#c5a66a" stop-opacity=".3"/>
          </linearGradient>
          <radialGradient id="mapGlow">
            <stop offset="0" stop-color="#d9bd7d" stop-opacity=".34"/>
            <stop offset="1" stop-color="#d9bd7d" stop-opacity="0"/>
          </radialGradient>
          <filter id="softGlow" x="-100%" y="-100%" width="300%" height="300%">
            <feGaussianBlur stdDeviation="7"/>
          </filter>
        </defs>
        <ellipse class="glow-wash" cx="372" cy="210" rx="245" ry="155"
                 fill="url(#mapGlow)"/>
        <g class="graticule">
          <ellipse cx="360" cy="210" rx="292" ry="160"/>
          <ellipse cx="360" cy="210" rx="205" ry="160"/>
          <ellipse cx="360" cy="210" rx="104" ry="160"/>
          <path d="M75 160 Q360 205 645 160 M68 210 H652 M75 260 Q360 215 645 260"/>
        </g>
        <g class="land-mass">
          <path d="M94 111 120 86 149 81 173 95 199 92 218 107 249 112 265 133
                   248 151 225 154 211 172 186 174 178 199 160 210 145 194 127 191
                   116 171 99 161 89 139 77 128Z"/>
          <path d="M226 222 247 218 264 229 270 250 261 272 254 299 243 325
                   230 345 224 326 228 300 216 280 218 260 207 243Z"/>
          <path d="M325 119 346 105 371 107 385 119 406 115 423 128 440 129
                   453 144 439 157 419 157 411 171 392 172 379 161 362 164 348 151
                   329 149 315 135Z"/>
          <path d="M363 176 384 170 406 178 421 196 414 217 407 239 393 264
                   379 286 365 274 357 250 347 231 349 208 340 193Z"/>
          <path d="M424 101 451 91 478 96 499 105 528 103 548 116 578 121 601 141
                   620 149 615 166 592 168 576 182 554 179 540 192 519 187 505 203
                   484 194 467 179 448 176 437 159 420 150 416 131Z"/>
          <path d="M536 244 557 238 579 246 592 262 582 277 559 280 544 268Z"/>
          <path d="M300 146 310 141 318 149 314 160 304 162 297 155Z"/>
        </g>
        <g class="routes">
          <path id="destination-route" d="M359 158 Q371 131 385 137 Q394 126 403 133 Q410 139 405 150 Q399 163 389 169 Q410 170 428 165 Q439 151 449 151"/>
        </g>
        <g class="map-points">{marker_markup}</g>
        <g class="journey-plane" aria-hidden="true">
          <path d="M-12 0 -3 -2 2 -9 5 -9 3 -2 11 0 3 2 5 9 2 9 -3 2Z"/>
          <animateMotion dur="34s" repeatCount="indefinite" rotate="auto"
                         path="M359 158 Q371 131 385 137 Q394 126 403 133 Q410 139 405 150 Q399 163 389 169 Q410 170 428 165 Q439 151 449 151"/>
        </g>
      </svg>
      <div class="map-caption">{text['map_caption']}</div>
      <span class="map-star star-a">✦</span>
      <span class="map-star star-b">·</span>
      <span class="map-star star-c">✧</span>
    </div>
    {destination_key}
    """


def _set_active_section(section: str) -> None:
    st.session_state["active_section"] = section


def _render_home(
    text: dict,
    language: str,
) -> None:
    left, right = st.columns([1.08, 0.92], gap="large")
    with left:
        st.markdown(
            f"""
            <div class="hero-copy">
              <div class="hero-eyebrow"><span></span>{text['hero_eyebrow']}</div>
              <h1>{text['hero_title']}</h1>
              <p class="hero-subtitle">{text['hero_subtitle']}</p>
              <div class="powered-note">
                <span class="powered-mark">✦</span>
                <span>{text['powered_by']}</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.button(
            text["ask_cta"],
            type="primary",
            key="hero_ask_study_abroad",
            use_container_width=False,
            on_click=_set_active_section,
            args=("assistant",),
        )
        st.caption(text["grounded_note"])
    with right:
        st.markdown(_world_map_illustration(text), unsafe_allow_html=True)

    feature_columns = st.columns(3, gap="medium")
    features = (
        ("home_card_grounded_title", "home_card_grounded_body", "01"),
        ("home_card_bilingual_title", "home_card_bilingual_body", "02"),
        ("home_card_source_title", "home_card_source_body", "03"),
    )
    for column, (title_key, body_key, number) in zip(feature_columns, features):
        with column:
            st.markdown(
                f"""
                <div class="feature-card" dir="{'rtl' if language == 'ar' else 'ltr'}">
                  <span class="feature-number">{number} / ✦</span>
                  <h3>{text[title_key]}</h3>
                  <p>{text[body_key]}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown(f"### {text['countries_heading']}")
    st.caption(text["countries_intro"])
    st.markdown(
        "<div class='destination-list'>"
        + "".join(
            f"<span class='destination-pill'>{arabic if language == 'ar' else english}</span>"
            for english, arabic in COUNTRIES
        )
        + "</div>",
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        st.markdown(f"### {text['home_company_heading']}")
        st.write(text["home_company_body"])


def _submit_question(
    question: str,
    original_question: str,
    clarification: dict | None,
    guide: dict,
    text: dict,
) -> None:
    language = _question_language(original_question, st.session_state.language)
    student_profile = _student_profile_for_question(
        original_question,
        clarification,
    )
    request_data = _ask_request_data(
        question,
        guide["source"],
        st.session_state.messages,
        original_question,
        student_profile,
    )
    user_record = {"role": "user", "content": original_question}
    if clarification:
        user_record["clarification"] = clarification
    st.session_state.messages.append(user_record)
    with st.chat_message("user"):
        st.markdown(original_question)
        if clarification:
            detail = clarification["country"]
            if clarification.get("currency"):
                detail += f" ? {clarification['currency']}"
            st.caption(detail)

    answer = text["request_failed"]
    answered = False
    with st.chat_message("assistant"):
        status = st.status(text["stage_request_received"], expanded=False)
        # Below the status box, which is collapsed and would hide the text.
        # Reserved now so the previous answer does not linger while waiting.
        reply = st.empty()
        with status:
            try:
                response = requests.post(
                    f"{API_URL}/ask/stream",
                    json=request_data,
                    stream=True,
                    timeout=(5, 195),
                )
                response.raise_for_status()
                result = None
                stream_error = None
                for line in response.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    if isinstance(line, bytes):
                        line = line.decode("utf-8")
                    if not line.startswith("data:"):
                        continue
                    event = json.loads(line[len("data:"):].strip())
                    if not isinstance(event, dict):
                        raise ValueError("Invalid answer event")
                    if event.get("type") == "progress":
                        stage = event.get("stage")
                        if isinstance(stage, str):
                            status.update(
                                label=text.get(f"stage_{stage}", text["thinking"]),
                                state="running",
                            )
                    elif event.get("type") == "result":
                        result = event.get("data")
                    elif event.get("type") == "error":
                        stream_error = event

                if stream_error is not None:
                    status.update(label=text["stage_failed"], state="error")
                    answer = (
                        text["generation_timeout"]
                        if stream_error.get("status_code") == 504
                        else text["service_unavailable"]
                        if stream_error.get("status_code") == 503
                        else text["request_failed"]
                    )
                elif not isinstance(result, dict) or not isinstance(result.get("answer"), str):
                    status.update(label=text["stage_failed"], state="error")
                    answer = text["invalid_response"]
                else:
                    answer = result["answer"].strip() or text["request_failed"]
                    status.update(label=text["stage_answer_ready"], state="complete")
                    answered = True
            except requests.HTTPError as error:
                answer = _api_error_message(error, text)
                status.update(label=text["stage_failed"], state="error")
            except requests.Timeout:
                answer = text["generation_timeout"]
                status.update(label=text["stage_failed"], state="error")
            except requests.RequestException:
                answer = text["service_unavailable"]
                status.update(label=text["stage_failed"], state="error")
            except (ValueError, TypeError):
                answer = text["invalid_response"]
                status.update(label=text["stage_failed"], state="error")
        if answered:
            reply.markdown(answer)
        else:
            reply.error(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer})


@st.cache_data(ttl=300, show_spinner=False)
def _guide_sections(api_url: str, language: str) -> list[dict]:
    try:
        response = requests.get(
            f"{api_url}/guide-questions", params={"language": language}, timeout=(2, 10)
        )
        response.raise_for_status()
        return response.json()["sections"]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return []


def _match_guide_questions(
    question: str, language: str, context: list[str]
) -> tuple[list[dict], str | None, list[str]]:
    """The nearest guide questions, an answer when stored facts give one, and
    the countries the conversation is about."""
    try:
        response = requests.post(
            f"{API_URL}/guide-questions/match",
            json={
                "question": question,
                "language": language,
                "conversation_context": context,
            },
            timeout=(2, 30),
        )
        response.raise_for_status()
        payload = response.json()
        answer = payload.get("answer")
        if not answer and payload.get("facts"):
            answer = _facts_message(payload["facts"], TEXT[language])
        return list(payload["matches"]), answer, list(payload.get("countries") or [])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return [], None, []


def _facts_message(facts: list[dict], text: dict) -> str:
    several = len({fact["country"] for fact in facts}) > 1
    close = any(fact.get("close") for fact in facts)
    lines = [text["nearest_facts" if close else "no_direct_answer"], ""]
    for fact in facts:
        label = f"{fact['country']}، {fact['label']}" if several and text["page_short"] == "ص." else (
            f"{fact['country']}, {fact['label']}" if several else fact["label"]
        )
        lines.append(f"- **{label}:** {fact['text']} ({text['page_short']} {fact['page']})")
    return "\n".join([*lines, "", f"*{text['nearest_facts_note']}*"])


def _show_guide_answer(
    number: int, asked: str, language: str, text: dict,
    shown_as: str | None = None, countries: list[str] | None = None,
) -> bool:
    """Add a stored answer to the conversation."""
    try:
        response = requests.post(
            f"{API_URL}/guide-questions/answer",
            json={
                "id": number, "language": language, "question": asked,
                "countries": countries or [],
            },
            timeout=(2, 10),
        )
        response.raise_for_status()
        result = response.json()
        content = f"**{result['title']}**\n\n{result['answer']}"
    except (requests.RequestException, ValueError, KeyError, TypeError):
        st.error(text["service_unavailable"])
        return False
    st.session_state.messages.append({"role": "user", "content": shown_as or asked})
    st.session_state.messages.append({"role": "assistant", "content": content})
    return True


def _render_guide_browser(text: dict, language: str) -> None:
    sections = _guide_sections(API_URL, language)
    if not sections:
        return
    with st.expander(text["browse_guide"]):
        section = st.selectbox(
            text["browse_section"], sections,
            format_func=lambda item: item["section"], key=f"browse_section_{language}",
        )
        chosen = st.selectbox(
            text["browse_question"], section["questions"],
            format_func=lambda item: item["title"], key=f"browse_question_{language}",
        )
        if st.button(text["browse_show"], key="browse_show"):
            st.session_state.pop("guide_matches", None)
            if _show_guide_answer(chosen["id"], chosen["title"], language, text):
                st.rerun()


def _render_guide_matches(offer: dict) -> None:
    """Ask which of the nearest questions was meant."""
    form_text = TEXT[offer["language"]]
    if not offer["answered"]:
        with st.chat_message("user"):
            st.markdown(offer["question"])
    with st.chat_message("assistant"):
        if offer["matches"]:
            st.markdown(form_text["not_it" if offer["answered"] else "did_you_mean"])
        for match in offer["matches"]:
            if st.button(
                match["title"], key=f"guide_match_{match['id']}", use_container_width=True
            ) and _show_guide_answer(
                match["id"], offer["question"], offer["language"], form_text,
                match["title"] if offer["answered"] else None,
                offer["countries"],
            ):
                st.session_state.pop("guide_matches", None)
                st.rerun()
        if st.button(form_text["answer_as_asked"], key="guide_match_none"):
            st.session_state.pop("guide_matches", None)
            st.session_state["answer_as_asked"] = offer["question"]
            st.session_state["pending_study_question"] = offer["question"]
            st.rerun()


def _render_assistant(
    text: dict,
    language: str,
    health: dict,
    documents: list[dict] | None,
    guide: dict | None,
) -> None:
    guide_ready = (
        health["ready"]
        and health.get("source_filtering", False)
        and guide is not None
    )
    st.markdown(
        f"""
        <div class="assistant-heading" dir="{'rtl' if language == 'ar' else 'ltr'}">
          <div class="assistant-sigil">?</div>
          <div>
            <div class="hero-eyebrow">{text['powered_by']}</div>
            <h1>{text['assistant_heading']}</h1>
            <p>{text['assistant_caption']}</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if not guide_ready:
        _render_diagnostic(text, health, documents, guide)

    st.markdown(
        _world_map_illustration(text, language, location="assistant"),
        unsafe_allow_html=True,
    )

    if not st.session_state.messages:
        st.markdown(
            f'<div class="welcome-message" dir="{"rtl" if language == "ar" else "ltr"}">'
            f'<span class="welcome-spark">?</span><p>{text["welcome"]}</p>'
            f"</div>",
            unsafe_allow_html=True,
        )
        if guide_ready:
            st.markdown(f"**{text['suggested_heading']}**")
            suggestion_columns = st.columns(3, gap="small")
            for index, (column, suggestion) in enumerate(
                zip(suggestion_columns, text["suggestions"])
            ):
                with column:
                    if st.button(
                        suggestion,
                        key=f"study_abroad_suggestion_{index}",
                        use_container_width=True,
                    ):
                        st.session_state["pending_study_question"] = suggestion
                        st.rerun()

    last_assistant = max(
        (index for index, item in enumerate(st.session_state.messages)
         if item.get("role") == "assistant"),
        default=-1,
    )
    for index, message in enumerate(st.session_state.messages):
        if message.get("role") not in {"user", "assistant"}:
            continue
        with st.chat_message(message["role"]):
            if index == last_assistant:
                st.caption(text["latest_answer"])
            st.markdown(message.get("content", ""))
            clarification = message.get("clarification")
            if message.get("role") == "user" and isinstance(clarification, dict):
                details = [str(clarification.get("country", ""))]
                if clarification.get("currency"):
                    details.append(str(clarification["currency"]))
                st.caption(" ? ".join(item for item in details if item))

    if not guide_ready:
        return

    offers_questions = health.get("guide_questions", False)
    if offers_questions:
        _render_guide_browser(text, language)
        # Cleared as soon as another question is typed.
        offer = st.empty()
        if st.session_state.get("guide_matches"):
            with offer.container():
                _render_guide_matches(st.session_state["guide_matches"])

    pending = st.session_state.get("pending_clarification")
    question = st.session_state.pop("pending_study_question", None)
    if pending is None and question is None:
        question = st.chat_input(text["chat_placeholder"], key="guide_chat_input")
    if pending is None and question and offers_questions:
        as_asked = st.session_state.pop("answer_as_asked", None) == question
        st.session_state.pop("guide_matches", None)
        offer.empty()
        # The guide's answers exist in both languages, whatever the page shows.
        question_language = _question_language(
            question, "en" if re.search(r"[A-Za-z]{2}", question) else language
        )
        matches, answer, countries = [], None, []
        if not as_asked:
            waiting = st.empty()
            with waiting.container():
                with st.chat_message("user"):
                    st.markdown(question)
                with st.chat_message("assistant"), st.spinner(
                    TEXT[question_language]["searching_guide"]
                ):
                    matches, answer, countries = _match_guide_questions(
                        question,
                        question_language,
                        _conversation_context_messages(st.session_state.messages, question),
                    )
            waiting.empty()
        if answer:
            st.session_state.messages.append({"role": "user", "content": question})
            st.session_state.messages.append({"role": "assistant", "content": answer})
        if matches or answer:
            st.session_state["guide_matches"] = {
                "question": question,
                "language": question_language,
                "matches": matches,
                "answered": bool(answer),
                "countries": countries,
            }
            st.rerun()
    if pending is None and question:
        student_profile = _student_profile_for_question(question)
        conversation_context = _conversation_context_messages(
            st.session_state.messages,
            question,
        )
        country = _country_in_question(question)
        clarification = {}
        if country is None:
            try:
                clarification = _clarify_question(
                    question,
                    conversation_context,
                    student_profile,
                )
            except (requests.RequestException, ValueError):
                st.error(text["service_unavailable"])
                return
        cost_question = _is_cost_question(question)
        explicit_categories = _cost_categories_in_question(question)
        all_costs = _asks_for_all_costs(question)
        needs_country = country is None and (
            clarification.get("needs_clarification") is True
            or (
                not conversation_context
                and _is_country_dependent_question(question)
            )
        )
        # A question that names its topic can be answered as it stands; only an
        # open-ended cost question needs its scope, level or currency narrowed.
        needs_topic_detail = (
            cost_question
            and not explicit_categories
            and not all_costs
            and not is_specific_question(question)
        )
        study_level = (
            _study_level_in_question(question)
            or _study_level_in_context(conversation_context)
            or student_profile.get("study_level")
        )
        if needs_country or needs_topic_detail:
            pending = {
                "question": question,
                "language": _question_language(question, language),
                "country": country,
                "needs_cost_categories": needs_topic_detail,
                "cost_categories": ["all"] if all_costs else explicit_categories,
                "needs_study_level": False,
                "study_level": study_level,
                "needs_currency": (
                    needs_topic_detail and not _has_explicit_currency(question)
                ),
                "currency_done": False,
            }
            st.session_state["pending_clarification"] = pending

    if pending is not None:
        pending = dict(pending)
        step = _next_clarification_step(pending)
        if step is None:
            question = _build_clarified_question(
                pending["question"],
                pending.get("country"),
                pending.get("currency"),
                pending["language"],
                pending.get("cost_categories"),
                pending.get("study_level"),
            )
            original_question = pending["question"]
            clarification_data = {
                "country": _country_name(pending["country"], pending["language"])
                if pending.get("country") else None,
                "cost_categories": pending.get("cost_categories", []),
                "study_level": pending.get("study_level"),
                "currency": pending.get("currency"),
            }
            st.session_state["pending_clarification"] = None
        else:
            form_text = TEXT[pending["language"]]
            st.info(_clarification_prompt(
                pending["question"], form_text, pending["language"], step
            ))
            st.caption(f"{step.replace('_', ' ').title()}")
            widget_key = f"clarification_{step}_{len(st.session_state.messages)}"
            submitted = False
            with st.form(f"study_abroad_clarification_{step}"):
                if step == "country":
                    country_labels = [form_text["country_prompt"]] + [
                        arabic if pending["language"] == "ar" else english
                        for english, arabic in COUNTRIES
                    ]
                    selected_value = st.selectbox(
                        form_text["country_label"], country_labels, key=widget_key
                    )
                elif step == "cost_categories":
                    selected_value = st.multiselect(
                        form_text["cost_category_label"],
                        form_text["cost_category_options"],
                        key=widget_key,
                    )
                elif step == "study_level":
                    selected_value = st.selectbox(
                        form_text["study_level_label"],
                        form_text["study_level_options"],
                        key=widget_key,
                    )
                else:
                    currency_options = [form_text["skip_currency"], *CURRENCIES]
                    selected_value = st.selectbox(
                        form_text["currency_label"], currency_options, key=widget_key
                    )
                    st.caption(form_text["currency_note"])
                submitted = st.form_submit_button(form_text["continue_button"])
            if submitted:
                if step == "country":
                    selected = next(
                        ((en, ar) for en, ar in COUNTRIES
                         if (ar if pending["language"] == "ar" else en) == selected_value),
                        None,
                    )
                    if selected is None:
                        st.error(form_text["clarification_required"])
                        return
                    pending["country"] = selected[0]
                elif step == "cost_categories":
                    if not selected_value:
                        st.error(form_text["cost_category_required"])
                        return
                    selected_categories = []
                    for category, label in zip(
                        ("tuition", "living", "visa_insurance", "financial_proof", "additional", "all"),
                        form_text["cost_category_options"],
                    ):
                        if label in selected_value:
                            selected_categories.append(category)
                    pending["cost_categories"] = (
                        ["all"] if "all" in selected_categories else selected_categories
                    )
                    pending["needs_cost_categories"] = False
                    pending["needs_study_level"] = (
                        not _study_level_in_question(pending["question"])
                        and ("tuition" in pending["cost_categories"] or "all" in pending["cost_categories"])
                    )
                elif step == "study_level":
                    level_labels = dict(zip(
                        form_text["study_level_options"][1:],
                        ("Bachelor's", "Master's", "Doctorate", "Not decided yet"),
                    ))
                    if selected_value not in level_labels:
                        st.error(form_text["study_level_required"])
                        return
                    pending["study_level"] = level_labels[selected_value]
                    pending["needs_study_level"] = False
                else:
                    pending["currency_done"] = True
                    if selected_value != form_text["skip_currency"]:
                        pending["currency"] = selected_value
                st.session_state["pending_clarification"] = pending
                if _next_clarification_step(pending) is not None:
                    st.rerun()
                    return
                question = _build_clarified_question(
                    pending["question"], pending.get("country"),
                    pending.get("currency"), pending["language"],
                    pending.get("cost_categories"), pending.get("study_level"),
                )
                original_question = pending["question"]
                clarification_data = {
                    "country": _country_name(pending["country"], pending["language"])
                    if pending.get("country") else None,
                    "cost_categories": pending.get("cost_categories", []),
                    "study_level": pending.get("study_level"),
                    "currency": pending.get("currency"),
                }
                st.session_state["pending_clarification"] = None
            else:
                return
    else:
        original_question = question
        clarification_data = None

    if question:
        _submit_question(
            question,
            original_question,
            clarification_data,
            guide,
            text,
        )
st.set_page_config(
    page_title="Study Abroad",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "language" not in st.session_state:
    st.session_state.language = "ar"
if "messages" not in st.session_state:
    st.session_state.messages = []
if "student_profile" not in st.session_state:
    st.session_state.student_profile = {}
if st.session_state.get("active_section") not in {"home", "assistant"}:
    st.session_state.active_section = "home"
# Translated labels make Streamlit treat the page selector as a new widget and
# reset it; assigning the value here keeps the student's page.
st.session_state.active_section = st.session_state.active_section
if "pending_clarification" not in st.session_state:
    st.session_state.pending_clarification = None
if "admin_authorized" not in st.session_state:
    st.session_state.admin_authorized = False
if "admin_records" not in st.session_state:
    st.session_state.admin_records = []

language = st.sidebar.selectbox(
    "Language / اللغة",
    options=["en", "ar"],
    format_func=lambda value: "English" if value == "en" else "العربية",
    key="language",
)
text = TEXT[language]
direction = "rtl" if language == "ar" else "ltr"
alignment = "right" if language == "ar" else "left"

st.markdown(
    f"""
    <style>
    :root {{
      --night: #071321;
      --night-raised: #0c1b2d;
      --night-card: rgba(15, 33, 53, .78);
      --line: rgba(193, 212, 232, .13);
      --gold: #d7b977;
      --gold-bright: #f0d99c;
      --blue: #70b7e9;
      --text: #edf2f8;
      --muted: #a6b5c7;
    }}
    .stApp {{
      color: var(--text);
      direction: {direction};
      background-color: var(--night);
      background-image:
        radial-gradient(1.2px 1.2px at 12% 18%, rgba(232,241,255,.52) 50%, transparent 100%),
        radial-gradient(1px 1px at 78% 12%, rgba(215,185,119,.58) 50%, transparent 100%),
        radial-gradient(1.2px 1.2px at 62% 44%, rgba(232,241,255,.35) 50%, transparent 100%),
        radial-gradient(1px 1px at 31% 68%, rgba(112,183,233,.5) 50%, transparent 100%),
        radial-gradient(1px 1px at 91% 76%, rgba(232,241,255,.35) 50%, transparent 100%),
        radial-gradient(ellipse at 82% 4%, rgba(28,78,122,.24), transparent 34rem),
        radial-gradient(ellipse at 4% 92%, rgba(67,83,115,.14), transparent 40rem),
        linear-gradient(145deg, #071321 0%, #091827 52%, #071321 100%);
      background-attachment: fixed;
      font-family: "Noto Sans Arabic", "Segoe UI", Tahoma, sans-serif;
      scroll-behavior: smooth;
    }}
    [data-testid="stHeader"] {{ background: rgba(7,19,33,.52); }}
    [data-testid="stToolbar"] {{ color: var(--muted); }}
    [data-testid="stMainBlockContainer"] {{
      max-width: 1390px;
      padding: 2rem clamp(1rem, 3vw, 3rem) 4rem;
      direction: {direction};
      text-align: {alignment};
    }}
    [data-testid="stSidebar"] {{
      background:
        radial-gradient(ellipse at 10% 0%, rgba(61,108,151,.15), transparent 55%),
        linear-gradient(180deg, #091827 0%, #0a1726 100%);
      border-inline-end: 1px solid var(--line);
    }}
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
    [data-testid="stSidebar"] label {{ color: #dbe5ef; }}
    [data-testid="stSidebar"] [data-testid="stAlert"] p {{
      color: #e9eef5 !important;
    }}
    .sidebar-brand {{
      padding: .7rem .2rem 1.35rem;
      margin-bottom: 1rem;
      border-bottom: 1px solid var(--line);
    }}
    .sidebar-brand strong {{
      display: block;
      color: var(--gold-bright);
      font-size: 1rem;
      letter-spacing: .13em;
    }}
    .sidebar-brand span {{
      display: block;
      margin-top: .5rem;
      color: var(--muted);
      font-size: .82rem;
      letter-spacing: .025em;
    }}
    [data-testid="stSidebar"] [role="radiogroup"] label {{
      border-radius: 10px;
      padding: .35rem .45rem;
    }}
    [data-testid="stSidebar"] [role="radiogroup"] label:hover {{
      background: rgba(255,255,255,.045);
    }}
    [data-testid="stSidebar"] div.stButton > button {{
      border: 1px solid var(--line);
      border-radius: 11px;
      background: rgba(255,255,255,.035);
      color: var(--text);
    }}
    [data-testid="stSidebar"] div.stButton > button:hover {{
      border-color: rgba(215,185,119,.55);
      color: var(--gold-bright);
      background: rgba(215,185,119,.07);
    }}
    .hero-copy {{ padding: clamp(1.2rem, 4vw, 3.2rem) 0 1rem; }}
    .hero-eyebrow {{
      display: flex;
      align-items: center;
      gap: .65rem;
      color: var(--gold);
      font-size: .72rem;
      font-weight: 650;
      letter-spacing: .17em;
      line-height: 1.7;
      text-transform: uppercase;
    }}
    .hero-eyebrow > span {{
      width: 25px;
      height: 1px;
      background: var(--gold);
      box-shadow: 0 0 12px rgba(215,185,119,.65);
    }}
    .hero-copy h1 {{
      max-width: 760px;
      margin: 1.05rem 0 1rem;
      color: #f4f6fb;
      font-family: Georgia, "Noto Serif Arabic", serif;
      font-size: clamp(2.5rem, 5.2vw, 4.65rem);
      font-weight: 500;
      letter-spacing: -.045em;
      line-height: 1.08;
    }}
    .hero-subtitle {{
      max-width: 580px;
      color: #bdc9d7;
      font-size: clamp(1rem, 1.4vw, 1.2rem);
      line-height: 1.85;
    }}
    .powered-note {{
      display: flex;
      align-items: center;
      gap: .7rem;
      margin: 1.65rem 0 1.35rem;
      color: #d7e0eb;
      font-size: .88rem;
    }}
    .powered-mark {{
      color: var(--gold-bright);
      font-size: 1.15rem;
      text-shadow: 0 0 16px rgba(215,185,119,.75);
    }}
    div.stButton > button {{
      min-height: 2.85rem;
      border: 1px solid rgba(215,185,119,.66);
      border-radius: 10px;
      color: #f5f2e9;
      background: rgba(215,185,119,.08);
      font-weight: 600;
      transition: background .2s ease, border-color .2s ease, transform .2s ease;
    }}
    div.stButton > button:hover {{
      border-color: var(--gold-bright);
      color: #fffaf0;
      background: rgba(215,185,119,.16);
      transform: translateY(-1px);
    }}
    div.stButton > button[kind="primary"] {{
      border: 1px solid #e6ca8b;
      color: #172033;
      background: linear-gradient(135deg, #ecd69e, #c9a95f);
      box-shadow: 0 8px 26px rgba(188,151,72,.19);
    }}
    div.stButton > button[kind="primary"]:hover {{
      border-color: #f4dfaa;
      color: #111b2b;
      background: linear-gradient(135deg, #f3dfa9, #d5b86e);
    }}
    .map-stage {{
      position: relative;
      min-height: 420px;
      margin: .4rem 0 1rem;
      overflow: hidden;
      border: 1px solid rgba(165,193,221,.12);
      border-radius: 26px;
      background:
        radial-gradient(ellipse at 52% 47%, rgba(36,86,129,.22), transparent 56%),
        linear-gradient(145deg, rgba(17,38,61,.64), rgba(7,19,33,.25));
      box-shadow: inset 0 1px rgba(255,255,255,.035), 0 20px 70px rgba(0,0,0,.12);
    }}
    .world-map {{
      position: absolute;
      inset: 12% 2% 5%;
      width: 96%;
      height: 82%;
      overflow: visible;
    }}
    .assistant-map-stage {{
      min-height: 250px;
      margin: .2rem 0 1.2rem;
      background:
        radial-gradient(ellipse at 54% 48%, rgba(36,86,129,.2), transparent 58%),
        linear-gradient(145deg, rgba(17,38,61,.5), rgba(7,19,33,.16));
    }}
    .assistant-map-stage .world-map {{ inset: 7% 2% 2%; height: 91%; }}
    .map-destination-key {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: .35rem .5rem;
      margin: -.55rem 0 1.1rem;
    }}
    .map-destination-key span {{
      padding: .2rem .55rem;
      border: 1px solid rgba(215,185,119,.18);
      border-radius: 999px;
      color: #dce5ee;
      background: rgba(15,33,53,.62);
      font-size: .72rem;
    }}
    .graticule ellipse, .graticule path {{
      fill: none;
      stroke: rgba(122,164,201,.13);
      stroke-width: 1;
    }}
    .land-mass path {{
      fill: url(#land);
      stroke: rgba(165,207,232,.44);
      stroke-width: 1.2;
      stroke-linejoin: round;
      filter: drop-shadow(0 0 8px rgba(77,148,193,.16));
    }}
    .routes path {{
      fill: none;
      stroke: rgba(225,195,126,.66);
      stroke-width: 1.15;
      stroke-dasharray: 4 7;
    }}
    .marker-pin {{
      fill: #e3c77f;
      stroke: rgba(8,22,36,.92);
      stroke-width: 1.4;
      filter: drop-shadow(0 1px 4px rgba(243,217,150,.65));
    }}
    .marker-core {{ fill: #11283d; }}
    .marker-leader {{ fill: none; stroke: rgba(233,213,166,.68); stroke-width: 1; }}
    .marker-label {{
      fill: #f0f3f8;
      font: 600 10px "Segoe UI", "Noto Sans Arabic", sans-serif;
      paint-order: stroke;
      stroke: rgba(7,19,33,.94);
      stroke-width: 3px;
      stroke-linejoin: round;
    }}
    .journey-plane {{ fill: #f5e4b5; filter: drop-shadow(0 0 5px rgba(240,217,156,.8)); }}
    .point-halo {{
      fill: #d8b972;
      opacity: .14;
      filter: url(#softGlow);
      transform-box: fill-box;
      transform-origin: center;
      animation: glowBreathe 5s ease-in-out infinite;
    }}
    @keyframes glowBreathe {{
      0%, 100% {{ opacity: .09; transform: scale(.88); }}
      50% {{ opacity: .2; transform: scale(1.08); }}
    }}
    .map-heading {{
      position: absolute;
      top: 1.45rem;
      left: 1.6rem;
      color: #c4cfdb;
      font-size: .76rem;
      letter-spacing: .09em;
      text-transform: uppercase;
    }}
    .map-heading span {{ color: var(--gold-bright); }}
    .map-caption {{
      position: absolute;
      right: 1.5rem;
      bottom: 1.35rem;
      color: #aebdcd;
      font-family: Georgia, serif;
      font-size: .95rem;
      font-style: italic;
      letter-spacing: .02em;
    }}
    .map-star {{
      position: absolute;
      color: rgba(240,217,156,.7);
      text-shadow: 0 0 12px rgba(215,185,119,.7);
    }}
    .star-a {{ top: 19%; right: 17%; }}
    .star-b {{ top: 34%; left: 12%; font-size: 1.8rem; }}
    .star-c {{ bottom: 21%; right: 12%; }}
    .map-orbit {{ position: absolute; border: 1px solid rgba(112,183,233,.07); border-radius: 50%; }}
    .orbit-one {{ width: 340px; height: 340px; top: 10%; left: 25%; }}
    .orbit-two {{ width: 470px; height: 470px; top: -4%; left: 15%; }}
    .feature-card {{
      height: 100%;
      min-height: 158px;
      padding: 1.15rem 1.2rem;
      border: 1px solid var(--line);
      border-radius: 15px;
      background: linear-gradient(145deg, rgba(17,37,59,.8), rgba(10,24,40,.56));
      transition: transform .22s ease, border-color .22s ease, box-shadow .22s ease;
    }}
    .feature-card:hover {{
      transform: translateY(-3px);
      border-color: rgba(215,185,119,.32);
      box-shadow: 0 14px 34px rgba(0,0,0,.16);
    }}
    .destination-list {{
      display: flex;
      flex-wrap: wrap;
      gap: .55rem;
      margin: .7rem 0 1.5rem;
    }}
    .destination-pill {{
      padding: .48rem .8rem;
      border: 1px solid rgba(215,185,119,.25);
      border-radius: 999px;
      color: #e8dfc8;
      background: rgba(215,185,119,.055);
      animation: rise-in .45s ease both;
    }}
    .hero-copy, .map-stage, .feature-card, .assistant-heading {{
      animation: rise-in .5s ease both;
    }}
    [data-testid="stChatMessage"] {{ animation: rise-in .24s ease both; }}
    @keyframes rise-in {{
      from {{ opacity: 0; transform: translateY(8px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
    .feature-number {{ color: var(--gold); font-size: .7rem; letter-spacing: .14em; }}
    .feature-card h3 {{ margin: .65rem 0 .45rem; color: #e7edf5; font-size: 1rem; }}
    .feature-card p {{ margin: 0; color: var(--muted); font-size: .88rem; line-height: 1.75; }}
    .guide-card-eyebrow {{
      margin: .1rem 0 .8rem;
      color: var(--gold-bright);
      font-size: .76rem;
      font-weight: 650;
      letter-spacing: .045em;
    }}
    [data-testid="stVerticalBlockBorderWrapper"] {{
      border-color: var(--line);
      border-radius: 17px;
      background: linear-gradient(145deg, rgba(16,35,57,.8), rgba(10,24,40,.64));
      box-shadow: 0 16px 38px rgba(0,0,0,.1);
    }}
    [data-testid="stMetric"] {{
      padding: .7rem .9rem;
      border: 1px solid rgba(193,212,232,.09);
      border-radius: 12px;
      background: rgba(255,255,255,.025);
    }}
    [data-testid="stMetricLabel"] {{ color: var(--muted); }}
    [data-testid="stMetricValue"] {{ color: var(--gold-bright); }}
    .assistant-heading {{
      display: flex;
      align-items: center;
      gap: 1.1rem;
      margin: .4rem 0 1.2rem;
    }}
    .assistant-sigil {{
      display: grid;
      width: 54px;
      height: 54px;
      flex: 0 0 auto;
      place-items: center;
      border: 1px solid rgba(215,185,119,.4);
      border-radius: 17px;
      color: var(--gold-bright);
      background: radial-gradient(circle, rgba(215,185,119,.18), rgba(215,185,119,.035));
      box-shadow: 0 0 30px rgba(215,185,119,.08);
      font-size: 1.35rem;
    }}
    .assistant-heading h1, .library-intro h1 {{
      margin: .35rem 0;
      color: #f0f3f8;
      font-family: Georgia, "Noto Serif Arabic", serif;
      font-size: clamp(1.8rem, 3vw, 2.7rem);
      font-weight: 500;
      letter-spacing: -.025em;
    }}
    .assistant-heading p, .library-intro p {{
      margin: .35rem 0 0;
      color: var(--muted);
      line-height: 1.8;
    }}
    .source-ribbon {{
      display: inline-flex;
      align-items: center;
      gap: .35rem;
      margin: .5rem 0 1.1rem;
      padding: .42rem .75rem;
      border: 1px solid rgba(215,185,119,.25);
      border-radius: 999px;
      color: #e7d6a9;
      background: rgba(215,185,119,.055);
      font-size: .78rem;
    }}
    .welcome-message {{
      display: flex;
      gap: .85rem;
      align-items: flex-start;
      margin: 1rem 0 .85rem;
      padding: 1.1rem 1.2rem;
      border: 1px solid rgba(112,183,233,.16);
      border-radius: 15px;
      color: #e4ebf3;
      background: linear-gradient(115deg, rgba(23,49,74,.68), rgba(13,29,47,.74));
      line-height: 1.85;
    }}
    .welcome-message p {{ margin: 0; }}
    .welcome-spark {{ color: var(--gold-bright); }}
    [data-testid="stChatMessage"] {{
      margin: .7rem 0;
      border: 1px solid rgba(193,212,232,.1);
      border-radius: 16px;
      background: rgba(14,31,50,.72);
    }}
    [data-testid="stChatMessageContent"] {{ color: #e9eff6; line-height: 1.8; }}
    [data-testid="stChatInput"] {{
      border-color: rgba(215,185,119,.35);
      border-radius: 14px;
      background: rgba(9,24,40,.94);
    }}
    [data-testid="stChatInput"] textarea {{ color: #eef3f8; }}
    [data-testid="stExpander"] {{
      border: 1px solid rgba(215,185,119,.18);
      border-radius: 13px;
      background: rgba(11,26,43,.56);
    }}
    .library-intro {{ margin-bottom: 1.5rem; }}
    [data-testid="stAlert"] {{ border-radius: 12px; }}
    [data-testid="stSpinner"] > div {{ color: var(--gold-bright); }}
    .stCaption {{ color: var(--muted); }}
    @media (max-width: 820px) {{
      [data-testid="stMainBlockContainer"] {{ padding: 1.2rem 1rem 3rem; }}
      .hero-copy {{ padding-top: .5rem; }}
      .map-stage {{ min-height: 320px; }}
      .world-map {{ inset: 10% 1% 8%; width: 98%; height: 78%; }}
      .orbit-two {{ left: 0; }}
      .assistant-heading {{ align-items: flex-start; }}
    }}
    @media (max-width: 560px) {{
      .hero-copy h1 {{ font-size: clamp(2.15rem, 11vw, 3.2rem); }}
      .map-stage {{ min-height: 260px; border-radius: 18px; }}
      .assistant-map-stage {{ min-height: 205px; }}
      .assistant-map-stage .journey-plane {{ display: none; }}
      .feature-card {{ min-height: 0; }}
      .assistant-sigil {{ width: 44px; height: 44px; border-radius: 14px; }}
      .welcome-message {{ padding: .9rem; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .journey-plane {{ display: none; }}
      *, *::before, *::after {{
        animation-duration: .01ms !important;
        animation-iteration-count: 1 !important;
        scroll-behavior: auto !important;
        transition-duration: .01ms !important;
      }}
    }}
    </style>
    """,
    unsafe_allow_html=True,
)

st.sidebar.markdown(
    f"""
    <div class="sidebar-brand">
      <strong>✦ &nbsp; STUDY ABROAD</strong>
      <span>{text['brand_tagline']}</span>
    </div>
    """,
    unsafe_allow_html=True,
)

health = _get_health(API_URL)
documents = _get_documents(API_URL) if health["ready"] else None
guide = _find_guide(documents)

if not health["online"]:
    st.sidebar.error(text["api_offline"])
elif not health["ready"]:
    st.sidebar.warning(text["api_uninitialized"])
elif not health.get("source_filtering", False):
    st.sidebar.warning(text["api_source_filter_unsupported"])
elif documents is None:
    st.sidebar.warning(text["guide_unavailable"])
elif guide is None:
    st.sidebar.error(text["guide_missing"])
else:
    st.sidebar.success(text["guide_verified"])

st.sidebar.markdown(f"**{text['navigation']}**")
section = st.sidebar.radio(
    text["navigation"],
    options=["home", "assistant"],
    format_func=lambda value: {
        "home": text["home"],
        "assistant": text["assistant"],
    }[value],
    key="active_section",
    label_visibility="collapsed",
)

if st.sidebar.button(text["clear_chat"], use_container_width=True):
    st.session_state.messages = []
    st.session_state.student_profile = {}
    st.session_state.pop("pending_guide_question", None)
    st.session_state.pending_clarification = None
    st.session_state.pop("pending_study_question", None)
    st.session_state.pop("guide_matches", None)
    st.session_state.pop("answer_as_asked", None)
    st.rerun()

_render_admin_diagnostics(text)

if section == "home":
    _render_home(text, language)
else:
    _render_assistant(text, language, health, documents, guide)
_render_admin_records(text)
