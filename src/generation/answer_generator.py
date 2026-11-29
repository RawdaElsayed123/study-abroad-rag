
import logging
import re
import time
import unicodedata
from collections.abc import Callable


logger = logging.getLogger(__name__)


class AnswerGenerator:

    COUNTRY_ALIASES = {
        "ألمانيا": ["ألمانيا", "المانيا", "الألمانية", "الالمانية", "ألماني", "الماني", "germany", "german"],
        "إسبانيا": ["إسبانيا", "اسبانيا", "الإسبانية", "الاسبانية", "إسباني", "اسباني", "spain", "spanish"],
        "إيطاليا": ["إيطاليا", "ايطاليا", "الإيطالية", "الايطالية", "إيطالي", "ايطالي", "italy", "italian"],
        "المجر": ["المجر", "هنغاريا", "مجري", "مجرية", "hungary", "hungarian"],
        "بولندا": ["بولندا", "البولندية", "بولندي", "poland", "polish"],
        "تركيا": ["تركيا", "التركية", "تركي", "turkey", "turkish"],
        "جورجيا": ["جورجيا", "الجورجية", "جورجي", "georgia", "georgian"],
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

    MONTHLY_TERMS = [
        "المعيشة شهريا", "المعيشة شهرياً",
        "المعيشة الشهرية", "تكلفة المعيشة",
        "المصاريف الشهرية", "تكاليف المعيشة",
        "living cost", "monthly cost", "per month",
        "monthly living", "living expenses",
    ]

    CASUAL_MONTHLY_TERMS = [
        "محتاج كام كل شهر", "أحتاج كام كل شهر",
        "محتاج كام شهريا", "اصرف كام شهريا",
        "أصرف كام شهريا", "كام هصرف في الشهر",
        "تكفيني كام شهريا", "المصاريف في الشهر",
        "كل شهر عشان اعيش", "شهريا عشان اعيش",
        "كل شهر", "شهريا", "شهرياً", "في الشهر",
    ]

    TOTAL_BUDGET_TERMS = [
        "الميزانية الكلية", "التكلفة الكلية",
        "التكلفة الإجمالية", "اجمالي التكلفة",
        "إجمالي التكلفة", "الميزانية السنوية",
        "الميزانية المتوقعة",
        "الميزانية السنوية المتوقعة",
        "total budget", "total cost", "first year cost",
    ]

    STUDY_COST_QUERY_TERMS = [
        "cost of studying", "costs of studying", "cost to study",
        "how much does studying", "how much to study",
        "study cost", "study costs", "cost of education",
        "تكلفة الدراسة", "تكاليف الدراسة", "مصاريف الدراسة",
        "كم تكلفة الدراسة", "كم تكلف الدراسة",
        "تكلف كام", "يكلف كام", "بتكلف كام", "هتكلف كام",
        "هيكلف كام", "هتكلفني كام", "هيكلفني كام",
        "هصرف كام على الدراسة", "الدراسة بكام", "بكام الدراسة",
        "التكلفة كام", "المصاريف كام", "مصاريف الجامعات كام",
    ]

    STUDY_COST_CONTEXT_TERMS = [
        "tuition", "university fee", "university fees",
        "public university", "public universities",
        "private university", "private universities",
        "semester contribution", "semester fee", "per semester",
        "annual tuition", "living cost", "living costs",
        "living expense", "living expenses", "cost of living",
        "student visa fee", "visa fee", "visa fees",
        "application fee", "rent", "accommodation", "housing cost",
        "housing costs",
        "الرسوم الدراسية", "الرسوم الجامعية", "الرسوم الحكومية",
        "الرسوم الخاصة", "المساهمة الفصلية", "رسوم الفصل",
        "حكومي:", "خاص:", "حكومي سنويا", "خاص سنويا",
        "مصاريف الحكومي", "مصاريف دراسة", "بدون مصاريف",
        "مساهمة فصلية", "الاستثناءات:", "االستثناءات:",
        "كل فصل", "في الفصل", "للفصل", "/ فصل", "/فصل",
        "معيشة", "المعيشة", "تكلفة المعيشة", "مصاريف المعيشة",
        "مصاريف الطالب الشهرية",
        "رسوم التأشيرة", "رسوم الفيزا", "التأشيرة:",
        "السكن الجامعي", "غرفة في شقة مشتركة",
        "تكلفة السكن", "تكاليف السكن", "الإيجار",
    ]

    STUDY_COST_CATEGORY_TERMS = (
        (
            ("public university", "public universities", "حكومي", "حكومية"),
            ("public universit", "state universit", "government universit", "حكومي", "حكومية"),
        ),
        (
            ("private university", "private universities", "خاص:", "خاص سنويا", "جامعة خاصة"),
            ("private universit", "خاص", "جامعة خاصة"),
        ),
        (
            ("living cost", "living expense", "cost of living", "المعيشة", "مصاريف المعيشة", "معيشة شهريا", "مصاريف الطالب الشهرية"),
            ("living cost", "living expense", "cost of living", "المعيشة", "مصاريف المعيشة", "معيشة"),
        ),
        (
            ("visa fee", "student visa fee", "رسوم التأشيرة", "التأشيرة:"),
            ("visa fee", "visa fees", "رسوم التأشيرة", "التأشيرة"),
        ),
        (
            ("exception", "baden", "bavari", "tum", "الاستثناء", "االستثناء", "بادن", "بافاريا", "جامعة ميونخ التقنية", "بعض الولايات", "بعض الواليات"),
            ("exception", "baden", "bavari", "tum", "الاستثناء", "بادن", "بافاريا", "جامعة ميونخ التقنية", "بعض الولايات"),
        ),
        (
            ("example:", "مثال:"),
            ("example", "مثال", "business program", "برنامج بيزنس", "6,960", "6960"),
        ),
    )

    HEALTH_INSURANCE_QUERY_TERMS = [
        "health insurance", "medical insurance", "insurance coverage",
        "insurance", "health coverage",
        "التأمين الصحي", "التأمين الطبي", "تأمين صحي", "تأمين طبي",
        "التامين الصحي", "التامين الطبي",
        "تأمين السفر", "تأمين شنجن", "تأمين شنغن",
        "شروط التأمين الصحي", "بوليصة التأمين",
    ]

    HEALTH_INSURANCE_EVIDENCE_TERMS = [
        "health insurance", "medical insurance", "health coverage",
        "insurance coverage", "schengen", "شنغن", "شنجن",
        "30,000", "30000",
        "التأمين الصحي", "تأمين صحي", "التأمين الطبي", "تأمين طبي",
        "التامين الصحي", "التامين الطبي",
    ]

    HEALTH_INSURANCE_CONTEXT_TERMS = [
        *HEALTH_INSURANCE_EVIDENCE_TERMS,
        "coverage", "تغطية", "30,000", "30000",
        "no exclusions", "without exclusions", "بدون استثناءات",
        "دون استثناءات", "لا توجد استثناءات",
    ]

    PRIVATE_TUITION_TERMS = [
        "الجامعات الخاصة", "جامعة خاصة",
        "الجامعة الخاصة", "رسوم الجامعات الخاصة",
        "مصاريف الجامعات الخاصة",
        "private university", "private universities",
        "private tuition",
    ]

    PUBLIC_TUITION_TERMS = [
        "الجامعات الحكومية", "جامعة حكومية",
        "الجامعة الحكومية", "رسوم الجامعات الحكومية",
        "مصاريف الجامعات الحكومية",
        "public university", "public universities",
        "public tuition",
    ]

    TUITION_CONTEXT_TERMS = [
        "حكومي", "حكومية", "الجامعات الحكومية",
        "خاص", "خاصة", "الجامعات الخاصة",
        "رسوم الدراسة", "المصاريف الدراسية",
        "الرسوم الدراسية", "مصاريف الجامعة",
        "tuition", "university fees",
    ]

    HOUSING_TERMS = [
        "السكن", "السكن الشهري", "تكلفة السكن",
        "تكاليف السكن", "سعر السكن", "أسعار السكن",
        "السكن الجامعي", "تكلفة السكن الجامعي",
        "سعر السكن الجامعي", "الغرفة المشتركة",
        "غرفة في شقة مشتركة", "الإيجار",
        "الإيجار الشهري", "تكلفة الإيجار",
        "housing", "rent", "student accommodation",
        "student housing",
    ]

    # صفحات الرسوم المعتمدة في دليل ألمانيا
    GERMANY_TUITION_PAGES = {7, 38}

    VISA_TERMS = [
        "تأشيرة", "التأشيرة", "فيزا",
        "تأشيرة الدراسة", "فيزا الدراسة",
        "الفيزا بتحتاج", "مطلوب للفيزا",
        "ورق الفيزا", "شروط الفيزا",
        "visa", "student visa",
        "إقامة الدراسة", "الإقامة الدراسية",
        "متطلبات التأشيرة", "رسوم التأشيرة",
        "السفارة", "tlscontact",
    ]

    FINANCIAL_PROOF_QUERY_TERMS = [
        "sperrkonto", "blocked account", "financial proof",
        "proof of funds", "financial requirement", "bank statement",
        "الحساب المغلق", "حساب مغلق", "إثبات القدرة المالية",
        "الإثبات المالي", "القدرة المالية", "إثبات مالي",
        "كشف حساب", "الضمان المالي", "بديل الحساب المغلق",
        "فلوس الحساب المغلق", "مبلغ الحساب المغلق",
        "تعهد كفالة",
        "how much money do i need", "how much money", "money do i need",
        "محتاج فلوس كام", "محتاج كام فلوس", "محتاج مبلغ كام",
    ]

    FINANCIAL_PROOF_CONTEXT_TERMS = [
        "sperrkonto", "blocked account", "financial proof",
        "proof of funds", "sponsorship", "scholarship",
        "commitment", "bank statement",
        "الحساب المغلق", "حساب مغلق", "إثبات القدرة المالية",
        "الإثبات المالي", "القدرة المالية", "إثبات مالي",
        "11,904", "11, 904", "11904", "992",
        "كفالة", "منحة رسمية", "كشف حساب",
        "10,179", "10,180", "7,200", "8,000", "زلوتي",
    ]

    ADMISSION_TERMS = [
        "شروط القبول",
        "القبول في الجامعات",
        "القبول الجامعي",
        "قبول الجامعة",
        "الحد الأدنى للقبول",
        "مجموع الثانوية",
        "الثانوية العامة",
        "ثانوية عامة",
        "الثانوية المصرية",
        "ثانوية مصرية",
        "بعد الثانوية",
        "بعد ثانوية",
        "شهادة الثانوية",
        "القبول المباشر",
        "مؤهل للقبول",
        "امتحان التثبيت",
        "شروط التقديم",
        "ينفع اقدم على جامعة",
        "ينفع اقدم بعد الثانوية",
        "اقدر اقدم على جامعة",
        "اقدر اقدم بعد الثانوية",
        "اقدم على جامعة",
        "التقديم على جامعة",
        "التقديم للجامعات",
        "اقدم ازاي على جامعة",
        "علمي علوم",
        "علمي رياضة",
        "المسار التقني",
        "المسار الإنساني",
        "admission requirements",
        "university admission",
        "direct admission",
        "thanaweya",
        "secondary school",
        "high school",
        "feststellungsprüfung",
        "feststellungspruefung",
        "study tracks",
        "high-school stream",
    ]

    STUDY_REQUIREMENTS_QUERY_TERMS = [
        "requirements for studying",
        "study requirements",
        "requirements to study",
        "what do i need to study",
        "what is required to study",
        "شروط الدراسة",
        "متطلبات الدراسة",
        "شروط السفر للدراسة",
        "متطلبات السفر للدراسة",
        "مطلوب للدراسة",
        "محتاج ايه عشان ادرس",
        "محتاج ايه للدراسة",
        "محتاجين ايه عشان ندرس",
        "لازم ايه عشان ادرس",
        "لازم ايه للدراسة",
        "ايه المطلوب عشان ادرس",
        "ايه المطلوب للدراسة",
        "المطلوب عشان ادرس",
        "اعمل ايه عشان ادرس",
        "ازاي ادرس",
        "ازاي اسافر ادرس",
        "عشان ادرس",
        "عشان اسافر ادرس",
        "عشان تسافر تدرس",
        "عاوز ادرس",
        "عايز ادرس",
        "نفسي ادرس",
        "عاوز اسافر ادرس",
        "عايز اسافر ادرس",
    ]

    DOCUMENT_TERMS = [
        "أوراق التقديم",
        "الأوراق المطلوبة",
        "المستندات المطلوبة",
        "الوثائق المطلوبة",
        "ملف التقديم",
        "الورق المطلوب",
        "ايه الورق",
        "الورق ايه",
        "ورق التقديم",
        "الاوراق ايه",
        "ايه الأوراق",
        "المستندات ايه",
        "ايه المستندات",
        "ورق السفر",
        "documents required",
        "application documents",
        "what documents", "documents do i need", "documents are required",
        "required documents", "what paperwork", "paperwork do i need",
    ]

    LANGUAGE_TERMS = [
        "متطلبات اللغة",
        "شروط اللغة",
        "مستوى اللغة",
        "لغة الدراسة",
        "شهادة اللغة",
        "امتحان اللغة",
        "اللغة المطلوبة",
        "مستوى الألماني",
        "مستوى الإنجليزي",
        "ألماني كام",
        "إنجليزي كام",
        "مطلوب ألماني",
        "مطلوب إنجليزي",
        "شهادة ألماني",
        "شهادة إنجليزي",
        "language requirements",
        "language proficiency",
    ]

    PREPARATORY_TERMS = [
        "السنة التحضيرية",
        "الجامعة التحضيرية",
        "studienkolleg",
        "foundation year",
    ]

    WORK_TERMS = [
    "بعد التخرج",
    "ماذا يحدث بعد التخرج",
    "الفرص بعد التخرج",
    "البقاء بعد التخرج",
    "الإقامة بعد التخرج",
    "العمل بعد الجامعة",

    "العمل أثناء الدراسة",
    "الشغل أثناء الدراسة",
    "العمل بعد التخرج",
    "الشغل بعد التخرج",
    "فرص العمل",
    "عدد أيام العمل",
    "هل يمكن العمل",
    "هل اقدر اشتغل",
    "هل أقدر أشتغل",
    "هل الطالب يشتغل",
    "الطالب يشتغل",
    "ساعات العمل للطلاب",
    "العمل للطلاب",
    "work during studies",
    "work after graduation",
    "work while studying",
    "working hours for students",
]


    def __init__(
        self,
        retriever,
        prompt_builder,
        llm,
        budget_extractor=None,
        budget_calculator=None,
        max_context_chunks=4,
    ):
        if (
            isinstance(max_context_chunks, bool)
            or not isinstance(max_context_chunks, int)
            or max_context_chunks <= 0
        ):
            raise ValueError("max_context_chunks must be a positive integer")

        self.retriever = retriever
        self.prompt_builder = prompt_builder
        self.llm = llm
        self.budget_extractor = budget_extractor
        self.budget_calculator = budget_calculator
        self.max_context_chunks = max_context_chunks

    @staticmethod
    def _normalize_arabic_query(text):
        text = unicodedata.normalize("NFKC", text or "")
        text = text.lower()
        text = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", text)
        text = re.sub(r"[أإآٱ]", "ا", text)
        text = text.replace("ى", "ي")
        text = text.replace("ؤ", "و")
        text = text.replace("ئ", "ي")
        text = text.replace("ة", "ه")
        return text

    @staticmethod
    def _contains_term(query, terms):
        normalized_query = AnswerGenerator._normalize_arabic_query(query)
        return any(
            AnswerGenerator._normalize_arabic_query(term) in normalized_query
            for term in terms
        )

    def _detect_countries(self, query):
        found = []
        normalized_query = self._normalize_arabic_query(query)

        for country, aliases in self.COUNTRY_ALIASES.items():
            if any(
                self._normalize_arabic_query(alias) in normalized_query
                for alias in aliases
            ):
                found.append(country)

        return found

    @staticmethod
    def _query_language(query):
        arabic_chars = len(re.findall(r"[\u0600-\u06FF]", query))
        latin_chars = len(re.findall(r"[a-zA-Z]", query))
        return "ar" if arabic_chars > latin_chars else "en"

    @staticmethod
    def _query_arabic_variant(query):
        normalized = AnswerGenerator._normalize_arabic_query(query)
        egyptian_markers = (
            "\u0627\u064a\u0647", "\u0625\u064a\u0647", "\u0645\u062d\u062a\u0627\u062c",
            "\u0639\u0627\u064a\u0632", "\u0639\u0627\u0648\u0632", "\u0643\u0627\u0645",
            "\u0627\u0632\u0627\u064a", "\u0645\u0641\u064a\u0634", "\u0645\u0634",
            "\u0628\u062a\u062d\u062a\u0627\u062c", "\u0627\u0644\u0648\u0631\u0642",
            "\u0631\u0633\u0648\u0645\u0647\u0627", "\u0645\u0634 \u0645\u0642\u0628\u0648\u0644",
        )
        return "egyptian" if any(marker in normalized for marker in egyptian_markers) else "msa"

    @staticmethod
    def _answer_script(text):
        arabic_chars = len(re.findall(r"[\u0600-\u06FF]", text or ""))
        latin_chars = len(re.findall(r"[a-zA-Z]", text or ""))
        return "ar" if arabic_chars >= 4 and arabic_chars >= latin_chars * 0.30 else "en"

    def _rewrite_answer_in_requested_language(
        self, query, answer, chunks, model_call_counter=None
    ):
        language = self._query_language(query)
        countries = self._detect_countries(query)
        # Existing Germany formatters and answer-language handling are stable;
        # this rewrite is needed for the newly targeted cross-country Arabic evidence path.
        if countries == ["\u0623\u0644\u0645\u0627\u0646\u064a\u0627"]:
            return answer
        variant = self._query_arabic_variant(query) if language == "ar" else None
        answer_script = self._answer_script(answer)
        needs_rewrite = answer_script != language
        topic = self._classify_question(query)
        source_arabic_chars = sum(
            len(re.findall(r"[\u0600-\u06FF]", chunk.get("text", "")))
            for chunk in chunks
        )
        if (
            language == "en"
            and topic in {"documents", "visa", "study_requirements"}
            and source_arabic_chars
            and len(countries) == 1
            and countries[0] != "\u0623\u0644\u0645\u0627\u0646\u064a\u0627"
        ):
            needs_rewrite = True
        if language == "ar" and not needs_rewrite and variant == "egyptian":
            needs_rewrite = self._query_arabic_variant(answer) != "egyptian"
        if language == "ar" and not needs_rewrite and variant == "msa":
            needs_rewrite = self._query_arabic_variant(answer) == "egyptian"
        if not needs_rewrite:
            return answer

        language_name = (
            "English" if language == "en"
            else "natural Egyptian Arabic" if variant == "egyptian"
            else "Modern Standard Arabic"
        )
        topic = self._classify_question(query)
        if topic == "visa":
            topic_instruction = (
                "Report only visa facts present in the evidence. Put visa fees, financial proof, "
                "insurance, and processing time in separate labeled bullets; omit any category not stated."
            )
        elif topic == "documents":
            topic_instruction = (
                "List only required documents stated in the evidence. Keep financial proof in a separate "
                "section and do not include visa fees, unrelated costs, or processing times."
            )
        elif topic == "study_requirements":
            topic_instruction = (
                "Return one concise bullet containing only the study, admission, or language condition stated in the evidence. "
                "Do not say that a degree or document is required unless the evidence says so. "
                "Do not include visa, financial-proof, insurance, fee, or processing-time facts."
            )
        else:
            topic_instruction = "Answer only the requested topic using facts stated in the evidence."
        evidence = []
        pages = []
        for chunk in chunks:
            metadata = chunk.get("metadata") or {}
            page = metadata.get("page")
            source = metadata.get("source", "guide.pdf")
            if page is not None:
                pages.append(page)
            evidence.append(f"[Source: {source}, page {page}]\n{chunk.get('text', '')}")
        if not evidence:
            return answer

        prompt = f"""Rewrite the answer in {language_name} only. Synthesize the evidence; do not copy source-language paragraphs.

Use only the evidence below. Preserve every relevant amount, currency, date, threshold, condition, exception, and official name exactly. Translate Arabic currency names literally: دولار means USD, يورو means EUR, and زلوتي means PLN; never convert an amount to the user's local currency. Do not change what a duration refers to (for example, passport return time is not passport validity). {topic_instruction} Translate all supported facts, including negation and exceptions, without reversing their meaning. Do not add generic advice or requirements that the evidence does not state. Use one concise bullet per category and include every relevant source-backed fact; do not omit facts to meet a bullet limit. Return only the final answer, without analysis or a preamble. Cite the evidence page(s) as (p. N). Do not include Arabic prose in an English answer or any CJK characters in an Arabic answer; retain necessary official names unchanged.

Question: {query}

Evidence:
{chr(10).join(evidence)}

Answer in {language_name} only:
"""
        number_pattern = r"(?<![\w])\d+(?:[,\s]\d{3})*(?:\.\s*\d+)?"
        source_numbers = self._numeric_tokens(" ".join(evidence), number_pattern)
        rewritten = ""
        best_grounded_rewrite = None
        retry_feedback = ""
        for attempt in range(2):
            try:
                retry_prompt = prompt if attempt == 0 else (
                    prompt + "\nCorrection: the previous draft did not preserve the source facts or requested language. "
                    "Include every source amount with its correct label and currency. Use one concise bullet per category. "
                    "Do not omit any source-backed facts, conditions, or checklist items. " + retry_feedback
                )
                if model_call_counter is not None:
                    model_call_counter["count"] += 1
                rewritten = self.llm.generate(retry_prompt).strip()
            except Exception:
                logger.exception("answer_language_rewrite_failed attempt=%d", attempt + 1)
                if attempt == 0:
                    continue
                fallback = best_grounded_rewrite or answer
                if not fallback or self._answer_script(fallback) != language:
                    return self._language_safe_failure_message(query, chunks)
                return fallback

            failure_reason = None
            if self._answer_script(rewritten) != language or (
                language == "en" and re.search(r"[\u0600-\u06ff]", rewritten)
            ) or re.search(r"[\u2e80-\u9fff]", rewritten):
                failure_reason = "wrong_script"
            elif language == "ar" and variant == "egyptian" and self._query_arabic_variant(rewritten) != "egyptian":
                failure_reason = "wrong_arabic_variant"
            else:
                answer_numbers = self._numeric_tokens(rewritten, number_pattern)
                if not answer_numbers.issubset(source_numbers):
                    failure_reason = "ungrounded_number"
                elif topic == "study_requirements" and any(
                    marker in " ".join(chunk.get("text", "") for chunk in chunks).casefold()
                    and marker not in rewritten.casefold()
                    for marker in ("ielts", "toefl", "testdaf", "dsh-2", "dsh", "cefr")
                ):
                    failure_reason = "omitted_study_requirement"
                    retry_feedback = (
                        "Preserve each language test or admission condition named in the evidence, "
                        "including its exact score or threshold."
                    )
                elif self._classify_question(query) == "visa":
                    rewritten = self._separate_answer_categories(rewritten)
                    if not self._visa_numeric_claims_are_grounded(rewritten, chunks):
                        failure_reason = "visa_numeric_grounding_or_omitted_amount"
                if (
                    failure_reason is None
                    and topic in {"visa", "documents"}
                    and not self._checklist_answer_is_complete(rewritten, chunks, topic)
                ):
                    failure_reason = "incomplete_checklist"
                    source_text = "\n".join(chunk.get("text", "") for chunk in chunks).casefold()
                    answer_text = rewritten.casefold()
                    missing = [
                        next((marker for marker in source_markers if marker in source_text), source_markers[0])
                        for source_markers, answer_markers in self._checklist_coverage_markers(topic)
                        if any(marker in source_text for marker in source_markers)
                        and not any(marker in answer_text for marker in answer_markers)
                    ]
                    if missing:
                        retry_feedback = "Translate and include the omitted evidence concepts: " + ", ".join(missing) + "."
            if failure_reason == "wrong_script":
                retry_feedback = f"Use {language_name} only. Do not use any other writing system."
            elif failure_reason == "wrong_arabic_variant":
                retry_feedback = "Use natural Egyptian colloquial Arabic (عامية مصرية), not Modern Standard Arabic."
            elif failure_reason == "ungrounded_number":
                retry_feedback = "Remove every amount not present in the evidence, while retaining all supported amounts."
            elif failure_reason == "visa_numeric_grounding_or_omitted_amount":
                retry_feedback = "Keep each amount with its source currency and visa category; include every fee, funds, and insurance amount."

            if failure_reason is None or failure_reason == "incomplete_checklist":
                best_grounded_rewrite = rewritten

            if failure_reason is None:
                break
            logger.warning(
                "answer_language_rewrite_failed attempt=%d reason=%s",
                attempt + 1, failure_reason,
            )
            if attempt == 1:
                if best_grounded_rewrite is None:
                    if not answer or self._answer_script(answer) != language:
                        return self._language_safe_failure_message(query, chunks)
                    return answer
                rewritten = best_grounded_rewrite

        page_values = sorted({page for page in pages if isinstance(page, int)})
        if page_values:
            citation = (
                "Source pages: " + ", ".join(str(page) for page in page_values) + "."
                if language == "en"
                else "\u0627\u0644\u0645\u0635\u062f\u0631: guide.pdf\u060c \u0635. "
                + ", ".join(str(page) for page in page_values) + "."
            )
            if not any(re.search(rf"\bp\.?\s*{page}\b", rewritten, re.IGNORECASE) for page in page_values):
                rewritten = rewritten.rstrip() + "\n" + citation
        return rewritten

    @staticmethod
    def _numeric_tokens(text, pattern=r"(?<![\w])\d+(?:[,\s]\d{3})*(?:\.\s*\d+)?"):
        normalized = re.sub(r"(?<=\d),\s+(?=\d{3}\b)", ",", text or "")
        normalized = re.sub(r"(?<=\d)\.\s+(?=\d)", ".", normalized)
        return {
            re.sub(r"[,\s]", "", token)
            for token in re.findall(pattern, normalized)
        }

    def _language_safe_failure_message(self, query, chunks):
        pages = sorted({
            metadata.get("page")
            for chunk in chunks
            for metadata in [chunk.get("metadata") or {}]
            if isinstance(metadata.get("page"), int)
        })
        language = self._query_language(query)
        variant = self._query_arabic_variant(query) if language == "ar" else None
        if language == "en":
            message = "I couldn't reliably render the retrieved evidence in English."
            citation = "Source pages: "
        elif variant == "egyptian":
            message = "مش قادر أصيغ المعلومات اللي في الدليل بشكل موثوق دلوقتي."
            citation = "المصدر: guide.pdf، ص. "
        else:
            message = "تعذر صياغة المعلومات المسترجعة من الدليل بصياغة موثوقة."
            citation = "المصدر: guide.pdf، ص. "
        if pages:
            return f"{message}\n{citation}{', '.join(str(page) for page in pages)}."
        return message

    @staticmethod
    def _source_number(pattern, text):
        match = re.search(pattern, text or "", re.IGNORECASE)
        if not match:
            return None
        value = re.sub(r"[,\s]", "", match.group(1).rstrip("., "))
        if re.fullmatch(r"\d+", value):
            return f"{int(value):,}"
        if re.fullmatch(r"\d+\.\d+", value):
            whole, decimal = value.split(".", 1)
            return f"{int(whole):,}.{decimal}"
        return value

    def _format_source_checklist(self, query, chunks):
        """Render structured visa/document evidence without a free-form rewrite."""
        countries = self._detect_countries(query)
        topic = self._classify_question(query)
        if len(countries) != 1 or topic not in {"visa", "documents", "study_requirements"}:
            return None
        language = self._query_language(query)
        variant = self._query_arabic_variant(query) if language == "ar" else None
        text = "\n".join(chunk.get("text", "") for chunk in chunks)
        normalized = re.sub(r"\s+", " ", text)
        pages = sorted({
            meta.get("page")
            for chunk in chunks
            for meta in [chunk.get("metadata") or {}]
            if isinstance(meta.get("page"), int)
        })
        citation = (
            " (p. " + ", ".join(map(str, pages)) + ")"
            if language == "en" and pages
            else " (ص. " + ", ".join(map(str, pages)) + ")"
            if language == "ar" and pages
            else ""
        )

        if countries == ["إسبانيا"] and topic == "visa":
            fee = self._source_number(r"(?:\u0631\u0633\u0648\u0645\s+\u062d\u0648\u0627\u0644\u064a|visa\s+fee:\s*(?:approximately\s*)?)\s*(?:\$|USD\s*)?([\d,. ]+)(?:\s*(?:\u062f\u0648\u0644\u0627\u0631|USD|dollars?))?", normalized)
            funds = self._source_number(r"(?:\u0625\u062b\u0628\u0627\u062a\s+\u0645\u0627\u0644\u064a|financial\s+proof:)\s*(?:\u20ac|EUR\s*)?([\d,. ]+)\s*(?:\u064a\u0648\u0631\u0648|EUR)?(?:\s*(?:\u0634\u0647\u0631\u064a\u0627|per\s+month|/month))?", normalized)
            cap_candidates = []
            for cap_match in re.finditer(
                r"(?:\u062d\u062f\s+\u0623\u0642\u0635\u0649|up\s+to)\s*(?:\u20ac|EUR\s*)?([\d][\d,. ]*)",
                normalized,
                re.IGNORECASE,
            ):
                candidate = re.sub(r"[,\s]", "", cap_match.group(1).rstrip("., "))
                if candidate.isdigit() and int(candidate) > 12:
                    cap_candidates.append(int(candidate))
            cap = f"{max(cap_candidates):,}" if cap_candidates else None
            hours = self._source_number(r"(?:\u0625\u062b\u0628\u0627\u062a\s+\u062f\u0631\u0627\u0633\u0629|proof\s+of(?:\s+at\s+least)?)\s*([\d,. ]+)\s*(?:\u0633\u0627\u0639\u0629|hours?)", normalized)
            if not all((fee, funds, cap, hours)):
                return None
            has_tuition = bool(re.search(
                r"(?:\u0625\u062b\u0628\u0627\u062a\s+\u062f\u0641\u0639.{0,55}\u0627\u0644\u062c\u0627\u0645\u0639\u0629\s+\u0642\u0628\u0644\s+\u0627\u0644\u062a\u0642\u062f\u064a\u0645|university\s+tuition\s+payment\s+proof\s+is\s+required)", normalized.casefold()
            ))
            insurance = bool(re.search(
                r"(?:\u062a\u0623\u0645\u064a\u0646\s+\u0635\u062d\u064a.*\u0634\u0631\u0643\u0629\s+\u0645\u0639\u062a\u0645\u062f\u0629.*\u0625\u0633\u0628\u0627\u0646\u064a\u0627.*\u0644\u0643\u0644\s+\u0627\u0644\u0645\u062f\u0629|health\s+insurance.{0,100}accepted\s+spanish\s+provider.{0,80}full\s+period)", normalized.casefold()
            ))
            if not (has_tuition and insurance):
                return None
            if language == "en":
                bullets = [
                    f"- Visa fee: approximately ${fee} (USD), plus the BLS center fee.",
                    f"- Financial proof: €{funds} per month (EUR), capped at €{cap} (EUR) for up to 12 months; a six-month bank statement is required. University fees are not counted toward this proof.",
                    "- Tuition payment proof: required before applying.",
                    f"- Study: proof of at least {hours} hours per week is required.",
                    "- Insurance: health insurance from an accepted Spanish provider for the full period; the guide gives no insurance amount.",
                ]
            elif variant == "egyptian":
                bullets = [
                    f"- رسوم الفيزا حوالي {fee} دولار، غير رسوم مركز BLS.",
                    f"- الإثبات المالي {funds} يورو شهريًا، بحد أقصى {cap} يورو لمدة تصل إلى 12 شهر، مع كشف حساب 6 شهور. مصاريف الجامعة مش بتتحسب ضمن الإثبات المالي.",
                    "- لازم إثبات دفع مصاريف الجامعة قبل التقديم.",
                    f"- لازم إثبات دراسة {hours} ساعة في الأسبوع على الأقل.",
                    "- التأمين الصحي لازم يكون من شركة معتمدة في إسبانيا ويغطي المدة كلها؛ الدليل ما ذكرش مبلغ للتأمين.",
                ]
            else:
                bullets = [
                    f"- رسوم التأشيرة نحو {fee} دولار أمريكي، إضافة إلى رسوم مركز BLS.",
                    f"- الإثبات المالي {funds} يورو شهريًا، وبحد أقصى {cap} يورو لمدة تصل إلى 12 شهرًا، مع كشف حساب لستة أشهر. ولا تُحتسب الرسوم الجامعية ضمن الإثبات المالي.",
                    "- يجب تقديم إثبات دفع الرسوم الجامعية قبل التقديم.",
                    f"- يجب إثبات الدراسة لمدة لا تقل عن {hours} ساعة أسبوعيًا.",
                    "- يلزم تأمين صحي من شركة معتمدة في إسبانيا يغطي المدة كاملة؛ لا يذكر الدليل مبلغًا للتأمين.",
                ]
            return "\n".join(bullets) + citation

        if countries == ["بولندا"] and topic == "visa":
            fee = self._source_number(r"الرسوم\s+([\d,. ]+)\s*دوالر", normalized)
            insurance = self._source_number(r"تأمين\s+سفر\s+([\d,. ]+)\s*يورو", normalized)
            daily = self._source_number(r"([\d, ]+)\s*زلوتي\s+لكل\s+يوم", normalized)
            extra = self._source_number(r"\+\s*([\d, ]+)\s*زلوتي\s+لو\s+مفيش\s+تذكرة\s+عودة", normalized)
            if not all((fee, insurance, daily, extra)):
                return None
            required = [
                ("استمارة e-Konsulat", "the e-Konsulat application form"),
                ("صورة", "a photograph"),
                ("جواز ساري", "a valid passport"),
                ("إثبات سكن", "proof of accommodation"),
                ("خطاب القبول", "the original university admission letter"),
                ("إثبات دفع المصاريف", "proof of tuition payment"),
                ("شهادة لغة الدراسة", "a language certificate"),
                ("تأمين سفر", "travel insurance"),
            ]
            if not all(ar in normalized for ar, _ in required):
                return None
            if language == "en":
                docs = "; ".join(
                    en for _, en in required if en != "travel insurance"
                )
                bullets = [
                    "- Visa: National D visa; apply through the embassy using e-Konsulat.",
                    f"- Visa fee: USD {fee} cash, non-refundable. Processing takes 15–30 days; an appeal must be filed within 14 days.",
                    f"- Documents: {docs}; return-ticket booking or a declaration to buy one; travel history for the last 7 years for first-time travelers; recognition decision; Arabic documents translated.",
                    f"- Insurance: travel insurance of EUR {insurance}, valid in Schengen and from an insurer on the Polish Foreign Ministry list.",
                    f"- Financial proof: PLN {daily} per day of stay, plus PLN {extra} if there is no return ticket. Accepted evidence includes a card credit-limit certificate or an account certificate from Poland or a Schengen country. Egyptian bank statements are not accepted.",
                ]
            elif variant == "egyptian":
                bullets = [
                    "- المطلوب فيزا وطنية D، والتقديم من السفارة عن طريق e-Konsulat.",
                    f"- الرسوم {fee} دولار كاش وغير مستردة. القرار بياخد من 15 لحد 30 يوم، والتظلم خلال 14 يوم.",
                    f"- الورق: استمارة e-Konsulat، صورة، جواز ساري، إثبات سكن، خطاب قبول الجامعة الأصلي، إثبات دفع المصاريف، شهادة لغة، حجز عودة أو إقرار بشرائه، وتأمين سفر {insurance} يورو ساري في دول شنجن من شركة على قائمة الخارجية البولندية. للمسافر لأول مرة، مطلوب سجل السفر لآخر 7 سنين وقرار الاعتراف بالشهادة، والأوراق العربية تترجم.",
                    f"- الإثبات المالي {daily} زلوتي عن كل يوم إقامة، زائد {extra} زلوتي لو مفيش تذكرة عودة. المقبول شهادة حد ائتماني أو إثبات حساب في بولندا/شنجن؛ كشوف البنوك المصرية مش مقبولة.",
                ]
            else:
                bullets = [
                    "- التأشيرة المطلوبة وطنية من الفئة D، والتقديم لدى السفارة عبر e-Konsulat.",
                    f"- الرسوم {fee} دولار نقدًا وغير مستردة. تستغرق المعالجة من 15 إلى 30 يومًا، ويُقدَّم التظلم خلال 14 يومًا.",
                    f"- المستندات: استمارة e-Konsulat، صورة، جواز ساري، إثبات سكن، خطاب القبول الجامعي الأصلي، إثبات دفع الرسوم، شهادة لغة، حجز عودة أو إقرار بشرائه، وتأمين سفر بقيمة {insurance} يورو صالح في شنغن ومن شركة مدرجة لدى الخارجية البولندية. وللمسافر لأول مرة يلزم سجل السفر لآخر 7 سنوات وقرار الاعتراف بالشهادة، مع ترجمة الأوراق العربية.",
                    f"- الإثبات المالي {daily} زلوتي عن كل يوم إقامة، إضافةً إلى {extra} زلوتي عند عدم وجود تذكرة عودة. يُقبل إثبات حد البطاقة الائتماني أو شهادة حساب من بولندا أو دولة شنغن؛ ولا تُقبل كشوف البنوك المصرية.",
                ]
            return "\n".join(bullets) + citation

        if countries == ["إيطاليا"] and topic == "documents":
            insurance = self._source_number(r"تأمين\s+سفر\s+طبي\s+([\d,. ]+)\s*يورو\s+لكل\s+المدة", normalized)
            funds = self._source_number(r"إثبات\s+مالي\s+([\d,. ]+)\s*يورو\s+للسنة", normalized)
            if not insurance or not funds or "universitaly" not in normalized.casefold() or "cimea" not in normalized.casefold():
                return None
            if language == "en":
                bullets = [
                    "- Documents: passport and photo; family registration certificate; return flight ticket; confirmed accommodation; university registration letter; mandatory Universitaly pre-enrolment letter approved by the university; B2 language certificate; previous education certificates translated into Italian.",
                    "- Qualification recognition: CIMEA comparability and verification, or a Declaration of Value from the consulate, after authentication by Egypt’s Ministry of Foreign Affairs.",
                    f"- Insurance: medical travel insurance of EUR {insurance} for the full period. The guide also says optional registration in the national health system after arrival costs EUR 700 per calendar year.",
                    f"- Financial proof (separate): EUR {funds} for one year in the student’s account or a relative’s account up to the fourth degree, supported by an original bank statement stamped by the bank for six months. A university housing request or scholarship alone is not accepted as proof.",
                ]
            elif variant == "egyptian":
                bullets = [
                    "- الورق: جواز السفر وصورة، قيد عائلي، تذكرة ذهاب، سكن مؤكد، خطاب تسجيل الجامعة وخطاب التسجيل المبدئي المعتمد من Universitaly، شهادة لغة B2، والشهادات الدراسية السابقة مترجمة للإيطالي.",
                    "- معادلة الشهادة: شهادة مقارنة وتحقق من CIMEA أو Declaration of Value من القنصلية، بعد توثيق الخارجية المصرية.",
                    f"- التأمين: تأمين سفر طبي بقيمة {insurance} يورو طول المدة. وبعد الوصول، التسجيل الاختياري في النظام الصحي الوطني بـ700 يورو للسنة الميلادية.",
                    f"- الإثبات المالي (منفصل عن قائمة الورق): {funds} يورو للسنة في حساب الطالب أو قريب لحد الدرجة الرابعة، مع كشف حساب أصلي مختوم لمدة 6 شهور. طلب السكن الجامعي أو المنحة لوحدهم مش كفاية كإثبات مالي.",
                ]
            else:
                bullets = [
                    "- المستندات: جواز السفر وصورة، قيد عائلي، تذكرة ذهاب، سكن مؤكد، خطاب تسجيل الجامعة وخطاب التسجيل المبدئي الإلزامي المعتمد من Universitaly، شهادة لغة B2، والشهادات الدراسية السابقة مترجمة إلى الإيطالية.",
                    "- معادلة المؤهل: شهادة مقارنة وتحقق من CIMEA أو Declaration of Value من القنصلية، بعد توثيق وزارة الخارجية المصرية.",
                    f"- التأمين: تأمين سفر طبي بقيمة {insurance} يورو طوال المدة. وبعد الوصول يمكن التسجيل اختياريًا في النظام الصحي الوطني مقابل 700 يورو للسنة الميلادية.",
                    f"- الإثبات المالي (منفصل): {funds} يورو للسنة في حساب الطالب أو قريب حتى الدرجة الرابعة، مع كشف حساب أصلي مختوم من البنك لستة أشهر. ولا يكفي طلب السكن الجامعي أو المنحة وحده لإثبات القدرة المالية.",
                ]
            return "\n".join(bullets) + citation

        if countries == ["\u0628\u0648\u0644\u0646\u062f\u0627"] and topic == "study_requirements":
            if language == "en" and re.search(r"[\u0600-\u06ff]", normalized):
                # Use the ordinary language-generation path for Arabic source text.
                return None
            test_score = re.search(
                r"IELTS\s*([\d,. ]+)\s*([\u2013-])\s*([\d,. ]+)",
                normalized,
                re.IGNORECASE,
            )
            if not test_score:
                return None
            lower = re.sub(r"[,\s]", "", test_score.group(1)).rstrip(".,")
            upper = re.sub(r"[,\s]", "", test_score.group(3)).rstrip(".,")
            separator = test_score.group(2)
            if language == "en":
                text_answer = f"For English-taught bachelor's programs, the guide lists IELTS {lower}{separator}{upper}."
            elif variant == "egyptian":
                text_answer = f"\u0644\u0648 \u0647\u062a\u062f\u0631\u0633 \u0628\u0643\u0627\u0644\u0648\u0631\u064a\u0648\u0633 \u0628\u0627\u0644\u0625\u0646\u062c\u0644\u064a\u0632\u064a\u060c \u0627\u0644\u062f\u0644\u064a\u0644 \u0630\u0627\u0643\u0631 IELTS \u0645\u0646 {lower} \u0644\u0640{upper}."
            else:
                text_answer = f"\u0644\u0628\u0631\u0627\u0645\u062c \u0627\u0644\u0628\u0643\u0627\u0644\u0648\u0631\u064a\u0648\u0633 \u0627\u0644\u062a\u064a \u062a\u064f\u062f\u0631\u0651\u064e\u0633 \u0628\u0627\u0644\u0625\u0646\u062c\u0644\u064a\u0632\u064a\u0629\u060c \u064a\u0630\u0643\u0631 \u0627\u0644\u062f\u0644\u064a\u0644 IELTS \u0645\u0646 {lower} \u0625\u0644\u0649 {upper}."
            return text_answer + citation
        return None

    @staticmethod
    def _separate_answer_categories(answer):
        """Put category labels on their own lines before category cleanup."""
        labels = (
            r"Visa fee", r"Financial proof", r"Proof of funds",
            r"Tuition(?: payment)? proof", r"Study requirements",
            r"Processing time", r"Passport return", r"Documents required",
        )
        pattern = re.compile(r"(?i)(?<!^)(?<!\n)(?<!-)\s+(?=(?:" + "|".join(labels) + r")\b)")
        return pattern.sub("\n", answer or "")

    @classmethod
    def _country_label(cls, countries, language):
        if not countries:
            return "الدليل" if language == "ar" else "the guide"

        names = [
            country if language == "ar"
            else cls.COUNTRY_NAMES_EN.get(country, country)
            for country in countries
        ]
        separator = " و" if language == "ar" else " and "
        return separator.join(names)

    @staticmethod
    def _localized(language, arabic, english):
        return arabic if language == "ar" else english

    def _is_monthly_living_query(self, query):
        return (
            self._contains_term(query, self.MONTHLY_TERMS)
            or self._contains_term(
                query, self.CASUAL_MONTHLY_TERMS
            )
        )

    def _is_total_budget_query(self, query):
        return self._contains_term(
            query, self.TOTAL_BUDGET_TERMS
        )

    def _is_study_cost_query(self, query):
        return self._contains_term(
            query, self.STUDY_COST_QUERY_TERMS
        )

    def _is_private_tuition_query(self, query):
        return self._contains_term(
            query, self.PRIVATE_TUITION_TERMS
        )

    def _is_public_tuition_query(self, query):
        return self._contains_term(
            query, self.PUBLIC_TUITION_TERMS
        )

    def _is_housing_cost_query(self, query):
        return self._contains_term(
            query, self.HOUSING_TERMS
        )
    def _is_visa_query(self, query):
        return self._contains_term(
            query, self.VISA_TERMS
        )

    def _classify_question(self, query):
        normalized = self._normalize_arabic_query(query).casefold()
        # Colloquial Arabic commonly expresses a study-requirements question
        # as "محتاج ايه عشان ادرس في ..." without using a document keyword.
        if (
            self._contains_term(query, ["\u0645\u062d\u062a\u0627\u062c", "\u0639\u0627\u064a\u0632", "\u0639\u0627\u0648\u0632"])
            and self._contains_term(query, ["\u0627\u062f\u0631\u0633"])
        ):
            return "study_requirements"

        if self._is_visa_query(query):
            return "visa"

        if self._contains_term(query, self.DOCUMENT_TERMS):
            return "documents"

        if re.search(r"\bwhat\s+(?:do\s+i\s+need|is\s+required|are\s+required).{0,50}\b(?:to\s+)?study\b", normalized):
            return "study_requirements"

        if self._contains_term(query, self.HEALTH_INSURANCE_QUERY_TERMS):
            return "health_insurance"

        if (
            self._contains_term(query, self.FINANCIAL_PROOF_QUERY_TERMS)
            and not self._contains_term(
                query,
                ["متطلبات التأشيرة", "رسوم التأشيرة", "visa requirements", "visa fee", "student visa"],
            )
        ):
            return "financial_proof"

        if self._contains_term(query, self.STUDY_REQUIREMENTS_QUERY_TERMS):
            return "study_requirements"

        if (
            self._contains_term(query, self.PREPARATORY_TERMS)
            and not self._contains_term(query, self.ADMISSION_TERMS)
        ):
            return "preparatory"

        if self._contains_term(query, self.DOCUMENT_TERMS):
            return "documents"

        if self._contains_term(query, self.LANGUAGE_TERMS):
            return "language"

        if self._contains_term(query, self.WORK_TERMS):
            return "work"

        if (
            self._contains_term(query, self.ADMISSION_TERMS)
            or self._contains_term(query, self.PREPARATORY_TERMS)
        ):
            return "admission"

        if self._is_housing_cost_query(query):
            return "housing"

        if self._is_total_budget_query(query):
            return "budget"

        if self._is_private_tuition_query(query):
            return "private_tuition"

        if self._is_public_tuition_query(query):
            return "public_tuition"

        if self._is_monthly_living_query(query):
            return "monthly_living"

        if self._is_study_cost_query(query):
            return "study_cost"

        return "general"


    @staticmethod
    def _unique_chunks(chunks):
        results = []
        seen = set()

        for chunk in chunks:
            key = chunk.get("chunk_id") or chunk.get("text", "")

            if key in seen:
                continue

            seen.add(key)
            results.append(chunk)

        return results

    def _select_generation_context(self, query, chunks):
        selected = []
        selected_ids = set()
        countries = self._detect_countries(query)
        # _filter_context has already applied country scope. Re-filtering its
        # topic-trimmed chunks here can discard valid evidence after the country
        # header was removed during extraction.
        scoped_chunks = chunks

        for country in countries:
            aliases = [
                alias.casefold()
                for alias in self.COUNTRY_ALIASES[country]
            ]
            for chunk in scoped_chunks:
                text = chunk.get("text", "").casefold()
                metadata = chunk.get("metadata") or {}
                metadata_country = metadata.get("country")
                matches_text = any(alias in text for alias in aliases)
                matches_metadata = (
                    isinstance(metadata_country, str)
                    and metadata_country.casefold()
                    in aliases + [country.casefold()]
                )
                if matches_text or matches_metadata:
                    chunk_id = id(chunk)
                    if chunk_id not in selected_ids:
                        selected.append(chunk)
                        selected_ids.add(chunk_id)
                    break

        target_count = max(self.max_context_chunks, len(selected))
        for chunk in scoped_chunks:
            if len(selected) >= target_count:
                break
            chunk_id = id(chunk)
            if chunk_id not in selected_ids:
                selected.append(chunk)
                selected_ids.add(chunk_id)

        return selected

    def _filter_country_rows(self, query, chunks):
        """
        Keep only chunks that clearly belong to the requested country.

        Important:
        A chunk mentioning several countries is considered unsafe for a
        single-country question because it can cause the LLM to mix facts
        between countries.
        """
        countries = self._detect_countries(query)

        if not countries:
            return chunks

        if len(countries) > 1:
            target_countries = set(countries)
            selected = []

            for chunk in chunks:
                text = chunk.get("text", "")
                metadata = chunk.get("metadata") or {}
                mentioned_countries = {
                    country
                    for country, aliases in self.COUNTRY_ALIASES.items()
                    if any(
                        alias.lower() in text.lower()
                        for alias in aliases
                    )
                }

                metadata_country = metadata.get("country")
                if isinstance(metadata_country, str):
                    mentioned_countries.update(
                        country
                        for country, aliases in self.COUNTRY_ALIASES.items()
                        if metadata_country.lower() == country.lower()
                        or any(
                            metadata_country.lower() == alias.lower()
                            for alias in aliases
                        )
                    )

                if not mentioned_countries or mentioned_countries.issubset(
                    target_countries
                ):
                    selected.append(chunk)

            return selected

        target_country = countries[0]
        target_aliases = [
            alias.lower()
            for alias in self.COUNTRY_ALIASES[target_country]
        ]

        other_country_aliases = []

        for country, aliases in self.COUNTRY_ALIASES.items():
            if country == target_country:
                continue

            for alias in aliases:
                other_country_aliases.append(alias.lower())

        selected = []
        target_pages = set()
        for chunk in chunks:
            text = chunk.get("text", "").lower()
            metadata = chunk.get("metadata") or {}
            metadata_country = metadata.get("country")
            metadata_targets = (
                self._detect_countries(metadata_country)
                if isinstance(metadata_country, str)
                else []
            )
            has_target = any(alias in text for alias in target_aliases) or target_country in metadata_targets
            has_other = any(alias in text for alias in other_country_aliases) or any(
                country != target_country for country in metadata_targets
            )
            if has_target and not has_other:
                page = metadata.get("page")
                try:
                    target_pages.add(int(page))
                except (TypeError, ValueError):
                    pass

        for chunk in chunks:
            text = chunk.get("text", "")
            lower = text.lower()
            metadata = chunk.get("metadata") or {}
            page = metadata.get("page")
            try:
                page = int(page)
            except (TypeError, ValueError):
                page = None
            metadata_country = metadata.get("country")
            metadata_targets = (
                self._detect_countries(metadata_country)
                if isinstance(metadata_country, str)
                else []
            )

            has_target = any(
                alias in lower
                for alias in target_aliases
            ) or target_country in metadata_targets

            has_other_country = any(
                alias in lower
                for alias in other_country_aliases
            ) or any(country != target_country for country in metadata_targets)

            germany_cost_summary = (
                target_country == "ألمانيا"
                and page == 38
                and self._classify_question(query) == "study_cost"
                and has_target
            )
            if has_other_country and not germany_cost_summary:
                continue

            if not has_target:
                page = metadata.get("page")
                try:
                    page = int(page)
                except (TypeError, ValueError):
                    page = None
                # Country profile sections often span adjacent pages where
                # the heading is printed only once. Keep only nearby untagged
                # continuation chunks when a matching country row was found.
                if page is None or not any(abs(page - seed_page) <= 1 for seed_page in target_pages):
                    continue

            if target_country != "ألمانيا" and self._has_germany_specific_evidence(text):
                continue

            selected.append(chunk)

        return selected

    @staticmethod
    def _has_germany_specific_evidence(text):
        text = (text or "").casefold()
        return any(marker in text for marker in (
            "sperrkonto", "blocked account", "11,904", "11 904", "11904",
            "videx", "tlscontact", "studienkolleg", "dsh-2", "aps",
            "thanaweya amma", "egyptian thanaweya", "الثانوية العامة المصرية",
            "الثانوية المصرية", "امتحان التثبيت",
        )) or bool(re.search(
            r"\b992\b|\bc1\b",
            text,
        ) and any(term in text for term in ("euro", "eur", "يورو", "german", "ألماني", "الماني", "dsh")))

    @staticmethod
    def _remove_insurance_amount_mislabeled_as_funds(answer, chunks):
        source_text = "\n".join(chunk.get("text", "") for chunk in chunks)
        fragments = re.split(r"[\r\n|؛;]+", source_text)
        insurance_only_30000 = False
        for fragment in fragments:
            for amount in re.finditer(r"30[\s,.]*000", fragment, re.IGNORECASE):
                window = fragment[max(0, amount.start() - 70):amount.end() + 70].casefold()
                has_insurance = any(term in window for term in (
                    "insurance", "تأمين", "التامين", "coverage", "تغطية", "schengen", "شنغن", "شنجن",
                ))
                has_funds_label = any(term in window for term in (
                    "financial proof", "proof of funds", "bank statement",
                    "الإثبات المالي", "إثبات مالي", "القدرة المالية",
                ))
                if has_insurance and not has_funds_label:
                    insurance_only_30000 = True
                    break
            if insurance_only_30000:
                break

        if not insurance_only_30000:
            return answer

        return "\n".join(
            line for line in answer.splitlines()
            if not (
                re.search(r"30[\s,.]*000", line, re.IGNORECASE)
                and any(term in line.casefold() for term in (
                    "financial proof", "proof of funds", "الإثبات المالي", "إثبات مالي", "القدرة المالية",
                ))
            )
        ).strip()

    @staticmethod
    def _split_outside_parens(text, split_newlines=False):
        parts = []
        current = []
        depth = 0
        i = 0
        length = len(text)
        while i < length:
            ch = text[i]
            if ch == "(":
                depth += 1
                current.append(ch)
            elif ch == ")":
                if depth > 0:
                    depth -= 1
                current.append(ch)
            elif split_newlines and ch in "\r\n":
                parts.append("".join(current))
                current = []
            elif ch in "|·•؛":
                parts.append("".join(current))
                current = []
            elif depth == 0 and ch == ";":
                parts.append("".join(current))
                current = []
            elif (
                depth == 0
                and ch in ".!?؟"
                and i + 1 < length
                and text[i + 1].isspace()
            ):
                current.append(ch)
                parts.append("".join(current))
                current = []
            else:
                current.append(ch)
            i += 1
        if current:
            parts.append("".join(current))
        return parts

    @classmethod
    def _extract_relevant_topic_text(cls, text, terms):
        if not text:
            return ""

        normalized = re.sub(r"\s+", " ", text)
        parts = cls._split_outside_parens(normalized, split_newlines=False)
        relevant = []
        seen = set()

        for part in parts:
            part = re.sub(r"\s+", " ", part).strip(" -•●؛,")
            key = part.casefold()
            if (
                part
                and key not in seen
                and any(term.casefold() in key for term in terms)
            ):
                relevant.append(part)
                seen.add(key)

        return "\n".join(relevant)

    @staticmethod
    def _extract_health_insurance_text(text, terms):
        if not text:
            return ""

        parts = re.split(
            r"[\r\n]+|[|·•;؛]+|(?<=[.!?؟])\s+",
            text,
        )
        leak_re = re.compile(
            r"\b(?:b\s*1|b\s*2|c\s*1|ielts|toefl|dsh|testdaf|"
            r"sperrkonto|blocked\s+account)\b|"
            r"11[\s,.]*904|992\s*يورو|الحساب\s+المغلق|حساب\s+مغلق|"
            r"إثبات\s+القدرة\s+المالية|"
            r"شهادة\s+لغة|مستوى\s+اللغة|language\s+(?:certificate|requirement|proficiency)",
            re.IGNORECASE,
        )
        insurance_re = re.compile(
            r"health\s+insurance|medical\s+insurance|health\s+coverage|"
            r"insurance\s+coverage|schengen|شنغن|شنجن|30[\s,.]*000|"
            r"الت[أا]مين\s+الصح[يى]|ت[أا]مين\s+صح[يى]|"
            r"الت[أا]مين\s+الطب[يى]|ت[أا]مين\s+طب[يى]",
            re.IGNORECASE,
        )
        relevant = []
        seen = set()

        for part in parts:
            part = re.sub(r"\s+", " ", part).strip(" -•●؛,")
            if not part:
                continue
            if leak_re.search(part):
                subparts = re.split(r"(?:،|,(?!\d{3}\b))+", part)
                kept_subparts = [
                    sub.strip(" -•●؛,")
                    for sub in subparts
                    if insurance_re.search(sub) and not leak_re.search(sub)
                ]
                if not kept_subparts:
                    continue
                part = "، ".join(kept_subparts)

            key = part.casefold()
            if (
                key not in seen
                and any(term.casefold() in key for term in terms)
            ):
                relevant.append(part)
                seen.add(key)

        return "\n".join(relevant)

    @staticmethod
    def _extract_financial_proof_text(text, terms):
        if not text:
            return ""

        parts = re.split(
            r"[\r\n]+|[|·•;؛]+|(?<=[.!?؟])\s+",
            text,
        )
        insurance_leak_re = re.compile(
            r"health\s+insurance|medical\s+insurance|health\s+coverage|"
            r"insurance\s+coverage|schengen|شنغن|شنجن|30[\s,.]*000|"
            r"الت[أا]مين\s+الصح[يى]|ت[أا]مين\s+صح[يى]|"
            r"الت[أا]مين\s+الطب[يى]|ت[أا]مين\s+طب[يى]",
            re.IGNORECASE,
        )
        proof_re = re.compile(
            r"sperrkonto|blocked\s+account|financial\s+proof|proof\s+of\s+funds|"
            r"sponsorship|scholarship|commitment|bank\s+statement|"
            r"الحساب\s+المغلق|حساب\s+مغلق|إثبات\s+القدرة\s+المالية|"
            r"الإثبات\s+المالي|القدرة\s+المالية|إثبات\s+مالي|"
            r"11[\s,.]*904|992\s*يورو|كفالة|منحة\s+رسمية|كشف\s+حساب",
            re.IGNORECASE,
        )
        relevant = []
        seen = set()

        for part in parts:
            part = re.sub(r"\s+", " ", part).strip(" -•●؛,")
            if not part:
                continue
            if insurance_leak_re.search(part):
                subparts = re.split(r"(?:،|,(?!\d{3}\b))+", part)
                kept_subparts = [
                    sub.strip(" -•●؛,")
                    for sub in subparts
                    if proof_re.search(sub) and not insurance_leak_re.search(sub)
                ]
                if not kept_subparts:
                    continue
                part = "، ".join(kept_subparts)

            key = part.casefold()
            if (
                key not in seen
                and any(term.casefold() in key for term in terms)
            ):
                relevant.append(part)
                seen.add(key)

        return "\n".join(relevant)

    @staticmethod
    def _extract_visa_relevant_text(text):
        """
        Extract only study-visa-related source fragments.
        Supports PDF separators and OCR variations.
        """
        if not text:
            return ""

        parts = re.split(
            r"[\r\n]+|[|·•]+|(?<=[.!؟])\s+|(?<=؛)\s*",
            text
        )

        relevant_re = re.compile(
            r"تأشير|فيزا|visa|tlscontact|السفارة|موعد السفارة|"
            r"e[- ]?konsulat|visa fee|\$|admission letter|university admission|tuition payment|language certificate|travel history|recognition decision|translated documents|passport|photographs?|accommodation|health insurance|financial proof|proof of funds|return ticket|processing time|\d+\s*days|\d+\s*hours|accepted spanish provider|"
            r"الحساب المغلق|sperrkonto|إثبات القدرة المالية|"
            r"إثبات مالي|المبلغ المالي|"
            r"التأمين الصحي|تأمين صحي|تأمين|شنغن|شنجن|"
            r"تغطية\s*30[\s,.]*000|30[\s,.]*000|"
            r"جواز السفر|جواز سار|صورة|صور|خطاب قبول|قبول جامعي|"
            r"الأوراق التعليمية|أوراق تعليمية|المستندات المطلوبة|الأوراق:|"
            r"إثبات سكن|إثبات دفع|إثبات مصاريف|دفع المصاريف|رسوم التسجيل|"
            r"قيد عائلي|تذكرة|شهادة سجل المسافرين|سجل المسافرين|"
            r"قرار الاعتراف|الاعتراف بالشهادة|e-konsulat|"
            r"مترجمة|ترجمة|"
            r"كشف حساب|زلوتي|pln|usd|دولار|يورو|eur|"
            r"البصمات|كفالة|تعهد كفالة|خطاب منحة|"
            r"موعد مسبق|مركز معتمد|شهادة اللغة|"
            r"ألماني|اللغة الألمانية|الإنجليزية|إنجليزي|"
            r"\bB\s*1\b|"
            r"4\s*[-–]\s*5\s*أسابيع|75\s*يورو|"
            r"11[\s,.]*904|992\s*يورو|"
            r"6\s*شهور|ستة أشهر|ترجمة معتمدة|توثيق",
            re.IGNORECASE
        )

        irrelevant_re = re.compile(
            r"بعد التخرج|البطاقة الزرقاء|blue card|"
            r"شغل أثناء الدراسة|العمل أثناء الدراسة|"
            r"140\s*يوم|120\s*يوم|"
            r"سنة تحضيرية|الجامعة التحضيرية|"
            r"رسوم الجامعات|الرسوم الدراسية|"
            r"الجامعات الحكومية|الجامعات الخاصة|"
            r"السكن الجامعي|شقة مشتركة|"
            r"معيشة شهريا|المعيشة الشهرية|"
            r"طب سنويا|هندسة سنويا|"
            r"لغة البكالوريوس|لغة الماجستير|"
            r"uni-assist|75\s*يورو.*30\s*يورو",
            re.IGNORECASE
        )

        kept = []

        for part in parts:
            part = re.sub(r"\s+", " ", part).strip(" -•●؛,")
            if not part:
                continue

            if irrelevant_re.search(part):
                continue

            if relevant_re.search(part):
                kept.append(part)

        unique = []
        seen = set()

        for part in kept:
            key = part.casefold()
            if key not in seen:
                seen.add(key)
                unique.append(part)

        return "\n".join(unique)

    @staticmethod
    def _extract_visa_section(text):
        if not text:
            return ""
        start_re = re.compile(
            r"(?:\u0627\u0644\u062a\u0623\u0634\u064a\u0631\u0629\s+\u0645\u0646\s+\u0627\u0644\u0642\u0627\u0647\u0631\u0629|"
            r"visa\s+(?:application|checklist|requirements|fee))",
            re.IGNORECASE,
        )
        match = start_re.search(text)
        if not match:
            return ""
        section = text[match.start():]
        stop_re = re.compile(
            r"(?:\u0628\u0639\u062f\s+\u0627\u0644\u0648\u0635\u0648\u0644|"
            r"\u0627\u0644\u0645\u0639\u064a\u0634\u0629\s+\u0648\u0627\u0644\u0633\u0643\u0646|"
            r"\u0627\u0644\u0634\u063a\u0644\s+\u0623\u062b\u0646\u0627\u0621\s+\u0627\u0644\u062f\u0631\u0627\u0633\u0629|"
            r"\u0627\u0644\u062e\u0644\u0627\u0635\u0629\s+\u0644\u0648\u0644\u064a\s+\u0627\u0644\u0623\u0645\u0631|"
            r"after\s+arrival|living\s+and\s+accommodation|work\s+during\s+studies|post-study)",
            re.IGNORECASE,
        )
        stop = stop_re.search(section, match.end() - match.start())
        if stop:
            section = section[:stop.start()]
        # OCR often splits a number and its unit across separate lines. Keep
        # the source wording but normalize whitespace before presenting it.
        return re.sub(r"\s+", " ", section).strip()

    @staticmethod
    def _extract_visa_summary_financial_proof(text):
        if not text or "|" not in text:
            return ""
        labels = (
            "\u0627\u0625\u0644\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a \u0644\u0644\u062a\u0623\u0634\u064a\u0631\u0629",
            "\u0627\u0625\u0644\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a \u0644\u0644\u062a\u0623\u0634\u064a\u0631\u0629",
            "\u0627\u0644\u0625\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a \u0644\u0644\u062a\u0623\u0634\u064a\u0631\u0629",
            "\u0627\u0625\u0644\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a",
            "\u0627\u0644\u0625\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a",
            "\u0625\u062b\u0628\u0627\u062a \u0645\u0627\u0644\u064a",
            "financial proof",
            "proof of funds",
        )
        return "\n".join(
            field.strip() for field in text.split("|")
            if any(label.casefold() in field.casefold() for label in labels)
        )

    @staticmethod
    def _extract_document_checklist_text(text):
        if not text:
            return ""
        excluded = (
            "\u0628\u0639\u062f \u0627\u0644\u0648\u0635\u0648\u0644",
            "\u0627\u0644\u0645\u0639\u064a\u0634\u0629 \u0648\u0627\u0644\u0633\u0643\u0646",
            "\u0627\u0644\u0634\u063a\u0644 \u0623\u062b\u0646\u0627\u0621 \u0627\u0644\u062f\u0631\u0627\u0633\u0629",
            "\u0627\u0644\u062e\u0644\u0627\u0635\u0629 \u0644\u0648\u0644\u064a \u0627\u0644\u0623\u0645\u0631",
            "after arrival", "living costs", "work during studies", "conclusion:",
        )
        financial = (
            "\u0625\u062b\u0628\u0627\u062a \u0645\u0627\u0644\u064a",
            "\u0627\u0644\u0625\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a",
            "financial proof", "proof of funds", "bank statement",
            "\u0643\u0634\u0641 \u062d\u0633\u0627\u0628",
        )
        documents = (
            "passport", "\u062c\u0648\u0627\u0632", "photograph", "\u0635\u0648\u0631\u0629",
            "family registration", "\u0642\u064a\u062f \u0639\u0627\u0626\u0644\u064a",
            "accommodation", "\u0633\u0643\u0646 \u0645\u0624\u0643\u062f",
            "admission", "\u062e\u0637\u0627\u0628 \u062a\u0633\u062c\u064a\u0644",
            "universitaly", "cimea", "dichiarazione di valore",
            "certificate", "\u0634\u0647\u0627\u062f\u0629", "translation", "\u0645\u062a\u0631\u062c\u0645",
            "authenticated", "\u062a\u0648\u062b\u064a\u0642", "insurance", "\u062a\u0623\u0645\u064a\u0646",
            "ticket", "\u062a\u0630\u0643\u0631\u0629", "universitaly",
        )
        parts = re.split(r"\s*[\u2022]\s*", text)
        kept = []
        for part in parts:
            part = re.split("|".join(re.escape(marker) for marker in excluded), part, maxsplit=1, flags=re.IGNORECASE)[0]
            part = re.split(r"\b(?:from 2026|\u0645\u0646 2026)", part, maxsplit=1, flags=re.IGNORECASE)[0]
            part = re.sub(r"\s+", " ", part).strip(" \t\r\n?-;")
            if not part:
                continue
            lowered = part.casefold()
            is_document_list = any(
                marker in lowered for marker in (
                    "\u0627\u0623\u0644\u0648\u0631\u0627\u0642:",
                    "documents:",
                    "\u0627\u0633\u062a\u0645\u0627\u0631\u0629 e-konsulat",
                )
            )
            financial_match = re.search(
                "|".join(re.escape(marker) for marker in financial),
                part,
                re.IGNORECASE,
            )
            if financial_match and not is_document_list:
                kept.append("Financial proof (separate): " + part[financial_match.start():])
            elif is_document_list or any(marker.casefold() in lowered for marker in documents):
                kept.append(part)
        return "\n".join(dict.fromkeys(kept))

    @classmethod
    def _format_visa_answer(cls, chunks, language="ar"):
        """
        Build a conservative, source-grounded Germany study-visa answer.
        Only state amounts and requirements that are present in the filtered
        source text; do not let the LLM merge unrelated clauses.
        """
        text = "\n".join(
            chunk.get("text", "") for chunk in chunks
        )
        normalized = re.sub(r"\s+", " ", text)
        localized = lambda arabic, english: cls._localized(
            language,
            arabic,
            english
        )
        lines = [
            localized(
                "شروط وتكاليف تأشيرة الدراسة في ألمانيا:",
                "German student visa requirements and fees:"
            )
        ]

        # Application route and timing
        if re.search(r"TLScontact", normalized, re.IGNORECASE):
            lines.append(
                localized(
                    "- التقديم من القاهرة عن طريق مركز TLScontact، "
                    "وبموعد مسبق.",
                    "- Apply from Cairo through TLScontact by appointment."
                )
            )
        elif re.search(r"القاهرة", normalized):
            lines.append(localized(
                "- التقديم من القاهرة بموعد مسبق.",
                "- Apply from Cairo by appointment."
            ))

        if re.search(r"البصمات", normalized):
            lines.append(
                localized(
                    "- البصمات إجبارية لكل متقدم يزيد عمره على 6 سنوات.",
                    "- Fingerprints are required for each applicant over "
                    "6 years old."
                )
            )

        if re.search(r"4\s*[-–]\s*5\s*أسابيع", normalized):
            lines.append(
                localized(
                    "- مدة معالجة التأشيرة: من 4 إلى 5 أسابيع من موعد "
                    "السفارة، وقد تستغرق وقتًا أطول.",
                    "- Processing takes 4 to 5 weeks after the embassy "
                    "appointment and may take longer."
                )
            )

        # Visa fee (do not confuse it with uni-assist application fees)
        if re.search(r"75\s*يورو", normalized):
            lines.append(
                localized(
                    "- رسوم التأشيرة: 75 يورو، وتُدفع بالجنيه المصري "
                    "وفقًا لما ورد في الدليل.",
                    "- Visa fee: 75 EUR, paid in Egyptian pounds as stated "
                    "in the guide."
                )
            )
        if re.search(r"37[.,]5\s*يورو", normalized):
            lines.append(localized(
                "- لمن هم دون 18 عامًا: 37.5 يورو.",
                "- Applicants under 18: 37.5 EUR."
            ))

        # Financial proof
        if re.search(r"11[\s,.]*904\s*يورو", normalized, re.IGNORECASE):
            lines.append(
                localized(
                    "- الحساب المغلق (Sperrkonto): 11,904 يورو للسنة، "
                    "أي 992 يورو شهريًا.",
                    "- Blocked account (Sperrkonto): 11,904 EUR per year, "
                    "or 992 EUR per month."
                )
            )
        elif re.search(r"992\s*يورو", normalized):
            lines.append(localized(
                "- المبلغ الشهري المذكور للحساب المغلق: 992 يورو.",
                "- Monthly blocked-account amount stated: 992 EUR."
            ))

        if re.search(r"تعهد كفالة|كفالة.*ألمانيا", normalized):
            lines.append(
                localized(
                    "- البديل المذكور للحساب المغلق: تعهد كفالة من شخص "
                    "مقيم في ألمانيا أو خطاب منحة رسمية.",
                    "- The stated alternative to a blocked account is a "
                    "formal declaration of commitment from a German "
                    "resident or an official scholarship letter."
                )
            )
        elif re.search(r"خطاب منحة رسمية", normalized):
            lines.append(localized(
                "- يمكن تقديم خطاب منحة رسمية كإثبات مالي.",
                "- An official scholarship letter can be submitted as "
                "proof of funds."
            ))

        if re.search(r"إثبات القدرة المالية|إثبات مالي|كشف حساب", normalized):
            lines.append(
                localized(
                    "- يجب تقديم إثبات للقدرة المالية؛ ويذكر الدليل العام "
                    "كشف الحساب أو كفالة ولي الأمر ضمن طرق الإثبات.",
                    "- Proof of financial means is required; the guide "
                    "mentions a bank statement or parental sponsorship."
                )
            )
        if re.search(r"6\s*شهور|ستة أشهر", normalized):
            lines.append(
                localized(
                    "- يفضّل أن يكون المال موجودًا في الحساب منذ فترة "
                    "(6 أشهر أفضل)، وليس إيداعًا واحدًا قبل الموعد.",
                    "- The funds should preferably have been in the "
                    "account for some time (6 months is preferable), "
                    "rather than deposited in one transfer before the "
                    "appointment."
                )
            )

        # Health insurance
        if re.search(r"30[\s,.]*000\s*يورو", normalized):
            lines.append(
                localized(
                    "- التأمين الصحي: تأمين ساري في دول شنغن بتغطية "
                    "30,000 يورو.",
                    "- Health insurance valid in the Schengen area with "
                    "30,000 EUR coverage."
                )
            )

        # Language proof
        if re.search(r"\bB1\b", normalized, re.IGNORECASE):
            lines.append(
                localized(
                    "- اللغة: شهادة ألمانية بمستوى B1 على الأقل من مركز "
                    "معتمد، أو إثبات اللغة الإنجليزية إذا كان البرنامج "
                    "باللغة الإنجليزية.",
                    "- Language: at least a B1 German certificate from an "
                    "approved center, or proof of English if the program "
                    "is taught in English."
                )
            )
        elif re.search(r"إثبات.*إنجليزي|إثبات اللغة الإنجليزية", normalized):
            lines.append(
                localized(
                    "- إذا كان البرنامج باللغة الإنجليزية، يُقدَّم إثبات "
                    "إتقان الإنجليزية.",
                    "- If the program is taught in English, provide proof "
                    "of English proficiency."
                )
            )

        # Shared documents from the general visa guidance page
        document_checks = [
            (
                r"خطاب قبول|قبول جامعي",
                "خطاب القبول الأصلي.",
                "Original admission letter."
            ),
            (
                r"إثبات دفع|رسوم التسجيل",
                "إثبات دفع المصاريف أو رسوم التسجيل.",
                "Proof of payment of expenses or enrollment fees."
            ),
            (
                r"جواز سفر|جواز سار",
                "جواز سفر ساري.",
                "Valid passport."
            ),
            (
                r"وثائق تعليمية|أوراق تعليمية",
                "الأوراق التعليمية موثقة ومترجمة.",
                "Educational documents, authenticated and translated."
            ),
            (
                r"إثبات سكن",
                "إثبات السكن.",
                "Proof of accommodation."
            ),
        ]
        documents = [
            localized(arabic, english)
            for pattern, arabic, english in document_checks
            if re.search(pattern, normalized, re.IGNORECASE)
        ]
        if documents:
            lines.append(localized(
                "- المستندات المطلوبة المذكورة في الدليل:",
                "- Documents listed in the guide:"
            ))
            lines.extend(f"  • {item}" for item in documents)

        if re.search(r"تأشيرة دخول طويلة المدة", normalized):
            lines.append(
                localized(
                    "- المطلوب تأشيرة دخول طويلة المدة لغرض الدراسة، "
                    "وليست تأشيرة سياحة أو تأشيرة إلكترونية.",
                    "- A long-stay entry visa for study is required, not a "
                    "tourist or electronic visa."
                )
            )

        if re.search(r"ترجمة معتمدة|توثيق كامل", normalized):
            lines.append(
                localized(
                    "- يجب استكمال الترجمة المعتمدة والتوثيق قبل موعد "
                    "السفارة.",
                    "- Certified translations and authentication should "
                    "be completed before the embassy appointment."
                )
            )

        if len(lines) == 1:
            # Safe fallback: keep the model's ability to answer if the
            # retrieved source wording differs from the known patterns.
            return None

        lines.extend([
            "",
            localized(
                "ملحوظة: المعلومات والأرقام أعلاه من الدليل المرفق، "
                "وقد تحتاج إلى التحقق من الجهات الرسمية قبل التقديم.",
                "Note: The information and figures above come from the "
                "provided guide; verify current requirements with official "
                "authorities before applying."
            )
        ])
        return "\n".join(lines)

    @staticmethod
    def _focused_study_requirement_chunk(chunk):
        text = chunk.get("text", "")
        page = (chunk.get("metadata") or {}).get("page")
        try:
            page = int(page)
        except (TypeError, ValueError):
            page = None
        language_re = re.compile(
            r"(?<![A-Za-z0-9])(?:ielts|toefl|testdaf|dsh(?:-2)?|b\s*1|b\s*2|c\s*1|cefr)(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        admission_re = re.compile(
            r"\b(?:thanaweya|secondary school|high school|direct admission|studienkolleg|feststellungspr.{1,2}fung|admission requirements|school qualification)\b|"
            r"60%|\u0627\u0644\u062b\u0627\u0646\u0648\u064a\u0629|\u0627\u0644\u0642\u0628\u0648\u0644 \u0627\u0644\u0645\u0628\u0627\u0634\u0631|\u0634\u0631\u0648\u0637 \u0627\u0644\u0642\u0628\u0648\u0644|\u0627\u0644\u0645\u0633\u0627\u0631 \u0627\u0644\u062a\u0642\u0646\u064a|\u0627\u0644\u0645\u0633\u0627\u0631 \u0627\u0644\u0625\u0646\u0633\u0627\u0646\u064a",
            re.IGNORECASE,
        )
        lines = []
        if page == 38 and "|" in text:
            candidates = [part.strip() for part in text.split("|")]
        else:
            candidates = re.split(r"[\r\n]+|(?<=[.!?])\s+", text)
        for candidate in candidates:
            candidate = re.sub(r"\s+", " ", candidate).strip(" \t?|-")
            if candidate and (language_re.search(candidate) or admission_re.search(candidate)):
                lines.append(candidate)
        if not lines:
            return None
        scoped = dict(chunk)
        scoped["text"] = "\n".join(dict.fromkeys(lines))
        return scoped

    @staticmethod
    def _study_requirement_source_answer(chunks, language):
        parts = []
        for chunk in chunks:
            text = chunk.get("text", "")
            page = (chunk.get("metadata") or {}).get("page")
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                suffix = f" (p. {page})" if page is not None else ""
                parts.append(f"- {line}{suffix}")
        if not parts:
            return None
        heading = (
            "\u0645\u062a\u0637\u0644\u0628\u0627\u062a \u0627\u0644\u062f\u0631\u0627\u0633\u0629 \u0648\u0641\u0642\u0627\u064b \u0644\u062f\u0644\u064a\u0644 \u0627\u0644\u062f\u0648\u0644\u0629:"
            if language == "ar"
            else "Study requirements from the country-specific guide text:"
        )
        return "\n".join([heading, *dict.fromkeys(parts)])

    def _filter_context(self, query, chunks):
        chunks = self._unique_chunks(chunks)

        # Apply country scope before topic-specific selection so even a
        # previously unclassified query cannot pass another country's chunks.
        chunks = self._filter_country_rows(query, chunks)

        question_type = self._classify_question(query)

        # -----------------------------------------
        # Topic-specific filtering
        # -----------------------------------------
        topic_terms = {
            "admission": [
                "شروط القبول",
                "القبول المباشر",
                "القبول الجامعي",
                "الثانوية العامة",
                "الثانوية المصرية",
                "مجموع",
                "60%",
                "السنة التحضيرية",
                "studienkolleg",
                "امتحان التثبيت",
                "feststellungsprüfung",
                "feststellungspruefung",
                "شهادة الثانوية",
                "سنة جامعية",
                "سنة دراسية ناجحة",
                "جامعة مصرية",
                "علمي علوم",
                "علمي رياضة",
                "أدبي",
                "المسار التقني",
                "المسار الإنساني",
                "مؤهل",
                "thanaweya",
                "direct admission",
                "secondary school",
                "high school",
            ],

            "documents": [
                "أوراق التقديم",
                "الأوراق المطلوبة",
                "المستندات",
                "الوثائق",
                "شهادة الثانوية",
                "ترجمة",
                "توثيق",
                "uni-assist",
                "universitaly",
                "cimea",
                "dichiarazione di valore",
                "financial proof",
                "proof of funds",
                "bank statement",
                "aps",
                "جواز السفر",
                "videx",
                "خطاب القبول",
                "خطاب الدوافع",
                "السيرة الذاتية",
            ],

            "language": [
                "متطلبات اللغة",
                "اللغة الألمانية",
                "اللغة الإنجليزية",
                "مستوى اللغة",
                "b1",
                "b2",
                "c1",
                "dsh",
                "testdaf",
                "ielts",
                "toefl",
                "لغة البكالوريوس",
                "لغة الماجستير",
            ],

            "preparatory": [
                "السنة التحضيرية",
                "studienkolleg",
                "امتحان التثبيت",
                "feststellungsprüfung",
                "feststellungspruefung",
                "الفصلان",
                "فصلين",
                "امتحان التقييم",
                "الامتحان النهائي",
                "المسار",
                "المسارات",
                "المسار التقني",
                "المسار الإنساني",
                "علمي علوم",
                "علمي رياضة",
                "أدبي",
                "60%",
                "القبول المباشر",
                "سنة دراسية ناجحة",
                "foundation year",
            ],

            "work": [
                "العمل أثناء الدراسة",
                "العمل بعد التخرج",
                "يوم كامل",
                "نصف يوم",
                "140 يوم",
                "280 يوم",
                "120 يوم",
                "ساعات العمل",
                "الحد الأدنى للأجر",
                "البطاقة الزرقاء",
                "blue card",
                "18 شهر",
                "18 شهرا",
                "إقامة البحث عن عمل",
            ],

            "health_insurance": self.HEALTH_INSURANCE_EVIDENCE_TERMS,

            "financial_proof": self.FINANCIAL_PROOF_CONTEXT_TERMS,

            "study_requirements": [
                "شروط القبول",
                "القبول المباشر",
                "الثانوية العامة",
                "الثانوية المصرية",
                "60%",
                "السنة التحضيرية",
                "studienkolleg",
                "امتحان التثبيت",
                "feststellungsprüfung",
                "متطلبات اللغة",
                "لغة الدراسة",
                "b1",
                "b2",
                "c1",
                "dsh",
                "ielts",
                "toefl",
                "uni-assist",
                "الحساب المغلق",
                "sperrkonto",
                "11,904",
                "11, 904",
                "تأمين صحي",
                "30,000",
                "30, 000",
                "تأشيرة",
                "tlscontact",
                "الأوراق",
                "جواز",
                "videx",
                "study requirements",
                "requirements",
                "admission",
            ],

            "study_cost": self.STUDY_COST_CONTEXT_TERMS,
        }

        # الأسئلة الجديدة
        study_countries = self._detect_countries(query)
        if question_type == "study_requirements" and study_countries and study_countries != ["\u0623\u0644\u0645\u0627\u0646\u064a\u0627"]:
            scoped = self._filter_country_rows(query, chunks)
            focused = [
                selected for chunk in scoped
                if (selected := self._focused_study_requirement_chunk(chunk)) is not None
            ]
            return self._rank_study_requirements_chunks(focused)

        if question_type in topic_terms:

            terms = topic_terms[question_type]

            relevant_chunks = []

            for chunk in chunks:
                text = chunk.get("text", "").lower()

                if any(
                    term.lower() in text
                    for term in terms
                ):
                    relevant_chunks.append(chunk)

            # Keep the original passages for established topic filters when
            # OCR wording prevents a match. Cost, insurance, and financial proof
            # are strict: unrelated same-country passages are not evidence.
            if relevant_chunks:
                chunks = relevant_chunks
            elif question_type in {"health_insurance", "study_cost", "financial_proof"}:
                return []
            elif question_type == "study_requirements":
                return chunks

            chunks = self._filter_country_rows(query, chunks)

            if question_type == "health_insurance":
                scoped_chunks = []
                for chunk in chunks:
                    relevant_text = self._extract_health_insurance_text(
                        chunk.get("text", ""),
                        self.HEALTH_INSURANCE_CONTEXT_TERMS,
                    )
                    if relevant_text:
                        scoped_chunk = dict(chunk)
                        scoped_chunk["text"] = relevant_text
                        scoped_chunks.append(scoped_chunk)
                return scoped_chunks

            if question_type == "financial_proof":
                scoped_chunks = []
                for chunk in chunks:
                    relevant_text = self._extract_financial_proof_text(
                        chunk.get("text", ""),
                        self.FINANCIAL_PROOF_CONTEXT_TERMS,
                    )
                    if relevant_text:
                        scoped_chunk = dict(chunk)
                        scoped_chunk["text"] = relevant_text
                        scoped_chunks.append(scoped_chunk)
                return scoped_chunks

            if question_type == "study_requirements":
                trimmed_chunks = [
                    self._trim_non_requirement_sections(chunk)
                    for chunk in chunks
                ]
                return self._rank_study_requirements_chunks(trimmed_chunks)

            if question_type in {"admission", "preparatory"}:
                return [
                    self._trim_non_admission_sections(chunk)
                    for chunk in chunks
                ]

            if question_type == "documents" and self._detect_countries(query):
                countries = self._detect_countries(query)
                if countries != ["\u0623\u0644\u0645\u0627\u0646\u064a\u0627"]:
                    checklist_chunks = []
                    for chunk in chunks:
                        # The page 38 matrix summarizes language, cost and
                        # visa data; it is not documentary checklist evidence.
                        if (chunk.get("metadata") or {}).get("page") == 38:
                            continue
                        extracted = self._extract_document_checklist_text(
                            chunk.get("text", "")
                        )
                        if extracted:
                            country = self.COUNTRY_NAMES_EN.get(countries[0], countries[0])
                            if country == "Italy":
                                page = (chunk.get("metadata") or {}).get("page")
                                if page == 26:
                                    extracted = "\n".join(
                                        part for part in extracted.splitlines()
                                        if "universitaly" in part.casefold()
                                        or "cimea" in part.casefold()
                                        or "dichiarazione di valore" in part.casefold()
                                        or "financial proof (separate)" in part.casefold()
                                    )
                                    if not extracted:
                                        continue
                            scoped_chunk = dict(chunk)
                            scoped_chunk["text"] = extracted
                            checklist_chunks.append(scoped_chunk)
                    return checklist_chunks

            if question_type == "study_cost":
                scoped_chunks = []
                for chunk in chunks:
                    relevant_text = self._extract_relevant_topic_text(
                        chunk.get("text", ""),
                        self.STUDY_COST_CONTEXT_TERMS,
                    )
                    if not relevant_text:
                        continue
                    lines = [
                        line for line in relevant_text.splitlines()
                        if (
                            re.search(r"\d", line)
                            or any(
                                marker in line.casefold()
                                for marker in (
                                    "tuition", "contribution", "living",
                                    "housing", "accommodation", "بدون مصاريف",
                                    "مصاريف", "مساهمة", "معيشة", "سكن",
                                )
                            )
                        )
                        and not (
                            not re.search(r"\d", line)
                            and line.strip() in {
                                "رسوم التأشيرة ورسوم مركز التقديم",
                                "المعيشة والسكن",
                            }
                        )
                    ]
                    if lines:
                        scoped_chunk = dict(chunk)
                        scoped_chunk["text"] = "\n".join(lines)
                        scoped_chunks.append(scoped_chunk)
                return scoped_chunks

            return chunks

        # -----------------------------------------
        # Housing
        # -----------------------------------------
        if question_type == "housing":

            housing_terms = [
                "السكن الجامعي",
                "شقة مشتركة",
                "غرفة في",
                "الإيجار",
                "studentenwerk",
                "accommodation",
                "housing",
                "rent",
            ]

            housing_chunks = [
                chunk for chunk in chunks
                if any(
                    term in chunk.get("text", "").lower()
                    for term in housing_terms
                )
            ]

            if housing_chunks:
                chunks = housing_chunks

            return self._filter_country_rows(query, chunks)

        # -----------------------------------------
        # Visa
        # -----------------------------------------
        if question_type == "visa":

            countries = self._detect_countries(query)
            if countries and countries != ["\u0623\u0644\u0645\u0627\u0646\u064a\u0627"]:
                detailed_chunks = []
                for chunk in chunks:
                    page = (chunk.get("metadata") or {}).get("page")
                    try:
                        page = int(page)
                    except (TypeError, ValueError):
                        page = None
                    if page != 14:
                        detailed_chunks.append(chunk)
                if detailed_chunks:
                    chunks = detailed_chunks
            visa_chunks = []

            for chunk in chunks:
                metadata = chunk.get("metadata", {})
                page = metadata.get("page")
                try:
                    page = int(page)
                except (TypeError, ValueError):
                    page = None

                text = chunk.get("text", "")
                lower = text.lower()

                if countries:
                    if countries == ["\u0623\u0644\u0645\u0627\u0646\u064a\u0627"]:
                        if page not in {14, 24, 38}:
                            continue
                    else:
                        country_match = any(
                            alias.lower() in lower
                            for country in countries
                            for alias in self.COUNTRY_ALIASES.get(country, [])
                        )
                        if not country_match:
                            continue
                elif not any(term.lower() in lower for term in self.VISA_TERMS):
                    continue

                if page == 38 and countries and countries != ["\u0623\u0644\u0645\u0627\u0646\u064a\u0627"]:
                    # Poland's detailed page 32 visa section has the complete
                    # financial rule; the compressed matrix repeats it with
                    # OCR debris, so prefer the full labeled source passage.
                    if (
                        self.COUNTRY_NAMES_EN.get(countries[0]) == "Poland"
                        and any(
                            (candidate.get("metadata") or {}).get("page") == 32
                            for candidate in chunks
                        )
                    ):
                        continue
                    visa_text = self._extract_visa_summary_financial_proof(text)
                elif countries and countries != ["\u0623\u0644\u0645\u0627\u0646\u064a\u0627"]:
                    visa_text = self._extract_visa_section(text)
                    if not visa_text:
                        lower_text = text.casefold()
                        continuation_markers = (
                            "\u0628\u0639\u062f \u0627\u0644\u0648\u0635\u0648\u0644",
                            "\u0627\u0644\u0645\u0639\u064a\u0634\u0629 \u0648\u0627\u0644\u0633\u0643\u0646",
                            "\u0627\u0644\u0634\u063a\u0644 \u0623\u062b\u0646\u0627\u0621 \u0627\u0644\u062f\u0631\u0627\u0633\u0629",
                            "\u0627\u0644\u062e\u0644\u0627\u0635\u0629 \u0644\u0648\u0644\u064a \u0627\u0644\u0623\u0645\u0631",
                        )
                        if any(marker in lower_text for marker in continuation_markers):
                            continue
                        if not re.search(
                            r"e-konsulat|passport|financial proof|proof of funds|"
                            r"\u062c\u0648\u0627\u0632|\u0625\u062b\u0628\u0627\u062a \u0645\u0627\u0644\u064a|"
                            r"\u0627\u0644\u0623\u0648\u0631\u0627\u0642|\u0627\u0644\u0642\u0628\u0648\u0644",
                            lower_text,
                            re.IGNORECASE,
                        ):
                            continue
                        visa_text = self._extract_visa_relevant_text(text)
                else:
                    visa_text = self._extract_visa_relevant_text(text)

                if not visa_text:
                    continue
                cleaned_chunk = dict(chunk)
                cleaned_chunk["text"] = visa_text
                visa_chunks.append(cleaned_chunk)
            return visa_chunks

        # -----------------------------------------
        # Tuition and budget
        # -----------------------------------------
        is_monthly = self._is_monthly_living_query(query)
        is_private = self._is_private_tuition_query(query)
        is_public = self._is_public_tuition_query(query)
        is_budget = self._is_total_budget_query(query)

        if not is_monthly:

            if is_private or is_public:

                tuition_chunks = [
                    chunk for chunk in chunks
                    if any(
                        term.lower() in chunk.get(
                            "text", ""
                        ).lower()
                        for term in self.TUITION_CONTEXT_TERMS
                    )
                ]

                if tuition_chunks:
                    chunks = tuition_chunks

                return self._filter_country_rows(query, chunks)

            if is_budget:
                return self._filter_country_rows(query, chunks)

            return chunks

        # -----------------------------------------
        # Monthly living costs
        # -----------------------------------------
        monthly_terms = [
            "المعيشة",
            "شهريا",
            "شهرياً",
            "شهري",
            "monthly",
            "living cost",
            "living expenses",
        ]

        monthly_chunks = [
            chunk for chunk in chunks
            if any(
                term in chunk.get("text", "").lower()
                for term in monthly_terms
            )
        ]

        if monthly_chunks:
            chunks = monthly_chunks

        return self._filter_country_rows(query, chunks)


    def _build_safe_prompt(self, query, selected_chunks):
        """
        Build a strict prompt that tells the LLM to answer only what was
        asked and never import facts from another country.
        """

        language = self._query_language(query)
        countries = self._detect_countries(query)
        country_label = self._country_label(countries, language)

        country_instruction = ""

        if len(countries) == 1:
            if language == "ar":
                country_instruction = (
                    f"الدولة المطلوبة في السؤال هي: {countries[0]}.\n"
                    "- استخدم معلومات هذه الدولة فقط، ولا تذكر أرقامًا أو شروطًا تخص دولة أخرى.\n"
                    "- إذا لم توجد معلومة مطلوبة لهذه الدولة في المصادر، قل إنها غير موجودة في المستندات."
                )
            else:
                country_instruction = (
                    f"Target country: {country_label}. Use facts for {country_label} only; "
                    "never import figures or conditions from other countries."
                )

        if language == "ar":
            scope_instruction = (
                "قواعد الإجابة:\n"
                "- أجب عن السؤال نفسه فقط بالعربية في نقاط موجزة.\n"
                "- إذا كان السؤال عامًا عن التكلفة، لخّص الفئات ذات الصلة في المصادر كلٌّ على حدة مع إبقاء الأمثلة منفصلة دون حساب إجمالي غير مدعوم.\n"
                "- حافظ على نطاق كل رقم وفئته ومدته كما وردت في المصدر ولا تضف مدة غير مذكورة مثل \"سنويًا\".\n"
                "- استخدم المقاطع ذات الصلة بالسؤال فقط؛ اشتراك الدولة أو المستند وحده لا يجعل المعلومة ذات صلة."
            )
            if self._classify_question(query) == "visa":
                scope_instruction += (
                    "\n- اعرض كل بند في قائمة التأشيرة التي يذكرها المصدر؛ لا تختزل الإجابة في رقم واحد. "
                    "افصل رسوم التأشيرة عن الإثبات المالي والتأمين، وضع مدة معالجة الطلب في بند مستقل. "
                    "انقل العملة مع كل مبلغ كما وردت."
                )
            elif self._classify_question(query) == "documents":
                scope_instruction += (
                    "\n- اذكر كل المستندات والإجراءات السابقة للتأشيرة التي يسردها المصدر، "
                    "بما فيها التوثيق والترجمة. افصل الإثبات المالي عن بقية المستندات واذكر كشف الحساب كدليل مالي."
                )
        else:
            scope_instruction = (
                "Answer in English only using concise bullets.\n"
                "- إذا كان السؤال عامًا عن التكلفة، لخّص الفئات ذات الصلة في المصادر كلٌّ على حدة.\n"
                "- Keep categories, exceptions, and individual examples separate; never invent totals or time periods."
            )
            if self._classify_question(query) == "visa":
                scope_instruction += (
                    "\n- Include every visa checklist item stated in the evidence; do not reduce the answer to one number. "
                    "Keep visa fees, financial proof, insurance, and processing time in separate labeled bullets. "
                    "Preserve each amount with its source currency."
                )
            elif self._classify_question(query) == "documents":
                scope_instruction += (
                    "\n- Include all required documents and pre-enrolment/authentication steps in the evidence. "
                    "Keep financial proof separate from the document checklist, and include bank statement evidence."
                )

        prompt_started = time.perf_counter()
        base_prompt = self.prompt_builder.build(
            query=query,
            retrieved_chunks=selected_chunks
        )

        sections = [scope_instruction]
        if country_instruction:
            sections.append(country_instruction)
        sections.append(base_prompt)
        prompt = "\n\n".join(sections)
        logger.info(
            "context_construction elapsed_seconds=%.3f "
            "selected_chunks=%d prompt_chars=%d",
            time.perf_counter() - prompt_started,
            len(selected_chunks),
            len(prompt),
        )
        return prompt

    @staticmethod
    def _checklist_coverage_markers(topic):
        common = [
            (("جواز", "passport"), ("passport", "جواز")),
            (("صورة", "صور", "photograph", "photo"), ("photo", "photograph", "صورة", "صور")),
            (("إثبات سكن", "سكن مؤكد", "accommodation"), ("accommodation", "سكن")),
            (("تأمين", "insurance"), ("insurance", "تأمين")),
            (("خطاب القبول", "خطاب تسجيل الجامعة", "admission letter"), ("admission", "university registration", "قبول", "تسجيل الجامعة")),
            (("شهادة لغة", "اللغة", "language certificate"), ("language", "لغة", "b2", "ielts")),
            (("15 hours", "15 ساعة", "15 hours of study"), ("15 hours", "15 ساعة", "study hours")),
            (("شركة إسبانية", "spanish provider", "accepted provider"), ("provider", "شركة", "مزود")),
            (("كشف حساب", "bank statement"), ("bank statement", "كشف حساب", "financial", "funds", "مالي")),
            (("إثبات مالي", "الإثبات المالي", "financial proof", "proof of funds"), ("financial", "funds", "إثبات مالي", "الإثبات المالي")),
            (("إثبات دفع", "tuition payment", "proof of tuition payment"), ("tuition", "payment", "دفع")),
            (("الشهادات السابقة", "شهادات الدراسة", "previous education", "certificates"), ("certificate", "education", "شهادة", "الشهادات")),
            (("مترجم", "ترجمة", "translated", "translation"), ("translated", "translation", "ترجمة", "مترجم")),
            (("موثق", "توثيق", "authenticated", "authentication"), ("authenticated", "authentication", "توثيق", "موثق")),
            (("universitaly",), ("universitaly",)),
            (("cimea", "dichiarazione di valore", "إعلان القيمة"), ("cimea", "dichiarazione", "إعلان القيمة")),
            (("شهادة ميلاد", "birth certificate"), ("birth certificate", "شهادة ميلاد")),
            (("قيد عائلي", "family registration"), ("family", "قيد عائلي")),
            (("تذكرة", "flight ticket"), ("ticket", "تذكرة", "flight")),
        ]
        if topic == "visa":
            common.extend([
                (("القاصر", "القاصرين", "minor", "minors"), ("minor", "parental consent", "birth certificate", "قاصر", "موافقة الوالدين", "شهادة ميلاد")),
                (("e-konsulat",), ("e-konsulat",)),
                (("universitaly",), ("universitaly",)),
                (("cimea", "dichiarazione di valore", "إعلان القيمة"), ("cimea", "dichiarazione", "إعلان القيمة")),
                (("قيد عائلي", "family registration"), ("family", "قيد عائلي")),
                (("تذكرة", "return ticket", "flight ticket"), ("ticket", "تذكرة", "flight")),
                (("سجل المسافرين", "travel history"), ("travel history", "سجل المسافرين")),
                (("قرار الاعتراف", "recognition decision"), ("recognition", "الاعتراف")),
            ])
        return common

    @staticmethod
    def _visa_evidence_groups(chunks):
        groups = {"fee": [], "funds": [], "insurance": [], "other": []}
        for chunk in chunks:
            text = chunk.get("text", "")
            # OCR commonly transposes the alif in the Arabic spelling of dollar.
            text = text.replace("دوالر", "دولار")
            visa_heading = re.search(
                r"\u0627\u0644\u062a\u0623\u0634\u064a\u0631\u0629\s+\u0645\u0646\s+\u0627\u0644\u0642\u0627\u0647\u0631\u0629|visa\s+from\s+cairo",
                text,
                re.IGNORECASE,
            )
            if visa_heading:
                text = text[visa_heading.start():]
            if "|" in text and (chunk.get("metadata") or {}).get("page") == 38:
                segments = re.split(r"\s*\|\s*", text)
            else:
                segments = re.split(r"\s*[\u2022]\s*", text)
            for segment in segments:
                category_segments = re.split(
                    r"(?=(?:\u0625\u062b\u0628\u0627\u062a\s+\u0645\u0627\u0644\u064a|"
                    r"\u0627\u0644\u0625\u062b\u0628\u0627\u062a\s+\u0627\u0644\u0645\u0627\u0644\u064a|"
                    r"\u0627\u0625\u0644\u062b\u0628\u0627\u062a\s+\u0627\u0644\u0645\u0627\u0644\u064a|"
                    r"financial proof|proof of funds|health insurance|travel insurance|"
                    r"\u062a\u0623\u0645\u064a\u0646(?:\s+\u0635\u062d\u064a|\s+\u0633\u0641\u0631)?))",
                    segment,
                    flags=re.IGNORECASE,
                )
                for segment in category_segments:
                    segment = re.sub(r"\s+", " ", segment).strip()
                    if not segment:
                        continue
                    lowered = segment.casefold()
                    if any(marker in lowered for marker in (
                    "\u0625\u062b\u0628\u0627\u062a \u0645\u0627\u0644\u064a",
                    "\u0627\u0644\u0625\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a",
                    "\u0627\u0625\u0644\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a",
                    "financial proof", "proof of funds",
                    )):
                        groups["funds"].append(segment)
                    elif any(marker in lowered for marker in (
                    "\u062a\u0623\u0645\u064a\u0646 \u0635\u062d\u064a", "\u062a\u0623\u0645\u064a\u0646 \u0633\u0641\u0631",
                    "\u062a\u0623\u0645\u064a\u0646", "health insurance", "travel insurance",
                    )):
                        groups["insurance"].append(segment)
                    elif any(marker in lowered for marker in (
                    "\u0631\u0633\u0648\u0645", "visa fee", "visa fees", "bls", "e-konsulat",
                    )):
                        groups["fee"].append(segment)
                    else:
                        groups["other"].append(segment)
        return groups

    def _visa_numeric_claims_are_grounded(self, answer, chunks):
        answer = self._separate_answer_categories(answer)
        source_groups = self._visa_evidence_groups(chunks)
        category_markers = {
            "funds": ("financial proof", "proof of funds", "financial requirement", "\u0625\u062b\u0628\u0627\u062a \u0645\u0627\u0644\u064a", "\u0627\u0644\u0625\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a", "\u0627\u0625\u0644\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a"),
            "insurance": ("health insurance", "travel insurance", "insurance coverage", "\u0627\u0644\u062a\u0623\u0645\u064a\u0646 \u0627\u0644\u0635\u062d\u064a", "\u062a\u0623\u0645\u064a\u0646 \u0635\u062d\u064a", "\u062a\u0623\u0645\u064a\u0646 \u0633\u0641\u0631"),
            "fee": ("visa fee", "application fee", "fee:", "\u0631\u0633\u0648\u0645 \u0627\u0644\u062a\u0623\u0634\u064a\u0631\u0629", "\u0631\u0633\u0648\u0645 \u0627\u0644\u0641\u064a\u0632\u0627", "\u0627\u0644\u0631\u0633\u0648\u0645", "\u0631\u0633\u0648\u0645"),
        }
        currency_re = re.compile(
            r"(?:(\$|\u20ac|\u00a3|USD|EUR|PLN|EGP|GBP)\s*(\d[\d,. ]*)|(\d[\d,. ]*)\s*(USD|EUR|PLN|EGP|GBP|dollars?|euros?|(?:egyptian\s+)?pounds?|zloty|z\u0142|\u062f\u0648\u0644\u0627\u0631|\u062f\u0648\u0627\u0644\u0631|\u064a\u0648\u0631\u0648|\u0632\u0644\u0648\u062a\u064a|\u062c\u0646\u064a\u0647(?:\s+\u0645\u0635\u0631\u064a)?))",
            re.IGNORECASE,
        )
        for line in (answer or "").splitlines():
            lowered = line.casefold()
            category = next((name for name, markers in category_markers.items() if any(marker in lowered for marker in markers)), None)
            if category is None:
                continue
            source_text = " ".join(source_groups[category]).casefold()
            for match in currency_re.finditer(line):
                amount = match.group(2) or match.group(3)
                amount = amount.rstrip("., ")
                normalized_amount = re.sub(r"[,\s]", "", re.sub(r"(?<=\d)\.\s+(?=\d)", ".", amount))
                if normalized_amount and normalized_amount not in self._normalize_numeric_text(source_text):
                    return False
                currency = (match.group(1) or match.group(4) or "").casefold()
                if currency in {"$", "usd", "dollar", "dollars", "\u062f\u0648\u0644\u0627\u0631", "\u062f\u0648\u0627\u0644\u0631"}:
                    if not any(term in source_text for term in ("usd", "dollar", "\u062f\u0648\u0644\u0627\u0631", "\u062f\u0648\u0627\u0644\u0631", "$")):
                        return False
                elif currency in {"\u20ac", "eur", "euro", "euros", "\u064a\u0648\u0631\u0648"}:
                    if not any(term in source_text for term in ("eur", "euro", "\u064a\u0648\u0631\u0648", "\u20ac")):
                        return False
                elif currency in {"pln", "zloty", "z\u0142", "\u0632\u0644\u0648\u062a\u064a"}:
                    if not any(term in source_text for term in ("pln", "zloty", "z\u0142", "\u0632\u0644\u0648\u062a\u064a")):
                        return False
                elif currency in {"egp", "gbp", "pound", "pounds", "egyptian pound", "egyptian pounds", "\u00a3", "\u062c\u0646\u064a\u0647", "\u062c\u0646\u064a\u0647 \u0645\u0635\u0631\u064a"}:
                    if not any(term in source_text for term in (currency, "\u062c\u0646\u064a\u0647", "\u00a3", "gbp", "egp")):
                        return False

        # Every currency amount in a visa-specific source category must survive
        # generation under the same category; this catches dropped fees as well
        # as fee/funds/insurance label swaps.
        answer_by_category = {name: [] for name in category_markers}
        for line in (answer or "").splitlines():
            lowered = line.casefold()
            category = next(
                (name for name, markers in category_markers.items()
                 if any(marker in lowered for marker in markers)),
                None,
            )
            if category:
                answer_by_category[category].append(line)
        for category, evidence_lines in source_groups.items():
            if category not in answer_by_category:
                continue
            answer_category_text = " ".join(answer_by_category[category]).casefold()
            normalized_answer_category = self._normalize_numeric_text(answer_category_text)
            for match in currency_re.finditer(" ".join(evidence_lines)):
                amount = match.group(2) or match.group(3)
                amount = amount.rstrip("., ")
                normalized_amount = re.sub(
                    r"[,\s]", "", re.sub(r"(?<=\d)\.\s+(?=\d)", ".", amount)
                )
                currency = (match.group(1) or match.group(4) or "").casefold()
                if normalized_amount and normalized_amount not in normalized_answer_category:
                    return False
                expected_currency_terms = {
                    "$": ("$", "usd", "dollar", "\u062f\u0648\u0644\u0627\u0631"),
                    "usd": ("$", "usd", "dollar", "\u062f\u0648\u0644\u0627\u0631"),
                    "dollar": ("$", "usd", "dollar", "\u062f\u0648\u0644\u0627\u0631"),
                    "dollars": ("$", "usd", "dollar", "\u062f\u0648\u0644\u0627\u0631"),
                    "\u062f\u0648\u0644\u0627\u0631": ("$", "usd", "dollar", "\u062f\u0648\u0644\u0627\u0631"),
                    "\u062f\u0648\u0644\u0627\u0631": ("$", "usd", "dollar", "\u062f\u0648\u0644\u0627\u0631"),
                    "\u062f\u0648\u0627\u0644\u0631": ("$", "usd", "dollar", "\u062f\u0648\u0627\u0644\u0631"),
                    "\u20ac": ("\u20ac", "eur", "euro", "\u064a\u0648\u0631\u0648"),
                    "eur": ("\u20ac", "eur", "euro", "\u064a\u0648\u0631\u0648"),
                    "euro": ("\u20ac", "eur", "euro", "\u064a\u0648\u0631\u0648"),
                    "euros": ("\u20ac", "eur", "euro", "\u064a\u0648\u0631\u0648"),
                    "\u064a\u0648\u0631\u0648": ("\u20ac", "eur", "euro", "\u064a\u0648\u0631\u0648"),
                    "pln": ("pln", "zloty", "z\u0142", "\u0632\u0644\u0648\u062a\u064a"),
                    "zloty": ("pln", "zloty", "z\u0142", "\u0632\u0644\u0648\u062a\u064a"),
                    "z\u0142": ("pln", "zloty", "z\u0142", "\u0632\u0644\u0648\u062a\u064a"),
                    "\u0632\u0644\u0648\u062a\u064a": ("pln", "zloty", "z\u0142", "\u0632\u0644\u0648\u062a\u064a"),
                }.get(currency, (currency,))
                if not any(term in answer_category_text for term in expected_currency_terms):
                    return False

        # The Spanish source attaches the EUR 7,200 cap to a maximum of
        # twelve months. A shared numeric value is not enough: preserve that
        # period and reject answers that label the cap as monthly.
        joined_source = re.sub(r"\s+", " ", " ".join(
            chunk.get("text", "") for chunk in chunks
        )).casefold()
        cap_values = [
            re.sub(r"[,\s]", "", match.group(1))
            for match in re.finditer(
                r"(?:\u062d\u062f\s+\u0623\u0642\u0635\u0649|up\s+to)\s*([\d, ]+)", joined_source
            )
        ]
        cap_values = [value for value in cap_values if value.isdigit() and int(value) > 12]
        cap = max(cap_values, key=int) if cap_values else None
        if cap and re.search(r"(?:600\s*\u064a\u0648\u0631\u0648\s*\u0634\u0647\u0631\u064a\u0627|600\s*eur\s*(?:per\s+month|monthly)|600\s*eur/month)", joined_source):
            answer_text = re.sub(r"\s+", " ", answer or "").casefold()
            cap_token = (
                re.escape(cap[:-3]) + r"[,\s]*" + re.escape(cap[-3:])
                if len(cap) > 3
                else re.escape(cap)
            )
            source_has_twelve_month_period = bool(re.search(
                r"(?:12\s*months?|12-month|\u0644\u0645\u062f\u0629\s+12\s+\u0634\u0647\u0631\w*|\u062d\u062f\s+\u0623\u0642\u0635\u0649\s+12\s+\u0634\u0647\u0631\w*)",
                joined_source,
            ))
            for line in answer_text.splitlines():
                cap_match = re.search(rf"(?<!\d){cap_token}(?!\d)", line)
                if not cap_match:
                    continue
                amount_context = line[cap_match.end():cap_match.end() + 40]
                if re.search(r"(?:per\s+month|monthly|/month|\u0634\u0647\u0631\u064a\u0627|\u0634\u0647\u0631\u064a\u064b\u0627)", amount_context):
                    return False
                period_context = line[cap_match.end():cap_match.end() + 80]
                if source_has_twelve_month_period and not re.search(
                    r"(?:12\s*months?|12-month|for\s+a\s+year|per\s+year|annually|annual|\u0633\u0646\u0629|\u0639\u0627\u0645|12\s*\u0634\u0647\u0631\w*)",
                    period_context,
                ):
                    return False
        return True

    @staticmethod
    def _spain_visa_required_items_are_covered(answer, source_text):
        """Require Spain tuition payment and weekly study evidence when sourced."""
        source = re.sub(r"\s+", " ", source_text or "").casefold()
        output = re.sub(r"\s+", " ", answer or "").casefold()
        tuition_source = bool(re.search(
            r"(?:tuition\s+payment|proof\s+of\s+tuition|\u0625\u062b\u0628\u0627\u062a\s+\u062f\u0641\u0639.{0,50}\u0627\u0644\u062c\u0627\u0645\u0639\u0629)",
            source,
        ))
        tuition_answer = bool(re.search(
            r"(?:tuition.{0,30}payment|payment.{0,30}tuition|\u0625\u062b\u0628\u0627\u062a\s+\u062f\u0641\u0639.{0,50}\u0627\u0644\u062c\u0627\u0645\u0639\u0629)",
            output,
        ))
        study_source = bool(re.search(
            r"15\s*(?:hours?|\u0633\u0627\u0639\u0629).{0,35}(?:week|weekly|\u0623\u0633\u0628\u0648\u0639)",
            source,
        ))
        study_answer = bool(re.search(
            r"15\s*(?:hours?|\u0633\u0627\u0639\u0629).{0,35}(?:week|weekly|\u0623\u0633\u0628\u0648\u0639)",
            output,
        ))
        if tuition_source and not tuition_answer:
            return False
        if study_source and not study_answer:
            return False
        return True

    def _checklist_answer_is_complete(self, answer, chunks, topic):
        # OCR often inserts line breaks between a number and its unit or within
        # a checklist phrase (e.g. "15\nساعة"). Normalize whitespace before
        # coverage matching so those source facts remain detectable.
        source_text = re.sub(
            r"\s+", " ", " ".join(chunk.get("text", "") for chunk in chunks)
        ).casefold()
        answer_text = re.sub(r"\s+", " ", answer or "").casefold()
        for source_markers, answer_markers in self._checklist_coverage_markers(topic):
            if topic == "visa" and any(
                marker in source_markers for marker in ("passport", "جواز")
            ):
                # A passport being returned after processing is not evidence
                # that passport documentation is part of the checklist.
                passport_required = any(marker in source_text for marker in (
                    "valid passport", "passport valid", "جواز ساري", "جواز صالح",
                    "passport and photographs", "passport and photo",
                ))
                if not passport_required:
                    continue
            if any(marker in source_text for marker in source_markers) and not any(
                marker in answer_text for marker in answer_markers
            ):
                return False
        if topic == "visa":
            if not self._spain_visa_required_items_are_covered(answer, source_text):
                return False
            if not self._visa_numeric_claims_are_grounded(answer, chunks):
                return False
        elif topic == "documents" and not self._document_category_amounts_are_covered(answer, chunks):
            return False
        return True

    @staticmethod
    def _document_category_amounts_are_covered(answer, chunks):
        """Require amounts explicitly attached to insurance or funds to survive synthesis."""
        source_segments = []
        for chunk in chunks:
            clean_text = re.sub(r"\s+", " ", chunk.get("text", ""))
            source_segments.extend(re.split(r"\s*[•]\s*|(?<!\d)\.\s+(?=[^\d])", clean_text))
        source_segments = [segment.casefold() for segment in source_segments if segment.strip()]
        answer_lines = (answer or "").splitlines()
        amount_currency = re.compile(
            r"(?:([$\u20ac\u00a3])\s*(\d[\d,. ]*)|"
            r"(\d[\d,. ]*)\s*(EUR|USD|PLN|EGP|GBP|euros?|dollars?|"
            r"zloty|z\u0142|\u064a\u0648\u0631\u0648|\u062f\u0648\u0644\u0627\u0631|"
            r"\u0632\u0644\u0648\u062a\u064a))",
            re.IGNORECASE,
        )

        def normalized_claims(text):
            claims = set()
            for match in amount_currency.finditer(text):
                amount = re.sub(r"[,.\s]", "", match.group(2) or match.group(3))
                currency = (match.group(1) or match.group(4) or "").casefold()
                if currency in {"€", "eur", "euro", "euros", "يورو"}:
                    currency = "eur"
                elif currency in {"$", "usd", "dollar", "dollars", "دولار"}:
                    currency = "usd"
                elif currency in {"pln", "zloty", "zł", "زلوتي"}:
                    currency = "pln"
                claims.add((amount, currency))
            return claims

        categories = (
            (("insurance", "تأمين", "التأمين"), ("insurance", "تأمين", "التأمين")),
            (("financial proof", "proof of funds", "إثبات مالي", "الإثبات المالي"),
             ("financial", "funds", "إثبات مالي", "الإثبات المالي")),
        )
        for source_terms, answer_terms in categories:
            for segment in source_segments:
                if not any(term in segment for term in source_terms):
                    continue
                required = normalized_claims(segment)
                if not required:
                    continue
                answer_context = " ".join(
                    line for line in answer_lines
                    if any(term in line.casefold() for term in answer_terms)
                )
                if not required.issubset(normalized_claims(answer_context)):
                    return False
        return True

    def _format_checklist_evidence_fallback(self, chunks, language, topic):
        terms = tuple(
            marker
            for source_markers, _ in self._checklist_coverage_markers(topic)
            for marker in source_markers
        )
        terms += (
            "e-konsulat", "universitaly", "cimea", "رسوم التأشيرة",
            "رسوم الفيزا", "الأوراق:", "المستندات المطلوبة", "شهادة لغة",
            "سجل المسافرين", "القرار خلال", "processing time",
        )
        fragments = []
        seen = set()
        for chunk in chunks:
            text = self._clean_pdf_cost_text(chunk.get("text", ""))
            text = re.sub(r"\s+", " ", text).strip()
            replacements = (
                ("قي عائلي", "قيد عائلي"),
                ("د خطاب التسجيل المبدئي", "خطاب التسجيل المبدئي"),
                ("تقب ل", "تقبل"),
                ("تين إثبات سكن", "إثبات سكن"),
                ("خالل", "خلال"),
                ("مواف قة", "موافقة"),
                ("الميالد", "الميلاد"),
                ("للم سافر ألول مرة", "للمسافر لأول مرة"),
                ("إعالن القيمة", "إعلان القيمة"),
                ("آلخر", "لآخر"),
                ("ب موعد", "بموعد"),
                ('أو" إعلان القيمة"', "أو إعلان القيمة"),
                ("Dichiarazione di Valore )", "Dichiarazione di Valore)"),
            )
            for old, new in replacements:
                text = text.replace(old, new)
            text = re.sub(r"(?<=\d)\.\s+(?=\d)", ".", text)
            text = re.sub(r"\s+[أا]$", "", text)
            page = (chunk.get("metadata") or {}).get("page")
            if not text or not any(term.casefold() in text.casefold() for term in terms):
                continue
            for part in re.split(r"\s*\u2022\s*", text):
                part = part.strip(" \t\r\n-;•")
                if not part:
                    continue
                segments = re.split(
                    r"(?=(?:\u0627\u0644\u0642\u0631\u0627\u0631\s+\u062e\u0644\u0627\u0644|"
                    r"\u0648\u0627\u0644\u062c\u0648\u0627\u0632\s+\u0628\u064a\u062a\u0631\u062f\s+\u0628\u0639\u062f))",
                    part,
                )
                for segment in segments:
                    segment = segment.strip()
                    if not segment:
                        continue
                    if re.match(r"\u0627\u0644\u0642\u0631\u0627\u0631\s+\u062e\u0644\u0627\u0644", segment):
                        segment = "\u0645\u062f\u0629 \u0645\u0639\u0627\u0644\u062c\u0629 \u0627\u0644\u0637\u0644\u0628: " + segment
                    elif re.match(r"\u0648\u0627\u0644\u062c\u0648\u0627\u0632\s+\u0628\u064a\u062a\u0631\u062f\s+\u0628\u0639\u062f", segment):
                        segment = "\u0645\u0648\u0639\u062f \u0627\u0633\u062a\u0631\u062f\u0627\u062f \u0627\u0644\u062c\u0648\u0627\u0632: " + segment
                    key = segment.casefold()
                    if key in seen:
                        continue
                    seen.add(key)
                    citation = f" (p. {page})" if page is not None else ""
                    fragments.append(f"- {segment}{citation}")

        if not fragments:
            return None
        heading = (
            "مقتطفات بنود المستندات والتأشيرة من الدليل (بالصياغة الأصلية):"
            if language == "ar"
            else "Relevant document and visa checklist excerpts from the guide (original wording):"
        )
        return "\n".join([heading, *fragments])

    @staticmethod
    def _clean_pdf_cost_text(text):
        cleaned = re.sub(r"[^\S\r\n]+", " ", text or "").strip()
        cleaned = re.sub(r"(?<=\d),\s+(?=\d{3}\b)", ",", cleaned)
        replacements = (
            ("اال", "الا"),
            ("األ", "الأ"),
            ("اإل", "الإ"),
            ("بد ون", "بدون"),
            ("الواليات", "الولايات"),
            ("المواصالت", "المواصلات"),
            ("األسرة", "الأسرة"),
            ("دوالر", "دولار"),
        )
        for old, new in replacements:
            cleaned = cleaned.replace(old, new)
        return cleaned

    @staticmethod
    def _normalize_numeric_text(text):
        return re.sub(r"(?<=\d)[\s,]+(?=\d)", "", (text or "").casefold())

    @classmethod
    def _extract_currency_numbers(cls, text):
        cleaned = cls._clean_pdf_cost_text(text)
        numbers = []
        patterns = (
            r"(?:€|\$)\s*(\d[\d,]*(?:\.\d+)?)(?:\s*[-–—]\s*(?:€|\$)?\s*(\d[\d,]*(?:\.\d+)?))?",
            r"(\d[\d,]*(?:\.\d+)?)(?:\s*(?:[-–—]|لـ|إلى|to)\s*(\d[\d,]*(?:\.\d+)?))?\s*(?:€|\$|EUR|USD|PLN|يورو|دولار|زلوتي)",
        )
        for pattern in patterns:
            for match in re.finditer(pattern, cleaned, re.IGNORECASE):
                for group in match.groups():
                    if not group:
                        continue
                    normalized = group.replace(",", "")
                    if normalized in {"2021", "2026", "2027", "2028"}:
                        continue
                    if normalized not in numbers:
                        numbers.append(normalized)
        return numbers

    @staticmethod
    def _answer_matches_language(answer_text, language):
        cleaned = re.sub(
            r"\b(?:sperrkonto|studienkolleg|feststellungsprüfung|feststellungspruefung|"
            r"tlscontact|uni-assist|videx|studentenwerk|ausländerbehörde|"
            r"ielts|toefl|dsh-2|dsh|testdaf|aps|eur|usd|pln|schengen|b1|b2|c1|t|g)\b",
            " ",
            answer_text or "",
            flags=re.IGNORECASE,
        )
        arabic_chars = len(re.findall(r"[\u0600-\u06FF]", cleaned))
        latin_chars = len(re.findall(r"[a-zA-Z]", cleaned))
        if language == "ar":
            return arabic_chars > latin_chars
        return latin_chars >= arabic_chars

    def _study_cost_answer_covers_evidence(self, answer, chunks, language=None):
        source_text = "\n".join(
            self._clean_pdf_cost_text(chunk.get("text", "")).casefold()
            for chunk in chunks
        )
        answer_text = self._clean_pdf_cost_text(answer).casefold()

        if language is not None and not self._answer_matches_language(answer_text, language):
            return False

        if any(
            marker in answer_text
            for marker in (
                "not stated",
                "no relevant information",
                "cannot be answered",
                "غير مذكور",
                "لم يتم العثور",
            )
        ):
            return False

        for evidence_terms, answer_terms in self.STUDY_COST_CATEGORY_TERMS:
            if any(term.casefold() in source_text for term in evidence_terms):
                if not any(term.casefold() in answer_text for term in answer_terms):
                    return False

        normalized_answer = self._normalize_numeric_text(answer)
        for number in self._extract_currency_numbers(source_text):
            if number not in normalized_answer:
                return False

        source_has_total = any(
            marker in source_text
            for marker in ("total", "إجمالي", "التقدير:", "السنة الأولى الكاملة")
        )
        if not source_has_total:
            for match in re.finditer(
                r"\b(?:overall|combined|total)\b[^.\n]{0,50}\d",
                answer_text,
            ):
                window = answer_text[max(0, match.start() - 25):match.end()]
                if not any(
                    neg in window
                    for neg in ("no total", "not provide", "does not", "without", "no single")
                ):
                    return False

        return True

    @staticmethod
    def _strip_leading_cost_label(clause):
        cleaned = re.sub(
            r"^(?:germany|spain|italy|hungary|poland|turkey|georgia|"
            r"ألمانيا|إسبانيا|إيطاليا|المجر|بولندا|تركيا|جورجيا)\s*[:：-]?\s*",
            "",
            clause,
            flags=re.IGNORECASE,
        )
        return cleaned.strip(" -•●؛,:")

    @classmethod
    def _split_cost_clauses(cls, text):
        cleaned = cls._clean_pdf_cost_text(text)
        raw_parts = cls._split_outside_parens(cleaned, split_newlines=True)
        clauses = []

        for raw_part in raw_parts:
            part = re.sub(r"\s+", " ", raw_part).strip(" -•●؛,")
            if not part:
                continue

            # Split embedded category markers inside a single extracted paragraph.
            sub_segments = re.split(
                r"\s+(?=(?:الاستثناءات|خاص|حكومي|المعيشة والسكن|الجامعات والمصاريف)\s*:|"
                r"(?:exceptions|private universities|public universities)\s*:)",
                part,
                flags=re.IGNORECASE,
            )
            for segment in sub_segments:
                segment = segment.strip(" -•●؛,")
                if not segment:
                    continue

                # Extract parenthetical examples (e.g. "(مثال: ...)" or "(example: ...)")
                inline_example_match = re.search(
                    r"\(\s*((?:مثال|example)\s*:\s*[^)]+)\)",
                    segment,
                    flags=re.IGNORECASE,
                )
                if inline_example_match:
                    example_text = inline_example_match.group(1).strip()
                    general_text = (
                        segment[:inline_example_match.start()]
                        + segment[inline_example_match.end():]
                    )
                    general_text = re.sub(r"\s+", " ", general_text).strip(" -•●؛,.")
                    parent_hint = segment.casefold()
                    if general_text:
                        clauses.append((general_text, False, parent_hint))
                    clauses.append((example_text, True, parent_hint))
                    continue

                # Split city-specific housing note (e.g., "، وفي ميونخ بتوصل 720")
                city_example_match = re.search(
                    r"[،,]\s*(وفي\s+[^\d،,]{2,25}\s+بتوصل\s+\d[\d,]*(?:\.\d+)?(?:\s*يورو)?)",
                    segment,
                )
                if city_example_match:
                    general_text = segment[:city_example_match.start()].strip(" -•●؛,.")
                    city_text = city_example_match.group(1).strip(" -•●؛,.")
                    if general_text:
                        clauses.append((general_text, False, segment.casefold()))
                    clauses.append((city_text, True, segment.casefold()))
                    continue

                # Split multiple public exceptions in one sentence.
                if re.search(r"(?:الاستثناءات|exceptions)\s*:", segment, re.IGNORECASE):
                    exc_body = re.sub(
                        r"^(?:الاستثناءات|exceptions)\s*:\s*",
                        "",
                        segment,
                        flags=re.IGNORECASE,
                    )
                    exc_parts = re.split(
                        r"[،,]\s*(?=و?(?:جامعات|جامعة|بعض\s*الولايات|ولاية|bavaria|baden|tum|some\s+bavarian))",
                        exc_body,
                        flags=re.IGNORECASE,
                    )
                    for exc_part in exc_parts:
                        exc_part = exc_part.strip(" و-•●؛,.")
                        if exc_part:
                            clauses.append((exc_part, False, "exception"))
                    continue

                is_example = bool(
                    re.match(r"^(?:example|مثال)\s*:", segment, re.IGNORECASE)
                )
                clauses.append((segment, is_example, segment.casefold()))

        return clauses

    @staticmethod
    def _is_meaningful_cost_clause(clause):
        lower = clause.casefold()
        if re.match(r"^(?:وهتزيد\s+من\s*)?\d{4}\s*/\s*\d{4}$", clause.strip()):
            return False
        if re.search(r"\(\s*\d{4}\s*/\s*\d{4}\s*\)$", clause.strip()) and not re.search(
            r"(?:€|\$|eur|usd|pln|يورو|دولار|زلوتي|بدون مصاريف|no tuition)",
            lower,
        ):
            return False
        has_currency_or_amount = bool(
            re.search(
                r"(?:€|\$|eur|usd|pln|يورو|دولار|زلوتي)\s*\d|"
                r"\d[\d,]*(?:\.\d+)?\s*(?:€|\$|eur|usd|pln|يورو|دولار|زلوتي|/\s*(?:فصل|شهر|سنة|month|semester|year))|"
                r"بتوصل\s*\d",
                lower,
            )
        )
        has_free_tuition = any(
            term in lower
            for term in ("no tuition", "do not charge tuition", "بدون مصاريف دراسة", "بدون مصاريف", "ما بتاخدش مصاريف")
        )
        return has_currency_or_amount or has_free_tuition

    @staticmethod
    def _classify_cost_clause(clause, is_example, parent_hint):
        lower = clause.casefold()
        if is_example:
            return "examples"
        if re.search(r"حكومي\s*[^:]*?سنويا", lower):
            return "public_tuition"
        if (
            "exception" in parent_hint
            or any(
                term in lower
                for term in (
                    "استثناء", "بعض الولايات", "ولاية بادن", "بافاريا", "ميونخ التقنية",
                    "baden", "bavari", "tum", "some states", "non-eu", "غير الأوروبيين",
                )
            )
        ):
            return "public_exceptions"
        if any(
            term in lower
            for term in ("حساب مغلق", "sperrkonto", "blocked account", "إثبات مالي", "proof of funds")
        ):
            return "financial_proof"
        if any(
            term in lower
            for term in ("خاص:", "خاص سنويا", "جامعة خاصة", "جامعات خاصة", "private universit", "private tuition")
        ):
            return "private_tuition"
        if any(
            term in lower
            for term in (
                "حكومي", "حكومية", "مساهمة فصلية", "السنة التحضيرية",
                "public universit", "state universit", "semester contribution", "studienkolleg",
            )
        ):
            return "public_tuition"
        if any(
            term in lower
            for term in ("السكن الجامعي", "شقة مشتركة", "غرفة", "studentenwerk", "housing", "accommodation", "rent", "dorm")
        ):
            return "housing"
        if any(
            term in lower
            for term in ("معيشة", "مصاريف الطالب الشهرية", "living cost", "living expense", "cost of living")
        ):
            return "living_costs"
        if any(term in lower for term in ("تأمين", "insurance")):
            return "health_insurance"
        if any(
            term in lower
            for term in ("تأشيرة", "فيزا", "uni-assist", "رسوم التقديم", "visa", "application fee")
        ):
            return "visa_fees"
        return "other_costs"

    @staticmethod
    def _format_currency_unit(currency_word):
        token = (currency_word or "").strip().lower()
        if token in {"€", "eur", "يورو"}:
            return "EUR"
        if token in {"$", "usd", "دولار"}:
            return "USD"
        if token in {"pln", "زلوتي"}:
            return "PLN"
        return currency_word

    @staticmethod
    def _format_period_en(period_text):
        token = (period_text or "").strip().lower()
        if any(w in token for w in ("فصل", "semester")):
            return "per semester"
        if any(w in token for w in ("سنة", "سنويا", "سنوي", "year")):
            return "per year"
        if any(w in token for w in ("شهر", "شهريا", "شهري", "month")):
            return "per month"
        return ""

    @classmethod
    def _translate_cost_clause_to_english(cls, clause, category, parent_hint=""):
        arabic_chars = len(re.findall(r"[\u0600-\u06FF]", clause))
        if arabic_chars == 0:
            cleaned = cls._strip_leading_cost_label(clause)
            if cleaned and cleaned[0].islower():
                cleaned = cleaned[0].upper() + cleaned[1:]
            return cleaned

        text = cls._clean_pdf_cost_text(clause)
        text = re.sub(r"\s*[-–—]\s*", "–", text)
        num = r"\d[\d,]*(?:\.\d+)?"
        cur = r"(?:يورو|دولار|زلوتي|EUR|USD|PLN|€|\$)"

        # Public no-tuition + semester contribution
        pub_contrib = re.search(
            rf"(?:بدون|ما بتاخدش)\s+مصاريف دراسة.*?({num})\s*(?:لـ|إلى|–)\s*({num})\s*({cur})\s*(كل\s*فصل|في\s*الفصل|للفصل|/\s*فصل)",
            text,
            re.IGNORECASE,
        )
        if pub_contrib:
            c = cls._format_currency_unit(pub_contrib.group(3))
            p = cls._format_period_en(pub_contrib.group(4))
            return (
                f"Most states do not charge tuition; semester contribution is "
                f"{pub_contrib.group(1)}–{pub_contrib.group(2)} {c} {p} "
                f"(covers transport and student services)."
            )

        # Public summary row (table)
        pub_summary = re.search(
            rf"[\)\(]*حكومي\s*[^:]*?سنويا[^:]*:\s*[+–-]*\s*بدون\s*مصاريف\s*[–+-]*\s*({num})\s*[+–-]+\s*({num})\s*({cur})\s*/\s*فصل(?:\s*\(بعض\s*الولايات\s*[–+-]*\s*({num})(?:\s*[–+-]\s*|\s+)({num})\s*(?:{cur})?\s*/\s*[\)\(]*فصل\)?)?",
            text,
            re.IGNORECASE,
        )
        if pub_summary:
            c = cls._format_currency_unit(pub_summary.group(3))
            base = f"Summary table (public): no tuition; {pub_summary.group(1)}–{pub_summary.group(2)} {c} per semester"
            if pub_summary.group(4) and pub_summary.group(5):
                base += f" (some states {pub_summary.group(4)}–{pub_summary.group(5)} {c} per semester)"
            return base + "."

        # Generic public annual tuition row
        pub_annual = re.search(
            rf"حكومي\s*سنويا[^:]*:\s*({num})\s*(?:لـ|إلى|–)\s*({num})\s*({cur})",
            text,
            re.IGNORECASE,
        )
        if pub_annual:
            c = cls._format_currency_unit(pub_annual.group(3))
            return f"Public universities: {pub_annual.group(1)}–{pub_annual.group(2)} {c} per year."

        # Public preparatory institute (Studienkolleg)
        prep_match = re.search(
            rf"السنة التحضيرية.*?(?:بدون|ما بتاخدش)\s+مصاريف دراسة.*?(?:حوالي\s*)?({num})\s*({cur})\s*(للفصل|كل\s*فصل|في\s*الفصل)?",
            text,
            re.IGNORECASE,
        )
        if prep_match:
            c = cls._format_currency_unit(prep_match.group(2))
            p = cls._format_period_en(prep_match.group(3) or "فصل")
            ex_note = " (example: Munich)" if "ميونخ" in text else ""
            return f"Public preparatory institutes: no tuition; registration fee is around {prep_match.group(1)} {c} {p}{ex_note}."

        # Public exceptions
        if category == "public_exceptions":
            tum_match = re.search(
                rf"جامعة\s+ميونخ\s+التقنية.*?({num})\s*(?:لـ|إلى|–)\s*({num})(?:\s*{cur})?\s*للبكالوريوس.*?({num})\s*(?:لـ|إلى|–)\s*({num})(?:\s*{cur})?\s*للماجستير(?:\s*(في\s*الفصل|كل\s*فصل|للفصل))?",
                text,
            )
            if tum_match:
                p = cls._format_period_en(tum_match.group(5) or "فصل")
                increase_note = " (planned increase from 2027/2028)" if "2027" in text or "2028" in text else ""
                return (
                    f"Technical University of Munich (TUM): "
                    f"{tum_match.group(1)}–{tum_match.group(2)} EUR {p} for bachelor's programs, and "
                    f"{tum_match.group(3)}–{tum_match.group(4)} EUR {p} for master's programs{increase_note}."
                )

            baden_match = re.search(
                rf"بادن\s*[–-]?\s*فورتمبرج.*?({num})\s*({cur})\s*(كل\s*فصل|في\s*الفصل|للفصل)?",
                text,
            )
            if baden_match:
                c = cls._format_currency_unit(baden_match.group(2))
                p = cls._format_period_en(baden_match.group(3) or "فصل")
                non_eu = " for non-EU students" if "غير الأوروبيين" in text else ""
                return f"Baden-Württemberg: {baden_match.group(1)} {c} {p}{non_eu}."

            bavaria_match = re.search(
                rf"جامعات\s+بافاريا(?:\s*\([^)]+\))?.*?({num})\s*(?:لـ|إلى|–)\s*({num})\s*({cur})\s*(كل\s*فصل|في\s*الفصل|للفصل)?",
                text,
            )
            if bavaria_match:
                c = cls._format_currency_unit(bavaria_match.group(3))
                p = cls._format_period_en(bavaria_match.group(4) or "فصل")
                munich_note = " (Munich and others)" if "ميونخ" in text else ""
                return f"Bavarian universities{munich_note}: {bavaria_match.group(1)}–{bavaria_match.group(2)} {c} {p}."

        # Private general tuition
        priv_match = re.search(
            rf"خاص(?:\s*سنويا)?[^:]*:\s*(?:من\s*)?(حوالي\s*)?({num})\s*(?:لـ|إلى|–)\s*({num})\s*({cur})(?:\s*(في\s*السنة|سنويا|كل\s*فصل|للفصل))?",
            text,
            re.IGNORECASE,
        )
        if priv_match and category == "private_tuition":
            approx = "approximately " if priv_match.group(1) else ""
            c = cls._format_currency_unit(priv_match.group(4))
            p = cls._format_period_en(priv_match.group(5) or ("سنويا" if "سنويا" in text else ""))
            return f"Private universities: {approx}{priv_match.group(2)}–{priv_match.group(3)} {c} {p}.".replace(" .", ".")

        # Private / program example
        if category == "examples":
            ex_prog = re.search(
                rf"(?:مثال\s*:\s*)?(?:برنامج\s*)?بيزنس\s+في\s+ميونخ\s*(?:بـ\s*)?({num})\s*({cur})\s*(للفصل|كل\s*فصل|في\s*الفصل|في\s*السنة|سنويا)?",
                text,
                re.IGNORECASE,
            )
            if ex_prog:
                c = cls._format_currency_unit(ex_prog.group(2))
                p = cls._format_period_en(ex_prog.group(3) or "")
                prefix = "Private university example: " if "خاص" in parent_hint or "private" in parent_hint else "Program example: "
                return f"{prefix}a Business program in Munich costs {ex_prog.group(1)} {c} {p}.".replace(" .", ".")

            city_housing = re.search(
                rf"وفي\s+([^\d]+?)\s+بتوصل\s+({num})(?:\s*({cur}))?",
                text,
            )
            if city_housing:
                city_name = "Munich" if "ميونخ" in city_housing.group(1) else city_housing.group(1).strip()
                c = cls._format_currency_unit(city_housing.group(3) or "يورو")
                return f"Housing example ({city_name}): a shared-apartment room can reach {city_housing.group(2)} {c}."

        # Living expenses
        avg_living = re.search(
            rf"متوسط\s+مصاريف\s+الطالب\s+الشهرية\s*(?:حوالي\s*)?({num})\s*({cur})",
            text,
        )
        if avg_living:
            c = cls._format_currency_unit(avg_living.group(2))
            note = " excluding the semester contribution" if "بدون المساهمة الفصلية" in text else ""
            data_note = " (2021 official data; current reality is somewhat higher)" if "2021" in text else ""
            return f"Average student living expenses: approximately {avg_living.group(1)} {c} per month{note}{data_note}."

        range_living = re.search(
            rf"معيشة\s+شهريا[^:]*:\s*({num})\s*(?:لـ|إلى|–)\s*({num})\s*({cur})",
            text,
        )
        if range_living:
            c = cls._format_currency_unit(range_living.group(3))
            return f"Monthly living expenses (summary range): {range_living.group(1)}–{range_living.group(2)} {c} per month."

        # Housing
        dorm_match = re.search(
            rf"السكن\s+الجامعي(?:\s*\([^)]*\))?\s*متوسطه\s*({num})\s*({cur})",
            text,
        )
        if dorm_match:
            c = cls._format_currency_unit(dorm_match.group(2))
            util = " (utilities included)" if "شامل المرافق" in text else ""
            return f"University dormitory (Studentenwerk): average {dorm_match.group(1)} {c} per month{util}."

        shared_match = re.search(
            rf"غرفة\s+في\s+شقة\s+مشتركة\s*متوسطها\s*({num})\s*({cur})",
            text,
        )
        if shared_match:
            c = cls._format_currency_unit(shared_match.group(2))
            cities = " across 38 university cities" if "38" in text else ""
            return f"Room in a shared apartment: average {shared_match.group(1)} {c} per month{cities}."

        # Health insurance (if included in cost chunks)
        ins_match = re.search(
            rf"التأمين\s+الحكومي\s*({num})\s*({cur})\s*(شهريا)?\s*لحد\s*سن\s*({num})\s*و\s*({num})",
            text,
        )
        if ins_match:
            c = cls._format_currency_unit(ins_match.group(2))
            return (
                f"Public student health insurance: {ins_match.group(1)} {c} per month up to age "
                f"{ins_match.group(4)}, and {ins_match.group(5)} {c} per month thereafter."
            )

        # Visa fee
        visa_match = re.search(
            rf"(?:رسوم\s*)?التأشيرة[^:]*:\s*({num})\s*({cur})",
            text,
        )
        if visa_match:
            c = cls._format_currency_unit(visa_match.group(2))
            return f"Student visa fee: {visa_match.group(1)} {c}."

        # Fallback: preserve cleaned original wording verbatim if no generic pattern matched.
        return text

    def _format_study_cost_evidence_answer(self, chunks, language, query=""):
        categorized = {
            "public_tuition": [],
            "public_exceptions": [],
            "private_tuition": [],
            "examples": [],
            "living_costs": [],
            "housing": [],
            "health_insurance": [],
            "visa_fees": [],
            "financial_proof": [],
            "other_costs": [],
        }
        seen_items = {}

        for chunk in chunks:
            raw_text = chunk.get("text", "").strip()
            if not raw_text:
                continue
            metadata = chunk.get("metadata") or {}
            page = metadata.get("page")

            for clause, is_example, parent_hint in self._split_cost_clauses(raw_text):
                if not self._is_meaningful_cost_clause(clause):
                    continue
                category = self._classify_cost_clause(clause, is_example, parent_hint)
                if language == "en":
                    rendered = self._translate_cost_clause_to_english(
                        clause,
                        category,
                        parent_hint,
                    )
                else:
                    rendered = self._strip_leading_cost_label(
                        self._clean_pdf_cost_text(clause)
                    )

                if not rendered:
                    continue
                dedup_text = re.sub(r"\bapproximately\s+", "", rendered.casefold())
                item_key = (category, self._normalize_numeric_text(dedup_text))
                if item_key in seen_items:
                    if page is not None and page not in seen_items[item_key]["pages"]:
                        seen_items[item_key]["pages"].append(page)
                    continue

                entry = {
                    "text": rendered,
                    "pages": [page] if page is not None else [],
                }
                seen_items[item_key] = entry
                categorized[category].append(entry)

        specific_items = sum(
            len(categorized[bucket])
            for bucket in categorized
            if bucket != "other_costs"
        )
        if specific_items == 0:
            heading = self._localized(
                language,
                "المقاطع ذات الصلة بالتكلفة من الدليل بصيغتها الأصلية:",
                "Relevant cost excerpts from the Guide:",
            )
            excerpts = []
            seen = set()
            for chunk in chunks:
                text = self._clean_pdf_cost_text(chunk.get("text", ""))
                metadata = chunk.get("metadata") or {}
                source = metadata.get("source")
                page = metadata.get("page")
                key = (source, page, text)
                if not text or key in seen:
                    continue
                seen.add(key)
                reference = ", ".join(
                    str(value)
                    for value in (source, f"page {page}" if page is not None else None)
                    if value is not None
                )
                excerpts.append(
                    f"- {reference}: {text}" if reference else f"- {text}"
                )
            return "\n\n".join([heading, *excerpts])

        countries = self._detect_countries(query) if query else []
        country_label = self._country_label(countries, language)
        if language == "ar":
            title = (
                f"ملخص تكاليف الدراسة في {country_label} وفقًا للدليل:"
                if countries
                else "ملخص تكاليف الدراسة وفقًا للدليل:"
            )
        else:
            title = (
                f"Study costs in {country_label} (from the Guide):"
                if countries
                else "Study costs (from the Guide):"
            )

        def format_citation(pages):
            if not pages:
                return ""
            if language == "ar":
                joined = "، ".join(str(p) for p in pages)
                return f" (صفحة {joined})"
            joined = ", ".join(f"p. {p}" for p in pages)
            return f" ({joined})"

        lines = [title]

        if categorized["public_tuition"] or categorized["public_exceptions"]:
            lines.append("")
            lines.append(self._localized(language, "الجامعات الحكومية:", "Public universities:"))
            for entry in categorized["public_tuition"]:
                lines.append(f"- {entry['text']}{format_citation(entry['pages'])}")
            if categorized["public_exceptions"]:
                lines.append(self._localized(language, "- الاستثناءات:", "- Exceptions:"))
                for entry in categorized["public_exceptions"]:
                    lines.append(f"  • {entry['text']}{format_citation(entry['pages'])}")

        if categorized["private_tuition"]:
            lines.append("")
            lines.append(self._localized(language, "الجامعات الخاصة:", "Private universities:"))
            for entry in categorized["private_tuition"]:
                lines.append(f"- {entry['text']}{format_citation(entry['pages'])}")

        if categorized["examples"]:
            lines.append("")
            lines.append(
                self._localized(
                    language,
                    "أمثلة محددة (ليست تكلفة عامة):",
                    "Examples (individual programs/cities, not general costs):",
                )
            )
            for entry in categorized["examples"]:
                lines.append(f"- {entry['text']}{format_citation(entry['pages'])}")

        if categorized["living_costs"] or categorized["housing"] or categorized["health_insurance"]:
            lines.append("")
            lines.append(self._localized(language, "تكاليف المعيشة والسكن:", "Living expenses and accommodation:"))
            for bucket in ("living_costs", "housing", "health_insurance"):
                for entry in categorized[bucket]:
                    lines.append(f"- {entry['text']}{format_citation(entry['pages'])}")

        if categorized["visa_fees"] or categorized["other_costs"]:
            lines.append("")
            lines.append(self._localized(language, "رسوم التأشيرة والإجراءات:", "Visa and administrative fees:"))
            for bucket in ("visa_fees", "other_costs"):
                for entry in categorized[bucket]:
                    lines.append(f"- {entry['text']}{format_citation(entry['pages'])}")

        if categorized["financial_proof"]:
            lines.append("")
            lines.append(self._localized(language, "الإثبات المالي للتأشيرة (منفصل عن الرسوم):", "Visa financial proof (separate from tuition/living fees):"))
            for entry in categorized["financial_proof"]:
                lines.append(f"- {entry['text']}{format_citation(entry['pages'])}")

        lines.extend([
            "",
            self._localized(
                language,
                "ملحوظة: يعرض الدليل هذه الفئات بشكل منفصل دون تقديم إجمالي واحد موحّد لكل الحالات، وتختلف التكاليف حسب نوع الجامعة والولاية والبرنامج.",
                "Note: The Guide lists these categories separately and does not provide a single combined total across all university types; actual costs depend on the university, state, and program.",
            ),
        ])
        return "\n".join(lines)

    _ANNUAL_PERIOD_RE = re.compile(
        r"\b(?:per\s+year|annually|annual|each\s+year|every\s+year|a\s+year)\b|"
        r"سنويا|سنويًا|في\s+السنة|للسنة|عن\s+السنة",
        re.IGNORECASE,
    )

    _LANGUAGE_LEAK_RE = re.compile(
        r"\b(?:b\s*1|b\s*2|c\s*1|ielts|toefl|dsh|testdaf)\b|"
        r"شهادة\s+لغة|مستوى\s+اللغة|language\s+(?:certificate|requirement|proficiency)",
        re.IGNORECASE,
    )

    def _health_insurance_answer_is_grounded(self, answer, chunks, language=None):
        source_text = self._clean_pdf_cost_text(
            "\n".join(chunk.get("text", "") for chunk in chunks)
        )
        answer_text = self._clean_pdf_cost_text(answer)
        source_lower = source_text.casefold()
        answer_lower = answer_text.casefold()

        if language is not None and not self._answer_matches_language(answer_text, language):
            return False

        if any(
            marker in answer_lower
            for marker in (
                "not stated",
                "no relevant information",
                "cannot be answered",
                "غير مذكور",
                "لم يتم العثور",
            )
        ):
            return False

        normalized_source = self._normalize_numeric_text(source_text)
        normalized_answer = self._normalize_numeric_text(answer_text)
        for amount in ("30000",):
            if amount in normalized_source and amount not in normalized_answer:
                return False

        if any(term in source_lower for term in ("schengen", "شنغن", "شنجن")):
            if not any(term in answer_lower for term in ("schengen", "شنغن", "شنجن")):
                return False

        if any(
            term in source_lower
            for term in (
                "no exclusions", "without exclusions",
                "بدون استثناءات", "دون استثناءات", "لا توجد استثناءات",
            )
        ):
            if not any(term in answer_lower for term in ("exclusion", "استثناء")):
                return False

        if not self._ANNUAL_PERIOD_RE.search(source_text) and self._ANNUAL_PERIOD_RE.search(answer_text):
            return False

        if not self._LANGUAGE_LEAK_RE.search(source_text) and self._LANGUAGE_LEAK_RE.search(answer_text):
            return False

        if not any(term in normalized_source for term in ("11904", "sperrkonto", "الحساب المغلق")):
            if any(term in normalized_answer for term in ("11904", "992", "sperrkonto", "blocked account", "الحساب المغلق", "حساب مغلق")):
                return False

        return True

    _FINANCIAL_PROOF_INSURANCE_LEAK_RE = re.compile(
        r"30[\s,.]*000|health\s+insurance|medical\s+insurance|schengen|"
        r"الت[أا]مين\s+الصح[يى]|ت[أا]مين\s+صح[يى]|شنغن|شنجن",
        re.IGNORECASE,
    )

    _REQUIREMENT_FACETS = (
        ("admission_rule", ("60%", "القبول المباشر", "جامعة مصرية", "امتحان التثبيت", "feststellungsprüfung", "direct admission", "egyptian university")),
        ("admission_tracks", ("علمي علوم", "علمي رياضة", "أدبي", "المسار التقني", "المسار الإنساني")),
        ("preparatory_details", ("فصلين", "130 يورو", "15 يناير", "15 يوليو", "studienkolleg")),
        ("degree_language", ("b2", "c1", "dsh", "ielts", "toefl", "لغة البكالوريوس", "لغة الماجستير")),
        ("visa_language", ("b1", "شهادة لغة")),
        ("application_auth", ("uni-assist", "aps", "ترجمة ألمانية معتمدة", "توثيق كامل")),
        ("financial_amount", ("11,904", "11904", "992 يورو", "sperrkonto", "تعهد كفالة", "منحة رسمية")),
        ("health_insurance", ("30,000", "30000", "تأمين صحي", "شنجن", "schengen", "بدون استثناءات")),
        ("visa_process", ("tlscontact", "75 يورو", "البصمات", "4 – 5 أسابيع", "4 لـ 5 أسابيع")),
        ("documents_checklist", ("videx", "جواز", "بيومتر", "سيرة ذاتية", "خطاب دوافع", "خطاب القبول", "إقرارين", "passport", "motivation letter", "admission letter")),
    )

    @classmethod
    def _chunk_requirement_facets(cls, chunk):
        text = cls._clean_pdf_cost_text(chunk.get("text", "")).casefold()
        normalized_num = cls._normalize_numeric_text(text)
        covered = set()
        for facet_name, terms in cls._REQUIREMENT_FACETS:
            if any(term in text or term in normalized_num for term in terms):
                covered.add(facet_name)
        return covered

    @classmethod
    def _rank_study_requirements_chunks(cls, chunks):
        if len(chunks) <= 1:
            return chunks

        remaining = [
            (index, chunk, cls._chunk_requirement_facets(chunk))
            for index, chunk in enumerate(chunks)
        ]
        ordered = []
        covered_facets = set()

        while remaining:
            best_pos = max(
                range(len(remaining)),
                key=lambda pos: (
                    len(remaining[pos][2] - covered_facets),
                    len(remaining[pos][2]),
                    -remaining[pos][0],
                ),
            )
            _, chosen_chunk, chosen_facets = remaining.pop(best_pos)
            ordered.append(chosen_chunk)
            covered_facets.update(chosen_facets)

        return ordered

    @classmethod
    def _has_structured_study_requirements_evidence(cls, chunks):
        covered = set()
        for chunk in chunks:
            covered.update(cls._chunk_requirement_facets(chunk))
        return len(covered) >= 3

    @staticmethod
    def _deduplicate_chunk_sentences(chunks):
        seen_sentences = set()
        deduped = []
        for chunk in chunks:
            text = chunk.get("text", "")
            if not text.strip():
                continue
            lines = re.split(r"[\r\n]+", text)
            kept_lines = []
            for line in lines:
                norm = re.sub(r"\s+", " ", line).strip()
                if not norm:
                    continue
                key = norm.casefold()
                if len(norm) >= 40 and key in seen_sentences:
                    continue
                seen_sentences.add(key)
                kept_lines.append(norm)
            if kept_lines:
                updated = dict(chunk)
                updated["text"] = "\n".join(kept_lines)
                deduped.append(updated)
        return deduped or chunks

    @staticmethod
    def _trim_non_requirement_sections(chunk):
        text = chunk.get("text", "")
        if not text:
            return chunk
        # Keep short synthetic chunks untouched; only trim multi-section guide chunks
        # that mix requirements with tuition/living/housing/work sections.
        if not any(
            marker in text
            for marker in ("الجامعات والمصاريف", "المعيشة والسكن", "الشغل أثناء الدراسة", "الخلاصة لولي الأمر")
        ):
            return chunk

        kept = []
        skip_cost_section = False
        for line in re.split(r"[\r\n]+|(?<=[.!?؟])\s+|(?=[•·])", text):
            stripped = line.strip()
            if not stripped:
                continue
            if any(
                h in stripped
                for h in ("الجامعات والمصاريف", "حكومي:", "خاص:", "المعيشة والسكن", "الشغل أثناء الدراسة", "الخلاصة لولي الأمر")
            ):
                skip_cost_section = True
                continue
            if any(
                h in stripped
                for h in (
                    "اللغة", "القبول للثانوية", "السنة التحضيرية", "uni-assist",
                    "الأوراق", "الجدول الزمني", "التأشيرة", "الحساب المغلق", "تأمين صحي",
                    "شهادة لغة", "مصاريف الحكومي", "لغة الدراسة", "الثانوية المصرية", "الإثبات المالي",
                )
            ):
                skip_cost_section = False
            if not skip_cost_section:
                kept.append(stripped)

        if not kept:
            return chunk
        trimmed = dict(chunk)
        trimmed["text"] = "\n".join(kept)
        return trimmed

    @staticmethod
    def _trim_non_admission_sections(chunk):
        text = chunk.get("text", "")
        if not text:
            return chunk
        if not any(
            marker in text
            for marker in ("الجامعات والمصاريف", "المعيشة والسكن", "الشغل أثناء الدراسة", "الخلاصة لولي الأمر", "التأشيرة من القاهرة")
        ):
            return chunk

        admission_terms = (
            "القبول", "الثانوية", "60%", "التحضيرية", "studienkolleg",
            "التثبيت", "سنة دراسية", "جامعة مصرية", "علمي", "أدبي",
            "المسار", "مسارات", "اللغة", "b2", "c1", "dsh", "ielts", "toefl",
            "uni-assist", "أوراق", "ترجمة", "توثيق", "aps",
            "admission", "direct admission", "feststellungsprüfung",
        )
        parts = re.split(r"[\r\n]+|[|·•]+|(?<=[.!?؟])\s+", text)
        kept = [
            p.strip() for p in parts
            if p.strip() and any(t in p.casefold() for t in admission_terms)
        ]
        if not kept:
            return chunk
        trimmed = dict(chunk)
        trimmed["text"] = "\n".join(kept)
        return trimmed

    def _financial_proof_answer_is_grounded(self, answer, chunks, language="en"):
        source_text = self._clean_pdf_cost_text(
            "\n".join(chunk.get("text", "") for chunk in chunks)
        )
        answer_text = self._clean_pdf_cost_text(answer)
        source_lower = source_text.casefold()
        answer_lower = answer_text.casefold()

        if any(
            marker in answer_lower
            for marker in (
                "not stated", "no relevant information", "cannot be answered",
                "غير مذكور", "لم يتم العثور",
            )
        ):
            return False

        expected_lang = "Arabic" if language == "ar" else "English"
        actual_lang = "Arabic" if len(re.findall(r"[\u0600-\u06FF]", answer_text)) > len(re.findall(r"[a-zA-Z]", re.sub(r"\b(?:sperrkonto|eur|usd|pln)\b", " ", answer_text, flags=re.IGNORECASE))) else "English"
        if actual_lang != expected_lang:
            return False

        normalized_source = self._normalize_numeric_text(source_text)
        normalized_answer = self._normalize_numeric_text(answer_text)
        if "11904" in normalized_source and "11904" not in normalized_answer:
            return False
        if "992" in normalized_source and "992" not in normalized_answer:
            return False

        if any(t in source_lower for t in ("كفالة", "sponsorship", "commitment")) and not any(
            t in answer_lower for t in ("كفالة", "sponsorship", "sponsor", "commitment", "guarantee")
        ):
            return False
        if any(t in source_lower for t in ("منحة رسمية", "scholarship")) and not any(
            t in answer_lower for t in ("منحة", "scholarship", "grant")
        ):
            return False

        if not self._FINANCIAL_PROOF_INSURANCE_LEAK_RE.search(source_text) and self._FINANCIAL_PROOF_INSURANCE_LEAK_RE.search(answer_text):
            return False

        return True

    def _format_financial_proof_answer(self, chunks, language, query=""):
        source_text = self._clean_pdf_cost_text(
            "\n".join(chunk.get("text", "") for chunk in chunks)
        )
        source_lower = source_text.casefold()
        normalized_source = self._normalize_numeric_text(source_text)
        pages = []
        for chunk in chunks:
            page = (chunk.get("metadata") or {}).get("page")
            if page is not None and page not in pages:
                pages.append(page)

        countries = self._detect_countries(query) if query else []
        country_label = self._country_label(countries, language)
        citation = (
            f" (صفحة {'، '.join(str(p) for p in pages)})"
            if language == "ar" and pages
            else (f" ({', '.join(f'p. {p}' for p in pages)})" if pages else "")
        )

        lines = [
            self._localized(
                language,
                f"متطلبات إثبات القدرة المالية للدراسة في {country_label}{citation}:"
                if countries
                else f"متطلبات إثبات القدرة المالية{citation}:",
                f"Financial proof requirements for studying in {country_label}{citation}:"
                if countries
                else f"Financial proof requirements{citation}:",
            )
        ]

        bullets = []
        if "11904" in normalized_source:
            if "992" in normalized_source:
                bullets.append(
                    self._localized(
                        language,
                        "- الحساب المغلق (Sperrkonto): 11,904 يورو للسنة (أي 992 يورو شهريًا)، يُفتح قبل التقديم ويسحب منه الطالب شهريًا بعد الوصول.",
                        "- Blocked account (Sperrkonto): €11,904 per year (€992 per month), opened before applying and withdrawn monthly after arrival.",
                    )
                )
            else:
                bullets.append(
                    self._localized(
                        language,
                        "- الحساب المغلق (Sperrkonto): 11,904 يورو للسنة.",
                        "- Blocked account (Sperrkonto): €11,904 per year.",
                    )
                )
        elif "992" in normalized_source:
            bullets.append(
                self._localized(
                    language,
                    "- الحساب المغلق (Sperrkonto): 992 يورو شهريًا.",
                    "- Blocked account (Sperrkonto): €992 per month.",
                )
            )

        has_sponsor = any(t in source_lower for t in ("كفالة", "sponsorship", "commitment"))
        has_scholarship = any(t in source_lower for t in ("منحة رسمية", "scholarship"))
        if has_sponsor or has_scholarship:
            if has_sponsor and has_scholarship:
                bullets.append(
                    self._localized(
                        language,
                        "- البدائل المقبولة للحساب المغلق: تعهد كفالة رسمي من شخص مقيم في ألمانيا، أو خطاب منحة رسمية.",
                        "- Accepted alternatives to the Sperrkonto: an official sponsorship letter (declaration of commitment) from a German resident, or an official scholarship letter.",
                    )
                )
            elif has_sponsor:
                bullets.append(
                    self._localized(
                        language,
                        "- البديل المذكور: تعهد كفالة من مقيم في ألمانيا.",
                        "- Alternative mentioned: an official sponsorship letter from a German resident.",
                    )
                )
            else:
                bullets.append(
                    self._localized(
                        language,
                        "- البديل المذكور: خطاب منحة رسمية.",
                        "- Alternative mentioned: an official scholarship letter.",
                    )
                )

        if not bullets:
            for chunk in chunks:
                text = self._clean_pdf_cost_text(chunk.get("text", ""))
                if text:
                    bullets.append(f"- {text}")

        lines.extend(bullets)
        return "\n".join(lines)

    def _admission_answer_is_grounded(self, answer, chunks, language="en"):
        source_text = self._clean_pdf_cost_text(
            "\n".join(chunk.get("text", "") for chunk in chunks)
        )
        answer_text = self._clean_pdf_cost_text(answer)
        source_lower = source_text.casefold()
        answer_lower = answer_text.casefold()

        if any(
            marker in answer_lower
            for marker in (
                "not stated", "no relevant information", "cannot be answered",
                "غير مذكور", "لم يتم العثور",
            )
        ):
            return False

        expected_lang = "Arabic" if language == "ar" else "English"
        latin_cleaned = re.sub(
            r"\b(?:studienkolleg|feststellungsprüfung|feststellungspruefung|ielts|toefl|dsh-2|dsh|b1|b2|c1|t|g)\b",
            " ",
            answer_text,
            flags=re.IGNORECASE,
        )
        actual_lang = "Arabic" if len(re.findall(r"[\u0600-\u06FF]", answer_text)) > len(re.findall(r"[a-zA-Z]", latin_cleaned)) else "English"
        if actual_lang != expected_lang:
            return False

        if "60%" in source_text and "60%" not in answer_text:
            return False
        if any(t in source_lower for t in ("studienkolleg", "السنة التحضيرية")) and not any(
            t in answer_lower for t in ("studienkolleg", "السنة التحضيرية", "preparatory")
        ):
            return False
        if any(t in source_lower for t in ("امتحان التثبيت", "feststellungsprüfung", "feststellungspruefung")) and not any(
            t in answer_lower for t in ("امتحان التثبيت", "feststellungsprüfung", "feststellungspruefung", "assessment exam")
        ):
            return False
        if any(t in source_lower for t in ("جامعة مصرية", "egyptian university")):
            if "german university" in answer_lower or "جامعة ألمانية" in answer_lower:
                return False
            if not any(t in answer_lower for t in ("egyptian university", "جامعة مصرية")):
                return False
        if any(t in source_lower for t in ("مش بتدي قبول مباشر", "not grant direct", "does not mean direct")) and not any(
            t in answer_lower for t in ("not", "no direct", "does not", "لا تمنح", "ليس", "مش بتدي", "لا يعطي")
        ):
            return False
        if any(t in source_lower for t in ("علمي علوم", "علمي رياضة", "أدبي")) and not any(
            t in answer_lower for t in ("track", "stream", "مسار", "شعبة", "علمي", "أدبي")
        ):
            return False

        return True

    def _format_admission_answer(self, chunks, language, query=""):
        source_text = self._clean_pdf_cost_text(
            "\n".join(chunk.get("text", "") for chunk in chunks)
        )
        source_lower = source_text.casefold()
        pages = []
        for chunk in chunks:
            page = (chunk.get("metadata") or {}).get("page")
            if page is not None and page not in pages:
                pages.append(page)

        countries = self._detect_countries(query) if query else []
        country_label = self._country_label(countries, language)
        citation = (
            f" (صفحة {'، '.join(str(p) for p in pages)})"
            if language == "ar" and pages
            else (f" ({', '.join(f'p. {p}' for p in pages)})" if pages else "")
        )

        lines = [
            self._localized(
                language,
                f"شروط القبول الأكاديمي والسنة التحضيرية للدراسة في {country_label}{citation}:"
                if countries
                else f"شروط القبول الأكاديمي والسنة التحضيرية{citation}:",
                f"Academic admission and preparatory-track requirements for {country_label}{citation}:"
                if countries
                else f"Academic admission and preparatory-track requirements{citation}:",
            )
        ]

        bullets = []
        if "60%" in source_text or "السنة التحضيرية" in source_text or "studienkolleg" in source_lower:
            bullets.append(
                self._localized(
                    language,
                    "- الثانوية العامة المصرية (القاعدة الرسمية منذ 2022): الحصول على مجموع 60% فأكثر يؤهّل للدخول إلى السنة التحضيرية (Studienkolleg) ثم اجتياز امتحان التثبيت (Feststellungsprüfung)، ولا يمنح قبولًا جامعيًا مباشرًا.",
                    "- Egyptian Thanaweya Amma (official rule since 2022): a score of 60% or higher may qualify students for the preparatory year (Studienkolleg), followed by the assessment exam (Feststellungsprüfung); it does not grant direct university admission.",
                )
            )

        if any(t in source_lower for t in ("سنة دراسية ناجحة في جامعة مصرية", "جامعة مصرية", "egyptian university")):
            bullets.append(
                self._localized(
                    language,
                    "- القبول الجامعي المباشر: يتطلب إتمام سنة دراسية ناجحة في جامعة مصرية بعد الثانوية العامة.",
                    "- Direct university admission: requires one successfully completed academic year at an Egyptian university after secondary school.",
                )
            )

        if any(t in source_lower for t in ("علمي علوم", "علمي رياضة", "أدبي", "المسار التقني", "المسار الإنساني")):
            bullets.append(
                self._localized(
                    language,
                    "- مسارات السنة التحضيرية حسب الشعبة: شعبة علمي علوم تفتح جميع مسارات السنة التحضيرية، وشعبة علمي رياضة تفتح المسار التقني (T)، والشعبة الأدبية تفتح المسار الإنساني (G).",
                    "- Eligible study tracks by high-school stream: Science-Biology (علمي علوم) opens all Studienkolleg tracks; Science-Math (علمي رياضة) opens the technical track (T); Literary (أدبي) opens the humanities track (G).",
                )
            )

        if any(t in source_lower for t in ("فصلين", "130", "15 يناير", "15 يوليو")):
            bullets.append(
                self._localized(
                    language,
                    "- تفاصيل السنة التحضيرية الحكومية: بدون مصاريف دراسة (رسوم تسجيل حوالي 130 يورو للفصل في ميونخ كمثال)، مدتها فصلان دراسيان، ومواعيد التقديم 15 يناير و15 يوليو.",
                    "- Public Studienkolleg details: no tuition fees (registration fee around 130 EUR per semester in Munich as an example), duration is 2 semesters, and application deadlines are January 15 and July 15.",
                )
            )

        if any(t in source_lower for t in ("b2", "c1", "dsh-2", "ielts", "toefl")):
            bullets.append(
                self._localized(
                    language,
                    "- اللغة للقبول الجامعي: البكالوريوس في الجامعات الحكومية بالألمانية غالبًا (يتطلب B2 وقت التقديم وDSH-2 أو C1 للتسجيل الفعلي)، بينما يتوفر الماجستير بالإنجليزية بشهادة IELTS 6.5 أو TOEFL حوالي 85–87.",
                    "- Language requirements for admission: public bachelor's programs are mostly in German (B2 required at application, DSH-2 or C1 for enrollment); English-taught master's programs typically require IELTS 6.5 or TOEFL around 85–87 (varies by university).",
                )
            )

        if not bullets:
            for chunk in chunks:
                text = self._clean_pdf_cost_text(chunk.get("text", ""))
                if text:
                    bullets.append(f"- {text}")

        lines.extend(bullets)
        return "\n".join(lines)

    def _study_requirements_answer_is_grounded(self, answer, chunks, language="en"):
        source_text = self._clean_pdf_cost_text(
            "\n".join(chunk.get("text", "") for chunk in chunks)
        )
        answer_text = self._clean_pdf_cost_text(answer)
        source_lower = source_text.casefold()
        answer_lower = answer_text.casefold()

        if any(
            marker in answer_lower
            for marker in (
                "not stated", "no relevant information", "cannot be answered",
                "غير مذكور", "لم يتم العثور",
            )
        ):
            return False

        expected_lang = "Arabic" if language == "ar" else "English"
        latin_cleaned = re.sub(
            r"\b(?:sperrkonto|studienkolleg|feststellungsprüfung|feststellungspruefung|tlscontact|uni-assist|videx|ielts|toefl|dsh-2|dsh|aps|eur|usd|b1|b2|c1|t|g)\b",
            " ",
            answer_text,
            flags=re.IGNORECASE,
        )
        actual_lang = "Arabic" if len(re.findall(r"[\u0600-\u06FF]", answer_text)) > len(re.findall(r"[a-zA-Z]", latin_cleaned)) else "English"
        if actual_lang != expected_lang:
            return False

        normalized_source = self._normalize_numeric_text(source_text)
        normalized_answer = self._normalize_numeric_text(answer_text)

        # Ensure financial proof (€11,904) and health insurance (€30,000) are never mixed up.
        for line in answer_text.splitlines():
            line_lower = line.casefold()
            line_norm = self._normalize_numeric_text(line)
            if any(t in line_lower for t in ("health insurance", "medical insurance", "التأمين الصحي", "تأمين صحي")):
                if "11904" in line_norm or "992" in line_norm:
                    return False
            if any(t in line_lower for t in ("sperrkonto", "blocked account", "الحساب المغلق", "حساب مغلق", "financial proof", "إثبات القدرة المالية")):
                if "30000" in line_norm:
                    return False

        if "11904" in normalized_source and "11904" not in normalized_answer:
            return False
        if "30000" in normalized_source and "30000" not in normalized_answer:
            return False
        if "60%" in source_text and "60%" not in answer_text:
            return False
        if any(t in source_lower for t in ("جامعة مصرية", "egyptian university")):
            if "german university" in answer_lower or "جامعة ألمانية" in answer_lower:
                return False
            if not any(t in answer_lower for t in ("egyptian university", "جامعة مصرية")):
                return False
        if any(t in source_lower for t in ("امتحان التثبيت", "feststellungsprüfung")) and not any(
            t in answer_lower for t in ("امتحان التثبيت", "feststellungsprüfung", "assessment exam")
        ):
            return False
        if any(t in source_lower for t in ("بدون استثناءات", "no exclusions")) and not any(
            t in answer_lower for t in ("exclusion", "استثناء")
        ):
            return False
        if any(t in source_lower for t in ("uni-assist",)) and "uni-assist" not in answer_lower:
            return False

        return True

    def _format_study_requirements_answer(self, chunks, language, query=""):
        source_text = self._clean_pdf_cost_text(
            "\n".join(chunk.get("text", "") for chunk in chunks)
        )
        source_lower = source_text.casefold()
        normalized_source = self._normalize_numeric_text(source_text)

        pages_by_topic = {
            "admission": [],
            "language": [],
            "application": [],
            "financial": [],
            "insurance": [],
            "visa_docs": [],
        }
        all_pages = []
        for chunk in chunks:
            text_l = self._clean_pdf_cost_text(chunk.get("text", "")).casefold()
            page = (chunk.get("metadata") or {}).get("page")
            if page is None:
                continue
            if page not in all_pages:
                all_pages.append(page)
            if any(t in text_l for t in ("60%", "studienkolleg", "السنة التحضيرية", "التثبيت", "جامعة مصرية", "علمي")):
                if page not in pages_by_topic["admission"]:
                    pages_by_topic["admission"].append(page)
            if any(t in text_l for t in ("b1", "b2", "c1", "dsh", "ielts", "toefl", "لغة البكالوريوس", "متطلبات اللغة")):
                if page not in pages_by_topic["language"]:
                    pages_by_topic["language"].append(page)
            if any(t in text_l for t in ("uni-assist", "aps", "الشتاء", "الصيف", "ترجمة ألمانية")):
                if page not in pages_by_topic["application"]:
                    pages_by_topic["application"].append(page)
            if any(t in text_l for t in ("11,904", "11, 904", "11904", "sperrkonto", "الحساب المغلق")):
                if page not in pages_by_topic["financial"]:
                    pages_by_topic["financial"].append(page)
            if any(t in text_l for t in ("30,000", "30, 000", "30000", "تأمين صحي", "شنجن")):
                if page not in pages_by_topic["insurance"]:
                    pages_by_topic["insurance"].append(page)
            if any(t in text_l for t in ("tlscontact", "videx", "البصمات", "جواز", "الأوراق", "التأشيرة")):
                if page not in pages_by_topic["visa_docs"]:
                    pages_by_topic["visa_docs"].append(page)

        def fmt_pages(plist):
            if not plist:
                return ""
            return (
                f" (صفحة {'، '.join(str(p) for p in plist)})"
                if language == "ar"
                else f" ({', '.join(f'p. {p}' for p in plist)})"
            )

        countries = self._detect_countries(query) if query else []
        country_label = self._country_label(countries, language)
        lines = [
            self._localized(
                language,
                f"متطلبات الدراسة في {country_label} وفقًا للدليل{fmt_pages(all_pages)}:"
                if countries
                else f"متطلبات الدراسة وفقًا للدليل{fmt_pages(all_pages)}:",
                f"Requirements for studying in {country_label} (from the Guide){fmt_pages(all_pages)}:"
                if countries
                else f"Requirements for studying (from the Guide){fmt_pages(all_pages)}:",
            )
        ]
        section_num = 0

        def add_section(ar_title, en_title, topic_key, bullets):
            nonlocal section_num
            if not bullets:
                return
            section_num += 1
            cite = fmt_pages(pages_by_topic[topic_key])
            lines.extend([
                "",
                self._localized(
                    language,
                    f"{section_num}. {ar_title}{cite}:",
                    f"{section_num}. {en_title}{cite}:",
                ),
                *bullets,
            ])

        # 1. Academic Admission & Preparatory Track
        admission_bullets = []
        if "60%" in source_text or "studienkolleg" in source_lower or "السنة التحضيرية" in source_text:
            admission_bullets.append(
                self._localized(
                    language,
                    "- الثانوية العامة المصرية (القاعدة الرسمية منذ 2022): مجموع 60% فأكثر قد يؤهّل للسنة التحضيرية (Studienkolleg) ثم امتحان التثبيت (Feststellungsprüfung)، ولا يمنح قبولًا جامعيًا مباشرًا.",
                    "- Egyptian Thanaweya Amma (official rule since 2022): 60% or higher may qualify for the preparatory year (Studienkolleg) followed by the assessment exam (Feststellungsprüfung); it does not grant direct university admission.",
                )
            )
        if any(t in source_lower for t in ("جامعة مصرية", "egyptian university")):
            admission_bullets.append(
                self._localized(
                    language,
                    "- القبول الجامعي المباشر: يتطلب سنة دراسية ناجحة في جامعة مصرية بعد الثانوية.",
                    "- Direct university admission: requires one successfully completed year at an Egyptian university after secondary school.",
                )
            )
        if any(t in source_lower for t in ("علمي علوم", "علمي رياضة", "أدبي")):
            admission_bullets.append(
                self._localized(
                    language,
                    "- مسارات السنة التحضيرية حسب الشعبة: علمي علوم يفتح كل المسارات، وعلمي رياضة يفتح المسار التقني (T)، والأدبي يفتح المسار الإنساني (G).",
                    "- Eligible tracks by high-school stream: Science-Biology (علمي علوم) opens all tracks; Science-Math (علمي رياضة) opens the technical track (T); Literary (أدبي) opens the humanities track (G).",
                )
            )
        if any(t in source_lower for t in ("فصلين", "130")):
            admission_bullets.append(
                self._localized(
                    language,
                    "- السنة التحضيرية في المعاهد الحكومية: بدون مصاريف دراسة (رسوم تسجيل حوالي 130 يورو للفصل في ميونخ كمثال)، مدتها فصلان، ومواعيدها 15 يناير و15 يوليو.",
                    "- Public Studienkolleg: no tuition (registration fee around 130 EUR per semester in Munich example), 2 semesters long, deadlines Jan 15 and July 15.",
                )
            )
        add_section("القبول الأكاديمي والسنة التحضيرية", "Academic Admission & Preparatory Track", "admission", admission_bullets)

        # 2. Language Requirements
        lang_bullets = []
        if any(t in source_lower for t in ("b2", "c1", "dsh-2", "ielts", "toefl")):
            lang_bullets.append(
                self._localized(
                    language,
                    "- للبكالوريوس في الجامعات الحكومية (بالألمانية غالبًا): مستوى B2 وقت التقديم، وDSH-2 أو C1 للتسجيل الفعلي (البرامج الإنجليزية نادرة في البكالوريوس).",
                    "- Bachelor's (mostly German-taught in public universities): B2 at application and DSH-2 or C1 for enrollment (English-taught bachelor's programs are rare).",
                )
            )
            if "ielts" in source_lower or "toefl" in source_lower:
                lang_bullets.append(
                    self._localized(
                        language,
                        "- للماجستير بالإنجليزية: متاح على نطاق واسع بشهادة IELTS 6.5 أو TOEFL حوالي 85–87 (تحدده كل جامعة).",
                        "- English-taught Master's: widely available with IELTS 6.5 or TOEFL around 85–87 (set per university).",
                    )
                )
        if "b1" in source_lower:
            lang_bullets.append(
                self._localized(
                    language,
                    "- للتأشيرة: شهادة لغة ألمانية بمستوى B1 على الأقل من مركز معتمد، أو إثبات الإنجليزية إذا كان البرنامج بالإنجليزية.",
                    "- For the visa: at least a B1 German certificate from an approved center, or proof of English if the program is taught in English.",
                )
            )
        add_section("متطلبات اللغة", "Language Requirements", "language", lang_bullets)

        # 3. Application, Deadlines & Authentication
        app_bullets = []
        if "uni-assist" in source_lower:
            app_bullets.append(
                self._localized(
                    language,
                    "- التقديم عبر uni-assist لمعظم الجامعات: 75 يورو لأول برنامج و30 يورو لكل برنامج إضافي، ويجب التقديم قبل الموعد بـ 8 أسابيع لأن التقييم يستغرق 4–6 أسابيع.",
                    "- Application via uni-assist (most universities): 75 EUR for the first program and 30 EUR per additional program; apply 8 weeks before the deadline as evaluation takes 4–6 weeks.",
                )
            )
        if any(t in source_lower for t in ("15 يوليو", "15 يناير", "31 مايو", "30 نوفمبر")):
            app_bullets.append(
                self._localized(
                    language,
                    "- مواعيد التقديم: فصل الشتاء يبدأ أكتوبر (آخر موعد عادة 15 يوليو) وفصل الصيف أبريل (15 يناير)، وبعض برامج الماجستير 31 مايو و30 نوفمبر.",
                    "- Deadlines: Winter semester starts Oct (usually due July 15), Summer semester starts Apr (Jan 15); some master's programs are May 31 and Nov 30.",
                )
            )
        if any(t in source_lower for t in ("ترجمة ألمانية معتمدة", "aps")):
            app_bullets.append(
                self._localized(
                    language,
                    "- التوثيق والترجمة: ترجمة ألمانية معتمدة وتوثيق كامل قبل موعد السفارة، ولا يُطلب شهادة APS للمصريين.",
                    "- Authentication & translation: certified German translations and full authentication before the embassy appointment; APS certificate is not required for Egyptians.",
                )
            )
        add_section("التقديم والمواعيد والتوثيق", "Application, Deadlines & Authentication", "application", app_bullets)

        # 4. Financial Proof (Strictly separate from Health Insurance)
        fin_lines = []
        if "11904" in normalized_source or "sperrkonto" in source_lower or "الحساب المغلق" in source_text:
            fin_lines.append(
                self._localized(
                    language,
                    "- الحساب المغلق (Sperrkonto): 11,904 يورو للسنة (992 يورو شهريًا)، يُفتح قبل التقديم.",
                    "- Blocked account (Sperrkonto): €11,904 per year (€992 per month), opened before applying.",
                )
            )
            if any(t in source_lower for t in ("كفالة", "منحة رسمية", "sponsorship", "scholarship")):
                fin_lines.append(
                    self._localized(
                        language,
                        "- البدائل المقبولة: تعهد كفالة رسمي من مقيم في ألمانيا أو خطاب منحة رسمية.",
                        "- Accepted alternatives: an official sponsorship letter from a German resident or an official scholarship letter.",
                    )
                )
        add_section("الإثبات المالي (الحساب المغلق / Sperrkonto)", "Financial Proof (Sperrkonto)", "financial", fin_lines)

        # 5. Health Insurance (Strictly separate from Financial Proof)
        ins_lines = []
        if "30000" in normalized_source or "تأمين صحي" in source_text or "health insurance" in source_lower:
            ins_lines.append(
                self._localized(
                    language,
                    "- تأمين صحي سارٍ في جميع دول شنغن بتغطية 30,000 يورو وبدون استثناءات، ويظل ساريًا حتى يبدأ التأمين الحكومي بعد التسجيل في الجامعة.",
                    "- Health insurance valid across the Schengen area with €30,000 coverage and no exclusions, remaining valid until public health insurance starts after university enrollment.",
                )
            )
        add_section("التأمين الصحي", "Health Insurance", "insurance", ins_lines)

        # 6. Visa & Required Documents
        visa_bullets = []
        if "tlscontact" in source_lower or "75 يورو" in source_text:
            visa_bullets.append(
                self._localized(
                    language,
                    "- التقديم للتأشيرة الوطنية من القاهرة عبر TLScontact بموعد مسبق، الرسوم 75 يورو نقدًا بالجنيه المصري (37.5 يورو لمن هم دون 18 عامًا)، والبصمات إجبارية لمن فوق 6 سنوات؛ المعالجة 4–5 أسابيع وقد تستغرق أطول.",
                    "- National study visa via TLScontact in Cairo by appointment: 75 EUR fee paid in EGP cash (37.5 EUR under 18), fingerprints required over age 6; processing takes 4–5 weeks or longer.",
                )
            )
        if any(t in source_lower for t in ("videx", "جواز", "بيومتريت", "بيومت ريتين", "إقرارين")):
            visa_bullets.append(
                self._localized(
                    language,
                    "- المستندات المطلوبة: جواز سفر (أقل من 10 سنوات وصالح 3 أشهر بعد السفر مع صفحتين فارغتين)، استمارة VIDEX، صورتان بيومتريتان، سيرة ذاتية، خطاب دوافع، الشهادات والدرجات موثقة ومترجمة، خطاب القبول (محددًا لغة الدراسة)، وإقراران موقعان من نماذج السفارة.",
                    "- Required documents: passport (issued within 10 years, valid 3+ months after travel, 2 blank pages), VIDEX form, 2 biometric photos, CV, motivation letter, authenticated & translated certificates/transcripts, admission letter (stating language of study), and 2 signed embassy declarations.",
                )
            )
        add_section("التأشيرة والمستندات المطلوبة", "Visa & Required Documents", "visa_docs", visa_bullets)

        if len(lines) == 1:
            for chunk in chunks:
                text = self._clean_pdf_cost_text(chunk.get("text", ""))
                page = (chunk.get("metadata") or {}).get("page")
                ref = fmt_pages([page]) if page is not None else ""
                if text:
                    lines.append(f"- {text}{ref}")

        return "\n".join(lines)

    def _format_health_insurance_answer(self, chunks, language, query=""):
        source_text = self._clean_pdf_cost_text(
            "\n".join(chunk.get("text", "") for chunk in chunks)
        )
        source_lower = source_text.casefold()
        normalized_source = self._normalize_numeric_text(source_text)
        pages = []
        for chunk in chunks:
            page = (chunk.get("metadata") or {}).get("page")
            if page is not None and page not in pages:
                pages.append(page)

        countries = self._detect_countries(query) if query else []
        country_label = self._country_label(countries, language)
        if pages:
            citation = (
                f" (صفحة {'، '.join(str(p) for p in pages)})"
                if language == "ar"
                else f" ({', '.join(f'p. {p}' for p in pages)})"
            )
        else:
            citation = ""

        lines = [
            self._localized(
                language,
                f"متطلبات تغطية التأمين الصحي للدراسة في {country_label}{citation}:"
                if countries
                else f"متطلبات تغطية التأمين الصحي{citation}:",
                f"Health insurance coverage requirements for studying in {country_label}{citation}:"
                if countries
                else f"Health insurance coverage requirements{citation}:",
            )
        ]

        bullets = []
        if "30000" in normalized_source:
            amount_label = "€30,000" if ("€" in source_text or "يورو" in source_text or "eur" in source_lower) else "30,000"
            if language == "ar":
                bullets.append(f"- تغطية التأمين الصحي المطلوبة: 30,000 يورو.")
            else:
                bullets.append(f"- Coverage amount: {amount_label} coverage.")

        if any(term in source_lower for term in ("schengen", "شنغن", "شنجن")):
            bullets.append(
                self._localized(
                    language,
                    "- الصلاحية الجغرافية: سارٍ في جميع دول منطقة شنغن.",
                    "- Geographic validity: valid throughout the Schengen area.",
                )
            )

        if any(
            term in source_lower
            for term in (
                "no exclusions", "without exclusions",
                "بدون استثناءات", "دون استثناءات", "لا توجد استثناءات",
            )
        ):
            bullets.append(
                self._localized(
                    language,
                    "- الاستثناءات: بدون استثناءات.",
                    "- Exclusions: no exclusions.",
                )
            )

        if any(
            term in source_lower
            for term in (
                "public health insurance starts",
                "public health insurance begins",
                "التأمين الحكومي يبدأ بعد التسجيل",
                "after university enrollment",
            )
        ):
            bullets.append(
                self._localized(
                    language,
                    "- مدة الصلاحية: يظل ساريًا حتى يبدأ التأمين الصحي الحكومي بعد التسجيل في الجامعة.",
                    "- Duration: remains valid until public health insurance starts after university enrollment.",
                )
            )

        if not bullets:
            for chunk in chunks:
                text = self._clean_pdf_cost_text(chunk.get("text", ""))
                if text:
                    bullets.append(f"- {text}")

        lines.extend(bullets)
        return "\n".join(lines)

    # ==========================================
    # Budget calculation
    # ==========================================

    def _build_budget_estimates(self, query, chunks):

        if not self._is_total_budget_query(query):
            return None

        countries = self._detect_countries(query)

        if "ألمانيا" not in countries:
            return None

        if not self.budget_extractor or not self.budget_calculator:
            return None

        extracted = self.budget_extractor.extract(
            chunks=chunks,
            country="ألمانيا"
        )

        if not extracted:
            return None

        living = extracted.get("monthly_living")

        public_fees = extracted.get(
            "annual_public_semester_contribution"
        )

        additional_state_fees = extracted.get(
            "additional_state_fees_per_year"
        )

        private_tuition = extracted.get(
            "annual_private_tuition"
        )

        if not living or not public_fees or not private_tuition:
            return None

        monthly_living = (
            living["min"],
            living["max"]
        )

        public_result = self.budget_calculator.calculate(
            monthly_living=monthly_living,
            annual_tuition=(0, 0),
            tuition_type="public",
            annual_mandatory_fees=(
                public_fees["min"],
                public_fees["max"]
            )
        )

        public_with_state_fees_result = None

        if additional_state_fees:
            public_with_state_fees_result = (
                self.budget_calculator.calculate(
                    monthly_living=monthly_living,
                    annual_tuition=(0, 0),
                    tuition_type="public_with_state_fees",
                    annual_mandatory_fees=(
                        additional_state_fees["min"],
                        additional_state_fees["max"]
                    )
                )
            )

        private_result = self.budget_calculator.calculate(
            monthly_living=monthly_living,
            annual_tuition=(
                private_tuition["min"],
                private_tuition["max"]
            ),
            tuition_type="private"
        )

        return {
            "country": "ألمانيا",
            "currency": extracted["currency"],
            "public_university": public_result,
            "public_university_with_state_fees": (
                public_with_state_fees_result
            ),
            "private_university": private_result,
            "extraction_sources": extracted["sources"]
        }

    # ==========================================
    # Tuition extraction
    # ==========================================

    def _build_tuition_estimate(self, query, chunks):

        is_private = self._is_private_tuition_query(query)
        is_public = self._is_public_tuition_query(query)

        if not is_private and not is_public:
            return None

        countries = self._detect_countries(query)
        results = []
        seen = set()

        for chunk in chunks:
            text = chunk.get("text", "")
            lower = text.lower()
            metadata = chunk.get("metadata", {})

            # التحقق من الدولة
            if countries and not any(
                alias.lower() in lower
                for country in countries
                for alias in self.COUNTRY_ALIASES[country]
            ):
                continue

            # في حالة ألمانيا نعتمد فقط على صفحات الرسوم المحددة
            if "ألمانيا" in countries:
                page = metadata.get("page")

                try:
                    page = int(page)
                except (TypeError, ValueError):
                    continue

                if page not in self.GERMANY_TUITION_PAGES:
                    continue

            public = (
                any(
                    term.lower() in lower
                    for term in self.PUBLIC_TUITION_TERMS
                )
                or "حكومي" in lower
                or "حكومية" in lower
            )

            private = (
                any(
                    term.lower() in lower
                    for term in self.PRIVATE_TUITION_TERMS
                )
                or "خاص سنويا" in lower
                or "خاص سنويًا" in lower
                or "جامعة خاصة" in lower
            )

            if is_private and is_public:
                if not private and not public:
                    continue

            elif is_private and not private:
                continue

            elif is_public and not public:
                continue

            source = metadata.get("source")
            page = metadata.get("page")

            key = (
                chunk.get("chunk_id"),
                source,
                page,
                text
            )

            if key in seen:
                continue

            seen.add(key)

            results.append({
                "text": text,
                "source": source,
                "page": page,
            })

        return results or None

    @staticmethod
    def _normalize_tuition_text(text):
        text = re.sub(r"\s+", " ", text)
        text = text.replace("–", "-").replace("—", "-")
        return text.strip()

    @staticmethod
    def _clean_tuition_number(number):
        return re.sub(r"[\s,]", "", number)

    def _extract_public_tuition_details(self, text):
        details = []

        madrid_annual_match = re.search(
            r"حكومي\s*سنويا\s*"
            r"\(\s*بيزنس\s*/\s*هندسة\s*\)\s*[:：]\s*"
            r"([\d,]+)\s*[-–—]\s*([\d,]+)\s*يورو"
            r".{0,30}مدريد",
            text
        )

        if madrid_annual_match:
            amounts = sorted(
                int(self._clean_tuition_number(value))
                for value in madrid_annual_match.groups()
            )
            details.append(
                "الرسوم الحكومية السنوية (بيزنس / هندسة) في مدريد: "
                f"{amounts[0]:,} - {amounts[1]:,} يورو."
            )

        # المساهمة الفصلية العادية
        normal_match = re.search(
            r"(?:من\s*)?([\d,\s]+?)\s*"
            r"(?:لـ|إلى|-)\s*"
            r"([\d,\s]+?)\s*يورو\s*"
            r"(?:كل\s*)?[/في]?\s*فصل",
            text
        )

        if normal_match:
            minimum = self._clean_tuition_number(
                normal_match.group(1)
            )
            maximum = self._clean_tuition_number(
                normal_match.group(2)
            )

            if minimum.isdigit() and maximum.isdigit():
                details.append(
                    f"المساهمة الفصلية المعتادة: "
                    f"{int(minimum):,} - "
                    f"{int(maximum):,} يورو."
                )

        # بعض الولايات ذات الرسوم الإضافية
        state_match = re.search(
            r"بعض\s*(?:الولايات|الواليات).{0,50}?"
            r"([\d,\s]+?)\s*"
            r"(?:لـ|إلى|-)\s*"
            r"([\d,\s]+?)\s*"
            r"(?:يورو)?\s*(?:[/في])?\s*فصل",
            text
        )

        if state_match:
            minimum = self._clean_tuition_number(
                state_match.group(1)
            )
            maximum = self._clean_tuition_number(
                state_match.group(2)
            )

            if minimum.isdigit() and maximum.isdigit():
                details.append(
                    f"رسوم بعض الولايات: "
                    f"{int(minimum):,} - "
                    f"{int(maximum):,} يورو للفصل."
                )

        # بادن فورتمبرج
        baden_match = re.search(
            r"بادن\s*[-–]?\s*فورتمبرج.{0,100}?"
            r"([\d,\s]+?)\s*يورو",
            text
        )

        if baden_match:
            amount = self._clean_tuition_number(
                baden_match.group(1)
            )

            if amount.isdigit():
                details.append(
                    f"بادن فورتمبرج: "
                    f"{int(amount):,} يورو للفصل."
                )

        # بافاريا
        bavaria_match = re.search(
            r"بافاريا.{0,120}?"
            r"([\d,\s]+?)\s*"
            r"(?:لـ|إلى|-)\s*"
            r"([\d,\s]+?)\s*يورو",
            text
        )

        if bavaria_match:
            minimum = self._clean_tuition_number(
                bavaria_match.group(1)
            )
            maximum = self._clean_tuition_number(
                bavaria_match.group(2)
            )

            if minimum.isdigit() and maximum.isdigit():
                details.append(
                    f"بافاريا: {int(minimum):,} - "
                    f"{int(maximum):,} يورو للفصل."
                )

        # جامعة ميونخ التقنية
        tum_match = re.search(
            r"جامعة ميونخ التقنية.{0,120}?"
            r"([\d,\s]+?)\s*"
            r"(?:لـ|إلى|-)\s*"
            r"([\d,\s]+?)\s*"
            r"للبكالوريوس.{0,80}?"
            r"([\d,\s]+?)\s*"
            r"(?:لـ|إلى|-)\s*"
            r"([\d,\s]+?)\s*"
            r"للماجستير",
            text
        )

        if tum_match:
            values = [
                self._clean_tuition_number(value)
                for value in tum_match.groups()
            ]

            if all(value.isdigit() for value in values):
                values = [int(value) for value in values]

                details.append(
                    f"جامعة ميونخ التقنية: "
                    f"{values[0]:,} - {values[1]:,} "
                    f"يورو للبكالوريوس، و"
                    f"{values[2]:,} - {values[3]:,} "
                    f"يورو للماجستير في الفصل."
                )

        return details

    def _extract_private_tuition_details(self, text):
        details = []

        private_match = re.search(
            r"خاص(?:ة)?\s*(?:سنويا|سنويًا|سنوي)?\s*[:：]?\s*"
            r"(?:من\s*)?"
            r"([\d,\s]+?)\s*"
            r"(?:لـ|إلى|-)\s*"
            r"([\d,\s]+?)\s*يورو"
            r"(?:\s*في\s*السنة|\s*سنويا|\s*سنويًا)?",
            text
        )

        if private_match:
            minimum = self._clean_tuition_number(
                private_match.group(1)
            )
            maximum = self._clean_tuition_number(
                private_match.group(2)
            )

            if minimum.isdigit() and maximum.isdigit():
                details.append(
                    f"الرسوم الدراسية السنوية: "
                    f"{int(minimum):,} - "
                    f"{int(maximum):,} يورو."
                )

        return details

    def _translate_tuition_detail(self, detail, language):
        if language == "ar":
            return detail

        amounts = re.findall(r"\d[\d,]*", detail)
        amount_text = [value.replace(",", "") for value in amounts]

        if "الرسوم الحكومية السنوية (بيزنس / هندسة)" in detail:
            return (
                "Annual public tuition (business/engineering) in Madrid: "
                f"{int(amount_text[0]):,}–{int(amount_text[1]):,} EUR."
            )

        if "جامعة ميونخ التقنية" in detail and len(amount_text) >= 4:
            return (
                "Technical University of Munich: "
                f"{int(amount_text[0]):,}–{int(amount_text[1]):,} EUR "
                "per semester for bachelor's programs, and "
                f"{int(amount_text[2]):,}–{int(amount_text[3]):,} EUR "
                "per semester for master's programs."
            )

        if "بادن" in detail and amount_text:
            return (
                f"Baden-Württemberg: {int(amount_text[0]):,} EUR "
                "per semester."
            )

        if "بافاريا" in detail and len(amount_text) >= 2:
            return (
                f"Bavaria: {int(amount_text[0]):,}–"
                f"{int(amount_text[1]):,} EUR."
            )

        if "الولايات" in detail and len(amount_text) >= 2:
            return (
                f"Additional fees in some states: {int(amount_text[0]):,}–"
                f"{int(amount_text[1]):,} EUR per semester."
            )

        if len(amount_text) >= 2:
            if "سنوية" in detail or "السنوية" in detail:
                return (
                    f"Annual tuition: {int(amount_text[0]):,}–"
                    f"{int(amount_text[1]):,} EUR."
                )
            return (
                f"Typical semester contribution: {int(amount_text[0]):,}–"
                f"{int(amount_text[1]):,} EUR per semester."
            )

        return detail

    def _format_tuition_answer(
        self,
        estimate,
        country=None,
        language="ar",
        include_public=True,
        include_private=True
    ):

        public_details = []
        private_details = []

        for item in estimate:

            text = self._normalize_tuition_text(
                item.get("text", "")
            )

            lower = text.lower()

            if "حكومي" in lower or "حكومية" in lower:
                extracted = self._extract_public_tuition_details(
                    text
                )

                for detail in extracted:
                    if detail not in public_details:
                        public_details.append(detail)

            if (
                "خاص" in lower
                or "خاصة" in lower
                or "private" in lower
            ):
                extracted = self._extract_private_tuition_details(
                    text
                )

                for detail in extracted:
                    if detail not in private_details:
                        private_details.append(detail)

        country_label = country or (
            "الدليل" if language == "ar" else "the guide"
        )
        if country_label in self.COUNTRY_NAMES_EN and language == "en":
            country_label = self.COUNTRY_NAMES_EN[country_label]

        localize = lambda arabic, english: self._localized(
            language,
            arabic,
            english
        )
        lines = [localize(
            f"معلومات الرسوم الدراسية في {country_label}:",
            f"Tuition information for {country_label}:"
        )]

        if include_public and public_details:
            lines.extend([
                "",
                localize(
                    "أولاً: الجامعات الحكومية",
                    "Public universities:"
                ),
            ])

            for detail in public_details:
                lines.append(
                    "- " + self._translate_tuition_detail(detail, language)
                )

        elif include_public:
            lines.extend([
                "",
                localize(
                    "لم يتم العثور على تفاصيل كافية "
                    "لرسوم الجامعات الحكومية.",
                    "The retrieved text did not contain enough detail "
                    "about public university fees."
                )
            ])

        if include_private and private_details:
            lines.extend([
                "",
                localize(
                    "ثانياً: الجامعات الخاصة",
                    "Private universities:"
                ),
            ])

            for detail in private_details:
                lines.append(
                    "- " + self._translate_tuition_detail(detail, language)
                )

        elif include_private:
            lines.extend([
                "",
                localize(
                    "لم يتم العثور على تفاصيل كافية "
                    "لرسوم الجامعات الخاصة.",
                    "The retrieved text did not contain enough detail "
                    "about private university fees."
                )
            ])

        notes = []
        if any("المساهمة الفصلية المعتادة" in detail for detail in public_details):
            notes.append(localize(
                "- المساهمة الفصلية في الجامعات الحكومية "
                "ليست بالضرورة رسومًا دراسية.",
                "- A public-university semester contribution is not "
                "necessarily tuition."
            ))
        if any("رسوم بعض الولايات" in detail for detail in public_details):
            notes.append(localize(
                "- تختلف الرسوم حسب الولاية والجامعة والبرنامج.",
                "- Fees vary by state, university, and program."
            ))
        notes.append(localize(
            "- الأرقام وفقًا للبيانات الموجودة في الدليل، "
            "ويجب مراجعة موقع الجامعة للتأكد من الرسوم الحالية.",
            "- Figures are from the guide; check the university's "
            "website for current fees."
        ))
        lines.extend(["", localize("ملحوظات:", "Notes:"), *notes])

        return "\n".join(lines)

    # ==========================================
    # Housing extraction
    # ==========================================

    def _extract_housing_data(self, chunks):

        results = {
            "university": None,
            "shared_room": None,
            "munich": None,
            "sources": [],
        }

        for chunk in chunks:
            text = chunk.get("text", "")
            matched = False

            match = re.search(
                r"السكن الجامعي.{0,150}?متوسط(?:ه|ها)?\s*([\d,]+)\s*يورو",
                text,
                re.IGNORECASE | re.DOTALL
            )

            if match:
                results["university"] = float(
                    match.group(1).replace(",", "")
                )
                matched = True

            match = re.search(
                r"غرفة في\s*شقة مشتركة.{0,150}?متوسط(?:ه|ها)?\s*([\d,]+)\s*يورو",
                text,
                re.IGNORECASE | re.DOTALL
            )

            if match:
                results["shared_room"] = float(
                    match.group(1).replace(",", "")
                )
                matched = True

            match = re.search(
                r"في ميونخ.{0,80}?بتوصل\s*([\d,]+)",
                text,
                re.IGNORECASE | re.DOTALL
            )

            if match:
                results["munich"] = float(
                    match.group(1).replace(",", "")
                )
                matched = True

            if matched:
                metadata = chunk.get("metadata", {})

                source = {
                    "source": metadata.get("source"),
                    "page": metadata.get("page"),
                }

                if source not in results["sources"]:
                    results["sources"].append(source)

        return results if results["sources"] else None

    # ==========================================
    # Answer formatting
    # ==========================================

    @staticmethod
    def _format_range(data):
        return (
            f"{data['min']:,.0f} - "
            f"{data['max']:,.0f}"
        )

    def _format_housing_answer(self, data, query):

        if not data:
            return ""

        language = self._query_language(query)
        countries = self._detect_countries(query)
        country = self._country_label(countries, language)
        localize = lambda arabic, english: self._localized(
            language,
            arabic,
            english
        )
        lines = [localize(
            f"وفقًا للبيانات الموجودة في الدليل، تكاليف السكن في {country} هي:",
            f"Housing costs for {country}, according to the guide:"
        )]

        if data["university"] is not None:
            lines.append(
                localize(
                    f"- السكن الجامعي: متوسط {data['university']:,.0f} "
                    "يورو شهريًا شامل المرافق.",
                    f"- University accommodation: an average of "
                    f"{data['university']:,.0f} EUR per month, utilities "
                    "included."
                )
            )

        if data["shared_room"] is not None:
            lines.append(
                localize(
                    f"- غرفة في شقة مشتركة: متوسط "
                    f"{data['shared_room']:,.0f} يورو شهريًا.",
                    f"- A room in a shared apartment: an average of "
                    f"{data['shared_room']:,.0f} EUR per month."
                )
            )

        if data["munich"] is not None and any(
            term in query.lower()
            for term in ("ميونخ", "munich")
        ):
            lines.append(
                localize(
                    f"- في ميونخ: قد تصل تكلفة الغرفة إلى "
                    f"{data['munich']:,.0f} يورو.",
                    f"- In Munich, room costs may reach "
                    f"{data['munich']:,.0f} EUR."
                )
            )

        lines.extend([
            "",
            localize(
                "ملحوظة: هذه الأرقام واردة في الدليل، "
                "ولا تمثل بالضرورة الأسعار الحالية.",
                "Note: These figures come from the guide and may not "
                "represent current prices."
            )
        ])

        return "\n".join(lines)

    def _format_budget_answer(self, estimates, language="ar"):

        if not isinstance(estimates, dict):
            return str(estimates)

        currency = estimates.get("currency", "EUR")

        localize = lambda arabic, english: self._localized(
            language,
            arabic,
            english
        )
        lines = [
            localize(
                "الميزانية السنوية التقديرية للدراسة في ألمانيا:",
                "Estimated annual study budget for Germany:"
            ),
            "",
            localize(
                "أولاً: الجامعة الحكومية (الرسوم العادية)",
                "Public university (standard fees):"
            ),
        ]

        public = estimates["public_university"]

        lines.extend([
            localize("المعيشة السنوية: ", "Annual living costs: ")
            + self._format_range(public["annual_living"]) + f" {currency}",

            localize(
                "المساهمات والرسوم الإلزامية: ",
                "Mandatory contributions and fees: "
            )
            + self._format_range(public["annual_mandatory_fees"])
            + f" {currency}",

            localize("إجمالي السنة الأولى: ", "First-year total: ")
            + self._format_range(public["partial_first_year_total"])
            + f" {currency}",
        ])

        state_fees = estimates.get(
            "public_university_with_state_fees"
        )

        if state_fees:
            lines.extend([
                "",
                localize(
                    "ثانياً: الجامعة الحكومية في الولايات ذات الرسوم الأعلى",
                    "Public university in states with higher fees:"
                ),

                localize("المعيشة السنوية: ", "Annual living costs: ")
                + self._format_range(
                    state_fees["annual_living"]
                )
                + f" {currency}",

                localize(
                    "رسوم الولاية السنوية: ",
                    "Annual state fees: "
                )
                + self._format_range(
                    state_fees["annual_mandatory_fees"]
                )
                + f" {currency}",

                localize("إجمالي السنة الأولى: ", "First-year total: ")
                + self._format_range(
                    state_fees["partial_first_year_total"]
                )
                + f" {currency}",
            ])

        lines.extend([
            "",
            localize("ثالثاً: الجامعة الخاصة", "Private university:"),
        ])

        private = estimates["private_university"]

        lines.extend([
            localize("المعيشة السنوية: ", "Annual living costs: ")
            + self._format_range(private["annual_living"])
            + f" {currency}",

            localize(
                "الرسوم الدراسية السنوية: ",
                "Annual tuition: "
            )
            + self._format_range(private["annual_tuition"])
            + f" {currency}",

            localize("إجمالي السنة الأولى: ", "First-year total: ")
            + self._format_range(
                private["partial_first_year_total"]
            )
            + f" {currency}",
        ])

        lines.extend([
            "",
            localize("ملاحظات:", "Notes:"),
            localize(
                "- الأرقام تقديرية وفقًا للبيانات الموجودة في الدليل.",
                "- Figures are estimates based on the guide."
            ),
            localize(
                "- رسوم الولايات ذات الرسوم الأعلى محسوبة بدلاً من الرسوم "
                "الحكومية العادية، وليست بالإضافة إليها.",
                "- Higher state fees replace the standard public fees in "
                "this estimate; they are not added on top."
            ),
            localize(
                "- هذه التقديرات لا تمثل بالضرورة الأسعار الحالية لكل "
                "الجامعات.",
                "- These estimates may not reflect current prices at every "
                "university."
            ),
        ])

        return "\n".join(lines)

    # ==========================================
    # Monthly comparison
    # ==========================================

    def _extract_monthly_country_data(self, chunks):

        results = []
        seen_countries = set()

        for chunk in chunks:
            text = chunk.get("text", "")

            country = None

            for name, aliases in self.COUNTRY_ALIASES.items():
                if any(
                    alias.lower() in text.lower()
                    for alias in aliases
                ):
                    country = name
                    break

            if not country or country in seen_countries:
                continue

            living_match = re.search(
                r"معيشة\s*شهريا[^:|]*:\s*([^|\n]+)",
                text,
                re.IGNORECASE
            )

            if not living_match:
                continue

            living_text = living_match.group(1)

            number_pattern = r"\d+(?:\s*,\s*\d{3})*(?:\.\d+)?"

            range_match = re.search(
                rf"({number_pattern})\s*[-–—]\s*({number_pattern})",
                living_text
            )

            if not range_match:
                continue

            value1 = float(
                re.sub(r"[,\s]", "", range_match.group(1))
            )

            value2 = float(
                re.sub(r"[,\s]", "", range_match.group(2))
            )

            minimum = min(value1, value2)
            maximum = max(value1, value2)

            lower = living_text.lower()

            if "يورو" in lower or "eur" in lower or "€" in lower:
                currency = "EUR"

            elif any(
                word in lower
                for word in ["دولار", "دوالر", "usd"]
            ) or "$" in living_text:
                currency = "USD"

            else:
                currency = None

            metadata = chunk.get("metadata", {})

            results.append({
                "country": country,
                "min": minimum,
                "max": maximum,
                "currency": currency,
                "source": metadata.get("source"),
                "page": metadata.get("page"),
            })

            seen_countries.add(country)

        return results

    def _format_monthly_comparison(self, data, language="ar"):

        if len(data) < 2:
            return ""

        currencies = {
            item["currency"] for item in data
        }

        localize = lambda arabic, english: self._localized(
            language,
            arabic,
            english
        )
        lines = [localize(
            "مقارنة تكاليف المعيشة الشهرية:",
            "Monthly living-cost comparison:"
        )]

        for item in data:

            country = item["country"]
            if language == "en":
                country = self.COUNTRY_NAMES_EN.get(country, country)

            if item["currency"]:
                amount = (
                    f"{item['min']:,.0f} - "
                    f"{item['max']:,.0f} "
                    f"{item['currency']}"
                )
            else:
                amount = localize(
                    "العملة غير محددة في المصدر",
                    "Currency is not specified in the source"
                )

            lines.append(
                f"- {country}: {amount}"
            )

        if None in currencies:
            lines.append(
                localize(
                    "بعض البيانات لا تحدد العملة، "
                    "لذلك لا يمكن إجراء مقارنة مالية كاملة.",
                    "Some figures do not specify a currency, so a complete "
                    "financial comparison is not possible."
                )
            )

        elif len(currencies) > 1:
            lines.append(
                localize(
                    "البيانات تستخدم عملات مختلفة، "
                    "ولا يمكن ترتيب الدول دون تحويل العملات.",
                    "The figures use different currencies, so the "
                    "countries cannot be ranked without currency conversion."
                )
            )

        else:
            lowest = min(
                data,
                key=lambda item: item["min"]
            )

            lines.append(
                localize(
                    f"أقل حد أدنى في البيانات هو "
                    f"{lowest['country']} بقيمة "
                    f"{lowest['min']:,.0f} "
                    f"{lowest['currency']} شهرياً.",
                    f"The lowest minimum in these figures is "
                    f"{self.COUNTRY_NAMES_EN.get(lowest['country'], lowest['country'])} "
                    f"at {lowest['min']:,.0f} {lowest['currency']} per month."
                )
            )

            lines.append(
                localize(
                    "قد تتداخل نطاقات التكاليف، "
                    "لذلك لا يمكن الجزم بأنها الأرخص في كل الحالات.",
                    "The cost ranges may overlap, so it cannot be concluded "
                    "that this country is always the cheapest."
                )
            )

        return "\n".join(lines)

    # ==========================================
    # Main generation
    # ==========================================

    def generate(
        self,
        query,
        limit=10,
        retrieval_limit=20,
        source=None,
        progress_callback: Callable[[str], None] | None = None,
    ):
        if not query or not query.strip():
            raise ValueError("Query cannot be empty")

        request_started = time.perf_counter()
        model_call_counter = {"count": 0}
        language = self._query_language(query)
        countries = self._detect_countries(query)
        normalized_query = self._normalize_arabic_query(query)
        country_specific_hint = any(term in normalized_query for term in (
            "sperrkonto", "blocked account", "الحساب المغلق", "حساب مغلق",
        ))
        if not countries and not country_specific_hint and self._classify_question(query) in {
            "financial_proof", "documents", "visa"
        }:
            return {
                "answer": (
                    "تقصد أي دولة؟ تختلف متطلبات المال والأوراق والتأشيرة من دولة لأخرى."
                    if language == "ar"
                    else "Which country do you mean? Financial, document, and visa requirements vary by country."
                ),
                "sources": [],
                "retrieved_chunks": [],
                "budget_estimates": None,
                "tuition_estimate": None,
            }
        retrieval_options = {
            "query": query,
            "limit": limit,
            "retrieval_limit": retrieval_limit,
        }
        if source is not None:
            retrieval_options["source"] = source
        if progress_callback is not None:
            retrieval_options["progress_callback"] = progress_callback

        retrieval_started = time.perf_counter()
        try:
            retrieved_chunks = self.retriever.search(**retrieval_options)
        finally:
            logger.info(
                "answer_stage=retrieval elapsed_seconds=%.3f "
                "source=%s",
                time.perf_counter() - retrieval_started,
                source or "all",
            )

        if not retrieved_chunks:
            return {
                "answer": (
                    "لم يتم العثور على معلومات ذات صلة "
                    "في المستندات."
                    if language == "ar"
                    else "No relevant information was found "
                    "in the documents."
                ),
                "sources": [],
                "retrieved_chunks": [],
                "budget_estimates": None,
                "tuition_estimate": None,
            }

        if progress_callback is not None:
            progress_callback("context_construction")
        context_started = time.perf_counter()
        selected_chunks = self._filter_context(
            query=query,
            chunks=retrieved_chunks
        )
        answer_chunks = selected_chunks
        logger.info(
            "answer_stage=context_selection elapsed_seconds=%.3f "
            "retrieved_chunks=%d selected_chunks=%d",
            time.perf_counter() - context_started,
            len(retrieved_chunks),
            len(selected_chunks),
        )

        if not selected_chunks:
            return {
                "answer": (
                    "لم يتم العثور على معلومات كافية "
                    "للإجابة عن السؤال في المستندات."
                    if language == "ar"
                    else "No relevant information was found "
                    "in the documents."
                ),
                "sources": [],
                "retrieved_chunks": [],
                "budget_estimates": None,
                "tuition_estimate": None,
            }

        answer_chunks = self._select_generation_context(
            query=query,
            chunks=selected_chunks,
        )
        structured_answer = self._format_source_checklist(query, answer_chunks)
        if structured_answer is not None:
            logger.info(
                "answer_stage=structured_source_facts topic=%s country=%s "
                "selected_chunks=%d model_calls=0",
                self._classify_question(query),
                self._detect_countries(query)[0],
                len(answer_chunks),
            )

        # Housing extraction
        housing_data = None
        housing_answer = None

        if self._is_housing_cost_query(query):
            housing_data = self._extract_housing_data(
                selected_chunks
            )

            if housing_data:
                housing_answer = self._format_housing_answer(
                    housing_data,
                    query
                )

        # Budget calculation
        budget_estimates = self._build_budget_estimates(
            query=query,
            chunks=selected_chunks
        )

        # Tuition extraction
        tuition_estimate = None

        if (
            not budget_estimates
            and not housing_answer
            and self._classify_question(query) in {
                "study_cost", "public_tuition", "private_tuition"
            }
        ):
            tuition_estimate = self._build_tuition_estimate(
                query=query,
                chunks=selected_chunks
            )

        # Monthly comparison
        monthly_data = None
        monthly_comparison = None

        if (
            self._is_monthly_living_query(query)
            and not housing_answer
        ):
            monthly_data = self._extract_monthly_country_data(
                selected_chunks
            )

            monthly_comparison = self._format_monthly_comparison(
                monthly_data,
                language=language
            )

        # Select final answer
        if structured_answer is not None:
            answer = structured_answer

        elif housing_answer:
            answer = housing_answer

        elif budget_estimates:
            answer = self._format_budget_answer(
                budget_estimates,
                language=language
            )

        elif tuition_estimate:
            countries = self._detect_countries(query)
            country_label = (
                countries[0]
                if len(countries) == 1
                else self._country_label(countries, language)
            )
            answer = self._format_tuition_answer(
                tuition_estimate,
                country=country_label,
                language=language,
                include_public=self._is_public_tuition_query(query),
                include_private=self._is_private_tuition_query(query)
            )

        elif monthly_comparison:
            answer = monthly_comparison

        else:
            if progress_callback is not None:
                progress_callback("prompt_construction")
            answer_chunks = self._select_generation_context(
                query=query,
                chunks=selected_chunks,
            )
            question_type = self._classify_question(query)

            if (
                question_type == "study_requirements"
                and self._detect_countries(query) == ["ألمانيا"]
                and self._has_structured_study_requirements_evidence(answer_chunks)
            ):
                logger.info(
                    "answer_stage=structured_requirements "
                    "selected_chunks=%d prompt_chunks=%d llm_skipped=true",
                    len(selected_chunks),
                    len(answer_chunks),
                )
                answer = self._format_study_requirements_answer(
                    answer_chunks,
                    language,
                    query=query,
                )
            else:
                prompt_chunks = (
                    self._deduplicate_chunk_sentences(answer_chunks)
                    if len(answer_chunks) > 1
                    else answer_chunks
                )
                logger.info(
                    "answer_stage=generation_context selected_chunks=%d "
                    "prompt_chunks=%d configured_limit=%d country_count=%d",
                    len(selected_chunks),
                    len(answer_chunks),
                    self.max_context_chunks,
                    len(self._detect_countries(query)),
                )
                prompt = self._build_safe_prompt(
                    query=query,
                    selected_chunks=prompt_chunks
                )

                # Arabic source excerpts need language synthesis. Generate that
                # answer directly from evidence instead of paying for an initial
                # draft that will immediately be rewritten.
                source_has_arabic = any(
                    re.search(r"[\u0600-\u06ff]", chunk.get("text", ""))
                    for chunk in answer_chunks
                )
                direct_translation_path = (
                    language == "en"
                    and source_has_arabic
                    and len(countries) == 1
                    and countries[0] != "\u0623\u0644\u0645\u0627\u0646\u064a\u0627"
                    and question_type in {"documents", "visa", "study_requirements"}
                )
                if progress_callback is not None:
                    progress_callback("generation")
                if direct_translation_path:
                    answer = ""
                    logger.info(
                        "answer_stage=initial_generation_skipped reason=direct_evidence_translation"
                    )
                else:
                    model_call_counter["count"] += 1
                    answer = self.llm.generate(prompt)

                if (
                    question_type == "study_cost"
                    and not self._study_cost_answer_covers_evidence(
                        answer,
                        answer_chunks,
                        language=language,
                    )
                ):
                    logger.warning(
                        "answer_grounding_check_failed topic=study_cost "
                        "action=deterministic_evidence_formatter"
                    )
                    answer = self._format_study_cost_evidence_answer(
                        answer_chunks,
                        language,
                        query=query,
                    )

                if (
                    question_type == "health_insurance"
                    and not self._health_insurance_answer_is_grounded(
                        answer,
                        answer_chunks,
                        language=language,
                    )
                ):
                    logger.warning(
                        "answer_grounding_check_failed topic=health_insurance "
                        "action=deterministic_evidence_formatter"
                    )
                    answer = self._format_health_insurance_answer(
                        answer_chunks,
                        language,
                        query=query,
                    )

                if (
                    question_type == "financial_proof"
                    and not self._financial_proof_answer_is_grounded(
                        answer,
                        answer_chunks,
                        language=language,
                    )
                ):
                    logger.warning(
                        "answer_grounding_check_failed topic=financial_proof "
                        "action=deterministic_evidence_formatter"
                    )
                    answer = self._format_financial_proof_answer(
                        answer_chunks,
                        language,
                        query=query,
                    )

                if (
                    question_type in {"admission", "preparatory"}
                    and not self._admission_answer_is_grounded(
                        answer,
                        answer_chunks,
                        language=language,
                    )
                ):
                    logger.warning(
                        "answer_grounding_check_failed topic=%s "
                        "action=deterministic_evidence_formatter",
                        question_type,
                    )
                    answer = self._format_admission_answer(
                        answer_chunks,
                        language,
                        query=query,
                    )

                if (
                    question_type == "study_requirements"
                    and self._detect_countries(query) == ["ألمانيا"]
                    and not self._study_requirements_answer_is_grounded(
                        answer,
                        answer_chunks,
                        language=language,
                    )
                ):
                    logger.warning(
                        "answer_grounding_check_failed topic=study_requirements "
                        "action=deterministic_evidence_formatter"
                    )
                    answer = self._format_study_requirements_answer(
                        answer_chunks,
                        language,
                        query=query,
                    )

                # Visa answers use a structured, source-grounded formatter
                # to avoid dropping key fees or mixing insurance and language.
                if (
                    question_type == "visa"
                    and self._is_visa_query(query)
                    and self._detect_countries(query) == ["ألمانيا"]
                ):
                    visa_answer = self._format_visa_answer(
                        selected_chunks,
                        language=language
                    )
                    if visa_answer:
                        answer = visa_answer

        question_type = self._classify_question(query)
        requested_countries = self._detect_countries(query)
        if (
            structured_answer is None
            and
            question_type == "study_requirements"
            and len(requested_countries) == 1
            and requested_countries[0] != "\u0623\u0644\u0645\u0627\u0646\u064a\u0627"
        ):
            source_answer = self._study_requirement_source_answer(answer_chunks, language)
            if source_answer:
                answer = source_answer
        if (
            structured_answer is None
            and
            question_type in {"documents", "visa"}
            and requested_countries
            and requested_countries != ["ألمانيا"]
            and not self._checklist_answer_is_complete(
                answer,
                answer_chunks,
                question_type,
            )
        ):
            excerpt_answer = self._format_checklist_evidence_fallback(
                answer_chunks,
                language,
                question_type,
            )
            if excerpt_answer:
                logger.warning(
                    "answer_grounding_check_failed topic=%s "
                    "action=country_scoped_source_excerpt_fallback",
                    question_type,
                )
                answer = excerpt_answer

        if structured_answer is None:
            answer = self._rewrite_answer_in_requested_language(
                query,
                answer,
                answer_chunks,
                model_call_counter=model_call_counter,
            )

        # OCR/LLM formatting can insert spaces inside decimal thresholds
        # (for example, IELTS 5. 5 - 6. 5). Keep numeric values intact.
        answer = re.sub(r"(?<=\d)\.\s+(?=\d)", ".", answer)

        # --------------------------------------------------
        # Final country guard
        # --------------------------------------------------
        # If the question names exactly one country, remove obvious
        # references to other countries from the generated answer.
        #
        # This is intentionally conservative: it removes complete lines
        # that explicitly mention another country, but does not modify
        # numeric values or normal Arabic text.
        countries = self._detect_countries(query)

        if len(countries) == 1:
            target_country = countries[0]

            other_aliases = []

            for country, aliases in self.COUNTRY_ALIASES.items():
                if country == target_country:
                    continue

                other_aliases.extend(
                    alias.lower()
                    for alias in aliases
                )

            cleaned_lines = []
            germany_only_markers = (
                "sperrkonto", "blocked account", "11,904", "11 904", "11904",
                "videx", "tlscontact", "studienkolleg", "dsh-2",
                "aps", "thanaweya amma", "egyptian thanaweya",
                "ثانوية عامة مصرية", "الثانوية العامة المصرية",
                "الثانوية المصرية", "امتحان التثبيت",
            )

            for line in answer.splitlines():
                lower_line = line.lower()

                if target_country != "ألمانيا" and any(
                    marker in lower_line for marker in germany_only_markers
                ):
                    continue

                if target_country != "ألمانيا" and re.search(
                    r"\b(?:c1)\b", lower_line
                ) and any(term in lower_line for term in ("german", "ألماني", "الماني", "dsh")):
                    continue
                if target_country != "ألمانيا" and re.search(
                    r"(?:€\s*992|\b992\s*(?:eur|euro|يورو|per month|/month|شهري))",
                    lower_line,
                ):
                    continue

                if any(
                    alias in lower_line
                    for alias in other_aliases
                ):
                    continue

                cleaned_lines.append(line)

            answer = "\n".join(cleaned_lines).strip()

        if self._classify_question(query) == "visa":
            answer = self._separate_answer_categories(answer)
            answer = self._remove_insurance_amount_mislabeled_as_funds(
                answer,
                selected_chunks,
            )

        # Collect sources
        sources = []
        seen_sources = set()

        if housing_answer and housing_data:
            source_chunks = housing_data["sources"]
            source_type = "direct"

        elif budget_estimates:
            extraction_sources = budget_estimates.get(
                "extraction_sources", {}
            )
            source_chunks = list(extraction_sources.values())
            source_type = "direct"

        elif tuition_estimate:
            source_chunks = tuition_estimate
            source_type = "direct"

        elif monthly_comparison and monthly_data:
            source_chunks = monthly_data
            source_type = "direct"

        else:
            source_chunks = answer_chunks
            source_type = "metadata"

        for chunk in source_chunks:
            if source_type == "metadata":
                metadata = chunk.get("metadata", {})
                source = metadata.get("source")
                page = metadata.get("page")
            else:
                source = chunk.get("source")
                page = chunk.get("page")

            source_key = (source, page)

            if (
                source_key not in seen_sources
                and (source is not None or page is not None)
            ):
                seen_sources.add(source_key)

                sources.append({
                    "source": source,
                    "page": page,
                })

        logger.info(
            "answer_stage=complete elapsed_seconds=%.3f "
            "source=%s retrieved_chunks=%d selected_chunks=%d model_calls=%d",
            time.perf_counter() - request_started,
            source or "all",
            len(retrieved_chunks),
            len(selected_chunks),
            model_call_counter["count"],
        )
        return {
            "answer": answer,
            "sources": sources,
            "retrieved_chunks": answer_chunks,
            "budget_estimates": budget_estimates,
            "tuition_estimate": tuition_estimate,
        }
