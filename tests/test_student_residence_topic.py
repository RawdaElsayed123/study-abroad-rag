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
    # Only its renewal question has verified general rules of its own.
    expected = "germany_renewal" if "بتتجدد" in question else None
    assert find_topic(question.format("ألمانيا"), ["ألمانيا"]) == expected


RENEWAL_GERMANY = [
    # as asked in the live check, and in plain formal Arabic and English
    "إقامة ابني في ألمانيا بتتجدد إزاي؟",
    "كيف أجدد إقامة الطالب في ألمانيا؟",
    "كيف يتجدد تصريح الإقامة في ألمانيا؟",
    "How do I renew the residence permit in Germany?",
    # when to renew
    "متى أجدد إقامة الطالب في ألمانيا؟",
    "الإقامة في ألمانيا بتتجدد إمتى؟",
    "When do I renew the residence permit in Germany?",
]


@pytest.mark.parametrize("question", RENEWAL_GERMANY)
def test_renewing_the_permit_in_germany(generator, question):  # noqa: F811
    assert find_topic(question, ["ألمانيا"]) == "germany_renewal"
    answer = _ask(generator, question)
    facts = [line for line in answer.splitlines() if line.startswith("- ")]
    assert len(facts) == 3
    english = question.isascii()
    if re.search(r"متى|إمتى|When", question):
        when, conditions, delay = facts
    else:
        conditions, when, delay = facts
    page = "(p. {})" if english else "(ص. {})"
    # Conditions: said to be general, not German.
    for text in (
        ["same in all countries and not specific to Germany", "enrolment certificate", "proof of funds for the coming year", "valid health insurance"]
        if english else ["عامة لكل الدول وليست خاصة بألمانيا", "شهادة قيد حديثة", "إثبات مالي للسنة القادمة", "تأمين صحي ساري"]
    ):
        assert text in conditions
    assert page.format(16) in conditions and page.format(16) in when
    assert ("general rule: at least 40 to 60 days before" if english else "قاعدة عامة أيضًا: قبل انتهاء الإقامة بـ40 إلى 60 يومًا على الأقل") in when
    # The third fact holds for a late graduation only, and says so first.
    assert delay.startswith("- Only if graduation is delayed:" if english else "- في حالة التأخر في التخرج فقط:")
    assert page.format(19) in delay
    assert ("all countries" if english else "لكل الدول") in answer.splitlines()[0]


@pytest.mark.parametrize("question", RENEWAL_GERMANY)
def test_no_renewal_fee_or_place_is_given_for_germany(generator, question):  # noqa: F811
    answer = _ask(generator, question)
    assert not re.search(r"يورو|رسوم|EUR|\bfee|مكتب|office|Ausländer|البلدية|municipal|TLS", answer)


@pytest.mark.parametrize("question", [
    # arrival, registration and the first permit
    "What do I have to do about my residence permit after I arrive in Germany?",
    "أعمل إيه عشان الإقامة بعد ما أوصل ألمانيا؟",
    "كيف أستخرج تصريح الإقامة بعد الوصول إلى ألمانيا؟",
    "How do I register my address for the residence permit in Germany?",
    "إقامة ابني في ألمانيا بتطلع إزاي أول مرة؟",
    # other things about the permit
    "كم مدة إقامة الطالب في ألمانيا؟",
    "كم رسوم إقامة الطالب في ألمانيا؟",
    "كم رسوم تجديد الإقامة في ألمانيا؟",
    # renewing something else
    "كيف أجدد جواز السفر في ألمانيا؟",
    "How do I renew the health insurance in Germany?",
])
def test_other_questions_about_germany_do_not_get_the_renewal_rules(question):
    assert find_topic(question, ["ألمانيا"]) != "germany_renewal"


@pytest.mark.parametrize("country", COUNTRIES)
@pytest.mark.parametrize("question", [
    "إقامة ابني في {} بتتجدد إزاي؟", "كيف أجدد إقامة الطالب في {}؟", "متى أجدد إقامة الطالب في {}؟",
])
def test_renewal_in_other_countries_is_unchanged(generator, question, country):  # noqa: F811
    question = question.format(country)
    assert find_topic(question, [country]) is None
    answer = _ask(generator, question)
    assert "ألمانيا" not in answer and "(ص. 16)" not in answer and "(ص. 19)" not in answer


def test_renewal_in_two_countries_is_not_answered_for_germany():
    assert find_topic("كيف أجدد إقامة الطالب في ألمانيا وإيطاليا؟", ["ألمانيا", "إيطاليا"]) is None


@pytest.mark.parametrize("question", [
    "لو ابني اتأخر في التخرج في ألمانيا، الإقامة بتتجدد؟",
    "If graduation is delayed, is the residence permit renewed in Germany?",
])
def test_wordings_outside_the_narrow_rule_are_not_covered_yet(question):
    """Known limit: these also contain words the approved rule does not include."""
    assert find_topic(question, ["ألمانيا"]) is None


# "When" asks for the date, so its fact comes first; the three facts stay the same.
WHEN_TO_RENEW = [
    "متى أجدد إقامة الطالب في {}؟",
    "إمتى أجدد إقامة ابني في {}؟",
    "الإقامة في {} بتتجدد إمتى؟",
    "متى تتجدد إقامة الطالب في {}؟",
    "إقامة بنتي في {} بتتجدد إمتى؟",
    "متى يجدد الطالب الإقامة في {}؟",
]


@pytest.mark.parametrize("question", WHEN_TO_RENEW)
def test_when_to_renew_in_germany_gives_the_date_first(generator, question):  # noqa: F811
    lead, _, *facts = _ask(generator, question.format("ألمانيا")).splitlines()
    assert "لكل الدول" in lead
    assert facts == [RENEWAL_LINES[fact] for fact in ("when", "conditions", "delay")]


def test_when_to_renew_in_germany_gives_the_date_first_in_english(generator):  # noqa: F811
    _, _, *facts = _ask(generator, "When do I renew the residence permit in Germany?").splitlines()
    assert [fact.split(",")[0].split(":")[0] for fact in facts] == [
        "- When to apply", "- Conditions", "- Only if graduation is delayed"]


@pytest.mark.parametrize("question", [
    "إقامة ابني في ألمانيا بتتجدد إزاي؟",
    "كيف أجدد إقامة الطالب في ألمانيا؟",
    "كيف يتجدد تصريح الإقامة في ألمانيا؟",
    "إمتى أجدد إقامة ألمانيا إزاي؟",
    "How do I renew the residence permit in Germany?",
])
def test_how_to_renew_in_germany_gives_the_conditions_first(generator, question):  # noqa: F811
    assert find_topic(question, ["ألمانيا"]) == "germany_renewal"
    _, _, *facts = _ask(generator, question).splitlines()
    assert len(facts) == 3
    if question.isascii():
        assert facts[0].startswith("- Conditions,") and facts[1].startswith("- When to apply,")
    else:
        assert facts == [RENEWAL_LINES[fact] for fact in ("conditions", "when", "delay")]


@pytest.mark.parametrize("question", [
    # "when" about something else, or together with another question
    "متى تنتهي إقامة ابنتي في ألمانيا؟",
    "متى أستلم إقامة ألمانيا؟",
    "إمتى أطلع أول إقامة في ألمانيا؟",
    "متى أجدد جواز السفر في ألمانيا؟",
    "متى أجدد التأمين في ألمانيا؟",
    "متى أجدد إقامة الطالب في ألمانيا وبكام؟",
    "أجدد الإقامة في ألمانيا إزاي وإمتى؟",
    "متى أجدد الإقامة لو اتأخر في التخرج في ألمانيا؟",
    "How and when do I renew the residence permit in Germany?",
])
def test_other_questions_with_when_do_not_get_the_renewal_rules(question):
    assert find_topic(question, ["ألمانيا"]) != "germany_renewal"


@pytest.mark.parametrize("country", COUNTRIES)
@pytest.mark.parametrize("question", WHEN_TO_RENEW)
def test_when_to_renew_in_other_countries_is_unchanged(generator, question, country):  # noqa: F811
    question = question.format(country)
    assert find_topic(question, [country]) is None
    answer = _ask(generator, question)
    assert "ألمانيا" not in answer and "(ص. 16)" not in answer and "(ص. 19)" not in answer


# Whole questions with the fact each asks for, which comes first in the answer.
WHOLE_RENEWAL = [
    ("ما شروط تجديد الإقامة في {}؟", "conditions"),
    ("إيه الورق المطلوب لتجديد إقامة {}؟", "conditions"),
    ("قبل كام يوم أجدد إقامة {}؟", "when"),
    ("لو ابني اتأخر في التخرج في {}، الإقامة بتتجدد إزاي؟", "delay"),
    # small differences
    ("ما هي شروط تجديد الإقامة في {}؟", "conditions"),
    ("إيه شروط تجديد إقامة الطالب في {}؟", "conditions"),
    ("إيه الورق المطلوب لتجديد إقامة ابني في {}؟", "conditions"),
    ("قبل كام يوم نجدد إقامة بنتي في {}؟", "when"),
    ("لو بنتي اتأخرت في التخرج في {}، الإقامة بتتجدد إزاي؟", "delay"),
    ("لو ابني اتأخر في التخرج في {} الإقامة بتتجدد إزاي", "delay"),
    # a line added by the UI
    ("ما شروط تجديد الإقامة في {}؟\nالمرحلة الدراسية: بكالوريوس", "conditions"),
]
RENEWAL_LINES = {
    "conditions": "- الشروط عامة لكل الدول وليست خاصة بألمانيا: شهادة قيد حديثة، وإثبات مالي للسنة القادمة، وتأمين صحي ساري. (ص. 16)",
    "when": "- موعد التقديم، وهو قاعدة عامة أيضًا: قبل انتهاء الإقامة بـ40 إلى 60 يومًا على الأقل. (ص. 16)",
    "delay": "- في حالة التأخر في التخرج فقط: تجدد ألمانيا، مثل بولندا والمجر، بناءً على شهادة القيد وتقدم الطالب. (ص. 19)",
}


@pytest.mark.parametrize("question, first", WHOLE_RENEWAL)
def test_whole_renewal_questions_about_germany(generator, question, first):  # noqa: F811
    question = question.format("ألمانيا")
    assert find_topic(question, ["ألمانيا"]) == "germany_renewal"
    lead, _, *facts = _ask(generator, question).splitlines()
    assert "لكل الدول" in lead
    # Exactly the three stored facts: no fee, place or limit in years is added.
    order = [first] + [fact for fact in RENEWAL_LINES if fact != first]
    assert facts == [RENEWAL_LINES[fact] for fact in order]


@pytest.mark.parametrize("question", [
    # the first permit and arrival
    "ما شروط الإقامة في ألمانيا؟",
    "ما شروط الحصول على الإقامة في ألمانيا؟",
    "إيه الورق المطلوب لإقامة ألمانيا؟",
    "إيه الورق المطلوب لأول إقامة في ألمانيا؟",
    "إيه الورق المطلوب بعد الوصول لألمانيا؟",
    "إيه الورق المطلوب لتأشيرة ألمانيا؟",
    "قبل كام يوم أقدم على إقامة ألمانيا؟",
    "بعد كام يوم أطلع إقامة ألمانيا؟",
    # fee, length and place
    "تجديد إقامة ألمانيا بكام؟",
    "ما رسوم تجديد الإقامة في ألمانيا؟",
    "ما مدة تجديد الإقامة في ألمانيا؟",
    "فين أجدد إقامة ألمانيا؟",
    # a second question, on the same line or the next
    "ما شروط ورسوم تجديد الإقامة في ألمانيا؟",
    "ما شروط تجديد الإقامة في ألمانيا وفين أقدم؟",
    "ما شروط تجديد الإقامة في ألمانيا؟ وبكام؟",
    "ما شروط تجديد الإقامة في ألمانيا؟\nوالرسوم كام؟",
    # one more word
    "ما شروط تجديد إقامة العمل في ألمانيا؟",
    "ما شروط تجديد الإقامة في ألمانيا بعد التخرج؟",
    "ما شروط تجديد الإقامة في ألمانيا وفرنسا؟",
    "لو ابني اتأخر 3 سنين في التخرج في ألمانيا، الإقامة بتتجدد إزاي؟",
    # another thing renewed, another delay, or a yes/no question
    "إيه الورق المطلوب لتجديد جواز السفر في ألمانيا؟",
    "ما شروط تجديد التأمين في ألمانيا؟",
    "لو ابني اتأخر في الوصول لألمانيا، الإقامة بتتجدد إزاي؟",
    "لو ابني رسب في ألمانيا، الإقامة بتتجدد إزاي؟",
    "لو ابني اتأخر في التخرج في ألمانيا، الإقامة بتتلغي؟",
    "هل الإقامة بتتجدد لو ابني اتأخر في التخرج في ألمانيا؟",
])
def test_anything_beyond_a_whole_renewal_question_is_not_covered(question):
    assert find_topic(question, ["ألمانيا"]) != "germany_renewal"


@pytest.mark.parametrize("question, _", WHOLE_RENEWAL)
def test_whole_renewal_questions_about_two_countries_are_not_covered(question, _):
    assert find_topic(question.format("ألمانيا وإيطاليا"), ["ألمانيا", "إيطاليا"]) is None


@pytest.mark.parametrize("country", COUNTRIES)
@pytest.mark.parametrize("question, _", WHOLE_RENEWAL)
def test_whole_renewal_questions_in_other_countries_are_unchanged(generator, question, _, country, monkeypatch):  # noqa: F811
    question = question.format(country)
    assert find_topic(question, [country]) is None
    answer = _ask(generator, question)
    monkeypatch.setattr(general_facts, "_GERMANY_RENEWAL", {})
    assert _ask(generator, question) == answer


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
