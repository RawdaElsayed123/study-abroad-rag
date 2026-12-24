"""Repair B: a question about the student's own residence permit is not a
question about parents living with their child."""

import json
import re
from pathlib import Path

import pytest

from src.generation import general_facts
from src.generation.general_facts import find_topic
from src.query_normalization import normalize_query_text
from test_general_facts import _ask, fast_normalization, generator  # noqa: F401


HERE = Path(__file__).parent
COUNTRIES = ["إيطاليا", "إسبانيا", "المجر", "بولندا", "تركيا", "جورجيا"]
PARENTS = "لا يمكن لولي الأمر الإقامة الطويلة"

OWN_PERMIT = [
    # formal Arabic
    "كم مدة إقامة الطالب في {}؟",
    "كم مرة يمكن تجديد إقامة الطالب في {}؟",
    "كم رسوم إقامة الطالب في {}؟",
    "متى تنتهي إقامة ابنتي في {}؟",
    "أين يُستخرج تصريح إقامة الطالب في {}؟",
    # Egyptian Arabic
    "إقامة ابني في {} بتتجدد إزاي؟",
    "إقامة الطالب في {} بكام؟",
    "إقامة بنتي في {} مدتها قد إيه؟",
    "نطلع إقامة الطالب في {} منين؟",
    "آخد إقامة الطالب في {} إزاي؟",
]
WITH_PARENTS = [
    "ينفع أعيش مع ابني في {}؟",
    "عايز إقامة مع ابني في {}",
    "ينفع آخد إقامة مع بنتي في {}؟",
    "أقدر أقعد مع ابني في {}؟",
    "هل إقامة الطالب تعطي ولي الأمر حق الإقامة في {}؟",
    "هل تسمح إقامة الطالب في {} باستقدام والديه؟",
    "إقامة لولي الأمر في {} وابنه بيدرس؟",
]

# "امه" (his mother) is also the end of "اقامه" (residence).
GETS_A_PERMIT = [
    # formal Arabic
    "هل تجيب الجامعة عن أسئلة إقامة الطلاب في {}؟",
    "هل تجيب السفارة عن طلب إقامة الطالب في {}؟",
    # Egyptian Arabic
    "ابني ياخد إقامة في {} منين؟",
    "بنتي تاخد إقامة في {} إزاي؟",
    "الطالب ياخد إقامة في {} بعد قد إيه؟",
    "ابني ياخد تصريح إقامة في {} بكام؟",
]
BRINGS_A_PARENT = [
    # formal Arabic
    "هل يمكن استقدام أمه إلى {}؟",
    "هل يحق للطالب استقدام والدته إلى {}؟",
    "هل تسمح {} باستقدام الأمهات؟",
    # Egyptian Arabic
    "ينفع ابني ياخد أمه معاه {}؟",
    "ينفع الطالب يجيب أمه {}؟",
    "بنتي تجيب أمها تعيش معاها في {}؟",
    "ينفع ياخد أبوه وأمه معاه {}؟",
    "ينفع ياخد مامته معاه {}؟",
]
# "والد" (father) is also the beginning of "والدراسه" (and the study).
AND_THE_STUDY = [
    # formal Arabic
    "كيف تجيب السفارة عن التأشيرة والدخول إلى {}؟",
    # Egyptian Arabic
    "ابني ياخد كورس لغة والدراسة في {} تبدأ إمتى؟",
    "ابني ياخد القبول والدفع في {} يكون إمتى؟",
    "بنتي تاخد منحة والدعم في {} قد إيه؟",
]
FATHER_WITH_ENDINGS = [
    # formal Arabic
    "هل يحق للطالب استقدام والده إلى {}؟",
    "هل يمكن استقدام والديه إلى {}؟",
    "هل يمكن للطالبة استقدام والديها إلى {}؟",
    "هل يمكن للطلاب استقدام والديهم إلى {}؟",
    "هل تسمح {} باستقدام الوالدين؟",
    "هل تسمح {} باستقدام الوالد؟",
    "هل يمكن لم شمل الوالدة في {}؟",
    # Egyptian Arabic
    "ينفع ابني ياخد والده معاه {}؟",
    "ينفع بنتي تاخد والدتها معاها {}؟",
    "ينفع ياخد أخوه ووالده معاه {}؟",
]


@pytest.mark.parametrize("country", COUNTRIES)
@pytest.mark.parametrize("question", OWN_PERMIT)
def test_the_students_own_permit_is_not_about_parents(question, country):
    assert find_topic(question.format(country), [country]) is None


@pytest.mark.parametrize("country", COUNTRIES)
@pytest.mark.parametrize("question", WITH_PARENTS)
def test_parents_who_want_to_stay_are_still_recognised(question, country):
    assert find_topic(question.format(country), [country]) == "parents"


@pytest.mark.parametrize("country", COUNTRIES)
@pytest.mark.parametrize("question", GETS_A_PERMIT)
def test_the_word_for_residence_is_not_read_as_mother(question, country):
    assert find_topic(question.format(country), [country]) is None


@pytest.mark.parametrize("country", COUNTRIES)
@pytest.mark.parametrize("question", AND_THE_STUDY)
def test_and_the_study_is_not_read_as_father(question, country):
    assert find_topic(question.format(country), [country]) is None


@pytest.mark.parametrize("country", COUNTRIES)
@pytest.mark.parametrize("question", BRINGS_A_PARENT + FATHER_WITH_ENDINGS)
def test_bringing_a_parent_is_still_recognised(question, country):
    assert find_topic(question.format(country), [country]) == "parents"


@pytest.mark.parametrize("question", [
    *OWN_PERMIT, *WITH_PARENTS, *GETS_A_PERMIT, *BRINGS_A_PARENT, *AND_THE_STUDY, *FATHER_WITH_ENDINGS,
])
def test_germany_keeps_its_own_route(question):
    assert find_topic(question.format("ألمانيا"), ["ألمانيا"]) is None


@pytest.mark.parametrize("question, country", [
    ("هل تسمح إقامة الطالب في تركيا باستقدام والديه؟", "تركيا"),  # TR12
    ("Can I live with my son in Spain while he studies there?", "إسبانيا"),  # ES12
])
def test_the_two_accepted_parent_answers_stay(generator, question, country):  # noqa: F811
    assert find_topic(question, [country]) == "parents"
    answer = _ask(generator, question)
    assert re.match(r"(?:No\.|لا،)", answer) and re.search(r"\((?:p|ص)\. 18\)", answer)


def test_renewing_the_permit_in_spain(generator):  # noqa: F811
    answer = _ask(generator, "كم مرة يمكن تجديد إقامة الطالب في إسبانيا؟")
    assert "تمديدين" in answer and "(ص. 29)" in answer
    assert PARENTS not in answer and "(ص. 18)" not in answer


@pytest.mark.parametrize("country, page, fact", [
    ("إيطاليا", 27, "مكتب البريد"), ("إسبانيا", 29, "TIE"), ("المجر", 31, "تأشيرة D"),
    ("بولندا", 33, "تصريح"), ("تركيا", 34, "ليرة"), ("جورجيا", 36, "لاري"),
])
@pytest.mark.parametrize("question", [
    "كم مدة إقامة الطالب في {}؟", "إقامة ابني في {} بتتجدد إزاي؟", "ابني ياخد إقامة في {} منين؟",
])
def test_the_answer_comes_from_the_countrys_residence_facts(generator, question, country, page, fact):  # noqa: F811
    answer = _ask(generator, question.format(country))
    assert fact in answer and f"(ص. {page})" in answer
    assert PARENTS not in answer and "(ص. 18)" not in answer


def test_only_one_known_question_changes_its_topic(monkeypatch):
    """Compare with the former patterns, which accepted "اقامه" without "مع" and
    found "امه" and "والد" inside other words."""
    known = []
    for folder in ("acceptance", "acceptance_v2"):
        path = HERE / folder / "dataset.json"
        if not path.exists():
            pytest.skip("the acceptance questions are not part of this copy")
        known += [case["question"] for case in json.loads(path.read_text(encoding="utf-8"))["cases"]]
    from src.query_normalization import COUNTRY_ALIASES, contains_country_alias

    def countries(question):
        text = normalize_query_text(question)
        return [
            country for country, aliases in COUNTRY_ALIASES.items()
            if any(contains_country_alias(text, normalize_query_text(alias)) for alias in aliases)
        ]

    now = {question: find_topic(question, countries(question)) for question in known}
    former = re.compile(
        r"\b(?:اخد اقامه|اقامه)\b.{0,40}\b(?:مع )?" + general_facts._AR_CHILD
        + r"|(?:استقدام|لم شمل|يجيب|تجيب|ياخد|تاخد).{0,25}(?:امه|والد)"
    )
    current = general_facts._lives_with_student
    monkeypatch.setattr(
        general_facts, "_lives_with_student", lambda text: current(text) or bool(former.search(text))
    )
    before = {question: find_topic(question, countries(question)) for question in known}
    assert len(known) == 207
    assert [question for question in known if now[question] != before[question]] == [
        "كم مرة يمكن تجديد إقامة الطالب في إسبانيا؟"
    ]
