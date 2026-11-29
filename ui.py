import json
import os

import requests
import streamlit as st


API_URL = (
    os.getenv("RAG_API_URL", "http://127.0.0.1:8000").strip().rstrip("/")
    or "http://127.0.0.1:8000"
)
GUIDE_FILENAME = "guide.pdf"

TEXT = {
    "en": {
        "brand": "STUDY ABROAD",
        "brand_tagline": "Your Gateway to the World",
        "navigation": "Explore",
        "home": "Home",
        "assistant": "Ask your guide",
        "library": "The Guide",
        "language": "Language / اللغة",
        "api_ready": "RAG service connected",
        "api_offline": "RAG service unavailable",
        "api_uninitialized": "RAG service is not ready",
        "api_source_filter_unsupported": (
            "Restart the API to enable Guide-only retrieval. Questions are "
            "disabled until source filtering is confirmed."
        ),
        "guide_verified": "Guide verified",
        "guide_unavailable": "Guide status unavailable",
        "guide_missing": (
            "The Study Abroad Guide could not be uniquely verified in the "
            "indexed knowledge base."
        ),
        "guide_missing_detail": (
            "The assistant is paused rather than using another indexed source. "
            "No document was uploaded, substituted, or selected ambiguously."
        ),
        "documents_unavailable": (
            "The indexed document list could not be checked. Try again when "
            "the RAG service is available."
        ),
        "api_unavailable": (
            "I can't reach the RAG service right now. Check the FastAPI "
            "server and its Ollama and Qdrant connections."
        ),
        "api_uninitialized": (
            "The API is online, but the RAG application has not finished "
            "initializing."
        ),
        "service_unavailable": (
            "The RAG/Ollama service is unavailable. Check that Ollama is "
            "running and try again."
        ),
        "request_failed": "The request could not be completed. Please try again.",
        "generation_timeout": (
            "The Guide search completed, but Qwen did not finish generating "
            "an answer before the timeout. Please try again shortly."
        ),
        "stage_request_received": "Connecting to the Guide assistant...",
        "stage_bm25_retrieval": "Searching Guide text with keyword retrieval...",
        "stage_embedding": "Creating a query embedding...",
        "stage_dense_retrieval": "Searching Guide passages by meaning...",
        "stage_country_retrieval": "Checking relevant country-table rows...",
        "stage_hybrid_fusion": "Combining and ranking Guide passages...",
        "stage_context_construction": "Selecting evidence for the answer...",
        "stage_prompt_construction": "Preparing the grounded prompt...",
        "stage_generation": "Generating an answer with the configured Qwen model...",
        "stage_answer_ready": "Answer ready",
        "stage_failed": "The request could not be completed",
        "invalid_response": "The RAG service returned an invalid response.",
        "hero_eyebrow": "A MORE INFORMED WAY TO GO FURTHER",
        "hero_title": "Your Journey to a World of Opportunities Starts Here.",
        "hero_subtitle": (
            "Explore your study abroad journey with your intelligent guide."
        ),
        "ask_cta": "Ask Your Guide",
        "powered_by": "Powered by the Study Abroad Guide",
        "grounded_note": (
            "Answers in this experience are grounded in the indexed Guide PDF."
        ),
        "map_label": "A world of possibilities",
        "map_caption": "Curiosity has no borders.",
        "home_card_grounded_title": "Grounded in your Guide",
        "home_card_grounded_body": (
            "Explore information from the indexed Study Abroad Guide, with "
            "source references when available."
        ),
        "home_card_bilingual_title": "Made for both languages",
        "home_card_bilingual_body": (
            "Ask in Arabic or English. The interface follows your selected "
            "reading direction."
        ),
        "home_card_source_title": "Know where it came from",
        "home_card_source_body": (
            "Open source details to review the Guide page and retrieved "
            "passage behind an answer."
        ),
        "home_guide_heading": "Your knowledge source",
        "assistant_heading": "Your Study Abroad Guide",
        "assistant_caption": (
            "A thoughtful companion for exploring the indexed Guide—not a "
            "substitute for its evidence."
        ),
        "welcome": (
            "Welcome! I'm here to help you explore the information in the "
            "Study Abroad Guide. What would you like to know?"
        ),
        "chat_placeholder": "Ask a question about the Study Abroad Guide...",
        "thinking": "Searching the Study Abroad Guide...",
        "suggested_heading": "A few places to begin",
        "suggestions": [
            "Year-one costs?",
            "Tuition & living?",
            "Visa funds?",
        ],
        "sources": "Guide sources",
        "page": "Page",
        "excerpt": "Retrieved passage",
        "no_answer": (
            "I couldn't find evidence for that in the indexed Study Abroad "
            "Guide. Try asking about a topic covered in the Guide."
        ),
        "clear_chat": "Start a new conversation",
        "library_heading": "The Study Abroad Guide",
        "library_caption": (
            "The existing indexed Guide is the sole source used by this "
            "assistant. Other indexed records are left untouched and are "
            "not searched here."
        ),
        "indexed": "Indexed and available",
        "not_verified": "Not verified",
        "indexed_chunks": "Indexed chunks",
        "pages": "PDF pages",
        "source_path": "Document path",
        "document_metadata": "Available index metadata",
        "diagnostic_heading": "Knowledge source check",
        "assistant_prompt": "Open the assistant to ask about the Guide.",
    },
    "ar": {
        "brand": "STUDY ABROAD",
        "brand_tagline": "بوابتك إلى العالم",
        "navigation": "اكتشف",
        "home": "الرئيسية",
        "assistant": "اسأل دليلك",
        "library": "الدليل",
        "language": "Language / اللغة",
        "api_ready": "خدمة RAG متصلة",
        "api_offline": "خدمة RAG غير متاحة",
        "api_uninitialized": "خدمة RAG غير جاهزة",
        "guide_verified": "تم التحقق من الدليل",
        "guide_unavailable": "حالة الدليل غير متاحة",
        "guide_missing": (
            "تعذر التحقق بشكل فريد من دليل الدراسة بالخارج في قاعدة "
            "المعرفة المفهرسة."
        ),
        "guide_missing_detail": (
            "تم إيقاف المساعد بدلًا من استخدام مصدر مفهرس آخر. "
            "لم يتم رفع ملف أو استبداله أو اختيار مصدر ملتبس."
        ),
        "documents_unavailable": (
            "تعذر التحقق من قائمة المستندات المفهرسة. حاول مجددًا عند "
            "توفر خدمة RAG."
        ),
        "api_unavailable": (
            "يتعذر الاتصال بخدمة RAG حاليًا. تحقق من تشغيل FastAPI "
            "واتصاله بخدمتي Ollama وQdrant."
        ),
        "api_uninitialized": (
            "واجهة API متصلة، لكن تطبيق RAG لم يكتمل تهيئته بعد."
        ),
        "api_source_filter_unsupported": (
            "أعد تشغيل API لتفعيل البحث في الدليل فقط. تم إيقاف الأسئلة "
            "حتى يتم التأكد من دعم تصفية المصدر."
        ),
        "service_unavailable": (
            "خدمة RAG أو Ollama غير متاحة. تحقق من تشغيل Ollama ثم حاول مجددًا."
        ),
        "request_failed": "تعذر إكمال الطلب. حاول مرة أخرى.",
        "generation_timeout": (
            "اكتمل البحث في الدليل، لكن نموذج Qwen لم يُكمل الإجابة قبل "
            "انتهاء المهلة. حاول مجددًا بعد قليل."
        ),
        "stage_request_received": "جارٍ الاتصال بمساعد الدليل...",
        "stage_bm25_retrieval": "جارٍ البحث عن الكلمات المطابقة في الدليل...",
        "stage_embedding": "جارٍ إنشاء تمثيل السؤال للبحث...",
        "stage_dense_retrieval": "جارٍ البحث الدلالي في مقاطع الدليل...",
        "stage_country_retrieval": "جارٍ التحقق من صفوف جداول الدول...",
        "stage_hybrid_fusion": "جارٍ دمج مقاطع الدليل وترتيبها...",
        "stage_context_construction": "جارٍ اختيار الأدلة المناسبة للإجابة...",
        "stage_prompt_construction": "جارٍ إعداد الطلب المستند إلى الدليل...",
        "stage_generation": "جارٍ إنشاء الإجابة بنموذج Qwen المحدد...",
        "stage_answer_ready": "اكتملت الإجابة",
        "stage_failed": "تعذر إكمال الطلب",
        "invalid_response": "أعادت خدمة RAG استجابة غير صالحة.",
        "hero_eyebrow": "طريق أكثر معرفة نحو آفاق أوسع",
        "hero_title": "رحلتك نحو عالم من الفرص تبدأ من هنا.",
        "hero_subtitle": "اكتشف رحلتك الدراسية بالخارج مع دليلك الذكي.",
        "ask_cta": "اسأل دليلك",
        "powered_by": "مدعوم بدليل الدراسة بالخارج",
        "grounded_note": "إجابات هذا المساعد مستندة إلى الدليل المفهرس.",
        "map_label": "عالم من الإمكانات",
        "map_caption": "الفضول لا تحدّه الحدود.",
        "home_card_grounded_title": "إجابات من الدليل",
        "home_card_grounded_body": (
            "استكشف المعلومات الواردة في دليل الدراسة بالخارج المفهرس، "
            "مع إظهار المراجع المتاحة."
        ),
        "home_card_bilingual_title": "العربية والإنجليزية",
        "home_card_bilingual_body": (
            "اسأل بالعربية أو الإنجليزية، وتتغير محاذاة الواجهة مع "
            "لغة القراءة."
        ),
        "home_card_source_title": "مصدر واضح لكل إجابة",
        "home_card_source_body": (
            "افتح تفاصيل المصدر لمراجعة صفحة الدليل والمقتطف المسترجع."
        ),
        "home_guide_heading": "مصدر المعرفة",
        "assistant_heading": "دليلك للدراسة بالخارج",
        "assistant_caption": (
            "رفيق لاستكشاف الدليل المفهرس، مع إجابات مرتبطة بمحتواه."
        ),
        "welcome": (
            "مرحبًا! أنا هنا لمساعدتك على استكشاف المعلومات في دليل "
            "الدراسة بالخارج. ما الذي تود معرفته؟"
        ),
        "chat_placeholder": "اسأل عن المعلومات الواردة في دليل الدراسة بالخارج...",
        "thinking": "أبحث في دليل الدراسة بالخارج...",
        "suggested_heading": "أسئلة يمكنك البدء بها",
        "suggestions": [
            "تكلفة السنة الأولى؟",
            "الرسوم والمعيشة؟",
            "إثبات التأشيرة المالي؟",
        ],
        "sources": "مصادر من الدليل",
        "page": "صفحة",
        "excerpt": "مقتطف مسترجع",
        "no_answer": (
            "لم أجد في دليل الدراسة بالخارج المفهرس ما يدعم هذه الإجابة. "
            "جرّب السؤال عن موضوع يتناوله الدليل."
        ),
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
        try:
            detail = response.json().get("detail")
        except (AttributeError, ValueError):
            detail = None
        return detail if isinstance(detail, str) else text["service_unavailable"]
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


def _render_guide_card(guide: dict | None, text: dict) -> None:
    if guide is None:
        return

    source = guide.get("source")
    filename = _document_filename(source) or text["library_heading"]
    chunks = guide.get("chunks")
    pages = guide.get("pages")
    page_count = len(pages) if isinstance(pages, list) else None

    with st.container(border=True):
        st.markdown(
            f'<div class="guide-card-eyebrow">✦ &nbsp; {text["indexed"]}</div>',
            unsafe_allow_html=True,
        )
        st.subheader(filename)
        st.caption(text["grounded_note"])

        values = []
        if isinstance(chunks, int) and not isinstance(chunks, bool):
            values.append((text["indexed_chunks"], chunks))
        if page_count is not None:
            values.append((text["pages"], page_count))

        if values:
            columns = st.columns(len(values))
            for column, (label, value) in zip(columns, values):
                column.metric(label, value)

        document_path = guide.get("document_path")
        if isinstance(document_path, str) and document_path.strip():
            st.caption(f"{text['source_path']}: {document_path}")


def _render_sources(sources: list, retrieved_chunks: list, text: dict) -> None:
    if not isinstance(sources, list) or not sources:
        return

    chunks = retrieved_chunks if isinstance(retrieved_chunks, list) else []
    with st.expander(f"{text['sources']} ({len(sources)})"):
        for source in sources:
            if not isinstance(source, dict):
                continue

            filename = source.get("source")
            page = source.get("page")
            label = (
                _document_filename(filename)
                if isinstance(filename, str)
                else text["library_heading"]
            )
            if page is not None:
                label += f" · {text['page']} {page}"
            st.markdown(f"**{label}**")

            seen_excerpts = set()
            for chunk in chunks:
                if not isinstance(chunk, dict):
                    continue
                metadata = chunk.get("metadata")
                if not isinstance(metadata, dict):
                    continue
                if filename is not None and metadata.get("source") != filename:
                    continue
                if page is not None and metadata.get("page") != page:
                    continue
                excerpt = chunk.get("text")
                if not isinstance(excerpt, str) or not excerpt.strip():
                    continue
                if excerpt in seen_excerpts:
                    continue
                seen_excerpts.add(excerpt)
                st.caption(text["excerpt"])
                st.text(excerpt)


def _world_map_illustration(text: dict) -> str:
    return f"""
    <div class="map-stage" dir="ltr" role="img"
         aria-label="{text['map_label']}">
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
          <path d="M158 145 Q350 40 548 147"/>
          <path d="M244 257 Q355 111 468 153"/>
          <path d="M360 210 Q423 88 551 258"/>
        </g>
        <g class="map-points">
          <circle class="point-halo" cx="158" cy="145" r="18"/>
          <circle cx="158" cy="145" r="3.5"/>
          <circle class="point-halo" cx="360" cy="210" r="23"/>
          <circle cx="360" cy="210" r="4.5"/>
          <circle class="point-halo" cx="548" cy="147" r="18"/>
          <circle cx="548" cy="147" r="3.5"/>
          <circle cx="244" cy="257" r="3"/>
          <circle cx="551" cy="258" r="3"/>
        </g>
      </svg>
      <div class="map-caption">{text['map_caption']}</div>
      <span class="map-star star-a">✦</span>
      <span class="map-star star-b">·</span>
      <span class="map-star star-c">✧</span>
    </div>
    """


def _set_active_section(section: str) -> None:
    st.session_state["active_section"] = section


def _render_home(
    text: dict,
    language: str,
    health: dict,
    documents: list[dict] | None,
    guide: dict | None,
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
            key="hero_ask_guide",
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

    st.markdown(f"### {text['home_guide_heading']}")
    if guide is None:
        _render_diagnostic(text, health, documents, guide)
    else:
        _render_guide_card(guide, text)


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
          <div class="assistant-sigil">✦</div>
          <div>
            <div class="hero-eyebrow">{text['powered_by']}</div>
            <h1>{text['assistant_heading']}</h1>
            <p>{text['assistant_caption']}</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if guide_ready:
        st.markdown(
            f'<div class="source-ribbon">✦ &nbsp; '
            f'{_document_filename(guide.get("source"))}</div>',
            unsafe_allow_html=True,
        )
    else:
        _render_diagnostic(text, health, documents, guide)

    if not st.session_state.messages:
        st.markdown(
            f'<div class="welcome-message" dir="{"rtl" if language == "ar" else "ltr"}">'
            f'<span class="welcome-spark">✦</span><p>{text["welcome"]}</p>'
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
                        key=f"guide_suggestion_{index}",
                        use_container_width=True,
                    ):
                        st.session_state["pending_guide_question"] = suggestion
                        st.rerun()

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            _render_sources(
                message.get("sources", []),
                message.get("retrieved_chunks", []),
                text,
            )

    pending_question = st.session_state.get("pending_guide_question")
    if pending_question is not None:
        del st.session_state["pending_guide_question"]
        question = pending_question
    else:
        question = st.chat_input(
            text["chat_placeholder"],
            disabled=not guide_ready,
            key="guide_chat_input",
        )

    if not question or not guide_ready:
        return

    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    answer = text["request_failed"]
    sources = []
    retrieved_chunks = []
    with st.chat_message("assistant"):
        with st.status(
            text["stage_request_received"],
            expanded=True,
        ) as request_status:
            try:
                response = requests.post(
                    f"{API_URL}/ask/stream",
                    json={
                        "question": question,
                        "source": guide["source"],
                    },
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
                            request_status.update(
                                label=text.get(
                                    f"stage_{stage}",
                                    text["thinking"],
                                ),
                                state="running",
                            )
                    elif event.get("type") == "result":
                        result = event.get("data")
                    elif event.get("type") == "error":
                        stream_error = event

                if stream_error is not None:
                    status_code = stream_error.get("status_code")
                    if status_code == 504:
                        answer = text["generation_timeout"]
                    elif status_code == 503:
                        detail = stream_error.get("detail")
                        answer = (
                            detail
                            if isinstance(detail, str)
                            else text["service_unavailable"]
                        )
                    else:
                        detail = stream_error.get("detail")
                        answer = (
                            detail
                            if isinstance(detail, str)
                            else text["request_failed"]
                        )
                    request_status.update(
                        label=text["stage_failed"],
                        state="error",
                    )
                    st.error(answer)
                    result = None

                if (
                    result is not None
                    and (
                        not isinstance(result, dict)
                        or not isinstance(result.get("answer"), str)
                    )
                ):
                    raise ValueError("Invalid answer response")

                if stream_error is None and result is None:
                    raise ValueError("Missing answer result")

                if result is not None:
                    sources = result.get("sources", [])
                    retrieved_chunks = result.get("retrieved_chunks", [])
                    if not isinstance(sources, list):
                        sources = []
                    if not isinstance(retrieved_chunks, list):
                        retrieved_chunks = []

                    request_status.update(
                        label=text["stage_answer_ready"],
                        state="complete",
                    )
                    if not sources and not retrieved_chunks:
                        answer = text["no_answer"]
                        st.info(answer)
                    else:
                        answer = result["answer"] or text["request_failed"]
                        st.markdown(answer)
                        _render_sources(sources, retrieved_chunks, text)
            except requests.HTTPError as error:
                answer = _api_error_message(error, text)
                request_status.update(label=text["stage_failed"], state="error")
                st.error(answer)
            except requests.Timeout as error:
                answer = _api_error_message(error, text)
                request_status.update(label=text["stage_failed"], state="error")
                st.error(answer)
            except requests.RequestException as error:
                answer = _api_error_message(error, text)
                request_status.update(label=text["stage_failed"], state="error")
                st.error(answer)
            except (ValueError, TypeError):
                answer = text["invalid_response"]
                request_status.update(label=text["stage_failed"], state="error")
                st.error(answer)

    st.session_state.messages.append({
        "role": "assistant",
        "content": answer,
        "sources": sources,
        "retrieved_chunks": retrieved_chunks,
    })


def _render_library(
    text: dict,
    language: str,
    health: dict,
    documents: list[dict] | None,
    guide: dict | None,
) -> None:
    st.markdown(
        f"""
        <div class="library-intro" dir="{'rtl' if language == 'ar' else 'ltr'}">
          <div class="hero-eyebrow">{text['diagnostic_heading']}</div>
          <h1>{text['library_heading']}</h1>
          <p>{text['library_caption']}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if guide is None:
        _render_diagnostic(text, health, documents, guide)
        return

    _render_guide_card(guide, text)
    st.caption(text["assistant_prompt"])
    st.button(
        text["ask_cta"],
        type="primary",
        key="library_ask_guide",
        on_click=_set_active_section,
        args=("assistant",),
    )


st.set_page_config(
    page_title="STUDY ABROAD · Your Gateway to the World",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "language" not in st.session_state:
    st.session_state.language = "ar"
if "messages" not in st.session_state:
    st.session_state.messages = []
if st.session_state.get("active_section") not in {
    "home",
    "assistant",
    "library",
}:
    st.session_state.active_section = "home"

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
    .map-points circle:not(.point-halo) {{
      fill: #f3d996;
      filter: drop-shadow(0 0 7px rgba(243,217,150,.9));
    }}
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
      .feature-card {{ min-height: 0; }}
      .assistant-sigil {{ width: 44px; height: 44px; border-radius: 14px; }}
      .welcome-message {{ padding: .9rem; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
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
    chunks = guide.get("chunks")
    if isinstance(chunks, int) and not isinstance(chunks, bool):
        st.sidebar.caption(f"{text['indexed_chunks']}: {chunks}")

st.sidebar.markdown(f"**{text['navigation']}**")
section = st.sidebar.radio(
    text["navigation"],
    options=["home", "assistant", "library"],
    format_func=lambda value: {
        "home": text["home"],
        "assistant": text["assistant"],
        "library": text["library"],
    }[value],
    key="active_section",
    label_visibility="collapsed",
)

if st.sidebar.button(text["clear_chat"], use_container_width=True):
    st.session_state.messages = []
    st.session_state.pop("pending_guide_question", None)
    st.rerun()

if section == "home":
    _render_home(text, language, health, documents, guide)
elif section == "assistant":
    _render_assistant(text, language, health, documents, guide)
else:
    _render_library(text, language, health, documents, guide)
