# Answer quality repair — focused phase update

## 2026-12-13 focused repair update

### Verified fixes

- Spain student-visa document questions now classify as `documents` instead of generic `visa`, allowing document/checklist context to precede visa-fee or financial-condition evidence.
- Hungarian proof-of-funds phrasing using colloquial Arabic now classifies as `financial_proof` rather than broad `study_cost`.
- Italy and nearby colloquial work phrases now classify as `work`, preventing the unrelated “what topic?” clarification path.
- Medicine or dental/pharmacy cost questions are treated as tuition/program-cost focused rather than mixed general-budget questions.
- Existing housing classification for “How much does student accommodation cost in Georgia?” remains `housing`; work classification for Germany and Poland remains `work`.

### Root causes

- The generic visa classifier ran before the document-checklist classifier, so a Spain question containing “student visa” and “documents” became a visa-fee/financial requirements question.
- Hungarian proof-of-funds Arabic phrasing lacked explicit “ثبت/معايا فلوس” cues.
- Italian colloquial work phrasing lacked reusable work cues.
- Medicine cost questions lacked a reusable tuition/program-cost focus cue.

### Files changed

- `src/generation/answer_generator.py`: added reusable financial-proof, work, document-priority, and medicine-cost cues.
- `tests/test_answer_quality_repairs.py`: added exact failing-question classifications, negative controls, and five successful control questions.
- `tests/answer_quality_repair_status.md`: documented this repair phase.

### Exact test results

- `tests/test_answer_quality_repairs.py` — **15 passed** (mocked, 5.23 s), including exact failing questions and the five successful controls.
- `tests/test_answer_generator_regression.py` — **79 passed, 4 failed**. The four failures are the previously known stale `llm.calls == 1` expectations for deterministic Germany admission formatting.
- `tests/test_api_streamlit.py` — **26 passed** (mocked, 1 FastAPI test-client deprecation warning).
- `python -m py_compile src/generation/answer_generator.py` — **passed**.
- `git diff --check` — **passed** for whitespace checks; only pre-existing LF/CRLF warnings for `tests/test_streamlit_ui.py` and `ui.py` were emitted.

### Live test status

- Qdrant at `http://localhost:6333/collections` was unavailable (HTTP 000).
- API at `http://localhost:8000/docs` was unavailable (HTTP 000).
- Ollama was running, but no live RAG answer test was attempted because existing Qdrant/API services were unavailable. No service was started or modified.

### Remaining known issues

- Live failing-question answers have not been verified against current Qdrant/Ollama evidence.
- The known Germany admission call-count assertions remain stale.
- Hungary admission garbling, Turkey admission noise, and Arabic comparison leakage remain previously documented unresolved issues.

### Control and acceptance status

- The five successful control questions are now explicit mocked intent/country assertions.
- Germany work, Georgia accommodation, Spain documents, Poland work, Hungary proof, Italy work, and Georgia medicine exact classifications are covered by mocked regressions.
- The system is **not fully approved** until live Qdrant/Ollama verification is completed. Another repair phase is justified only if live evidence exposes remaining formatting or retrieval failures.

Date: 2026-12-07

## Scope and preservation

This phase was stopped at stabilization. No more application behavior changes are planned in this phase. No Git reset, clean, checkout, commit, push, PDF change, publish-copy change, Qdrant rebuild, or model change was performed. Existing dirty project work was preserved.

At the operation check, no pytest or `answer_evaluation_runner` process was running. The live evaluation reports under `tmp/answer_quality_*.json` were present and readable; no running process needed to be stopped.

## Changes made in this phase

- Narrowed study-work evidence to the work passage and excluded neighboring cost, visa, and post-graduation sections when the question asks about work during study.
- Added explicit English recognition for “permitted student work”.
- Preserved a city modifier in focused cost intents and removed the unrelated Turin section from a Milan-only answer. The combined Milan accommodation and budget intent now stays with the single supported Milan evidence passage.
- Clarified in the translation prompt that `Tasa 079` is an official label, not an amount.
- Added focused regression coverage for country-scoped work extraction, study-score evidence, Milan/Turin separation, and city retention during intent focusing.

No other implementation areas were modified during stabilization.

## Focused test results

- `.venv\Scripts\python.exe -m pytest -p no:cacheprovider tests/test_answer_quality_repairs.py -q` — **11 passed** (final run, 2.87 seconds).
- A focused existing regression run of `test_bilingual_admission_and_studienkolleg_preserve_egyptian_rules` and `test_two_country_comparison_preserves_both_countries_for_each_topic` — **5 failed**. Four parameterized German admission cases expect one LLM call but the current path makes none; the multi-intent comparison test expects 2 retrieval calls but observed 4. These failures remain unresolved and are not treated as passes.

## Saved live answers reviewed

These are actual Ollama/Qdrant answer-runner outputs saved during this work. The runner's automatic `answer_pass=True` did not always match manual content quality.

| Case | Answer / evidence review | Latency |
|---|---|---:|
| Hungary admission, English | Page 30. Nonempty; says there is no national minimum and universities decide. The university examples are garbled/repeated (“Business Corvinus, IBS, Corvinus IBS”), so this remains partial. | 10.438 s |
| Turkey admission, English | Pages 34–35. Lists SAT, YÖS-TR/YÖS, and direct secondary-score routes. It also includes an unexplained “10% for siblings” and repeated routes; partial. | 13.735 s |
| Italy/Hungary work comparison, English — latest saved run | Pages 27, 31, 38. Italy: 20 hours/week and max 1,040/year. Hungary: 30 hours/week; full-time up to 90 days/year outside study periods; student ID required. This version is materially improved and preserves the key work limits. | 20.485 s |
| Italy/Hungary work comparison, Arabic — latest saved run | Pages 26, 27, 30, 31, 38. The Italy section drifts into tuition, language, and admission; Hungary includes a residence-processing duration. **Fails scope and answer quality.** | 151.531 s |
| Milan accommodation and monthly budget, English — latest saved run | Page 27 only. Correctly gives Politecnico dorm at €395–705/month and the full Milan monthly budget at about €1,700. No Turin figures remain. | 3.906 s |
| Milan accommodation and monthly budget, Arabic | Page 27 contains the correct Milan figures, but the saved Arabic answer also includes unrelated visa, financial-proof, and exam-fee material. **Partial.** | 3.313 s |
| Turkey residence after arrival, English | Page 34. Gives YKN registration, e-ikamet via the international student office, 964 lira card fee, 90-day decision limit, and address registration within 20 working days. The wording around the 90-day decision is awkward. | 22.625 s |
| Turkey residence after arrival, Egyptian Arabic | Page 34. Same core route and amounts, but contains an OCR-like fragment around the 90-day decision. **Partial localization.** | 49.235 s |
| Spain Egyptian admission, English and Arabic | Page 28. `Tasa 079` remains named as an administrative fee rather than a bare “079” amount, but the answer includes irrelevant language facts and OCR-like standalone values. **Partial.** | 12.750 s / 17.250 s |

No current live result was saved for Spain tuition or Poland all-costs in the final targeted runs. The historical answer report contains only an older Poland dorm/living-cost case, not a verified complete all-cost answer; it is insufficient for acceptance. Those two requests are **not verified** here.

## Git and workspace checks

`git status --short` shows extensive existing modified and untracked project work. The implementation file and regression test file are among the modified/untracked files; all other listed work was preserved. This report is newly added.

`git diff --check` reports:

- `src/generation/answer_generator.py:441` — trailing whitespace.
- `tests/test_hybrid_retriever_regression.py:495` — blank line at EOF.
- Line-ending conversion warnings for `tests/test_streamlit_ui.py` and `ui.py`.

These formatting findings were left untouched during stabilization.

## Current assessment and next step

The work comparison in English and the Milan answer are verified improvements. Hungary/Turkey admission outputs remain partial; the Arabic multi-country comparison remains incorrect; Arabic Milan includes unrelated sections; and Spain tuition plus Poland all-costs were not verified live. The automatic evaluation's 100% pass summaries for small selected batches should not be used as a quality acceptance signal.

Next step: address only the listed failures in a separate repair phase, then rerun those exact live cases. No full 39-case answer benchmark was rerun in this stabilization phase, so a new correct/partial/incorrect total is not available.

## Final limited acceptance review

Review date: 2026-12-07

### Regression failures: classification

The five failures were rerun with `--tb=short`. No production behavior was changed to make these tests green.

| Failing assertion | Classification | Evidence |
|---|---|---|
| Germany Thanaweya Amma admission, English: `llm.calls == 1` (0 observed) | Stale call-count expectation; not a factual regression in the generated answer | The deterministic answer is in English, cites p. 24, and includes the 60% threshold, Studienkolleg/Feststellungsprüfung, direct admission after one completed Egyptian university year, and T/G track distinctions. It passes the assertions that follow the call-count assertion when checked against the current result. |
| Germany Thanaweya Amma admission, Arabic: `llm.calls == 1` (0 observed) | Stale call-count expectation; not a factual regression in the generated answer | The deterministic MSA answer is in Arabic, cites p. 24, and contains the same source-backed requirements and distinctions. |
| Germany Studienkolleg vs direct admission, English: `llm.calls == 1` (0 observed) | Stale call-count expectation; not a factual regression in the generated answer | The deterministic English answer contains the required Germany admission facts and p. 24 citation. |
| Germany Studienkolleg vs direct admission, Arabic: `llm.calls == 1` (0 observed) | Stale call-count expectation; not a factual regression in the generated answer | The deterministic MSA answer contains the required Germany admission facts and p. 24 citation. |
| Germany/Spain study-cost and work comparison: expected 2 retrieval calls, observed 4 | Retrieval call-count difference without an answer-coverage failure in the fixture | Current routing isolates each of 2 topics by each of 2 countries (Germany study costs, Spain study costs, Germany work, Spain work). The fixture answer retains both country sections. The old assertion expects combined-country calls, which conflicts with per-country evidence isolation. It costs two additional retrieval calls; no country omission or mixing was observed in this fixture run. |

These results classify the failures as outdated call-count expectations and a retrieval-call-count difference, rather than evidence that Germany admission facts or country routing became incorrect. The live Arabic comparison issue below is a separate answer-quality failure.

### Remaining failures: answer, evidence, likely cause

- **Hungary admission** — Question: “Does Hungary set a national minimum high-school score for admission?” Answer excerpt: “No officially set”; then malformed/repeated names (“Business Korvus”, “IBS Korvus”, trailing “6”). Evidence: guide p. 30, chunk IDs `guide.pdf_p30_c2` and `guide.pdf_p30_c1`; the guide states there is no uniform national minimum, universities decide, IBS asks for at least 50%, Corvinus has no minimum, and Pécs medicine prefers strong chemistry/biology grades. Likely cause: translation/synthesis of OCR-heavy university names and thresholds from a mixed admission chunk; the core national-minimum answer survives, but examples are unreliable.
- **Turkey admission** — Question: “What admission routes can Turkish universities use for Egyptian applicants?” Answer excerpt: “SAT”, “10% for siblings”, “YÖS-TR or YÖS”, “Direct acceptance of the high school average”, then repeats YÖS-TR/SAT. Evidence: pp. 34–35, chunks `guide.pdf_p35_c1`, `guide.pdf_p34_c1`, and `guide.pdf_p34_c2`; the route passage supports YÖS-TR, a university's own YÖS, SAT, or direct secondary-school score, with some example score thresholds. Likely cause: the mixed admission/timeline chunk contains adjacent details and the synthesis retained an unexplained sibling fragment while duplicating route facts.
- **Arabic Italy/Hungary work comparison** — Question: “قارن ساعات العمل المسموح بها للطلاب في إيطاليا والمجر.” Answer: “إيطاليا: 20 ساعة أسبوعيا بحد أقصى 1,040 ساعة في السنة. المجر: ... 30 ساعة أسبوعيا أثناء الدراسة.” Evidence: pp. 27, 31, 38; Italy's passage supports 20 hours/week and 1,040/year; Hungary's page 31 also states full-time work up to 90 days/year outside study periods and requires a valid student ID. Likely cause: answer synthesis omitted the second Hungary work allowance/condition even though the relevant chunks were retrieved.

### Six requested live checks

Each question was sent to the current `AnswerGenerator` backed by the existing Qdrant collection and Ollama model. No Qdrant re-ingestion or rebuild occurred. Pages and chunk IDs below are the returned evidence metadata.

| Question | Actual answer result | Pages / chunks | Time | Decision |
|---|---|---|---:|---|
| “What are tuition fees in Spain for bachelor's students?” | Correctly reports Madrid public Bachelor's tuition €6,822–€8,186/year and lists Master's and private tuition separately. It also includes application/admission charges in a separate heading although the question asks tuition. | pp. 28, 29, 38; `guide.pdf_p28_c1`, `guide.pdf_p38_c4`, `guide.pdf_p29_c1`, `guide.pdf_p28_c2` | 12.657 s | **Accepted with scope caveat**: tuition is correct; adjacent fees are explicitly separated. |
| “What are all documented costs for studying in Spain?” | Separates tuition, living/accommodation, visa fee (~US$85), health insurance (no unsupported price), proof of funds (€600/month, capped at €7,200 for up to 12 months), and application/admission fees. Notes tuition does not count toward visa funds. | pp. 28, 29, 38; `guide.pdf_p38_c4`, `guide.pdf_p28_c2`, `guide.pdf_p29_c1`, `guide.pdf_p28_c1` | 24.003 s | **Accepted**: broad coverage is grouped by category and the insurance price is not invented. |
| “What are all documented costs for studying in Poland?” | Covers tuition, living/dorm estimates, $150 visa fee, €30,000 insurance coverage, separate 75 PLN/day + 2,500 PLN proof-of-funds rule, and application/residence fees. It labels PLN/EUR amounts separately and explicitly flags currency or period when the source line does not repeat it. | pp. 32, 33, 38; `guide.pdf_p32_c2`, `guide.pdf_p32_c1`, `guide.pdf_p38_c6`, `guide.pdf_p33_c1` | 17.773 s | **Accepted with source-ambiguity caveat**: some city/university entries have currency or period omitted in the PDF and the answer marks that ambiguity rather than asserting a conversion. |
| “Does Hungary set a national minimum high-school score for admission?” | Says no national minimum is set and universities decide; the following university names/examples are garbled and repeated, including an unexplained trailing “6”. | p. 30; `guide.pdf_p30_c2`, `guide.pdf_p30_c1` | 12.638 s | **Not accepted**: answer is incomplete/garbled after the core finding. |
| “What admission routes can Turkish universities use for Egyptian applicants?” | Lists SAT, YÖS-TR/YÖS, and direct high-school-score routes, but also adds unexplained “10% for siblings” and repeats routes. | pp. 34–35; `guide.pdf_p35_c1`, `guide.pdf_p34_c1`, `guide.pdf_p34_c2` | 13.791 s | **Not accepted**: noisy and partly unexplained evidence. |
| “قارن ساعات العمل المسموح بها للطلاب في إيطاليا والمجر.” | Italy: 20 hours/week, max 1,040/year. Hungary: 30 hours/week during studies. It omits the guide's full-time allowance up to 90 days/year outside study periods and the student-ID condition. | pp. 27, 31, 38; `guide.pdf_p38_c3`, `guide.pdf_p27_c1`, `guide.pdf_p31_c1`, `guide.pdf_p38_c5` | 18.555 s | **Not accepted**: correct country-specific weekly limits, but missing the Hungary exception and condition. |

### Whitespace and worktree

Removed only the trailing space on `src/generation/answer_generator.py:441` and the extra blank line at EOF in `tests/test_hybrid_retriever_regression.py`. These edits changed no code tokens or test logic.

Final focused checks:

- `tests/test_answer_quality_repairs.py` — **11 passed** (3.54 s).
- The two existing targeted tests — **5 failed** as classified above; no assertion or validator was changed.
- `git diff --check` — no whitespace errors remain. Git still warns that line endings in `tests/test_streamlit_ui.py` and `ui.py` may be converted from LF to CRLF.
- `git status --short` still contains the pre-existing modified/untracked project files; the review added/updated only this report and made the two whitespace-only edits noted above. No commit or push was made.

### Final decision

**Stage status: NOT ACCEPTED.** Spain tuition, Spain all-costs, and Poland all-costs passed this limited factual/category review with the stated source-ambiguity caveats. The four Germany test failures are stale call-count assertions rather than incorrect deterministic answers; the multi-intent failure is a call-count expectation that predates per-country isolation. Hungary admission, Turkey admission, and the Arabic Italy/Hungary comparison remain partial or noisy. These three live answer-quality failures prevent final acceptance. No full suite, 39-case answer benchmark, or 238-case retrieval benchmark was run.
