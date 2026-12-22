
import re
import logging
import time
from collections.abc import Callable

from src.query_normalization import (
    COUNTRY_ALIASES,
    contains_country_alias,
    normalize_query_text,
)
from src.retrieval.bm25_retriever import BM25Retriever
from src.retrieval.dense_retriever import DenseRetriever
from src.retrieval.reranker import RRFFusion


logger = logging.getLogger(__name__)


class HybridRetriever:

    COUNTRY_ALIASES = COUNTRY_ALIASES

    BILINGUAL_BM25_CONCEPTS = (
        (
            ("health insurance", "medical insurance", "insurance coverage", "schengen",
             "التأمين الصحي", "تأمين صحي", "التأمين الطبي", "تأمين طبي",
             "تأمين السفر", "تأمين شنجن", "تأمين شنغن", "بوليصة التأمين",
             "شنغن", "شنجن"),
            "تأمين صحي التأمين الصحي شنجن 30000 بدون استثناءات health insurance schengen 30000",
        ),
        (
            ("sperrkonto", "blocked account", "financial proof", "proof of funds",
             "sponsorship", "scholarship", "الحساب المغلق", "حساب مغلق",
             "كشف حساب", "الضمان المالي", "بديل الحساب المغلق", "منحة",
             "إثبات القدرة المالية", "القدرة المالية", "الإثبات المالي", "إثبات مالي", "كفالة"),
            "الحساب المغلق Sperrkonto إثبات القدرة المالية 11904 992 تعهد كفالة منحة blocked account financial proof",
        ),
        (
            ("thanaweya", "secondary school", "high school", "الثانوية",
             "ثانوية عامة", "بعد الثانوية", "ينفع اقدم", "اقدر اقدم",
             "اقدم على جامعة", "التقديم على جامعة", "مجموع", "60%"),
            "الثانوية العامة المصرية 60% القبول المباشر سنة دراسية جامعة مصرية",
        ),
        (
            ("studienkolleg", "preparatory", "foundation year", "feststellungsprüfung",
             "feststellungspruefung", "السنة التحضيرية", "التحضيرية", "امتحان التثبيت"),
            "السنة التحضيرية Studienkolleg امتحان التثبيت المسار التقني الإنساني",
        ),
        (
            ("direct admission", "القبول المباشر"),
            "القبول المباشر سنة دراسية ناجحة في جامعة مصرية",
        ),
        (
            ("stream", "streams", "track", "tracks", "شعبة", "مسار", "مسارات"),
            "علمي علوم علمي رياضة أدبي مسارات المسار التقني الإنساني",
        ),
        (
            ("language", "proficiency", "b1", "b2", "c1", "ielts", "toefl", "dsh",
             "اللغة", "اللغة المطلوبة", "شهادة لغة", "ألماني كام", "إنجليزي كام",
             "مستوى الألماني", "مستوى الإنجليزي", "شهادة ألماني", "شهادة إنجليزي"),
            "اللغة B1 B2 C1 DSH IELTS TOEFL شهادة لغة",
        ),
        (
            ("uni-assist", "application", "documents", "authentication", "translation",
             "الأوراق", "الورق", "الورق المطلوب", "ورق التقديم", "ورق السفر",
             "المستندات", "التقديم", "ترجمة", "توثيق"),
            "uni-assist التقديم 75 يورو 30 الأوراق جواز السفر VIDEX ترجمة معتمدة توثيق خطاب القبول",
        ),
        (
            ("visa", "embassy", "tlscontact", "تأشيرة", "التأشيرة", "فيزا",
             "تأشيرة الدراسة", "فيزا الدراسة", "ورق الفيزا", "شروط الفيزا", "السفارة"),
            "التأشيرة TLScontact 75 يورو البصمات 4 5 أسابيع",
        ),
        (
            ("requirements", "conditions", "eligibility", "شروط", "متطلبات", "القبول",
             "محتاج ايه", "لازم ايه", "ايه المطلوب", "اعمل ايه", "عاوز اعرف", "عايز اعرف",
             "ازاي ادرس", "عشان ادرس", "اسافر ادرس", "مطلوب ايه"),
            "شروط متطلبات القبول الثانوية السنة التحضيرية اللغة الأوراق التأشيرة الإثبات المالي التأمين الصحي",
        ),
        (
            ("cost", "costs", "tuition", "tuition fees", "university fees", "fee", "fees",
             "bachelor", "bachelors", "bachelor's", "undergraduate", "master", "masters", "master's",
             "living", "housing", "rent", "all costs", "all documented costs", "budget", "money",
             "تكلفة", "تكاليف", "مصاريف", "رسوم", "معيشة", "سكن", "مبلغ", "فلوس", "ميزانية",
             "بكالوريوس", "ماجستير", "جامعات", "حكومي", "خاص", "كل التكاليف", "جميع التكاليف", "كل المصاريف",
             "تكلف كام", "يكلف كام", "بتكلف كام", "هتكلف كام", "هيكلف كام",
             "هصرف كام", "الدراسة بكام", "التكلفة كام", "المصاريف كام", "بكام", "قد ايه", "قد إيه"),
            "الجامعات والمصاريف حكومي خاص البكالوريوس الماجستير يورو زلوتي دولار سنويا للفصل شهريا مساهمة فصلية مصاريف المعيشة المعيشة والسكن السكن الجامعي سكن جامعي غرفة في شقة مشتركة التأشيرة الإثبات المالي تأمين رسوم التقديم",
        ),
    )

    def __init__(
        self,
        bm25_retriever: BM25Retriever,
        dense_retriever: DenseRetriever,
        rrf: RRFFusion,
        vector_store=None,
        required_source: str | None = None
    ):
        # When set, every search is confined to this document, including
        # searches whose caller names no source.
        self.required_source = required_source
        self.bm25_retriever = bm25_retriever
        self.dense_retriever = dense_retriever
        self.rrf = rrf
        self.vector_store = vector_store

        self.normalized_aliases = {
            country: [
                self._normalize(alias)
                for alias in aliases
            ]
            for country, aliases in self.COUNTRY_ALIASES.items()
        }

    @staticmethod
    def _normalize(text: str) -> str:
        return normalize_query_text(text)

    def _detect_countries(self, query: str) -> list[str]:
        normalized_query = self._normalize(query)

        detected = []

        for country, aliases in self.normalized_aliases.items():
            if any(
                contains_country_alias(normalized_query, alias)
                for alias in aliases
            ):
                detected.append(country)

        return detected

    _COMPARATIVE_COUNTRY_MENTION_RE = re.compile(
        r"(?:أغلى|أرخص|أفضل|أقل|أعلى|أصعب|أسهل|اكثر|أكثر)\s+من\s+"
        r"(?:ألمانيا|المانيا|إيطاليا|ايطاليا|إسبانيا|اسبانيا|المجر|هنغاريا|بولندا|تركيا|جورجيا)|"
        r"\b(?:more\s+expensive|cheaper|higher|lower|better|worse|easier|harder)\s+than\s+"
        r"(?:germany|italy|spain|hungary|poland|turkey|georgia)\b",
        re.IGNORECASE,
    )

    @classmethod
    def _strip_comparative_country_mentions(cls, text: str) -> str:
        return cls._COMPARATIVE_COUNTRY_MENTION_RE.sub(" ", text or "")

    def _mentions_country(
        self,
        text: str,
        country: str
    ) -> bool:
        normalized_text = self._normalize(self._strip_comparative_country_mentions(text))

        return any(
            contains_country_alias(normalized_text, alias)
            for alias in self.normalized_aliases[country]
        )

    def _countries_in_text(self, text: str) -> set[str]:
        return {
            country
            for country in self.COUNTRY_ALIASES
            if self._mentions_country(text, country)
        }

    def _retrieve_country_rows(
        self,
        countries: list[str],
        limit: int,
        source: str | None = None
    ) -> list[dict]:
        if self.vector_store is None:
            return []

        target_countries = set(countries)
        rows = []
        seen_chunks = set()

        # Over-fetch text matches before filtering out multi-country chunks so
        # dedicated single-country pages beyond the first N storage rows are not truncated.
        fetch_limit = max(limit * 5, 100)

        for country in countries:
            for alias in self.COUNTRY_ALIASES[country]:
                if source is None:
                    search_results = self.vector_store.search_by_text(
                        text=alias,
                        limit=fetch_limit
                    )
                else:
                    search_results = self.vector_store.search_by_text(
                        text=alias,
                        limit=fetch_limit,
                        source=source
                    )

                for result in search_results:
                    text = result.get("text", "")
                    mentioned_countries = self._countries_in_text(text)

                    if country not in mentioned_countries:
                        continue

                    if not mentioned_countries.issubset(target_countries):
                        continue

                    chunk_key = (
                        result.get("chunk_id")
                        or text
                    )
                    if chunk_key in seen_chunks:
                        continue

                    seen_chunks.add(chunk_key)
                    rows.append(result)

        rows.extend(self._page_continuations(rows, seen_chunks))
        return rows

    def _page_continuations(self, rows: list[dict], seen_chunks: set) -> list[dict]:
        """
        Find the rest of a country's page when it was split mid-section.

        Such a chunk may never repeat the country's name, so a text match alone
        silently loses its facts. It belongs to the country only if every other
        named chunk on that page does.
        """
        pages = {}
        for chunk in getattr(self.bm25_retriever, "documents", None) or []:
            metadata = chunk.get("metadata") or {}
            if metadata.get("page") is not None:
                key = (metadata.get("source"), metadata["page"])
                pages.setdefault(key, []).append(chunk)

        continuations = []
        for row in rows:
            metadata = row.get("metadata") or {}
            siblings = pages.pop((metadata.get("source"), metadata.get("page")), [])
            named = [self._countries_in_text(c.get("text", "")) for c in siblings]
            if len(set().union(*named)) != 1:
                continue
            for chunk, countries in zip(siblings, named):
                key = chunk.get("chunk_id") or chunk.get("text", "")
                if not countries and key not in seen_chunks:
                    seen_chunks.add(key)
                    continuations.append(chunk)
        return continuations

    def _country_priority(
        self,
        result: dict,
        target_countries: list[str]
    ) -> int:
        text = result.get("text", "")

        if not target_countries:
            return 0

        mentioned_targets = [
            country
            for country in target_countries
            if self._mentions_country(text, country)
        ]

        if mentioned_targets:
            return 0

        mentioned_other_countries = [
            country
            for country in self.COUNTRY_ALIASES
            if self._mentions_country(text, country)
        ]

        if mentioned_other_countries:
            return 2

        # General information that does not mention a country
        return 1

    @staticmethod
    def _has_germany_specific_evidence(text: str) -> bool:
        text = (text or "").casefold()
        markers = (
            "sperrkonto", "blocked account", "11,904", "11 904", "11904",
            "videx", "tlscontact", "studienkolleg", "dsh-2",
            "امتحان التثبيت", "feststellungsprüfung", "feststellungspruefung",
        )
        if any(marker in text for marker in markers):
            return True
        if re.search(r"\baps\b", text):
            return True
        if re.search(r"\b992\b", text) and any(
            term in text for term in ("euro", "eur", "يورو")
        ):
            return True
        return bool(re.search(r"\bc1\b", text)) and any(
            term in text
            for term in ("german", "ألماني", "الماني", "dsh")
        )

    def _expand_bm25_query(self, query: str) -> str:
        normalized_query = self._normalize(query)
        expansions = []

        for country in self._detect_countries(query):
            expansions.append(country)

        for triggers, expansion in self.BILINGUAL_BM25_CONCEPTS:
            if any(self._normalize(trigger) in normalized_query for trigger in triggers):
                expansions.append(expansion)

        if not expansions:
            return query

        return f"{query} " + " ".join(expansions)

    def search(
        self,
        query: str,
        limit: int = 5,
        retrieval_limit: int = 10,
        source: str | None = None,
        progress_callback: Callable[[str], None] | None = None,
    ) -> list[dict]:

        if not query or not query.strip():
            raise ValueError("Query cannot be empty")

        if limit <= 0 or retrieval_limit <= 0:
            raise ValueError(
                "Limits must be greater than zero"
            )

        if self.required_source is not None:
            if source is not None and source != self.required_source:
                raise ValueError(
                    "Only the official study abroad guide can be searched."
                )
            source = self.required_source

        # 1. Detect countries in the question
        target_countries = self._detect_countries(query)

        search_started = time.perf_counter()
        # 2. BM25 retrieval
        if progress_callback is not None:
            progress_callback("bm25_retrieval")
        bm25_started = time.perf_counter()
        bm25_query = self._expand_bm25_query(query)
        try:
            if source is None:
                bm25_results = self.bm25_retriever.search(
                    query=bm25_query,
                    limit=retrieval_limit
                )
            else:
                bm25_results = self.bm25_retriever.search(
                    query=bm25_query,
                    limit=retrieval_limit,
                    source=source
                )
        finally:
            logger.info(
                "retrieval_stage=bm25 elapsed_seconds=%.3f",
                time.perf_counter() - bm25_started,
            )

        # 3. Dense retrieval
        dense_options = {
            "query": query,
            "limit": retrieval_limit,
        }
        if source is not None:
            dense_options["source"] = source
        if progress_callback is not None:
            dense_options["progress_callback"] = progress_callback
        dense_results = self.dense_retriever.search(**dense_options)

        # 4. Retrieve country rows that may be missed by ranked search.
        if progress_callback is not None:
            progress_callback("country_retrieval")
        country_started = time.perf_counter()
        country_results = self._retrieve_country_rows(
            target_countries,
            limit=retrieval_limit,
            source=source
        )
        logger.info(
            "retrieval_stage=country_rows elapsed_seconds=%.3f "
            "country_count=%d result_count=%d",
            time.perf_counter() - country_started,
            len(target_countries),
            len(country_results),
        )

        result_lists = [bm25_results, dense_results]
        if country_results:
            result_lists.append(country_results)

        # retrieval_limit applies to each search, not the fused candidate set.
        if progress_callback is not None:
            progress_callback("hybrid_fusion")
        fusion_started = time.perf_counter()
        fusion_limit = sum(len(results) for results in result_lists)
        final_results = self.rrf.fuse(
            result_lists=result_lists,
            limit=max(fusion_limit, 1)
        )
        logger.info(
            "retrieval_stage=rrf elapsed_seconds=%.3f candidate_count=%d",
            time.perf_counter() - fusion_started,
            fusion_limit,
        )

        # 5. Remove duplicate chunks
        unique_results = []
        seen_ids = set()

        for result in final_results:
            chunk_id = result.get("chunk_id")

            if chunk_id is not None:
                if chunk_id in seen_ids:
                    continue

                seen_ids.add(chunk_id)

            unique_results.append(result)

        # Second barrier: never rely on the individual searches alone to keep
        # other indexed documents out of user-facing evidence.
        if self.required_source is not None:
            unique_results = [
                result
                for result in unique_results
                if (result.get("metadata") or {}).get("source")
                == self.required_source
            ]

        # An explicit country is a hard evidence boundary. Ranking alone can
        # still leave unrelated, high-scoring country chunks in the candidate
        # set, so remove them before applying the caller's result limit.
        if target_countries:
            target_set = set(target_countries)
            scoped_results = []
            for result in unique_results:
                mentioned = self._countries_in_text(result.get("text", ""))
                metadata = result.get("metadata") or {}
                metadata_country = metadata.get("country")
                if isinstance(metadata_country, str):
                    mentioned.update(self._detect_countries(metadata_country))
                if mentioned and not mentioned.issubset(target_set):
                    continue
                if (
                    "ألمانيا" not in target_set
                    and self._has_germany_specific_evidence(
                        result.get("text", "")
                    )
                ):
                    continue
                scoped_results.append(result)
            unique_results = scoped_results

        # 6. Prioritize chunks related to the requested country
        if target_countries:
            unique_results.sort(
                key=lambda result: self._country_priority(
                    result,
                    target_countries
                )
            )

        # 7. Return the requested number of results
        results = unique_results[:limit]
        logger.info(
            "retrieval_stage=hybrid_total elapsed_seconds=%.3f "
            "result_count=%d source=%s",
            time.perf_counter() - search_started,
            len(results),
            source or "all",
        )
        return results
