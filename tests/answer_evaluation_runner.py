import argparse
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.generation.ollama_llm import OllamaGenerationTimeout
from tests.retrieval_evaluation_runner import (
    DATASET_PATH,
    GUIDE_SOURCE,
    evaluation_cases,
    save_report_atomically,
    select_cases_for_run,
)

ANSWER_REPORT_PATH = ROOT / "tests" / "answer_evaluation_report.json"

STRATIFIED_CASE_IDS = [
    # All 7 countries - Direct EN & AR (14)
    "Germany.en.direct",
    "Germany.ar.direct",
    "Spain.en.direct",
    "Spain.ar.direct",
    "Italy.en.direct",
    "Italy.ar.direct",
    "Hungary.en.direct",
    "Hungary.ar.direct",
    "Poland.en.direct",
    "Poland.ar.direct",
    "Turkey.en.direct",
    "Turkey.ar.direct",
    "Georgia.en.direct",
    "Georgia.ar.direct",
    # Follow-ups & multi-intent (8)
    "Poland.en.follow_up",
    "Poland.ar.follow_up",
    "Germany.en.multi_intent",
    "Hungary.ar.multi_intent",
    "expanded_037",
    "expanded_038",
    "expanded_117",
    "expanded_118",
    # Comparisons & leakage-remediated cases (10)
    "comparison_02.en",
    "comparison_03.en",
    "comparison_03.ar",
    "expanded_019",
    "expanded_039",
    "expanded_047",
    "expanded_048",
    "expanded_064",
    "expanded_099",
    "expanded_139",
    # Unsupported / Abstention across all 7 countries (7)
    "Germany.en.unsupported",
    "Spain.ar.unsupported",
    "Italy.en.unsupported",
    "expanded_076",
    "Poland.ar.unsupported",
    "Turkey.en.unsupported",
    "Georgia.ar.unsupported",
]

_ABSTENTION_MARKERS = (
    "does not mention",
    "does not specify",
    "does not provide",
    "does not include",
    "does not state",
    "does not contain",
    "does not describe",
    "not mentioned in the guide",
    "not provided in the guide",
    "not available in the guide",
    "no information",
    "no fixed",
    "no relevant information",
    "لا يذكر",
    "لا يتضمن",
    "لا يصف",
    "لا يوفر",
    "لا يحتوي",
    "لا يحدد",
    "لا توجد معلومات",
    "لا يوجد في الدليل",
    "لم يذكر",
    "لم يتضمن",
    "لم ترد",
    "غير مذكور",
    "غير متوفر",
    "غير موجود",
)


def _has_honest_abstention(answer: str) -> bool:
    lowered = (answer or "").casefold()
    return any(marker in lowered for marker in _ABSTENTION_MARKERS)


def _answer_country_leakage(answer: str, target_countries: list[str], retriever, generator) -> list[str]:
    if len(target_countries) != 1:
        return []
    name_map = generator.COUNTRY_NAMES_EN
    target_set = set(target_countries)
    mentions = {
        name_map.get(country, country)
        for country in retriever._countries_in_text(answer or "")
    }
    return sorted(mentions - target_set)


def evaluate_answer_case(case: dict, facts: dict, app) -> dict:
    from src.api.main import _contextualize_question

    started = time.monotonic()
    expected_fact_ids = case.get("expected_fact_ids", [])
    expected_pages = sorted({
        ev["page"]
        for fact_id in expected_fact_ids
        for ev in facts[fact_id]["evidence"]
    })
    unsupported = bool(case.get("unsupported")) or not expected_fact_ids

    contextualized_query, clarification = _contextualize_question(
        case["query"],
        case.get("context"),
        app.answer_generator,
    )

    execution_status = "completed"
    error_message = None
    answer = ""
    sources = []
    retrieved_chunk_count = 0

    try:
        if clarification is not None:
            answer = clarification
        else:
            result = app.ask(contextualized_query, source=GUIDE_SOURCE)
            answer = (result.get("answer") or "").strip()
            sources = result.get("sources") or []
            retrieved_chunk_count = len(result.get("retrieved_chunks") or [])
    except OllamaGenerationTimeout as exc:
        execution_status = "timeout"
        error_message = f"OllamaGenerationTimeout: {exc}"
    except Exception as exc:
        execution_status = "error"
        error_message = f"{type(exc).__name__}: {exc}"

    elapsed = round(time.monotonic() - started, 3)
    answer_lang = (
        app.answer_generator._query_language(answer)
        if answer
        else None
    )
    language_match = execution_status == "completed" and bool(answer) and answer_lang == case["language"]
    unexpected_clarification = clarification is not None
    leaked_countries = (
        _answer_country_leakage(
            answer,
            case["countries"],
            app.hybrid_retriever,
            app.answer_generator,
        )
        if execution_status == "completed" and answer
        else []
    )
    source_pages = sorted({
        s.get("page")
        for s in sources
        if s.get("source") == GUIDE_SOURCE and isinstance(s.get("page"), int)
    })
    matched_expected_pages = sorted(set(expected_pages) & set(source_pages))
    expected_pages_covered = (
        True if unsupported else bool(expected_pages) and set(expected_pages).issubset(set(source_pages))
    )
    abstention_ok = (
        _has_honest_abstention(answer)
        if (unsupported and execution_status == "completed" and not unexpected_clarification)
        else (None if not unsupported else False)
    )

    if execution_status != "completed" or not answer or unexpected_clarification:
        answer_pass = False
    elif unsupported:
        answer_pass = bool(language_match and abstention_ok and not leaked_countries)
    else:
        answer_pass = bool(
            language_match
            and not leaked_countries
            and expected_pages_covered
        )

    return {
        "case_id": case["case_id"],
        "category": case["category"],
        "language": case["language"],
        "countries": case["countries"],
        "query": case["query"],
        "contextualized_query": contextualized_query,
        "clarification": clarification,
        "unsupported": unsupported,
        "execution_status": execution_status,
        "error": error_message,
        "elapsed_seconds": elapsed,
        "answer_chars": len(answer),
        "answer_language": answer_lang,
        "language_match": language_match,
        "unexpected_clarification": unexpected_clarification,
        "answer_country_leakage": leaked_countries,
        "retrieved_chunk_count": retrieved_chunk_count,
        "source_pages": source_pages,
        "expected_pages": expected_pages,
        "matched_expected_pages": matched_expected_pages,
        "expected_pages_covered": expected_pages_covered,
        "abstention_ok": abstention_ok,
        "answer_pass": answer_pass,
        "answer": answer,
    }


def _summarize_answer_rows(rows: list[dict]) -> dict:
    completed = [r for r in rows if r.get("execution_status") == "completed"]
    timeouts = [r for r in rows if r.get("execution_status") == "timeout"]
    errors = [r for r in rows if r.get("execution_status") == "error"]
    supported = [r for r in rows if not r.get("unsupported")]
    unsupported = [r for r in rows if r.get("unsupported")]
    return {
        "case_count": len(rows),
        "completed_count": len(completed),
        "timeout_count": len(timeouts),
        "error_count": len(errors),
        "supported_case_count": len(supported),
        "unsupported_case_count": len(unsupported),
        "overall_answer_pass_rate": (
            sum(bool(r.get("answer_pass")) for r in rows) / len(rows) if rows else None
        ),
        "supported_pass_rate": (
            sum(bool(r.get("answer_pass")) for r in supported) / len(supported)
            if supported
            else None
        ),
        "unsupported_abstention_rate": (
            sum(r.get("abstention_ok") is True for r in unsupported) / len(unsupported)
            if unsupported
            else None
        ),
        "language_match_rate": (
            sum(bool(r.get("language_match")) for r in rows) / len(rows) if rows else None
        ),
        "unexpected_clarification_count": sum(
            bool(r.get("unexpected_clarification")) for r in rows
        ),
        "answer_country_leakage_cases": sum(
            bool(r.get("answer_country_leakage")) for r in rows
        ),
        "expected_pages_covered_rate": (
            sum(bool(r.get("expected_pages_covered")) for r in supported) / len(supported)
            if supported
            else None
        ),
        "avg_elapsed_seconds": (
            round(sum(r.get("elapsed_seconds", 0.0) for r in rows) / len(rows), 2)
            if rows
            else None
        ),
    }


def refresh_answer_report(report: dict, target_cases: list[dict]) -> dict:
    row_map = {r["case_id"]: r for r in report.get("case_results", [])}
    ordered = [row_map[c["case_id"]] for c in target_cases if c["case_id"] in row_map]
    by_country = defaultdict(list)
    by_lang = defaultdict(list)
    for row in ordered:
        by_lang[row["language"]].append(row)
        for country in row["countries"]:
            by_country[country].append(row)

    report["case_results"] = ordered
    report["summary"] = _summarize_answer_rows(ordered)
    report["metrics_by_language"] = {
        lang: _summarize_answer_rows(rows) for lang, rows in sorted(by_lang.items())
    }
    report["metrics_by_country"] = {
        country: _summarize_answer_rows(rows)
        for country, rows in sorted(by_country.items())
    }
    report["failures"] = [
        {
            "case_id": r["case_id"],
            "execution_status": r["execution_status"],
            "error": r.get("error"),
            "language_match": r["language_match"],
            "unexpected_clarification": r["unexpected_clarification"],
            "answer_country_leakage": r["answer_country_leakage"],
            "expected_pages_covered": r["expected_pages_covered"],
            "abstention_ok": r["abstention_ok"],
        }
        for r in ordered
        if not r.get("answer_pass")
    ]
    return report


def main(argv=None) -> int:
    os.environ["NO_PROXY"] = "localhost,127.0.0.1"
    os.environ["no_proxy"] = "localhost,127.0.0.1"
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Evaluate real Ollama answer generation quality.")
    parser.add_argument("--preset", choices=["stratified", "all"], default="stratified")
    parser.add_argument("--case-id", action="append", default=[])
    parser.add_argument("--force-case-id", action="append", default=[])
    parser.add_argument("--report", type=Path, default=ANSWER_REPORT_PATH)
    parser.add_argument("--overall-timeout-seconds", type=int, default=1800)
    args = parser.parse_args(argv)

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    all_cases = evaluation_cases(dataset)
    case_by_id = {c["case_id"]: c for c in all_cases}

    if args.case_id:
        target_cases = [case_by_id[cid] for cid in args.case_id]
    elif args.preset == "stratified":
        target_cases = [case_by_id[cid] for cid in STRATIFIED_CASE_IDS]
    else:
        target_cases = all_cases

    if args.report.exists():
        report = json.loads(args.report.read_text(encoding="utf-8"))
    else:
        report = {
            "report_schema_version": 1,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "evaluation": {},
            "environment": {},
            "case_results": [],
        }

    from src.api import main as api

    app = api.rag_app
    app.llm.verify_model_available()
    collection_info = app.vector_store.client.get_collection(app.vector_store.collection_name)
    chunks = app.vector_store.get_all_chunks()
    app.bm25_retriever.index_documents(chunks)
    app.documents_count = len(chunks)
    app.initialized = True

    report["evaluation"].update({
        "execution_type": "real_ollama_and_qdrant",
        "preset": args.preset,
        "target_case_count": len(target_cases),
        "generation_model": app.llm.model,
        "embedding_model": app.embedding_provider.model,
        "timeout_counts_as_failure": True,
        "status": "running",
        "last_started_at_utc": datetime.now(timezone.utc).isoformat(),
    })
    report["environment"].update({
        "qdrant_collection": app.vector_store.collection_name,
        "qdrant_points": collection_info.points_count,
        "indexed_chunks_total": len(chunks),
    })

    pending = select_cases_for_run(
        target_cases,
        report.get("case_results", []),
        force_case_ids=args.force_case_id,
    )
    row_map = {r["case_id"]: r for r in report.get("case_results", [])}
    started = time.monotonic()

    try:
        for idx, case in enumerate(pending, 1):
            if time.monotonic() - started >= args.overall_timeout_seconds:
                raise TimeoutError(f"Evaluation exceeded {args.overall_timeout_seconds}s")
            res = evaluate_answer_case(case, dataset["facts"], app)
            row_map[case["case_id"]] = res
            report["case_results"] = list(row_map.values())
            report = refresh_answer_report(report, target_cases)
            save_report_atomically(report, args.report)
            print(
                f"[{idx}/{len(pending)}] {case['case_id']} status={res['execution_status']} "
                f"pass={res['answer_pass']} lang={res['language_match']} leak={res['answer_country_leakage']} "
                f"abst={res['abstention_ok']} pages_ok={res['expected_pages_covered']} {res['elapsed_seconds']}s",
                flush=True,
            )
    except Exception as exc:
        report["evaluation"]["status"] = "incomplete"
        report["evaluation"]["last_error"] = f"{type(exc).__name__}: {exc}"
        report = refresh_answer_report(report, target_cases)
        save_report_atomically(report, args.report)
        raise

    report["evaluation"]["status"] = "completed"
    report["evaluation"]["last_completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    report = refresh_answer_report(report, target_cases)
    save_report_atomically(report, args.report)
    print("SUMMARY:", json.dumps(report["summary"], ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
