import json
from pathlib import Path
from types import SimpleNamespace

from retrieval_evaluation_runner import (
    build_case_result,
    evaluation_cases,
    run_evaluation,
    save_report_atomically,
    select_cases_for_run,
)


def test_evaluation_runner_flattens_all_dataset_cases():
    dataset_path = Path(__file__).with_name("study_abroad_evaluation.json")
    DATASET = json.loads(dataset_path.read_text(encoding="utf-8"))

    cases = evaluation_cases(DATASET)

    assert len(cases) == 238
    assert len({case["case_id"] for case in cases}) == 238


def test_page_match_without_expected_fact_excerpt_is_not_a_pass():
    case = {
        "case_id": "sample.en.direct",
        "countries": ["Germany"],
        "language": "en",
        "category": "direct",
        "query": "What is required?",
        "expected_fact_ids": ["germany_language"],
    }
    facts = {
        "germany_language": {
            "evidence": [{"page": 24, "quote": "B2 is required at application"}],
        },
    }
    chunks = [{
        "chunk_id": "irrelevant-on-correct-page",
        "text": "The student work rules are listed here.",
        "metadata": {"source": "guide.pdf", "page": 24},
    }]

    result = build_case_result(
        case=case,
        facts=facts,
        contextualized_query=case["query"],
        clarification=None,
        retrieval_queries=[case["query"]],
        retrieved_chunks=chunks,
        detected_countries={"Germany"},
        country_leakage_chunks=[],
    )

    assert result["evidence_page_recall"] == 1
    assert result["evidence_reference_recall"] == 0
    assert result["matched_fact_ids"] == []
    assert result["case_evidence_pass"] is False


def test_all_cited_excerpts_and_pages_are_required_for_evidence_pass():
    case = {
        "case_id": "sample.en.direct",
        "countries": ["Germany"],
        "language": "en",
        "category": "direct",
        "query": "What language level is required?",
        "expected_fact_ids": ["germany_language"],
    }
    facts = {
        "germany_language": {
            "evidence": [
                {"page": 24, "quote": "B2 is required at application"},
                {"page": 25, "quote": "DSH-2 is required for enrollment"},
            ],
        },
    }
    one_excerpt = [{
        "chunk_id": "first-quote",
        "text": "B2 is required at application.",
        "metadata": {"source": "guide.pdf", "page": 24},
    }]
    complete_evidence = one_excerpt + [{
        "chunk_id": "second-quote",
        "text": "DSH-2 is required for enrollment.",
        "metadata": {"source": "guide.pdf", "page": 25},
    }]

    incomplete = build_case_result(
        case, facts, case["query"], None, [case["query"]],
        one_excerpt, {"Germany"}, [],
    )
    complete = build_case_result(
        case, facts, case["query"], None, [case["query"]],
        complete_evidence, {"Germany"}, [],
    )

    assert incomplete["case_evidence_pass"] is False
    assert complete["matched_fact_ids"] == ["germany_language"]
    assert complete["case_evidence_pass"] is True


def test_resume_skips_saved_cases_but_force_ids_are_re_evaluated():
    cases = [
        {"case_id": "already-complete"},
        {"case_id": "pending"},
    ]
    saved_results = [{"case_id": "already-complete"}]

    assert [
        case["case_id"]
        for case in select_cases_for_run(cases, saved_results)
    ] == ["pending"]
    assert [
        case["case_id"]
        for case in select_cases_for_run(
            cases,
            saved_results,
            force_case_ids={"already-complete"},
        )
    ] == ["already-complete", "pending"]


def test_report_save_is_atomic_and_round_trips_json(tmp_path):
    report_path = tmp_path / "retrieval-report.json"
    report = {"case_results": [{"case_id": "sample", "case_evidence_pass": False}]}

    save_report_atomically(report, report_path)

    assert json.loads(report_path.read_text(encoding="utf-8")) == report
    assert list(tmp_path.iterdir()) == [report_path]


def test_run_evaluation_resolves_api_contextualizer_and_saves_case(
    tmp_path,
    monkeypatch,
):
    from src.api import main as api

    case = {
        "case_id": "Germany.en.unsupported",
        "countries": ["Germany"],
        "language": "en",
        "category": "unsupported",
        "query": "What is not covered?",
        "expected_fact_ids": [],
    }
    indexed_chunk = {
        "chunk_id": "guide-1",
        "text": "Indexed guide text",
        "metadata": {"source": "guide.pdf", "page": 1},
    }
    collection_info = SimpleNamespace(
        points_count=1,
        config=SimpleNamespace(
            params=SimpleNamespace(vectors=SimpleNamespace(size=1024))
        ),
    )
    app = SimpleNamespace(
        embedding_provider=SimpleNamespace(
            timeout=30,
            model="bge-m3",
            expected_dimensions=1024,
        ),
        embedding_service=SimpleNamespace(
            generate_embedding=lambda _text: []
        ),
        vector_store=SimpleNamespace(
            client=SimpleNamespace(
                get_collection=lambda _name: collection_info
            ),
            collection_name="test",
            get_all_chunks=lambda: [indexed_chunk],
        ),
        bm25_retriever=SimpleNamespace(index_documents=lambda _chunks: None),
        hybrid_retriever=SimpleNamespace(
            search=lambda **_kwargs: [],
        ),
        answer_generator=SimpleNamespace(
            COUNTRY_NAMES_EN={"Germany": "Germany"},
            _multi_intent_parts=lambda _query: [],
            _detect_countries=lambda _query: ["Germany"],
        ),
    )
    monkeypatch.setattr(
        api,
        "_contextualize_question",
        lambda question, _context, _generator: (question, None),
    )
    report_path = tmp_path / "report.json"
    report = {
        "evaluation": {},
        "environment": {},
        "methodology": {},
        "case_results": [],
    }

    result = run_evaluation(
        app=app,
        dataset={"facts": {}},
        report=report,
        cases=[case],
        report_path=report_path,
        overall_timeout_seconds=30,
    )

    assert result["evaluation"]["status"] == "completed"
    assert result["evaluation"]["completed_cases"] == 1
    assert result["evaluation"]["not_evaluated_cases"] == 0
    assert result["case_results"][0]["retriever_invoked"] is True
    assert json.loads(report_path.read_text(encoding="utf-8"))[
        "case_results"
    ][0]["case_id"] == case["case_id"]
