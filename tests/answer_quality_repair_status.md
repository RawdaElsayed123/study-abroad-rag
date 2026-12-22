# Qdrant network exposure closed (2026-12-22, third phase)

**Verdict: READY.** Qdrant now accepts connections only from this computer. This resolves the open-port warning and limitation 1 in the second-phase report below.

## Changes

| File | Change |
|---|---|
| `compose.yaml` | Ports published as `127.0.0.1:6333:6333` and `127.0.0.1:6334:6334` (they were open on every interface) |
| `src/vector_store/qdrant_store.py` | Default address changed from `http://localhost:6333` to `http://127.0.0.1:6333` |
| `README.md` | The manual `docker run` command and the stated address match the above |
| `tests/test_qdrant_store_unit.py` | One test checks both the published ports and the app's address |

**Why the app's address changed:** Windows tries `localhost` over IPv6 first. Nothing listens there any more, so every Qdrant connection waited about 2 seconds, and one measured answer took 34 seconds. With `127.0.0.1`, answers take 3-4 seconds again.

The service name, internal ports, image, volume, collection and network are unchanged.

## How the application connects

Only Qdrant runs in Docker. The API and Streamlit run directly on Windows and reach Qdrant through the published port, not through Docker's internal network. Streamlit talks only to the API. If the API is ever moved into Docker, it will need `http://qdrant:6333`; that name was checked and works.

## Verification (live)

| Check | Before | After |
|---|---|---|
| Listening addresses for 6333 and 6334 | all interfaces | `127.0.0.1` only |
| Connection to the WiFi address (192.168.1.15) | open | **refused** |
| Connections to the four virtual adapter addresses | open | **refused** |
| Connections to `::1` and the IPv6 link-local addresses | not tested | **refused** |
| `qdrant:6333` and `qdrant:6334` from another container on the project network | not tested | both work |
| Stored data: all 72 points, vectors, payloads and collection settings (SHA-256) | `2cd559ab...` | identical |

- Automated tests (mocked): **626 passed, 0 failed, 0 skipped.**
- Live API: 4 of 4 answers correct, 3.2 to 3.9 seconds.
- Real browser (Edge), full Arabic journey through UI, API and Qdrant: 20 of 20.

The container was recreated from the same local image with the same volume. The first start failed because the old container's port had not been released yet, so Qdrant was down for a few minutes. The second start worked.

**Limitation:** the network check was made from this computer against its own addresses. It was not repeated from a second device. The listening addresses show that Windows accepts these ports on `127.0.0.1` only.

Qdrant still has no password, so any program or container on this computer may be able to reach it.

---

# Final delivery verification (2026-12-22, second phase)

**Verdict: READY.** `/ingest` now requires the administrator password, all 238 evaluation cases pass, and the application was checked in a real browser in both languages.

**Before putting this on a shared network or server, close Qdrant's port.** `compose.yaml` publishes Qdrant on every network interface with no key, so anyone who can reach port 6333 can read or replace the stored data without using the API. Publishing it as `127.0.0.1:6333:6333` (and the same for 6334) closes this. It was not changed because Qdrant configuration was out of scope.

This section replaces the verdict, test totals and items 1 and 5 of "Known remaining defects" in the first-phase report below.

## 1. `/ingest` security

- **Finding:** `/ingest` was the only route that could change data, and it had no authentication.
- **Fix:** it now uses the existing administrator check (`STUDY_ABROAD_ADMIN_PASSWORD`, sent as `Authorization: Bearer <password>`), before the file or the index is touched. With no password configured, every upload is refused.
- **Unchanged:** the ingestion process itself, `app.ingest_pdf(...)` in Python, and the stored data. The UI does not use this endpoint.
- **Mocked tests:** 18 unauthorized combinations (no, wrong or malformed credentials, and no password configured; `guide.pdf` and another name). Each confirms nothing is written, read or ingested. The four existing ingestion tests keep every assertion and now send the password. One more test fails if a new API route is added without review.
- **Live:** no password, a wrong password and a wrong scheme returned 403. The right password reached PDF validation (400 for a deliberately invalid file). No real upload was made.

## 2. The remaining evaluation failure

Case `expanded_147` compares study residence in Hungary and Poland. The missing page 32 is required evidence: it says students enter Poland on a national D visa, and the answer mentioned only the later residence card. The answer now states both as separate steps, taken from the guide. The grader and expected facts were not changed. Result: **238 of 238**.

## 3. Real browser

Microsoft Edge (headless) with the real UI, API, Qdrant and Ollama.

- **Arabic: 20 of 20 checks.** Home page, map and airplane, right-to-left layout, all seven countries, a follow-up, an unsupported question, and the full cost clarification (country, category, level, answer).
- **English: every check passed, across three runs.** The first run reached its time limit after all seven countries, the follow-up and the unsupported question. Two shorter runs finished the clarification steps.

The browser found four defects that the automated tests had missed. All are fixed:

| Defect | Cause |
|---|---|
| **The newest answer was hidden**: students saw only "answer complete" | It was drawn inside a collapsed status box (already present before this work) |
| Changing language returned the student to Home | Streamlit reset the page selector when its labels were translated |
| An exchange-rate question opened a cost form | The word "price" was read as an open-ended cost question |
| Complete questions during a conversation were asked "which topic?" (scholarships, exchange rate) | Questions outside the known topics were treated as if the topic were missing |

## 4. Answer accuracy

- **Numbers:** in 560 offline answers, all 3,893 numbers on lines with a page reference appear on that page. The only two flags are the words "page 38" themselves.
- **Germany visa and proof of funds** now include the reduced fee for under-18s, the fingerprint rule and page numbers.
- **Germany insurance:** a model draft that loses the "until public insurance starts" condition or the page number is now replaced.
- **Arabic questions** containing words such as "المؤهل" were cut in the middle of the word. Fixed.

## 5. Results

| Check | Type | Result |
|---|---|---|
| All suites in `tests/` | Mocked | **625 passed, 0 failed, 0 skipped** |
| Evaluation cases, model stubbed | Offline | **238 of 238** |
| 322 clear phrasings: misrouted / unneeded clarification | Offline | **0 / 0** |
| 322 questions over HTTP (7 countries, 11 categories, Arabic and English) | Live | 321 identical to the offline answers; the other one was the insurance draft above |
| Germany questions asked again after that fix | Live | 10 of 10 |
| Real browser | Live | All checks passed |

Median live answer time was 3.3 seconds, and the longest was 19.8.

## 6. Files changed in this phase

`src/api/main.py`, `src/generation/guide_facts.py`, `src/generation/answer_generator.py`, `ui.py`, `README.md` (how administrators upload), `tests/test_api_streamlit.py`, `tests/test_streamlit_ui.py`, `tests/test_guide_facts.py`.

Qdrant still holds its 72 stored chunks. The PDF, models, Qdrant configuration, branch and history are unchanged, and nothing was committed or pushed.

## 7. Remaining limitations

1. Qdrant's open port, described at the top.
2. The PDF must not be re-ingested without rechecking (item 2 in the first-phase list). This also applies to administrators using `/ingest`.
3. Unusual questions still use the small model and may be brief or wrong. Germany's admission, insurance and general tuition answers also call it, then check the result against the guide.
4. An unauthorized upload is refused only after the server has received the file. Set a request size limit on the web server in front of the API.
5. The language-switch fix is covered by the browser check only, because Streamlit's test tool does not reproduce the problem.
6. Not tested: phones, browsers other than Edge, several users at once, a real administrator upload, the root-level `test_*.py` scripts, and the guide's facts against official sources.

---

# First phase: repair report (2026-12-22)

**Verdict: READY for the essential student questions, on one condition: the API's `/ingest` endpoint must not be reachable by the public** (see "Known remaining defects", item 1). Older phase reports are kept below this section.

## 1. What was broken, and why

| Defect | Root cause |
|---|---|
| Resume and test chunks could be retrieved for student questions, even for "work in Germany" | Searches without a `source` covered every stored document, any other `source` was accepted, and `/documents` listed the private file name |
| Wrong, incomplete or garbled answers outside Germany (for example, living costs given as the price of medicine in Georgia) | The 3B model rewrote long mixed passages, and dropped conditions, swapped figures or invented facts |
| Accommodation questions returned the full cost summary | Every country except Germany used the study-cost formatter |
| Italy's proof of funds was not found | It is stored in a chunk that never names Italy, so country search skipped it |
| Clear questions misrouted (70 of 322 phrasings) | Everyday wordings were missing from the term lists, and substring matching found "rent" in "parents" |
| Unneeded category, level or currency questions (63 of 322 phrasings) | The UI treated any price word as an open-ended cost question |
| Residence after arrival lost its topic in follow-ups | `residence_permit` was missing from the API topic lists |
| Comparisons mixed evidence or dropped the second topic | Countries were kept apart only when the question said "compare", and only one topic was used |
| Wrong deadlines ("June 9" for Poland) and invented visa fees in "Tell me about Georgia" | Both were left to the model |

## 2. Fixes and files changed

- `src/config.py`, `src/application.py`, `src/retrieval/hybrid_retriever.py`: every search is limited to `guide.pdf`, results are filtered again afterwards, and other sources are refused (HTTP 400). Chunks that continue a country's page are now found.
- `src/generation/guide_facts.py` (new): 256 rules (including scope notes) restate guide sentences in English and Arabic with page numbers. Numbers are always captured from the retrieved text. If an essential sentence is missing or a range is reversed, the rule is not used.
- `src/generation/answer_generator.py`: uses those answers first and falls back to the previous path; fixes to routing, splitting and comparisons.
- `src/api/main.py`: residence topic added; `/documents` lists only the guide.
- `ui.py`: asks for a category, level or currency only when the cost question is open-ended. No change to layout, map, animation, history or language toggle.
- Tests: new `test_guide_facts.py`, `test_source_isolation.py` and `guide_index_snapshot.json` (guide chunks as stored); additions to `test_streamlit_ui.py`.

No PDF, stored vector, model, dependency, branch or remote was changed. Nothing was committed or pushed.

### Test expectations that were changed

- `test_conversation_context.py` (2 cases): expected `visa` for residence after arrival. `test_answer_quality_repairs.py` requires `residence_permit` for the same question, so both could not pass. The other assertions are unchanged.
- `test_multi_intent_generation.py` (1): expected two searches that mixed both countries. It now requires four, each naming exactly one country, with both topics reaching both countries.
- `test_answer_generator_regression.py` (1): checks prompt trimming, which is now only the fallback path. The test switches direct answers off; all its assertions are unchanged.

## 3. Test results

### Mocked or offline

| Check | Before | After |
|---|---|---|
| All suites in `tests/` | 378 passed, 3 failed | **592 passed, 0 failed, 0 skipped** |
| 322 clear phrasings: misrouted | 70 | **0** |
| 322 clear phrasings: unneeded clarification | 63 | **0** |
| 238 evaluation cases, project grader, model stubbed | not run | **237 passed, 1 failed** |

The failed case is `expanded_147` (residence duration and accommodation, Hungary and Poland). The grader also expects page 32 as a source; the answer cites 30, 31 and 33. The grader checks language, pages, country leakage and refusals, not every fact.

### Live (real Qdrant, Ollama and API)

| Check | Result |
|---|---|
| 322 questions over HTTP, compared with the offline answers | 321 identical; 1 worded differently by the model but correct (Germany insurance, Arabic) |
| Deadlines and country overviews, 7 countries, Arabic and English | 28 of 28 |
| Real UI against the live API: direct, follow-up and ambiguous questions | 10 of 10 |
| Unscoped searches on real Qdrant, including resume wording | only `guide.pdf` returned (5 of 5) |
| Refusals: weather, sport, scholarships, family visit | no invented facts (5 of 5) |

The 322-question run came before the deadline and overview fix. Afterwards all 322 offline answers were confirmed unchanged, and 17 were asked again live with identical results.

## 4. Coverage

All seven countries in Arabic and English: admission, documents, language, tuition (including medicine), living, accommodation, visa, insurance, proof of funds, work during and after study, residence after arrival, deadlines. The English answers were read against the guide facts; Arabic and English use the same captured values. Pages 30, 32 and 34 were also compared with the rendered PDF.

## 5. Known remaining defects

1. **`/ingest` has no authentication.** Uploading a file named `guide.pdf` could replace the official guide. Block this endpoint before exposing the API. It was left alone because existing tests require it.
2. **Do not re-ingest the PDF without rechecking.** The installed extraction libraries now move some numbers compared with the stored index. At least 16 rules would stop matching. Refresh the snapshot and rerun `test_guide_facts.py` first.
3. Files uploaded through `/ingest` are no longer searchable. This follows from limiting answers to the guide.
4. The resume and test chunks are still stored in Qdrant, as instructed, but cannot be reached through questions.
5. Unusual questions outside the covered topics still use the 3B model and may be brief or wrong. Several common Germany topics (admission, visa, insurance, funds, tuition) also call it, which takes about 8-30 seconds instead of about 4; their answers are checked against the guide.
6. Direct Arabic answers are in Modern Standard Arabic, even for questions in Egyptian dialect.
7. The guide gives no residence steps for Germany, no monthly living cost or housing prices for Turkey, and no master's entry criteria except for Italy. The answers say so.

## 6. Not verified

- The root-level `test_*.py` scripts were not run, because some may write to Qdrant.
- The UI was driven by Streamlit's test tool, not viewed in a browser.
- Several users at once, and the facts themselves against official sources.

---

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
