
import pytest

from src.retrieval.hybrid_retriever import HybridRetriever


class FakeBM25:
    def search(self, query, limit):
        return [
            {"chunk_id": "bm25_001", "text": "BM25 result"}
        ]


class FakeDense:
    def search(self, query, limit):
        return [
            {"chunk_id": "dense_001", "text": "Dense result"}
        ]


class FakeRRF:
    def fuse(self, result_lists, limit):
        assert len(result_lists) >= 2
        results = []
        seen = set()
        for result_list in result_lists:
            for result in result_list:
                if result["chunk_id"] not in seen:
                    seen.add(result["chunk_id"])
                    results.append(result)
        return results[:limit]


class FakeVectorStore:
    def search_by_text(self, text, limit):
        rows = {
            "ألمانيا": [
                {
                    "chunk_id": "germany_001",
                    "text": "الدولة: ألمانيا | معيشة شهريا: 850 – 1,100 يورو"
                }
            ],
            "إسبانيا": [
                {
                    "chunk_id": "spain_001",
                    "text": "الدولة: إسبانيا | معيشة شهريا: 900 – 1,360 يورو"
                }
            ]
        }

        return rows.get(text, [])


@pytest.fixture
def retriever():
    return HybridRetriever(
        bm25_retriever=FakeBM25(),
        dense_retriever=FakeDense(),
        rrf=FakeRRF(),
        vector_store=FakeVectorStore()
    )


def test_hybrid_search_returns_bm25_and_dense_results(retriever):
    results = retriever.search("Hybrid Search")

    ids = [item["chunk_id"] for item in results]

    assert "bm25_001" in ids
    assert "dense_001" in ids


def test_hybrid_search_retrieves_requested_country_rows(retriever):
    results = retriever.search(
        "قارن مصاريف المعيشة شهريا في ألمانيا وإسبانيا"
    )

    ids = [item["chunk_id"] for item in results]

    assert "germany_001" in ids
    assert "spain_001" in ids


def test_hybrid_search_does_not_duplicate_chunks(retriever):
    results = retriever.search("Hybrid Search")

    ids = [item["chunk_id"] for item in results]

    assert len(ids) == len(set(ids))


def test_hybrid_search_without_vector_store():
    retriever = HybridRetriever(
        bm25_retriever=FakeBM25(),
        dense_retriever=FakeDense(),
        rrf=FakeRRF()
    )

    results = retriever.search("Hybrid Search")

    ids = [item["chunk_id"] for item in results]

    assert "bm25_001" in ids
    assert "dense_001" in ids


def test_hybrid_search_passes_source_scope_to_all_retrievers():
    class SourceAwareBM25(FakeBM25):
        def __init__(self):
            self.requested_source = None

        def search(self, query, limit, source=None):
            self.requested_source = source
            return [{"chunk_id": "guide-bm25", "text": "Guide result"}]

    class SourceAwareDense(FakeDense):
        def __init__(self):
            self.requested_source = None

        def search(self, query, limit, source=None):
            self.requested_source = source
            return [{"chunk_id": "guide-dense", "text": "Guide result"}]

    class SourceAwareVectorStore(FakeVectorStore):
        def __init__(self):
            self.requested_sources = []

        def search_by_text(self, text, limit, source=None):
            self.requested_sources.append(source)
            return []

    bm25 = SourceAwareBM25()
    dense = SourceAwareDense()
    vector_store = SourceAwareVectorStore()
    retriever = HybridRetriever(
        bm25_retriever=bm25,
        dense_retriever=dense,
        rrf=FakeRRF(),
        vector_store=vector_store
    )

    results = retriever.search(
        "Germany tuition",
        source="guide.pdf"
    )

    assert bm25.requested_source == "guide.pdf"
    assert dense.requested_source == "guide.pdf"
    assert vector_store.requested_sources
    assert set(vector_store.requested_sources) == {"guide.pdf"}
    assert {chunk["chunk_id"] for chunk in results} == {
        "guide-bm25",
        "guide-dense",
    }


def test_hybrid_search_rejects_empty_query(retriever):
    with pytest.raises(ValueError, match="Query cannot be empty"):
        retriever.search("")


def test_hybrid_search_rejects_invalid_limits(retriever):
    with pytest.raises(ValueError, match="Limits must be greater than zero"):
        retriever.search("Hybrid Search", limit=0)
def test_hybrid_search_respects_final_limit(retriever):
    results = retriever.search(
        "قارن مصاريف المعيشة شهريا في ألمانيا وإسبانيا",
        limit=2,
        retrieval_limit=10
    )

    assert len(results) == 2

    ids = [item["chunk_id"] for item in results]

    # Country rows retain priority.
    assert ids == ["germany_001", "spain_001"]


def test_bilingual_bm25_expansion_retrieves_equivalent_arabic_and_english_evidence():
    from src.retrieval.bm25_retriever import BM25Retriever
    from src.retrieval.reranker import RRFFusion

    chunks = [
        {
            "chunk_id": "germany_p24_c1",
            "text": (
                "ألمانيا: الثانوية المصرية بمجموع 60% فأكتر بتدي الحق في دخول السنة التحضيرية "
                "(Studienkolleg) ثم امتحان التثبيت، ومش بتدي قبول مباشر في الجامعة. "
                "القبول المباشر بيتطلب سنة دراسية ناجحة في جامعة مصرية بعد الثانوية. "
                "علمي علوم بتفتح كل مسارات السنة التحضيرية، وعلمي رياضة المسار التقني (T)، "
                "والأدبي المسار الإنساني (G)."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "germany_p24_c2",
            "text": (
                "الحساب المغلق (Sperrkonto): 11,904 يورو للسنة = 992 يورو شهريا. "
                "البديل: تعهد كفالة من مقيم في ألمانيا أو خطاب منحة رسمية. "
                "تأمين صحي ساري في كل دول شنجن بتغطية 30,000 يورو بدون استثناءات "
                "لحد ما التأمين الحكومي يبدأ بعد التسجيل في الجامعة."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "spain_p28",
            "text": "إسبانيا: 600 يورو شهريا بحد أقصى 7,200 يورو.",
            "metadata": {"source": "guide.pdf", "page": 28},
        },
    ]

    bm25 = BM25Retriever()
    bm25.index_documents(chunks)

    class EmptyDense:
        def search(self, query, limit, source=None):
            return []

    hybrid = HybridRetriever(
        bm25_retriever=bm25,
        dense_retriever=EmptyDense(),
        rrf=RRFFusion(k=60),
    )

    pairs = [
        (
            "What is the Sperrkonto financial proof required in Germany?",
            "ما هو الحساب المغلق وإثبات القدرة المالية المطلوب في ألمانيا؟",
            "germany_p24_c2",
        ),
        (
            "What health insurance coverage is required for studying in Germany?",
            "ما هي تغطية التأمين الصحي المطلوبة للدراسة في ألمانيا؟",
            "germany_p24_c2",
        ),
        (
            "What is the Egyptian Thanaweya Amma requirement for Germany?",
            "ما شروط الثانوية العامة المصرية للدراسة في ألمانيا؟",
            "germany_p24_c1",
        ),
        (
            "What is the difference between Studienkolleg and direct admission in Germany?",
            "ما الفرق بين السنة التحضيرية والقبول المباشر في ألمانيا؟",
            "germany_p24_c1",
        ),
        (
            "What is التأمين الصحي required in Germany?",
            "ما هو حساب Sperrkonto المطلوب في ألمانيا؟",
            "germany_p24_c2",
        ),
    ]

    for en_query, ar_query, expected_id in pairs:
        en_ids = [item["chunk_id"] for item in hybrid.search(en_query, limit=3)]
        ar_ids = [item["chunk_id"] for item in hybrid.search(ar_query, limit=3)]
        assert expected_id in en_ids, f"Missing {expected_id} for {en_query}"
        assert expected_id in ar_ids, f"Missing {expected_id} for {ar_query}"


def test_colloquial_egyptian_arabic_retrieves_same_evidence_as_msa_and_english():
    from src.retrieval.bm25_retriever import BM25Retriever
    from src.retrieval.reranker import RRFFusion

    chunks = [
        {
            "chunk_id": "germany_p24_c1",
            "text": (
                "ألمانيا: الجامعات الحكومية بدون مصاريف دراسة، مساهمة فصلية 100 لـ 450 يورو. "
                "الجامعات الخاصة: من 9,000 لـ 14,000 يورو سنويا. "
                "الثانوية العامة المصرية بمجموع 60% فأكتر تدخل السنة التحضيرية (Studienkolleg) "
                "ثم امتحان التثبيت، والقبول المباشر يتطلب سنة دراسية ناجحة في جامعة مصرية. "
                "علمي علوم، علمي رياضة، أدبي، اللغة الألمانية B2 أو C1 أو IELTS."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "germany_p24_c2",
            "text": (
                "التقديم عبر uni-assist بـ 75 يورو ثم 30 يورو مع ترجمة معتمدة وتوثيق الأوراق. "
                "التأشيرة من القاهرة عبر TLScontact بـ 75 يورو وتأخذ 4 لـ 5 أسابيع. "
                "الحساب المغلق (Sperrkonto): 11,904 يورو للسنة = 992 يورو شهريا. "
                "البديل: تعهد كفالة أو خطاب منحة رسمية. "
                "تأمين صحي ساري في دول شنجن بتغطية 30,000 يورو بدون استثناءات."
            ),
            "metadata": {"source": "guide.pdf", "page": 24},
        },
        {
            "chunk_id": "germany_p25_c1",
            "text": (
                "الأوراق المطلوبة للتقديم والسفر: جواز سفر ساري، استمارة VIDEX، "
                "صور بيومترية، خطاب القبول، الشهادة والدرجات مترجمة وموثقة."
            ),
            "metadata": {"source": "guide.pdf", "page": 25},
        },
        {
            "chunk_id": "spain_p28",
            "text": "إسبانيا: 600 يورو شهريا بحد أقصى 7,200 يورو.",
            "metadata": {"source": "guide.pdf", "page": 28},
        },
    ]

    bm25 = BM25Retriever()
    bm25.index_documents(chunks)

    class EmptyDense:
        def search(self, query, limit, source=None):
            return []

    hybrid = HybridRetriever(
        bm25_retriever=bm25,
        dense_retriever=EmptyDense(),
        rrf=RRFFusion(k=60),
    )

    topic_triplets = [
        (
            "What are the requirements for studying in Germany?",
            "ما هي شروط الدراسة في ألمانيا؟",
            "محتاج ايه عشان ادرس في ألمانيا؟",
            "germany_p24_c1",
        ),
        (
            "How much does studying in Germany cost?",
            "كم تكلفة الدراسة في ألمانيا؟",
            "الدراسة في ألمانيا تكلف كام؟",
            "germany_p24_c1",
        ),
        (
            "What is the Sperrkonto financial proof in Germany?",
            "ما هو الحساب المغلق وإثبات القدرة المالية في ألمانيا؟",
            "الحساب المغلق ده كام؟",
            "germany_p24_c2",
        ),
        (
            "What health insurance coverage is required for Germany?",
            "ما هي شروط التأمين الصحي المطلوب للدراسة في ألمانيا؟",
            "التأمين الصحي لازم يكون عامل ازاي؟",
            "germany_p24_c2",
        ),
        (
            "Can Egyptian Thanaweya Amma students enter German universities?",
            "ما شروط القبول للثانوية العامة المصرية في ألمانيا؟",
            "ينفع اقدم على جامعة في ألمانيا بعد الثانوية؟",
            "germany_p24_c1",
        ),
        (
            "What documents are required for applying and visa in Germany?",
            "ما هي الأوراق المطلوبة للتقديم والتأشيرة في ألمانيا؟",
            "الورق المطلوب ايه؟",
            "germany_p25_c1",
        ),
        (
            "What are the student visa requirements for Germany?",
            "ما هي متطلبات التأشيرة الدراسية لألمانيا؟",
            "الفيزا بتحتاج ايه؟",
            "germany_p24_c2",
        ),
    ]

    for en_query, msa_query, egyptian_query, expected_id in topic_triplets:
        en_ids = [item["chunk_id"] for item in hybrid.search(en_query, limit=3)]
        msa_ids = [item["chunk_id"] for item in hybrid.search(msa_query, limit=3)]
        egy_ids = [item["chunk_id"] for item in hybrid.search(egyptian_query, limit=3)]
        assert expected_id in en_ids, f"Missing {expected_id} for English: {en_query}"
        assert expected_id in msa_ids, f"Missing {expected_id} for MSA: {msa_query}"
        assert expected_id in egy_ids, f"Missing {expected_id} for Egyptian Arabic: {egyptian_query}"


def test_hybrid_search_keeps_spain_and_poland_profiles_with_thanaweya_and_comparatives():
    from src.retrieval.bm25_retriever import BM25Retriever
    from src.retrieval.reranker import RRFFusion

    chunks = [
        {
            "chunk_id": "guide.pdf_p28_c1",
            "text": (
                "إسبانيا: الجامعات والمصاريف\n"
                "حكومي: في مدريد البكالوريوس من 6,822 لـ 8,186 يورو في السنة لـ 60 ساعة معتمدة. "
                "خاص: جامعة IE 26,500 يورو للسنة الأولى.\n"
                "القبول للثانوية المصرية لوحدها بتدي من 5 لـ 6 من 10."
            ),
            "metadata": {"source": "guide.pdf", "page": 28},
        },
        {
            "chunk_id": "guide.pdf_p29_c1",
            "text": (
                "المعيشة والسكن\n"
                "مدريد من 900 لـ 1,300 يورو شهريا شاملة، واشتراك المواصلات 54.60 يورو. "
                "الخلاصة لولي الأمر: إسبانيا أغلى من إيطاليا في الحكومي، لكن مسار القبول فيها واضح."
            ),
            "metadata": {"source": "guide.pdf", "page": 29},
        },
        {
            "chunk_id": "guide.pdf_p32_c1",
            "text": (
                "بولندا: الجامعات والمصاريف\n"
                "حكومي: المتوسط الرسمي للبرامج الإنجليزية حوالي 3,000 يورو في السنة، والنطاق العام من 2,000 لـ 6,000. "
                "جامعة وارسو التقنية: علوم حاسب 5,520 للبكالوريوس. "
                "الاعتراف بالثانوية المصرية عبر NAWA."
            ),
            "metadata": {"source": "guide.pdf", "page": 32},
        },
        {
            "chunk_id": "guide.pdf_p24_c1",
            "text": "ألمانيا: الثانوية المصرية بمجموع 60% فأكتر بتدخل السنة التحضيرية (Studienkolleg).",
            "metadata": {"source": "guide.pdf", "page": 24},
        },
    ]

    bm25 = BM25Retriever()
    bm25.index_documents(chunks)

    class EmptyDense:
        def search(self, query, limit, source=None):
            return []

    hybrid = HybridRetriever(
        bm25_retriever=bm25,
        dense_retriever=EmptyDense(),
        rrf=RRFFusion(k=60),
    )

    spain_tuition_ids = [
        c["chunk_id"]
        for c in hybrid.search("What are tuition fees in Spain for bachelor's students?", limit=5)
    ]
    spain_all_ids = [
        c["chunk_id"]
        for c in hybrid.search("What are all documented costs for studying in Spain?", limit=5)
    ]
    poland_ids = [
        c["chunk_id"]
        for c in hybrid.search("What are all documented costs for studying in Poland?", limit=5)
    ]

    assert "guide.pdf_p28_c1" in spain_tuition_ids
    assert "guide.pdf_p24_c1" not in spain_tuition_ids
    assert {"guide.pdf_p28_c1", "guide.pdf_p29_c1"}.issubset(set(spain_all_ids))
    assert "guide.pdf_p32_c1" in poland_ids
    assert "guide.pdf_p24_c1" not in poland_ids


def test_retrieve_country_rows_overfetches_past_filtered_multicountry_chunks():
    overview_chunks = [
        {
            "chunk_id": f"guide.pdf_p{i}_c1",
            "text": "إيطاليا وألمانيا وإسبانيا: معلومات عامة.",
            "metadata": {"source": "guide.pdf", "page": i},
        }
        for i in range(1, 22)
    ]
    italy_work_chunk = {
        "chunk_id": "guide.pdf_p27_c1",
        "text": "الشغل أثناء الدراسة في إيطاليا: 20 ساعة أسبوعيا بحد أقصى 1,040 ساعة في السنة.",
        "metadata": {"source": "guide.pdf", "page": 27},
    }
    all_matching = overview_chunks + [italy_work_chunk]

    class ManyMatchVectorStore:
        def __init__(self):
            self.limits = []

        def search_by_text(self, text, limit, source=None):
            self.limits.append(limit)
            if text == "إيطاليا":
                return all_matching[:limit]
            return []

    class EmptyBM25:
        def search(self, query, limit, source=None):
            return []

    class EmptyDense:
        def search(self, query, limit, source=None):
            return []

    vs = ManyMatchVectorStore()
    retriever = HybridRetriever(
        bm25_retriever=EmptyBM25(),
        dense_retriever=EmptyDense(),
        rrf=FakeRRF(),
        vector_store=vs,
    )

    results = retriever.search(
        "Compare work while studying in Spain and Italy",
        limit=10,
        retrieval_limit=20,
        source="guide.pdf",
    )

    assert any(limit >= 100 for limit in vs.limits)
    assert [chunk["chunk_id"] for chunk in results] == ["guide.pdf_p27_c1"]
