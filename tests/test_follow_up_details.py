"""Repair R1: a follow-up that only changes a detail keeps the earlier topic."""

import re

import pytest

from src.api import main as api
from src.generation import guide_facts
from test_country_identification import _ask, fast_normalization, generator  # noqa: F401


def _follow(generator, question, *earlier):  # noqa: F811
    resolved, clarification = api._contextualize_question(question, list(earlier), generator)
    return clarification or _ask(generator, resolved), clarification


HOUSING_ES = "السكن في مدريد في إسبانيا بكام؟"
ROOM_DE = "How much does a room in a shared flat cost in Germany?"
VISA_HU = "How do I get a student visa for Hungary?"
RESIDENCE_GE = "How do I get a residence permit after arrival in Georgia?"
FEES_PL = "What are tuition fees in Poland?"


@pytest.mark.parametrize(
    ("question", "earlier", "facts", "absent"),
    [
        # DE07, ES08, HU06, GE07
        ("And how much is it in Munich?", ROOM_DE, ["720"], ["Madrid"]),
        ("طب وفي برشلونة؟", HOUSING_ES, ["450", "650"], ["الطب"]),
        ("وماذا عن مدينة بيتش؟", "كم تكلفة السكن الجامعي في بودابست في المجر؟", ["160", "210"], []),
        ("And how much does it cost if I want it in 10 days?", RESIDENCE_GE, ["600 GEL (10 days)"], []),
        # cities, also in another country
        ("And in Krakow?", "How much is a room in Warsaw, Poland?", ["1,000–1,800 PLN"], []),
        ("طب وفي وارسو؟", HOUSING_ES, ["520", "زلوتي"], ["مدريد", "الطب", "يورو"]),
        ("What about Istanbul?", "How much is housing in Spain?", ["KYK"], ["Madrid"]),
        # universities
        ("What about Sapienza?", "What are tuition fees in Italy?", ["300 EUR"], []),
        ("And the University of Warsaw?", FEES_PL, ["University of Warsaw"], []),
        ("طب وجامعة كوزمينسكي؟", "مصاريف الجامعات في بولندا كام؟", ["كوزمينسكي", "19,400"], []),
        # prices and durations
        ("And how much is it?", VISA_HU, ["110 EUR"], []),
        ("طب بكام؟", "ازاي اعمل فيزا للمجر؟", ["110 يورو"], ["الطب"]),
        ("And how long does it take?", VISA_HU, ["weeks"], []),
        # subjects and levels, after tuition only
        ("And for medicine?", FEES_PL, ["18,800"], ["Kozminski"]),
        ("طب والهندسة؟", "مصاريف الجامعات في بولندا كام؟", ["الهندسة"], []),
    ],
)
def test_detail_follow_up_is_answered(generator, question, earlier, facts, absent):  # noqa: F811
    answer, clarification = _follow(generator, question, earlier)
    assert clarification is None
    assert "FREE MODEL TEXT" not in answer
    assert [fact for fact in facts if fact not in answer] == []
    assert [text for text in absent if text in answer] == []


@pytest.mark.parametrize(
    ("question", "earlier"),
    [
        ("What about it?", "What are the admission requirements in Germany?"),
        ("And is there a good gym in Munich?", ROOM_DE),
        ("And how much is a mobile phone there?", ROOM_DE),
        ("طب وفيه نوادي كورة في برشلونة؟", HOUSING_ES),
        ("And is Budapest safe?", "How much is housing in Hungary?"),
        ("And APS?", ROOM_DE),
        ("And how much is it?", "What are the admission requirements in Poland?"),
        ("And for medicine?", "How much is housing in Hungary?"),
    ],
)
def test_new_or_unclear_subject_is_still_asked_about(generator, question, earlier):  # noqa: F811
    _, clarification = _follow(generator, question, earlier)
    assert clarification in {
        "What would you like to know about this country?", "ما الموضوع الذي تريد الاستفسار عنه؟"
    }


def test_new_topic_replaces_the_earlier_one(generator):  # noqa: F811
    answer, clarification = _follow(generator, "And can I work there?", "How much is housing in Hungary?")
    assert clarification is None
    assert "30 hours" in answer and "Budapest" not in answer


def test_an_official_system_is_its_own_topic(generator):  # noqa: F811
    answer, clarification = _follow(generator, "What about Studienkolleg?", ROOM_DE)
    assert clarification is None
    assert "Studienkolleg" in answer and "720" not in answer


def test_two_earlier_countries_still_need_a_choice(generator):  # noqa: F811
    _, clarification = _follow(generator, "And in Munich?", "Compare housing in Germany and Spain")
    assert clarification == "Which country should I use for this follow-up?"


def test_new_question_marker_still_drops_the_context(generator):  # noqa: F811
    question = "New question: how much is it in Munich?"
    assert api._contextualize_question(question, [HOUSING_ES], generator) == (question, None)


@pytest.mark.parametrize(
    ("question", "earlier"),
    [
        ("طب لو إسبانيا؟", "تكاليف الدراسة في ألمانيا"),
        ("طب وإسبانيا؟", "تكاليف الدراسة في ألمانيا"),
        ("طب، لو في إسبانيا؟", "تكاليف الدراسة في ألمانيا"),
        ("طيب لو إسبانيا؟", "تكاليف الدراسة في ألمانيا"),
        ("So what about Spain?", "Study costs in Germany"),
    ],
)
def test_so_is_not_medicine(generator, question, earlier):  # noqa: F811
    resolved, clarification = api._contextualize_question(question, [earlier], generator)
    assert clarification is None
    assert "med" not in guide_facts._focus(resolved)
    answer = _ask(generator, resolved)
    assert "6,822" in answer
    assert not re.search(r"^- الطب:", answer)


@pytest.mark.parametrize(
    "question",
    [
        "طب في جورجيا بكام؟", "طب وهندسة في بولندا بكام؟", "عايز ادرس طب في المجر بكام؟",
        "كم تكلفة الطب في بولندا؟", "طب وصيدلة في المجر بكام؟", "How much is medicine in Georgia?",
    ],
)
def test_medicine_is_still_understood(question):
    assert "med" in guide_facts._focus(question)
    assert "tuition" in guide_facts.detect_topics(question)


def test_dentistry_is_still_understood():
    assert guide_facts._focus("طب الأسنان في بولندا بكام؟") >= {"dent"}
    assert "med" not in guide_facts._focus("طب الأسنان في بولندا بكام؟")


def test_so_with_a_full_question_keeps_its_own_subject():
    question = "طب لو عايز ادرس في إيطاليا المصاريف كام؟"
    assert "med" not in guide_facts._focus(question)
    assert "med" in guide_facts._focus("طب لو عايز ادرس طب في إيطاليا المصاريف كام؟")
