import pytest

from src.generation.answer_generator import AnswerGenerator
from src.api.main import _contextualize_question
from src.query_normalization import (
    normalize_query_text,
    prepare_retrieval_query,
)
from src.retrieval.bm25_retriever import BM25Retriever
from src.retrieval.dense_retriever import DenseRetriever
from src.student_profile import update_student_profile


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (
            "What are tution fees and accomodation in Germeny?",
            "what are tuition fees and accommodation in germany?",
        ),
        (
            "عايز اعرف متطلبت القبول في المانيه",
            "عايز اعرف متطلبات القبول في المانيا",
        ),
        (
            "ماجستر في اسبانيا",
            "ماجستير في اسبانيا",
        ),
        (
            "Need accomodation في ايطاليه",
            "need accommodation في ايطاليا",
        ),
    ],
)
def test_normalizes_explicit_english_arabic_and_mixed_variants(query, expected):
    assert normalize_query_text(query) == expected


@pytest.mark.parametrize(
    ("country_variant", "expected_country"),
    [
        ("Deutschland", "ألمانيا"),
        ("espania", "إسبانيا"),
        ("Italia", "إيطاليا"),
        ("هنجاريا", "المجر"),
        ("Polonia", "بولندا"),
        ("Türkiye", "تركيا"),
        ("Sakartvelo", "جورجيا"),
    ],
)
def test_country_aliases_cover_variants_for_all_supported_countries(
    country_variant,
    expected_country,
):
    generator = AnswerGenerator(None, None, None)

    assert generator._detect_countries(f"Study in {country_variant}") == [
        expected_country
    ]


def test_unknown_or_ambiguous_fragments_are_not_guessed():
    assert normalize_query_text("Study in Germ?") == "study in germ?"
    assert normalize_query_text("I need a bache degree and 1000 dolars") == (
        "i need a bache degree and 1000 dolars"
    )
    assert normalize_query_text("I am reading about Germania and Georgie") == (
        "i am reading about germania and georgie"
    )
    generator = AnswerGenerator(None, None, None)
    assert generator._detect_countries("I am reading about Germania and Georgie") == []
    assert generator._detect_countries("جامعة بولونيا في إيطاليا") == ["إيطاليا"]


def test_typos_are_used_consistently_by_follow_up_multi_intent_and_profile():
    generator = AnswerGenerator(None, None, None)

    follow_up, clarification = _contextualize_question(
        "طب شروط العمل؟",
        ["I want to study in Germeny."],
        generator,
    )
    assert clarification is None
    assert "سياق الدولة المقصودة: ألمانيا" in follow_up
    assert generator._detect_countries("What about Germeny?") == ["ألمانيا"]
    assert generator._classify_question("What are tution fees in Germany?") == (
        "study_cost"
    )
    assert {
        topic
        for topic, _ in generator._multi_intent_parts(
            "Tution fees and work requirements in Germeny"
        )
    } == {"study_cost", "work"}
    assert update_student_profile(
        "I want to study a Bachelor's degree in Germeny."
    ) == {
        "target_country": "Germany",
        "study_level": "Bachelor's",
    }


def test_uncorrected_country_fragment_triggers_clarification_not_retrieval():
    class UnexpectedRetriever:
        def search(self, **_kwargs):
            pytest.fail("An unrecognized country must not be inferred.")

    generator = AnswerGenerator(UnexpectedRetriever(), None, None)

    result = generator.generate("What are tution fees in Germ?")

    assert "Which country" in result["answer"]
    assert result["retrieved_chunks"] == []


def test_retrieval_preparation_corrects_typos_but_preserves_valid_queries():
    assert prepare_retrieval_query("What are Germany's tuition fees?") == (
        "What are Germany's tuition fees?"
    )
    assert prepare_retrieval_query("What are tution fees in Germeny?") == (
        "What are tuition fees in Germany?"
    )
    assert prepare_retrieval_query("Need accommodation في إيطاليا") == (
        "Need accommodation في ايطاليا"
    )


def test_dense_retriever_embeds_safe_correction_and_keeps_normal_query_unchanged():
    class RecordingEmbeddingService:
        def __init__(self):
            self.queries = []

        def generate_embedding(self, text):
            self.queries.append(text)
            return [1.0]

    class EmptyVectorStore:
        def search(self, query_embedding, limit, source=None):
            return []

    embeddings = RecordingEmbeddingService()
    retriever = DenseRetriever(embeddings, EmptyVectorStore())

    retriever.search("What are tution fees in Germeny?")
    retriever.search("What are Germany's tuition fees?")

    assert embeddings.queries == [
        "What are tuition fees in Germany?",
        "What are Germany's tuition fees?",
    ]


def test_bm25_retrieval_uses_the_same_safe_query_correction():
    retriever = BM25Retriever()
    retriever.index_documents(
        [
            {
                "chunk_id": "germany-tuition",
                "text": "Germany tuition fees are listed in the guide.",
                "metadata": {"source": "guide.pdf"},
            },
            {
                "chunk_id": "spain-visa",
                "text": "Spain visa rules are listed in the guide.",
                "metadata": {"source": "guide.pdf"},
            },
            {
                "chunk_id": "poland-housing",
                "text": "Poland housing options are listed in the guide.",
                "metadata": {"source": "guide.pdf"},
            },
        ]
    )

    results = retriever.search(
        "What are tution fees in Germeny?",
        source="guide.pdf",
    )

    assert [item["chunk_id"] for item in results] == ["germany-tuition"]


def test_bm25_retrieval_matches_arabic_letter_variants():
    retriever = BM25Retriever()
    retriever.index_documents(
        [
            {
                "chunk_id": "italy-living",
                "text": "تكاليف المعيشة في إيطاليا موضحة في الدليل.",
                "metadata": {"source": "guide.pdf"},
            },
            {
                "chunk_id": "spain-visa",
                "text": "متطلبات التأشيرة في إسبانيا موضحة في الدليل.",
                "metadata": {"source": "guide.pdf"},
            },
            {
                "chunk_id": "poland-work",
                "text": "قواعد العمل في بولندا موضحة في الدليل.",
                "metadata": {"source": "guide.pdf"},
            },
        ]
    )

    results = retriever.search(
        "تكاليف المعيشه في ايطاليا",
        source="guide.pdf",
    )

    assert results
    assert results[0]["chunk_id"] == "italy-living"


@pytest.mark.parametrize(
    ("query", "expected_country"),
    [
        ("إيه ورق فيزا الطالب للمجر، خصوصًا القبول والسكن؟", "المجر"),
        ("What insurence do I need for Germnay?", "ألمانيا"),
        ("What documants do I need for Spane?", "إسبانيا"),
        ("What is the dorm fee and living cost in Polend?", "بولندا"),
        ("How much do appartments cost in Georga?", "جورجيا"),
        ("What is required accommodation like in Milan?", "إيطاليا"),
        ("السكن في ميلانو بكام؟", "إيطاليا"),
    ],
)
def test_country_detection_handles_hungary_preposition_typos_and_milan(
    query,
    expected_country,
):
    generator = AnswerGenerator(None, None, None)

    assert generator._detect_countries(query) == [expected_country]


def test_topic_typos_normalize_for_retrieval():
    assert prepare_retrieval_query("What documants do I need for Spane?") == (
        "What documents do I need for Spain?"
    )
    assert prepare_retrieval_query("How much do appartments cost in Georga?") == (
        "How much do apartments cost in Georgia?"
    )
