"""The residence-permit fact that answers the question is shown first.

Only the order may change: every fact, figure and page stays. Runs offline on
the stored guide text; the model always fails here, so it is never needed.
"""

import re

import pytest

from src.generation import guide_facts
from src.generation.general_facts import find_topic
from test_guide_facts import chunks, fast_normalization, generator  # noqa: F401


def _ask(generator, question):  # noqa: F811
    return generator.generate(question, source="guide.pdf")["answer"]


def _facts(answer):
    return [line for line in answer.splitlines() if line.startswith("- ")]


@pytest.fixture
def former_order(monkeypatch):
    """The answer as it was before this repair."""
    def ask(generator, question):  # noqa: F811
        with monkeypatch.context() as patch:
            patch.setattr(guide_facts, "_residence_facts_in_order", lambda query, chosen: chosen)
            return _ask(generator, question)
    return ask


# question; what the first fact must contain; how many facts there are
CASES = [
    # The four cases confirmed live.
    ("كم مدة إقامة الطالب في المجر؟", ["مدته من سنة إلى 3 سنوات", "(ص. 31)"], 3),
    ("إقامة ابني في إيطاليا بتتجدد إزاي؟", ["التجديد قبل الانتهاء بـ60 يومًا", "(ص. 27)"], 2),
    ("كم رسوم اقامة الطالب في تركيا؟", ["رسوم البطاقة 964 ليرة", "(ص. 34)"], 3),
    ("اقامة الطالب في جورجيا بكام؟", ["الرسوم: 300 لاري", "(ص. 36)"], 3),
    # The same four in other words and languages.
    ("How long is the student residence permit in Hungary valid?", ["It lasts one to 3 years", "(p. 31)"], 3),
    ("إقامة بنتي في المجر مدتها قد إيه؟", ["مدته من سنة إلى 3 سنوات"], 3),
    ("How do I renew the residence permit in Italy?", ["Renew 60 days before it expires", "(p. 27)"], 2),
    ("كيف يُجدد تصريح إقامة الطالب في إيطاليا؟", ["التجديد قبل الانتهاء بـ60 يومًا"], 2),
    ("How much does the residence permit cost in Turkey?", ["964 Turkish lira", "(p. 34)"], 3),
    ("تصريح الإقامة في تركيا بكام؟", ["964 ليرة"], 3),
    ("What is the residence permit fee in Georgia?", ["300 GEL", "(p. 36)"], 3),
    ("ما رسوم تصريح الإقامة في جورجيا؟", ["300 لاري"], 3),
]


@pytest.mark.parametrize("question, first, count", CASES)
def test_the_fact_asked_for_comes_first(generator, former_order, question, first, count):  # noqa: F811
    answer, before = _ask(generator, question), former_order(generator, question)
    facts, facts_before = _facts(answer), _facts(before)
    assert all(text in facts[0] for text in first)
    assert len(facts) == count
    # The same facts, word for word, with the same introduction.
    assert sorted(facts) == sorted(facts_before)
    assert answer.split("- ")[0] == before.split("- ")[0]
    # The others keep their order.
    assert facts[1:] == [fact for fact in facts_before if fact != facts[0]]


# These had the right fact first, and a broader rule once moved it down.
@pytest.mark.parametrize("question, first", [
    ("ما المدة المسموحة للتقديم على الإقامة في جورجيا؟", "بـ40 يومًا"),
    ("ما المدة المتاحة لطلب تصريح الإقامة بعد الوصول في جورجيا؟", "بـ40 يومًا"),
    ("مدة التقديم على الإقامة في جورجيا قد إيه؟", "بـ40 يومًا"),
    ("How much is the monthly income required for the residence permit in Georgia?", "proof of income"),
    ("How much is the balance I need for a Georgian residence permit?", "monthly balance"),
])
def test_a_deadline_or_an_income_question_keeps_its_right_first_fact(generator, former_order, question, first):  # noqa: F811
    answer = _ask(generator, question)
    assert first in _facts(answer)[0]
    assert answer == former_order(generator, question)


@pytest.mark.parametrize("question", [
    # time allowed to apply, waiting and deciding
    "آخر مدة أقدم فيها على إقامة جورجيا إمتى؟",
    "مدة طلب الإقامة في جورجيا كام يوم؟",
    "كم مدة الموافقة على إقامة الطالب في تركيا؟",
    "كم مدة الرد على طلب الإقامة في المجر؟",
    "ما مدة انتظار بطاقة الإقامة في بولندا؟",
    "مدة قرار الإقامة في تركيا كام يوم؟",
    "What is the duration of the residence permit procedure in Hungary?",
    "How long do I have to apply for the residence permit in Georgia?",
    # income, bank balance and fines are not the fee
    "الدخل المطلوب لإقامة جورجيا بكام؟",
    "الرصيد المطلوب للإقامة في جورجيا بكام؟",
    "كم الدخل المطلوب لإقامة الطالب في جورجيا؟",
    "كم تكلفة إثبات الدخل لإقامة جورجيا؟",
    "How much income do I need for a residence permit in Georgia?",
    "غرامة تأخير الإقامة في تركيا بكام؟",
    "How much is the fine for a late residence permit in Turkey?",
    # several parts, joined in any way
    "ما مدة إقامة الطالب في جورجيا ورسومها؟",
    "ما مدة الإقامة في تركيا ومن أين أستخرجها؟",
    "الإقامة في تركيا بكام وبتطلع منين؟",
    "إقامة جورجيا بكام وأقدم عليها فين؟",
    "ما رسوم الإقامة في تركيا، ومتى أسجل العنوان؟",
    "كم رسوم الإقامة في جورجيا؟ وأقدم فين؟",
    "رسوم الإقامة ومدتها في تركيا؟",
    "إقامة تركيا بكام مع شرح الخطوات؟",
    "الإقامة في جورجيا بكام غير كده محتاج إيه؟",
    "What is the residence permit fee in Georgia, and where do I apply?",
    "What is the fee and where do I apply for residence in Turkey?",
    "How much is the residence permit in Turkey & how do I apply?",
    # renewal together with its fee, or where no stored fact says how
    "كم رسوم تجديد الإقامة في جورجيا؟",
    "تجديد الإقامة في تركيا بكام؟",
    "How much does it cost to renew the residence permit in Georgia?",
    "إقامة ابني في جورجيا بتتجدد إزاي؟",
    "How do I renew a residence permit in Georgia?",
])
def test_anything_beyond_one_plain_question_keeps_the_order(generator, former_order, question):  # noqa: F811
    assert _ask(generator, question) == former_order(generator, question)


# A second line that asks for something else.
@pytest.mark.parametrize("question", [
    "الإقامة في تركيا بكام؟\nوأقدم فين؟",
    "الإقامة في تركيا بكام\nوأقدم فين؟",
    "كم رسوم الإقامة في جورجيا؟\n\nومن أين أستخرجها؟",
    "كم مدة إقامة الطالب في المجر؟\nوما رسومها؟",
    "كم مدة إقامة الطالب في المجر\nورسومها",
    "إقامة ابني في إيطاليا بتتجدد إزاي؟\nوالورق المطلوب إيه؟",
    "إقامة الطالب في تركيا بكام؟\r\nمدتها قد إيه؟",
    "How much does the residence permit cost in Turkey?\nWhere do I apply?",
    "How much does the residence permit cost in Turkey\nand where do I apply?",
    "How long is the student residence permit in Hungary valid?\nWhat is the fee?",
    "How do I renew the residence permit in Italy?\nWhich documents do I need?",
    "What is the residence permit fee in Georgia?\n- how long does it take",
])
def test_a_second_line_with_another_question_keeps_the_order(generator, former_order, question):  # noqa: F811
    assert guide_facts._residence_question(question) is None
    assert _ask(generator, question) == former_order(generator, question)


# A second line that only finishes the question, or that the app itself added.
@pytest.mark.parametrize("question, first", [
    ("كم رسوم إقامة الطالب\nفي تركيا؟", "رسوم البطاقة 964 ليرة"),
    ("كم مدة إقامة الطالب\n\nفي المجر؟\n", "مدته من سنة إلى 3 سنوات"),
    ("إقامة ابني في إيطاليا\nبتتجدد إزاي؟", "التجديد قبل الانتهاء بـ60 يومًا"),
    ("اقامة الطالب في جورجيا\r\nبكام؟", "الرسوم: 300 لاري"),
    ("How much does the residence permit cost\nin Turkey?", "964 Turkish lira"),
    ("How long is the student residence permit\nin Hungary valid?", "It lasts one to 3 years"),
    ("How do I renew the residence permit\nin Italy?", "Renew 60 days before it expires"),
    ("كم رسوم إقامة الطالب؟\nسياق الدولة المقصودة: تركيا.", "رسوم البطاقة 964 ليرة"),
    ("كم مدة إقامة الطالب في المجر؟\nالمرحلة الدراسية: ماجستير.", "مدته من سنة إلى 3 سنوات"),
    ("What is the residence permit fee?\nStudy country context: Georgia.\nStudy level context: Master's.", "300 GEL"),
])
def test_a_second_line_that_belongs_to_the_question_is_understood(generator, former_order, question, first):  # noqa: F811
    answer = _ask(generator, question)
    assert first in _facts(answer)[0]
    assert sorted(_facts(answer)) == sorted(_facts(former_order(generator, question)))


@pytest.mark.parametrize("question", [
    "بكام؟", "How much is it?", "المدة قد إيه؟", "كم رسوم الدراسة في إقامة الطالب في تركيا؟", "هي مدتها قد إيه؟",
])
def test_a_price_or_duration_word_alone_is_not_enough(question):
    assert guide_facts._residence_question(question) is None


@pytest.mark.parametrize("question, topic", [
    ("ما المطلوب لاستخراج الإقامة في تركيا بعد الوصول؟", "residence"),
    ("What must I do about residence after I arrive in Georgia?", "residence"),
    # how long it takes, not how long it lasts
    ("كم مدة استخراج تصريح الإقامة في تركيا؟", "residence"),
    ("How long does the residence permit take in Hungary?", "residence"),
    # two things at once
    ("ما مدة أول تصريح إقامة مؤقتة للطالب في بولندا وما رسومه؟", "residence"),
    ("How much is the residence card in Turkey and how long does the decision take?", "residence"),
    ("كم رسوم تجديد إقامة الطالب في جورجيا؟", "residence"),
    # yes or no
    ("لو سقطت في كل المواد أول سنة في إيطاليا، الإقامة هتتجدد؟", "residence"),
    # nothing of the kind is stored
    ("إقامة الطالب في المجر بتتجدد إزاي؟", "residence"),
    ("كم مدة إقامة الطالب في إيطاليا؟", "residence"),
    ("كم مدة إقامة الطالب في ألمانيا؟", "residence"),
    ("إقامة ابني في ألمانيا بتتجدد إزاي؟", "residence"),
    ("كم رسوم إقامة الطالب في ألمانيا؟", "residence"),
    # other topics that also have fees, durations or deadlines
    ("كم رسوم تأشيرة المجر؟", "visa"),
    ("How much is tuition in Turkey?", "tuition"),
    ("السكن في جورجيا بكام؟", "housing"),
    ("How long is the health insurance in Hungary valid?", "insurance"),
])
def test_every_other_question_is_unchanged(generator, former_order, question, topic):  # noqa: F811
    assert topic in guide_facts.detect_topics(question)
    assert _ask(generator, question) == former_order(generator, question)


@pytest.mark.parametrize("question, country", [
    ("هل تسمح إقامة الطالب في تركيا باستقدام والديه؟", "تركيا"),
    ("Can I live with my son in Spain while he studies there?", "إسبانيا"),
    ("عايز إقامة مع ابني في إيطاليا", "إيطاليا"),
    ("ينفع آخد إقامة مع بنتي في جورجيا؟", "جورجيا"),
])
def test_questions_about_parents_are_unchanged(generator, former_order, question, country):  # noqa: F811
    assert find_topic(question, [country]) == "parents"
    answer = _ask(generator, question)
    assert re.search(r"\((?:p|ص)\. 18\)", answer) and answer == former_order(generator, question)


def test_only_the_order_is_ever_changed():
    chosen = [
        {"text": (rule[3], rule[4])} for country in guide_facts.RULES for rule in guide_facts.RULES[country]
        if "residence" in rule[0].split()
    ]
    for question, asked in (("كم مدة الإقامة؟", "duration"), ("الإقامة بتتجدد إزاي؟", "renewal"), ("الإقامة بكام؟", "fee")):
        ordered = guide_facts._residence_facts_in_order(question, chosen)
        gives = guide_facts._RESIDENCE_ASKS[asked][2]
        front = [rule for rule in chosen if gives.search(rule["text"][0])]
        # Stable: both groups keep the order they had.
        assert front and ordered != chosen
        assert ordered == front + [rule for rule in chosen if rule not in front]
