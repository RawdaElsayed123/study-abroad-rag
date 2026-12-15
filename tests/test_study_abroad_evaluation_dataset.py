import hashlib
import json
import unicodedata
from collections import Counter
from pathlib import Path

import pymupdf


ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = Path(__file__).with_name("study_abroad_evaluation.json")
DATASET = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
COUNTRIES = {
    "Germany",
    "Spain",
    "Italy",
    "Hungary",
    "Poland",
    "Turkey",
    "Georgia",
}
COUNTRY_CATEGORIES = {
    "direct",
    "follow_up",
    "multi_intent",
    "typo",
    "unsupported",
}
EXPANDED_CATEGORIES = {
    "visa_residence",
    "required_documents",
    "health_insurance",
    "accommodation_living",
    "bachelor_admission",
    "masters_admission",
    "post_study",
    "scholarships",
    "egyptian_follow_up",
    "additional_typos",
    "multi_topic_comparison",
}
EXPECTED_TOPICS = {
    "direct": {"admission"},
    "follow_up": {"living_cost"},
    "multi_intent": {"tuition", "language", "work"},
    "typo": {"tuition"},
    "unsupported": set(),
}
EXPANDED_EXPECTED_TOPICS = {
    "visa_residence": {"visa_residence"},
    "required_documents": {"required_documents"},
    "health_insurance": {"health_insurance"},
    "accommodation_living": {"accommodation", "living_cost"},
    "bachelor_admission": {"bachelor_admission"},
    "masters_admission": {"masters_admission"},
    "post_study": {"post_study"},
    "scholarships": {"scholarships"},
}


def _normalized_text(value):
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(normalized.split())


def _evaluation_cases():
    for country, country_data in DATASET["country_cases"].items():
        for language, cases in country_data.items():
            for category, case in cases.items():
                yield {
                    "countries": [country],
                    "language": language,
                    "category": category,
                    **case,
                }

    for comparison in DATASET["comparisons"]:
        for language in ("en", "ar"):
            yield {
                "countries": comparison["countries"],
                "language": language,
                "category": "comparison",
                **comparison[language],
            }

    yield from DATASET["expanded_cases"]


def test_dataset_covers_all_countries_languages_and_question_categories():
    assert set(DATASET["country_cases"]) == COUNTRIES
    assert all(set(cases) == {"en", "ar"} for cases in DATASET["country_cases"].values())
    assert all(
        set(language_cases) == COUNTRY_CATEGORIES
        for country_data in DATASET["country_cases"].values()
        for language_cases in country_data.values()
    )
    assert sum(
        len(language_cases)
        for country_data in DATASET["country_cases"].values()
        for language_cases in country_data.values()
    ) == 70
    assert len(DATASET["comparisons"]) == 7

    country_counts = Counter()
    language_counts = Counter()
    category_counts = Counter()
    cases = list(_evaluation_cases())

    assert len(DATASET["expanded_cases"]) == 154
    expanded_categories = Counter(
        case["category"] for case in DATASET["expanded_cases"]
    )
    assert expanded_categories == Counter(
        {category: 14 for category in EXPANDED_CATEGORIES}
    )

    for case in cases:
        country_counts.update(case["countries"])
        language_counts[case["language"]] += 1
        category_counts[case["category"]] += 1

    assert len(cases) == 238
    assert country_counts == Counter({country: 38 for country in COUNTRIES})
    assert language_counts == Counter({"en": 119, "ar": 119})
    assert category_counts == Counter(
        {
            "direct": 14,
            "follow_up": 14,
            "multi_intent": 14,
            "typo": 14,
            "unsupported": 14,
            "comparison": 14,
            **{category: 14 for category in EXPANDED_CATEGORIES},
        }
    )


def test_cases_and_expected_facts_have_valid_structure():
    fact_ids = set(DATASET["facts"])
    case_ids = []

    for country, country_data in DATASET["country_cases"].items():
        for language, cases in country_data.items():
            for category, case in cases.items():
                case_ids.append((country, language, category))
                assert case["query"].strip()
                assert set(case["expected_fact_ids"]) <= fact_ids
                assert {
                    DATASET["facts"][fact_id]["country"]
                    for fact_id in case["expected_fact_ids"]
                } <= {country}
                assert {
                    DATASET["facts"][fact_id]["topic"]
                    for fact_id in case["expected_fact_ids"]
                } == EXPECTED_TOPICS[category]
                if category == "follow_up":
                    assert case["context"]
                    assert set(case) == {"context", "query", "expected_fact_ids"}
                elif category == "unsupported":
                    assert not case["expected_fact_ids"]
                    assert case["reason"].strip()
                else:
                    assert case["expected_fact_ids"]

    assert len(case_ids) == len(set(case_ids))

    for comparison in DATASET["comparisons"]:
        assert len(comparison["countries"]) == 2
        assert set(comparison["countries"]) <= COUNTRIES
        for language in ("en", "ar"):
            case = comparison[language]
            assert case["query"].strip()
            assert set(case["expected_fact_ids"]) <= fact_ids
            assert {
                DATASET["facts"][fact_id]["country"]
                for fact_id in case["expected_fact_ids"]
            } == set(comparison["countries"])
            assert {
                DATASET["facts"][fact_id]["topic"]
                for fact_id in case["expected_fact_ids"]
            } == {"work"}

    expanded_case_ids = []
    for case in DATASET["expanded_cases"]:
        countries = case["countries"]
        category = case["category"]
        expected_fact_ids = case["expected_fact_ids"]
        expanded_case_ids.append(
            (tuple(countries), case["language"], category)
        )

        assert case["language"] in {"en", "ar"}
        assert category in EXPANDED_CATEGORIES
        assert len(countries) == (2 if category == "multi_topic_comparison" else 1)
        assert set(countries) <= COUNTRIES
        assert case["query"].strip()
        assert set(expected_fact_ids) <= fact_ids
        expected_countries = {
            DATASET["facts"][fact_id]["country"]
            for fact_id in expected_fact_ids
        }
        assert expected_countries <= set(countries)

        if case.get("unsupported", False):
            assert not expected_fact_ids
            assert case["unsupported_reason"].strip()
        else:
            assert expected_fact_ids
            assert "unsupported_reason" not in case

        actual_topics = {
            DATASET["facts"][fact_id]["topic"]
            for fact_id in expected_fact_ids
        }
        if category in EXPANDED_EXPECTED_TOPICS and expected_fact_ids:
            assert actual_topics == EXPANDED_EXPECTED_TOPICS[category]
        elif category == "multi_topic_comparison":
            assert expected_countries == set(countries)
            assert len(actual_topics) >= 2
        elif category == "egyptian_follow_up":
            assert case.get("context")
        elif category == "additional_typos":
            assert expected_fact_ids

    assert len(expanded_case_ids) == len(set(expanded_case_ids))
    expected_single_case_ids = {
        ((country,), language, category)
        for country in COUNTRIES
        for language in ("en", "ar")
        for category in EXPANDED_CATEGORIES - {"multi_topic_comparison"}
    }
    actual_single_case_ids = {
        case_id
        for case_id in expanded_case_ids
        if case_id[2] != "multi_topic_comparison"
    }
    assert actual_single_case_ids == expected_single_case_ids

    for fact in DATASET["facts"].values():
        assert fact["country"] in COUNTRIES
        assert fact["topic"].strip()
        assert fact["claim"].strip()
        assert fact["evidence"]
        for evidence in fact["evidence"]:
            assert isinstance(evidence["page"], int)
            assert 1 <= evidence["page"] <= DATASET["pdf_page_count"]
            assert evidence["quote"].strip()


def test_dataset_is_pinned_to_the_evidenced_guide_pdf():
    pdf_path = ROOT / DATASET["source_pdf"]
    assert hashlib.sha256(pdf_path.read_bytes()).hexdigest() == DATASET["source_sha256"]

    with pymupdf.open(pdf_path) as document:
        assert len(document) == DATASET["pdf_page_count"]


def test_every_evidence_quote_occurs_on_its_cited_pdf_page():
    pdf_path = ROOT / DATASET["source_pdf"]
    with pymupdf.open(pdf_path) as document:
        page_text = {
            page_number: _normalized_text(document[page_number - 1].get_text())
            for page_number in range(1, len(document) + 1)
        }

    missing_quotes = []
    for fact_id, fact in DATASET["facts"].items():
        for evidence in fact["evidence"]:
            quote = _normalized_text(evidence["quote"])
            if quote not in page_text[evidence["page"]]:
                missing_quotes.append(
                    f"{fact_id}: quote not found on PDF page {evidence['page']}"
                )

    assert not missing_quotes, "\n".join(missing_quotes)
