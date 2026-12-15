import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.query_normalization import normalize_for_matching


DATASET_PATH = ROOT / "tests" / "study_abroad_evaluation.json"
REPORT_PATH = ROOT / "tests" / "retrieval_evaluation_report.json"
GUIDE_SOURCE = "guide.pdf"
RESULT_LIMIT = 10
RETRIEVAL_LIMIT = 20


def evaluation_cases(dataset):
    cases = []
    for country, languages in dataset["country_cases"].items():
        for language, categories in languages.items():
            for category, case in categories.items():
                cases.append({
                    "case_id": f"{country}.{language}.{category}",
                    "countries": [country],
                    "language": language,
                    "category": category,
                    **case,
                })

    for index, comparison in enumerate(dataset["comparisons"], start=1):
        for language in ("en", "ar"):
            cases.append({
                "case_id": f"comparison_{index:02d}.{language}",
                "countries": comparison["countries"],
                "language": language,
                "category": "comparison",
                **comparison[language],
            })

    for index, case in enumerate(dataset["expanded_cases"], start=1):
        cases.append({"case_id": f"expanded_{index:03d}", **case})
    return cases


def select_cases_for_run(cases, existing_results, force_case_ids=()):
    completed_ids = {
        result["case_id"]
        for result in existing_results
        if result.get("execution_status", "completed") == "completed"
    }
    forced_ids = set(force_case_ids)
    return [
        case
        for case in cases
        if case["case_id"] not in completed_ids
        or case["case_id"] in forced_ids
    ]


def _normalized_evidence_text(value):
    normalized = normalize_for_matching(value or "").casefold()
    return "".join(character for character in normalized if character.isalnum())


def build_case_result(
    case,
    facts,
    contextualized_query,
    clarification,
    retrieval_queries,
    retrieved_chunks,
    detected_countries,
    country_leakage_chunks,
    duration_seconds=0.0,
    embedding_requests=0,
):
    expected_fact_ids = case.get("expected_fact_ids", [])
    expected_pages = set()
    expected_references = []
    for fact_id in expected_fact_ids:
        for index, evidence in enumerate(facts[fact_id]["evidence"], start=1):
            expected_pages.add(evidence["page"])
            expected_references.append({
                "reference_id": f"{fact_id}:{index}",
                "fact_id": fact_id,
                "page": evidence["page"],
                "quote": evidence["quote"],
            })

    guide_chunks = [
        chunk for chunk in retrieved_chunks
        if (chunk.get("metadata") or {}).get("source") == GUIDE_SOURCE
    ]
    retrieved_pages = {
        (chunk.get("metadata") or {}).get("page")
        for chunk in guide_chunks
        if isinstance((chunk.get("metadata") or {}).get("page"), int)
    }
    matched_pages = expected_pages & retrieved_pages
    matched_references = []
    for reference in expected_references:
        normalized_quote = _normalized_evidence_text(reference["quote"])
        if normalized_quote and any(
            (chunk.get("metadata") or {}).get("page") == reference["page"]
            and normalized_quote in _normalized_evidence_text(chunk.get("text", ""))
            for chunk in guide_chunks
        ):
            matched_references.append(reference["reference_id"])

    matched_reference_set = set(matched_references)
    matched_fact_ids = [
        fact_id
        for fact_id in expected_fact_ids
        if all(
            reference["reference_id"] in matched_reference_set
            for reference in expected_references
            if reference["fact_id"] == fact_id
        )
    ]
    evidence_pass = (
        None
        if not expected_fact_ids
        else len(matched_references) == len(expected_references)
        and len(matched_fact_ids) == len(expected_fact_ids)
    )
    target_countries = set(case["countries"])
    detected_countries = set(detected_countries)
    retrieved_chunk_refs = [
        {
            "chunk_id": chunk.get("chunk_id"),
            "source": (chunk.get("metadata") or {}).get("source"),
            "page": (chunk.get("metadata") or {}).get("page"),
        }
        for chunk in guide_chunks
    ]
    unmatched_references = [
        reference
        for reference in expected_references
        if reference["reference_id"] not in matched_reference_set
    ]

    return {
        "case_id": case["case_id"],
        "execution_status": "completed",
        "evidence_validation_status": "verified_from_retrieved_chunk_text",
        "category": case["category"],
        "language": case["language"],
        "countries": case["countries"],
        "query": case["query"],
        "conversation_context": case.get("context", []),
        "contextualized_query": contextualized_query,
        "clarification": clarification,
        "retriever_invoked": bool(retrieval_queries),
        "retrieval_queries": retrieval_queries,
        "parsed_intent_count": len(retrieval_queries) if len(retrieval_queries) > 1 else 0,
        "expected_fact_ids": expected_fact_ids,
        "expected_pages": sorted(expected_pages),
        "retrieved_pages": sorted(retrieved_pages),
        "matched_pages": sorted(matched_pages),
        "expected_evidence_reference_count": len(expected_references),
        "matched_evidence_reference_ids": matched_references,
        "unmatched_evidence_references": unmatched_references,
        "matched_fact_ids": matched_fact_ids,
        "case_evidence_pass": evidence_pass,
        "evidence_page_recall": (
            len(matched_pages) / len(expected_pages) if expected_pages else None
        ),
        "evidence_reference_recall": (
            len(matched_references) / len(expected_references)
            if expected_references else None
        ),
        "evidence_fact_recall": (
            len(matched_fact_ids) / len(expected_fact_ids)
            if expected_fact_ids else None
        ),
        "full_evidence_coverage": (
            len(matched_references) == len(expected_references)
            if expected_references else None
        ),
        "unsupported": not expected_fact_ids,
        "detected_countries": sorted(detected_countries),
        "target_country_scope_resolved": detected_countries == target_countries,
        "country_leakage_chunks": country_leakage_chunks,
        "retrieved_chunk_count": len(guide_chunks),
        "retrieved_chunks": retrieved_chunk_refs,
        "duration_seconds": round(duration_seconds, 3),
        "embedding_requests": embedding_requests,
    }


def _metric_summary(rows):
    supported = [row for row in rows if not row.get("unsupported", False)]
    unsupported = [row for row in rows if row.get("unsupported", False)]
    invoked = [row for row in rows if row.get("retriever_invoked", False)]
    verified = [
        row for row in rows
        if row.get("evidence_validation_status") == "verified_from_retrieved_chunk_text"
    ]
    verified_supported = [row for row in verified if not row.get("unsupported", False)]
    page_denominator = sum(len(row.get("expected_pages", [])) for row in supported)
    page_numerator = sum(len(row.get("matched_pages", [])) for row in supported)
    ref_denominator = sum(
        row.get("expected_evidence_reference_count", 0)
        for row in verified_supported
    )
    ref_numerator = sum(
        len(row.get("matched_evidence_reference_ids", []))
        for row in verified_supported
    )
    fact_denominator = sum(len(row.get("expected_fact_ids", [])) for row in verified_supported)
    fact_numerator = sum(len(row.get("matched_fact_ids", [])) for row in verified_supported)
    retrieved_count = sum(row.get("retrieved_chunk_count", 0) for row in rows)
    leakage_count = sum(len(row.get("country_leakage_chunks", [])) for row in rows)

    return {
        "case_count": len(rows),
        "supported_case_count": len(supported),
        "unsupported_case_count": len(unsupported),
        "target_country_scope_resolution_accuracy": (
            sum(row.get("target_country_scope_resolved", False) for row in rows) / len(rows)
            if rows else None
        ),
        "retrieval_reached_rate": (
            len(invoked) / len(rows) if rows else None
        ),
        "pre_retrieval_clarification_count": sum(
            row.get("clarification") is not None for row in rows
        ),
        "evidence_page_recall": (
            page_numerator / page_denominator if page_denominator else None
        ),
        "verified_evidence_reference_recall": (
            ref_numerator / ref_denominator if ref_denominator else None
        ),
        "verified_evidence_fact_recall": (
            fact_numerator / fact_denominator if fact_denominator else None
        ),
        "verified_supported_case_pass_rate": (
            sum(row.get("case_evidence_pass") is True for row in verified_supported)
            / len(verified_supported)
            if verified_supported else None
        ),
        "verified_supported_case_count": len(verified_supported),
        "retriever_invoked_case_count": len(invoked),
        "retriever_invoked_nonempty_rate": (
            sum(row.get("retrieved_chunk_count", 0) > 0 for row in invoked) / len(invoked)
            if invoked else None
        ),
        "unsupported_cases_with_retrieval_rate": (
            sum(row.get("retrieved_chunk_count", 0) > 0 for row in unsupported)
            / len(unsupported)
            if unsupported else None
        ),
        "country_leakage_chunk_count": leakage_count,
        "country_leakage_rate": leakage_count / retrieved_count if retrieved_count else 0.0,
        "retrieved_chunk_count": retrieved_count,
        "retrieval_query_count": sum(len(row.get("retrieval_queries", [])) for row in rows),
    }


def refresh_report(report, cases):
    case_map = {row["case_id"]: row for row in report.get("case_results", [])}
    ordered_results = [
        case_map[case["case_id"]]
        for case in cases
        if case["case_id"] in case_map
    ]
    completed_ids = {row["case_id"] for row in ordered_results}
    by_country = defaultdict(list)
    by_language = defaultdict(list)
    by_category = defaultdict(list)
    by_country_language = defaultdict(list)
    for row in ordered_results:
        by_language[row["language"]].append(row)
        by_category[row["category"]].append(row)
        for country in row["countries"]:
            by_country[country].append(row)
            by_country_language[f"{country}|{row['language']}"].append(row)

    report["case_results"] = ordered_results
    report["summary"] = _metric_summary(ordered_results)
    report["summary"].update({
        "requested_case_count": len(cases),
        "completed_case_count": len(ordered_results),
        "not_evaluated_case_count": len(cases) - len(ordered_results),
    })
    report.setdefault("evaluation", {}).update({
        "requested_cases": len(cases),
        "completed_cases": len(ordered_results),
        "not_evaluated_cases": len(cases) - len(ordered_results),
    })
    report["metrics_by_country"] = {
        country: _metric_summary(by_country[country])
        for country in sorted({country for case in cases for country in case["countries"]})
    }
    report["metrics_by_language"] = {
        language: _metric_summary(by_language[language])
        for language in ("en", "ar")
    }
    report["metrics_by_category"] = {
        category: _metric_summary(by_category[category])
        for category in sorted({case["category"] for case in cases})
    }
    report["metrics_by_country_and_language"] = {
        key: _metric_summary(by_country_language[key])
        for key in sorted({
            f"{country}|{language}"
            for case in cases
            for country in case["countries"]
            for language in (case["language"],)
        })
    }
    report["coverage"] = {
        "requested_cases_by_category": {
            category: sum(case["category"] == category for case in cases)
            for category in sorted({case["category"] for case in cases})
        },
        "completed_cases_by_category": {
            category: sum(row["category"] == category for row in ordered_results)
            for category in sorted({case["category"] for case in cases})
        },
        "not_evaluated_case_ids": [
            case["case_id"] for case in cases if case["case_id"] not in completed_ids
        ],
    }
    report["evidence_gaps"] = [
        {
            "case_id": row["case_id"],
            "query": row["query"],
            "expected_fact_ids": row["expected_fact_ids"],
            "expected_pages": row["expected_pages"],
            "retrieved_pages": row["retrieved_pages"],
            "missing_pages": sorted(set(row["expected_pages"]) - set(row["retrieved_pages"])),
            "unmatched_evidence_references": row.get("unmatched_evidence_references", []),
            "reason": (
                "legacy_evidence_not_verified"
                if row.get("evidence_validation_status") != "verified_from_retrieved_chunk_text"
                else "expected_evidence_not_retrieved"
            ),
        }
        for row in ordered_results
        if row.get("expected_fact_ids") and row.get("case_evidence_pass") is not True
    ]
    report["pre_retrieval_clarifications"] = {
        "count": sum(row.get("clarification") is not None for row in ordered_results),
        "cases": [
            {
                "case_id": row["case_id"],
                "category": row["category"],
                "language": row["language"],
                "target_countries": row["countries"],
                "question": row["query"],
                "conversation_context": row.get("conversation_context", []),
                "clarification": row["clarification"],
            }
            for row in ordered_results
            if row.get("clarification") is not None
        ],
    }
    return report


def save_report_atomically(report, report_path):
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=report_path.parent,
            prefix=f".{report_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            temp_path = Path(file.name)
            json.dump(report, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, report_path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def _load_report(report_path, dataset, dataset_path):
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        old_fact_recall = report.get("summary", {}).get(
            "end_to_end_supported_evidence_fact_recall",
            report.get("summary", {}).get("evidence_fact_recall"),
        )
        if old_fact_recall is not None:
            report["previous_page_only_metrics"] = {
                "overall_evidence_fact_recall": old_fact_recall,
                "by_country": {
                    country: metrics.get(
                        "end_to_end_supported_evidence_fact_recall",
                        metrics.get("evidence_fact_recall"),
                    )
                    for country, metrics in report.get("metrics_by_country", {}).items()
                },
                "by_language": {
                    language: metrics.get(
                        "end_to_end_supported_evidence_fact_recall",
                        metrics.get("evidence_fact_recall"),
                    )
                    for language, metrics in report.get("metrics_by_language", {}).items()
                },
                "by_category": {
                    category: metrics.get(
                        "end_to_end_supported_evidence_fact_recall",
                        metrics.get("evidence_fact_recall"),
                    )
                    for category, metrics in report.get("metrics_by_category", {}).items()
                },
                "note": "Previous fact metrics inferred facts from page matches only and are not quote-verified.",
            }
        for result in report.get("case_results", []):
            if result.get("evidence_validation_status"):
                continue
            result["legacy_page_matched_fact_ids"] = result.pop(
                "matched_fact_ids", []
            )
            result["matched_fact_ids"] = []
            result["matched_evidence_reference_ids"] = []
            result["evidence_validation_status"] = "legacy_page_only_unverified"
            result["case_evidence_pass"] = None
    else:
        report = {
            "report_schema_version": 2,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "evaluation": {},
            "environment": {},
            "methodology": {},
            "case_results": [],
        }
    report.setdefault("report_schema_version", 2)
    report["evaluation"].update({
        "execution_type": "real_local_retrieval",
        "mocked_components": [],
        "live_generation_run": False,
        "dataset_path": str(dataset_path),
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "requested_cases": len(evaluation_cases(dataset)),
        "case_persistence": "atomic report replacement after each completed case",
    })
    report["methodology"].update({
        "retrieval_pipeline": "Existing BM25 + dense Qdrant retrieval + country-row retrieval + RRF fusion + existing country filtering.",
        "initialization": "Read-only Qdrant payload load and in-memory BM25 build; no collection creation, ingestion, re-indexing, or Qdrant writes.",
        "evidence_validation": "A fact is supported only when every expected PDF evidence quote occurs in retrieved guide chunk text on its cited page. Returning chunks or matching page numbers alone does not pass a case.",
        "generation": "Ollama answer generation is not run.",
        "legacy_results": "Previously saved page-only matches are preserved separately and excluded from verified fact metrics until chunk text is matched against every cited evidence excerpt.",
    })
    return report


def _country_leakage(chunks, target_countries, retriever, generator):
    name_map = generator.COUNTRY_NAMES_EN
    leaked = []
    for chunk in chunks:
        mentions = {
            name_map.get(country, country)
            for country in retriever._countries_in_text(chunk.get("text", ""))
        }
        metadata_country = (chunk.get("metadata") or {}).get("country")
        if isinstance(metadata_country, str):
            mentions.update(
                name_map.get(country, country)
                for country in generator._detect_countries(metadata_country)
            )
        outside = mentions - set(target_countries)
        if outside:
            leaked.append({
                "chunk_id": chunk.get("chunk_id"),
                "page": (chunk.get("metadata") or {}).get("page"),
                "non_target_countries": sorted(outside),
            })
    return leaked


def _result_from_existing(case, existing, facts, chunks_by_id, generator, retriever):
    refs = existing.get("retrieved_chunks", [])
    chunks = [
        chunks_by_id[ref.get("chunk_id")]
        for ref in refs
        if ref.get("chunk_id") in chunks_by_id
    ]
    if len(chunks) != len(refs):
        return None
    query = existing.get("contextualized_query", case["query"])
    detected = {
        generator.COUNTRY_NAMES_EN.get(country, country)
        for country in generator._detect_countries(query)
    }
    updated = build_case_result(
        case=case,
        facts=facts,
        contextualized_query=query,
        clarification=existing.get("clarification"),
        retrieval_queries=existing.get("retrieval_queries", []),
        retrieved_chunks=chunks,
        detected_countries=detected,
        country_leakage_chunks=_country_leakage(
            chunks, case["countries"], retriever, generator
        ),
        duration_seconds=existing.get("duration_seconds", 0.0),
        embedding_requests=existing.get("embedding_requests", 0),
    )
    updated["conversation_context"] = case.get("context", [])
    return updated


def run_evaluation(
    app,
    dataset,
    report,
    cases,
    report_path,
    force_case_ids=(),
    embedding_timeout_seconds=120,
    overall_timeout_seconds=1800,
):
    from src.api.main import _contextualize_question

    started = time.monotonic()
    run_started = datetime.now(timezone.utc).isoformat()
    app.embedding_provider.timeout = embedding_timeout_seconds

    collection_info = app.vector_store.client.get_collection(
        app.vector_store.collection_name
    )
    chunks = app.vector_store.get_all_chunks()
    guide_chunks = [
        chunk for chunk in chunks
        if (chunk.get("metadata") or {}).get("source") == GUIDE_SOURCE
    ]
    if not guide_chunks:
        raise RuntimeError(f"No indexed chunks found for source '{GUIDE_SOURCE}'.")
    app.bm25_retriever.index_documents(chunks)
    chunks_by_id = {
        chunk["chunk_id"]: chunk
        for chunk in chunks
        if chunk.get("chunk_id")
    }

    case_by_id = {case["case_id"]: case for case in cases}
    result_by_id = {
        row["case_id"]: row for row in report.get("case_results", [])
    }
    for case_id, existing in list(result_by_id.items()):
        case = case_by_id.get(case_id)
        if case is None:
            continue
        if existing.get("evidence_validation_status") == "verified_from_retrieved_chunk_text":
            continue
        hydrated = _result_from_existing(
            case,
            existing,
            dataset["facts"],
            chunks_by_id,
            app.answer_generator,
            app.hybrid_retriever,
        )
        if hydrated is not None:
            result_by_id[case_id] = hydrated

    report["case_results"] = list(result_by_id.values())
    report["environment"].update({
        "qdrant_collection": app.vector_store.collection_name,
        "qdrant_points": collection_info.points_count,
        "qdrant_vector_size": collection_info.config.params.vectors.size,
        "indexed_chunks_total": len(chunks),
        "indexed_guide_chunks": len(guide_chunks),
        "retrieval_source_filter": GUIDE_SOURCE,
        "embedding_model": app.embedding_provider.model,
        "embedding_dimensions": app.embedding_provider.expected_dimensions,
    })
    report["evaluation"].update({
        "status": "running",
        "embedding_timeout_seconds": embedding_timeout_seconds,
        "overall_timeout_seconds": overall_timeout_seconds,
        "last_run_started_at_utc": run_started,
        "last_run_pending_case_count": len(select_cases_for_run(
            cases,
            report["case_results"],
            force_case_ids=force_case_ids,
        )),
        "last_run_forced_case_ids": list(force_case_ids),
        "last_error": None,
    })
    report = refresh_report(report, cases)
    save_report_atomically(report, report_path)

    pending = select_cases_for_run(
        cases,
        report["case_results"],
        force_case_ids=force_case_ids,
    )
    embedding_counter = {"requests": 0}
    original_generate_embedding = app.embedding_service.generate_embedding

    def counted_generate_embedding(text):
        embedding_counter["requests"] += 1
        return original_generate_embedding(text)

    app.embedding_service.generate_embedding = counted_generate_embedding
    query_count = 0
    try:
        for case_index, case in enumerate(pending, start=1):
            if time.monotonic() - started >= overall_timeout_seconds:
                raise TimeoutError(
                    f"Overall evaluation exceeded {overall_timeout_seconds} seconds."
                )
            case_started = time.monotonic()
            contextualized_query, clarification = _contextualize_question(
                case["query"],
                case.get("context"),
                app.answer_generator,
            )
            intents = (
                app.answer_generator._multi_intent_parts(contextualized_query)
                if clarification is None
                else []
            )
            if clarification is not None:
                retrieval_queries = []
            elif intents:
                all_topics = {topic for topic, _clause in intents}
                retrieval_queries = [
                    app.answer_generator._focused_intent_query(
                        contextualized_query,
                        topic,
                        clause,
                        all_topics,
                    )
                    for topic, clause in intents
                ]
            else:
                retrieval_queries = [contextualized_query]

            chunks_by_key = {}
            requests_before_case = embedding_counter["requests"]
            for query in retrieval_queries:
                query_count += 1
                for chunk in app.hybrid_retriever.search(
                    query=query,
                    limit=RESULT_LIMIT,
                    retrieval_limit=RETRIEVAL_LIMIT,
                    source=GUIDE_SOURCE,
                ):
                    key = chunk.get("chunk_id") or (
                        (chunk.get("metadata") or {}).get("source"),
                        (chunk.get("metadata") or {}).get("page"),
                        chunk.get("text", ""),
                    )
                    chunks_by_key.setdefault(key, chunk)
            retrieved_chunks = list(chunks_by_key.values())
            detected_countries = {
                app.answer_generator.COUNTRY_NAMES_EN.get(country, country)
                for country in app.answer_generator._detect_countries(contextualized_query)
            }
            result = build_case_result(
                case=case,
                facts=dataset["facts"],
                contextualized_query=contextualized_query,
                clarification=clarification,
                retrieval_queries=retrieval_queries,
                retrieved_chunks=retrieved_chunks,
                detected_countries=detected_countries,
                country_leakage_chunks=_country_leakage(
                    retrieved_chunks,
                    case["countries"],
                    app.hybrid_retriever,
                    app.answer_generator,
                ),
                duration_seconds=time.monotonic() - case_started,
                embedding_requests=(
                    embedding_counter["requests"] - requests_before_case
                ),
            )
            result_by_id[case["case_id"]] = result
            report["case_results"] = list(result_by_id.values())
            report = refresh_report(report, cases)
            completed = report["summary"]["completed_case_count"]
            report["evaluation"].update({
                "status": "running",
                "completed_cases": completed,
                "last_completed_case_id": case["case_id"],
                "embedding_requests_this_run": embedding_counter["requests"],
                "retrieval_queries_this_run": query_count,
            })
            save_report_atomically(report, report_path)
            print(
                f"completed_case={case['case_id']} "
                f"progress={case_index}/{len(pending)} "
                f"evidence_pass={result['case_evidence_pass']}",
                flush=True,
            )
    except Exception as error:
        report["evaluation"].update({
            "status": "incomplete",
            "last_error": f"{type(error).__name__}: {error}",
            "embedding_requests_this_run": embedding_counter["requests"],
            "retrieval_queries_this_run": query_count,
            "last_run_elapsed_seconds": round(time.monotonic() - started, 2),
        })
        report = refresh_report(report, cases)
        save_report_atomically(report, report_path)
        raise
    finally:
        app.embedding_service.generate_embedding = original_generate_embedding

    report["evaluation"].update({
        "status": (
            "completed"
            if report["summary"]["completed_case_count"] == len(cases)
            else "incomplete"
        ),
        "last_error": None,
        "embedding_requests_this_run": embedding_counter["requests"],
        "retrieval_queries_this_run": query_count,
        "last_run_elapsed_seconds": round(time.monotonic() - started, 2),
        "last_run_completed_at_utc": datetime.now(timezone.utc).isoformat(),
    })
    report = refresh_report(report, cases)
    save_report_atomically(report, report_path)
    return report


def _check_services(app):
    import requests

    collection_info = app.vector_store.client.get_collection(
        app.vector_store.collection_name
    )
    response = requests.get(
        f"{app.embedding_provider.base_url}/api/tags",
        timeout=(5, 10),
    )
    response.raise_for_status()
    available = {
        item.get("name", "").split(":")[0]
        for item in response.json().get("models", [])
    }
    if app.embedding_provider.model.split(":")[0] not in available:
        raise RuntimeError(
            f"Embedding model '{app.embedding_provider.model}' is not available in Ollama."
        )
    return collection_info


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Resume the evidence-grounded real retrieval evaluation."
    )
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--report", type=Path, default=REPORT_PATH)
    parser.add_argument(
        "--force-case-id",
        action="append",
        default=[],
        help="Re-evaluate this case even if it already has a saved result.",
    )
    parser.add_argument("--embedding-timeout-seconds", type=int, default=120)
    parser.add_argument("--overall-timeout-seconds", type=int, default=1800)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    cases = evaluation_cases(dataset)
    report = _load_report(args.report, dataset, args.dataset)
    pending = select_cases_for_run(
        cases,
        report.get("case_results", []),
        force_case_ids=args.force_case_id,
    )
    if args.dry_run:
        print(json.dumps({
            "case_count": len(cases),
            "saved_case_count": len(report.get("case_results", [])),
            "pending_case_count": len(pending),
            "forced_case_ids": args.force_case_id,
            "pending_case_ids": [case["case_id"] for case in pending],
        }, ensure_ascii=False, indent=2))
        return 0

    from src.api import main as api

    preflight_passed = False
    try:
        _check_services(api.rag_app)
        preflight_passed = True
        report = run_evaluation(
            app=api.rag_app,
            dataset=dataset,
            report=report,
            cases=cases,
            report_path=args.report,
            force_case_ids=args.force_case_id,
            embedding_timeout_seconds=args.embedding_timeout_seconds,
            overall_timeout_seconds=args.overall_timeout_seconds,
        )
    except Exception as error:
        report["evaluation"].update({
            "status": "incomplete" if preflight_passed else "blocked_service",
            "last_error": f"{type(error).__name__}: {error}",
            "last_attempted_at_utc": datetime.now(timezone.utc).isoformat(),
            "last_attempt": {
                "status": "incomplete" if preflight_passed else "blocked_service",
                "planned_case_count": len(pending),
                "forced_case_ids": args.force_case_id,
                "error": f"{type(error).__name__}: {error}",
            },
        })
        report = refresh_report(report, cases)
        save_report_atomically(report, args.report)
        print(
            f"evaluation stopped: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
