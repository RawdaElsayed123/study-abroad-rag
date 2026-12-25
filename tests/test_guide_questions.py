"""The guide's 46 questions: stored data, matching, API and page."""

import json
import re
import shutil
from pathlib import Path

import numpy as np
import pymupdf
import pytest
import requests
import streamlit as st
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import rebuild_guide_questions
import ui
from src.api import main as api
from src.generation import guide_questions as gq


ROOT = Path(__file__).parents[1]
UI_PATH = ROOT / "ui.py"
QUESTIONS = gq._stored()["questions"]
TEXTS, NUMBERS, VECTORS = gq._phrasings()
FACTS, FACT_VECTORS = gq._facts()
HUNGARY = next(n for n, fact in enumerate(FACTS) if fact["country"] == "المجر")


def _numbers(text):
    text = re.sub(r"(?<=\d),\s*(?=\d{3}(?!\d))", "", text.replace("\u200f", ""))
    return sorted(re.findall(r"\d+(?:\.\d+)?", text))


def _embed(question):
    """The stored vector of a phrasing, so no model is needed."""
    return VECTORS[TEXTS.index(question)]


def test_every_guide_question_has_an_answer_and_phrasings():
    assert [item["id"] for item in QUESTIONS] == list(range(1, 47))
    for item in QUESTIONS:
        assert len(item["phrasings"]) == 10
        assert item["parts"][0]["lead"] and all(all(part["text"]) for part in item["parts"])
    assert VECTORS.shape == (460, 1024)
    assert np.allclose(np.linalg.norm(VECTORS, axis=1), 1, atol=1e-2)


def test_every_figure_is_on_its_cited_page_and_equal_in_both_languages():
    guide = pymupdf.open(ROOT / "knowledge" / "documents" / "guide.pdf")
    for item in QUESTIONS:
        for part in item["parts"]:
            arabic, english = map(_numbers, part["text"])
            assert arabic == english, (item["id"], part["text"])
            page = set(_numbers(guide[part["page"] - 1].get_text()))
            assert set(arabic) <= page, (item["id"], part["page"], part["text"])


def test_nearest_offers_three_questions_with_the_right_one_first():
    for item in QUESTIONS:
        if gq._NAMED_PLACE.search(gq.normalize_query_text(item["phrasings"][0])):
            continue
        offered = gq.nearest(item["phrasings"][0], "ar", _embed)
        assert len(offered) == 3 and len({match["id"] for match in offered}) == 3
        assert item["id"] in [match["id"] for match in offered]


@pytest.mark.parametrize("question", ["", "   ", "x" * 501, "How much is Kozminski University?"])
def test_nothing_is_offered_without_asking_the_model(question):
    def embed(_):
        raise AssertionError("must not be called")
    assert gq.nearest(question, "en", embed) == []


def test_nothing_is_offered_for_an_unrelated_question_or_another_model(monkeypatch):
    far = np.zeros(1024)
    far[0] = 1
    assert gq.nearest("Best gyms?", "en", lambda _: far) == []
    assert gq.nearest("Best gyms?", "en", lambda _: np.zeros(1024)) == []
    monkeypatch.setenv("OLLAMA_EMBEDDING_MODEL", "another-model")
    assert not gq.available()
    assert gq.nearest(TEXTS[0], "ar", _embed) == []


def test_answer_is_limited_to_the_countries_asked_about():
    hungary = gq.answer(29, "ar", ["المجر"])["answer"]
    assert "310 إلى 530" in hungary and "(ص. 17)" in hungary
    assert "**المجر:**" in hungary and "ألمانيا" not in hungary
    assert hungary.index("**المجر:**") < hungary.index("عقدًا مكتوبًا")
    both = gq.answer(40, "en", ["ألمانيا", "إسبانيا"])["answer"]
    assert "**Germany:** 18 months" in both and "**Spain:** 24 months" in both and "**Italy:**" not in both
    everything = gq.answer(29, "en", [])["answer"]
    assert all(f"**{name}:**" in everything for name in gq._ENGLISH_NAMES.values())
    assert gq.answer(99, "ar", []) is None


def test_answer_says_when_a_country_has_no_detail_of_its_own():
    assert "The guide gives no separate detail here for Turkey" in gq.answer(28, "en", ["تركيا"])["answer"]
    assert "no separate detail" not in gq.answer(37, "en", ["تركيا"])["answer"]


@pytest.fixture(autouse=True)
def no_stored_answer(request, monkeypatch):
    """Most tests here need no search index."""
    if "stored" not in request.node.name:
        monkeypatch.setattr(api, "_stored_fact_answer", lambda question, history: None)


@pytest.mark.parametrize("reply, expected", [
    ("- Rent is 300 EUR. (p. 17)", True),
    ("Rent is 300 EUR.", False),
    ("لا يذكر الدليل برنامج منح دراسية محددًا أو شروطه لهذه الدولة.", True),
    ("The guide does not state a price for this insurance.", True),
    ("\n".join(f"- Fact {n} (p. 17)" for n in range(5)), False),
])
def test_stored_answers_are_short_and_cite_a_page(monkeypatch, reply, expected):
    monkeypatch.setattr(type(api.rag_app.answer_generator), "generate",
                        lambda self, query, source: {"answer": reply})
    assert api._stored_fact_answer("Rent in Hungary?", []) == (reply if expected else None)


def test_stored_answers_never_use_the_model(monkeypatch):
    kind = type(api.rag_app.answer_generator)
    model = api.rag_app.answer_generator.llm

    def generate(self, query, source):
        try:
            self.llm.generate("write an answer")
        except Exception:
            return {"answer": "invented (p. 1)"}

    monkeypatch.setattr(kind, "generate", generate)
    assert api._stored_fact_answer("Rent in Hungary?", []) is None
    assert api.rag_app.answer_generator.llm is model

    def with_opening(self, query, answer, language):
        try:
            return self.llm.generate("opening") + answer
        except Exception:
            return answer

    monkeypatch.setattr(kind, "_with_opening", with_opening)
    monkeypatch.setattr(kind, "generate", lambda self, query, source: {
        "answer": self._with_opening(query, "- A fact (p. 3)", "en")})
    assert api._stored_fact_answer("Rent in Hungary?", []) == "- A fact (p. 3)"


def test_api_lists_matches_and_answers(monkeypatch):
    client = TestClient(api.app)
    monkeypatch.setattr(api.rag_app.embedding_service, "generate_embedding", _embed)
    assert client.get("/health").json()["guide_questions"] is True
    sections = client.get("/guide-questions", params={"language": "en"}).json()["sections"]
    assert sum(len(section["questions"]) for section in sections) == 46
    body = {"question": "كم إيجار السكن للطلاب؟", "language": "ar"}
    matches = client.post("/guide-questions/match", json=body).json()["matches"]
    assert matches[0]["id"] == 29
    result = client.post("/guide-questions/answer", json={
        "id": 29, "language": "en", "question": "Rent in Berlin?"}).json()
    assert "**Germany:**" in result["answer"] and "Hungary" not in result["answer"]
    assert client.post("/guide-questions/answer", json={"id": 0}).status_code == 404


def test_api_offers_nothing_when_the_model_fails(monkeypatch):
    def fail(_):
        raise RuntimeError("offline")
    monkeypatch.setattr(api.rag_app.embedding_service, "generate_embedding", fail)
    response = TestClient(api.app).post("/guide-questions/match", json={"question": "How much is rent?"})
    assert response.status_code == 200 and response.json() == {
        "matches": [], "facts": [], "answer": None, "countries": []}


class _Response:
    status_code = 200

    def __init__(self, payload=None, events=()):
        self.payload, self.events = payload, events

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload

    def iter_lines(self, decode_unicode=False):
        return [f"data: {json.dumps(event)}" for event in self.events]


@pytest.fixture
def page(monkeypatch):
    st.cache_data.clear()
    sent = []

    def get(url, **kwargs):
        if url.endswith("/health"):
            return _Response({"initialized": True, "source_filtering": True, "guide_questions": True})
        if url.endswith("/documents"):
            return _Response({"documents": [{"source": "guide.pdf", "chunks": 66, "pages": [1]}]})
        return _Response({"sections": gq.listing(kwargs["params"]["language"])})

    def post(url, **kwargs):
        body = kwargs["json"]
        sent.append((url.rsplit("8000", 1)[-1], body))
        if url.endswith("/match"):
            near = [] if "gym" in body["question"] else [
                {"id": n, "title": QUESTIONS[n - 1]["title"][1]} for n in (29, 30, 25)]
            facts = gq.nearest_facts("x", ["المجر"], body["language"], lambda _: FACT_VECTORS[HUNGARY][1])
            return _Response({"matches": near, "countries": ["المجر"] if "there" in body["question"] else [], "facts": facts if "Hungary" in body["question"] else []})
        if url.endswith("/guide-questions/answer"):
            return _Response(gq.answer(body["id"], body["language"], body["countries"]))
        if url.endswith("/clarify"):
            return _Response({"needs_clarification": False})
        return _Response(events=[{"type": "result", "data": {"answer": "The usual answer."}}])

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)
    app = AppTest.from_file(str(UI_PATH), default_timeout=30)
    app.session_state["language"] = "en"
    app.session_state["active_section"] = "assistant"
    app.run()
    return app, sent


def _shown(app):
    return "\n".join(item.value for item in app.markdown)


def test_page_offers_questions_and_shows_the_chosen_answer(page):
    app, sent = page
    app.chat_input[0].set_value("Rent for a student room per month?").run()
    assert not app.exception
    assert "Did you mean one of these questions?" in _shown(app)
    assert not any(path == "/ask/stream" for path, _ in sent)
    app.button(key="guide_match_29").click().run()
    assert not app.exception
    assert "318 EUR" in _shown(app) and "Did you mean" not in _shown(app)
    assert [m["role"] for m in app.session_state["messages"]] == ["user", "assistant"]
    assert not any(path == "/ask/stream" for path, _ in sent)


def test_page_answers_as_asked_when_no_offer_fits(page):
    app, sent = page
    app.chat_input[0].set_value("Which shops open on Sunday?").run()
    app.button(key="guide_match_none").click().run()
    assert not app.exception
    assert "The usual answer." in _shown(app) and "Did you mean" not in _shown(app)
    assert [path for path, _ in sent].count("/guide-questions/match") == 1


def test_page_answers_directly_when_nothing_is_near(page):
    app, _ = page
    app.chat_input[0].set_value("Best gym?").run()
    assert not app.exception
    assert "The usual answer." in _shown(app) and "Did you mean" not in _shown(app)


def test_a_new_question_replaces_the_offer(page):
    app, _ = page
    app.chat_input[0].set_value("Rent for a student room per month?").run()
    app.chat_input[0].set_value("Best gym?").run()
    assert not app.exception
    assert "The usual answer." in _shown(app) and "Did you mean" not in _shown(app)


def test_page_lets_visitors_browse_the_guide(page):
    app, _ = page
    app.button(key="browse_show").click().run()
    assert not app.exception
    assert "Not for every student" in _shown(app)


def test_an_english_question_gets_english_offers_on_the_arabic_page(page):
    app, sent = page
    app.session_state["language"] = "ar"
    app.run()
    app.chat_input[0].set_value("Rent for a student room per month?").run()
    assert not app.exception
    assert sent[-1][0] == "/guide-questions/match" and sent[-1][1]["language"] == "en"
    assert "Did you mean one of these questions?" in _shown(app)


def test_every_country_fact_is_the_one_the_guide_copy_gives():
    assert rebuild_guide_questions.country_facts() == FACTS


def test_rebuilding_unchanged_data_changes_nothing(monkeypatch, tmp_path):
    shutil.copytree(gq.DATA, tmp_path / "data")
    monkeypatch.setattr(rebuild_guide_questions, "DATA", tmp_path / "data")
    known = {460: VECTORS, 2 * len(FACTS): FACT_VECTORS.reshape(2 * len(FACTS), -1)}
    rebuild_guide_questions.main(embed=lambda texts: known[len(texts)])
    for name in ("questions.json", "facts.json"):
        assert json.loads((tmp_path / "data" / name).read_text(encoding="utf-8")) == json.loads(
            (gq.DATA / name).read_text(encoding="utf-8"))
    for name in ("vectors.npy", "fact_vectors.npy"):
        assert np.allclose(np.load(tmp_path / "data" / name), np.load(gq.DATA / name), atol=2e-3)


def test_nearest_facts_stay_in_the_countries_asked_about():
    def embed(_):
        return FACT_VECTORS[HUNGARY][0]
    one = gq.nearest_facts("سؤال", ["المجر"], "ar", embed)
    assert len(one) == 3 and one[0]["text"] == FACTS[HUNGARY]["text"][0]
    assert {fact["country"] for fact in one} == {"المجر"}
    two = gq.nearest_facts("question", ["المجر", "بولندا"], "en", embed)
    assert [fact["country"] for fact in two] == ["Hungary", "Hungary", "Poland", "Poland"]
    assert gq.nearest_facts("question", [], "en", embed) == []
    assert gq.nearest_facts("question", ["المجر"], "en", lambda _: np.zeros(1024)) == []


def test_a_follow_up_keeps_the_country_and_question_before_it(monkeypatch):
    seen = []
    monkeypatch.setattr(api.rag_app.embedding_service, "generate_embedding",
                        lambda text: seen.append(text) or FACT_VECTORS[HUNGARY][0])
    body = {"question": "طب والماجستير؟", "language": "ar",
            "conversation_context": ["كم رسوم كورفينوس في المجر؟"]}
    facts = TestClient(api.app).post("/guide-questions/match", json=body).json()["facts"]
    assert {fact["country"] for fact in facts} == {"المجر"}
    assert seen[-1] == "كم رسوم كورفينوس في المجر؟ طب والماجستير؟"


def test_a_follow_up_about_something_else_is_read_alone(monkeypatch):
    seen = []
    monkeypatch.setattr(api.rag_app.embedding_service, "generate_embedding",
                        lambda text: seen.append(text) or FACT_VECTORS[HUNGARY][0])
    body = {"question": "طب والسكن هناك؟", "language": "ar",
            "conversation_context": ["هل يمكن العمل أثناء الدراسة في المجر؟"]}
    facts = TestClient(api.app).post("/guide-questions/match", json=body).json()["facts"]
    assert {fact["country"] for fact in facts} == {"المجر"}
    assert set(seen) == {"طب والسكن هناك؟"}
    housing = {fact["text"][0] for fact in FACTS if "housing" in fact["topics"]}
    assert facts and {fact["text"] for fact in facts} <= housing


def test_a_short_follow_up_finds_its_topic_even_when_no_fact_is_close(monkeypatch):
    far = np.zeros(1024)
    far[0] = 1
    monkeypatch.setattr(api.rag_app.embedding_service, "generate_embedding", lambda text: far)
    body = {"question": "طب والسكن هناك؟", "language": "ar",
            "conversation_context": ["هل يمكن العمل أثناء الدراسة في بولندا؟"]}
    result = TestClient(api.app).post("/guide-questions/match", json=body).json()
    assert result["countries"] == ["بولندا"] and len(result["facts"]) == 3
    assert all(fact["close"] for fact in result["facts"])


def test_the_chosen_answer_keeps_the_country_of_the_conversation():
    client = TestClient(api.app)
    body = {"id": 29, "language": "ar", "question": "طب والسكن هناك؟", "countries": ["بولندا"]}
    answer = client.post("/guide-questions/answer", json=body).json()["answer"]
    assert "**بولندا:**" in answer and "ألمانيا" not in answer
    # A country in the question itself comes first.
    answer = client.post("/guide-questions/answer", json={
        **body, "question": "السكن في المجر بكام؟"}).json()["answer"]
    assert "**المجر:**" in answer and "بولندا" not in answer


def test_a_comparison_keeps_to_its_topic_in_both_countries():
    facts = gq.nearest_facts(
        "بولندا ولا المجر أحسن للشغل وانا بدرس؟", ["بولندا", "المجر"], "ar",
        lambda _: FACT_VECTORS[HUNGARY][0])
    assert [fact["country"] for fact in facts] == ["بولندا"] * 2 + ["المجر"] * 2
    work = {fact["text"][0] for fact in FACTS if "work" in fact["topics"]}
    assert {fact["text"] for fact in facts} <= work


def test_page_says_when_only_distant_facts_were_found():
    fact = {"country": "Hungary", "label": "Work", "text": "A fact.", "page": 3}
    text = ui.TEXT["en"]
    assert ui._facts_message([{**fact, "close": True}], text).startswith("This is what the guide says")
    assert ui._facts_message([{**fact, "close": False}], text).startswith("I found no direct answer")


def test_page_shows_country_facts_at_once_with_questions_below(page):
    app, sent = page
    app.chat_input[0].set_value("Rent in Hungary?").run()
    assert not app.exception
    shown = _shown(app)
    assert FACTS[HUNGARY]["text"][1] in shown and "Not what you meant?" in shown
    assert not any(path == "/ask/stream" for path, _ in sent)
    app.button(key="guide_match_25").click().run()
    assert [m["role"] for m in app.session_state["messages"]] == ["user", "assistant"] * 2
    assert app.session_state["messages"][2]["content"] == QUESTIONS[24]["title"][1]


def test_a_general_question_does_not_inherit_the_country_before_it(monkeypatch):
    seen = []
    monkeypatch.setattr(api, "_stored_fact_answer", lambda question, history: seen.append(history))
    monkeypatch.setattr(api.rag_app.embedding_service, "generate_embedding", _embed)
    context = ["Can I work while studying in Poland?"]
    client = TestClient(api.app)
    general = QUESTIONS[10]["phrasings"][7]
    by_country = QUESTIONS[12]["phrasings"][7]
    assert "Egyptian bank" in general and not any(part["country"] for part in QUESTIONS[10]["parts"])
    for question in (general, by_country):
        client.post("/guide-questions/match", json={
            "question": question, "language": "en", "conversation_context": context})
    assert seen == [[], context]


def test_page_shows_the_question_while_the_guide_is_searched(page, monkeypatch):
    app, _ = page
    source = UI_PATH.read_text(encoding="utf-8")
    assert source.index('["searching_guide"]') < source.index("countries = _match_guide_questions(")
    app.chat_input[0].set_value("Rent in Hungary?").run()
    assert _shown(app).count("Rent in Hungary?") == 1


def test_page_sends_the_country_of_the_conversation_with_the_choice(page):
    app, _ = page
    app.chat_input[0].set_value("And a room there?").run()
    app.button(key="guide_match_29").click().run()
    assert not app.exception
    assert "**Hungary:**" in _shown(app) and "**Germany:**" not in _shown(app)


@pytest.mark.parametrize("question, language, countries, expected", [
    ("How much is a PhD in Germany per year?", "en", ["ألمانيا"], "no information about PhD programmes"),
    ("كم راتب المهندس حديث التخرج في تركيا؟", "ar", ["تركيا"], "لا يذكر الدليل معلومات عن مرتبات الخريجين"),
    ("الجو في بولندا في الشتا عامل إيه؟", "ar", ["بولندا"], "لا يذكر الدليل معلومات عن الطقس"),
    ("مصاريف الدراسة في فرنسا كام؟", "ar", [], "سبع دول فقط"),
    ("عايز أدرس بفرنسا", "ar", [], "سبع دول فقط"),
    ("How do I study in Canada?", "en", [], "only seven countries"),
    # The guide does answer these.
    ("Is Poland cheaper than France?", "en", ["بولندا"], None),
    ("What salary does the Blue Card need?", "en", ["ألمانيا"], None),
    ("محتاج شهادة راتب من والده لتأشيرة جورجيا؟", "ar", ["جورجيا"], None),
    ("كم تكلفة السكن في المجر؟", "ar", ["المجر"], None),
])
def test_topics_the_guide_lacks_are_named(question, language, countries, expected):
    answer = gq.not_covered(question, language, countries)
    assert expected in answer if expected else answer is None


def test_no_question_the_guide_answers_is_turned_away():
    for item in QUESTIONS:
        for text in [*item["phrasings"], *item["title"]]:
            assert gq.not_covered(text, "ar", []) is None, text


def test_the_topics_listed_as_missing_are_not_in_the_guide():
    guide = pymupdf.open(ROOT / "knowledge" / "documents" / "guide.pdf")
    texts = [page.get_text() for page in guide] + [text for fact in FACTS for text in fact["text"]]
    texts = [gq.normalize_query_text(text).lower() for text in texts]
    for label, pattern in gq._NOT_COVERED:
        if label[1] != "graduate salaries":
            assert not any(re.search(pattern, text) for text in texts), label


def test_api_says_a_topic_is_missing_instead_of_showing_other_facts(monkeypatch):
    monkeypatch.setattr(api.rag_app.embedding_service, "generate_embedding",
                        lambda text: FACT_VECTORS[HUNGARY][0])
    result = TestClient(api.app).post("/guide-questions/match", json={
        "question": "What is the weather in Hungary?", "language": "en"}).json()
    assert result["answer"].startswith("The guide has no information about the weather")
    assert result["facts"] == []
