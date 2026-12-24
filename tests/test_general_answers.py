"""Repair R5: free answers to general questions must come from the guide."""

import re
from pathlib import Path

import pytest

from src.api import main as api
from src.generation import general_answers, general_facts
from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from test_country_identification import fast_normalization, generator  # noqa: F401


EN, AR = general_answers.NOT_IN_GUIDE["en"], general_answers.NOT_IN_GUIDE["ar"]
UN02 = "ايه أحسن شركة موبايل في بولندا للطلبة؟"
HONESTY = (
    "Answer only from the excerpts below", "otherwise say it is not stated",
    "Use only excerpts relevant to the question", "Cite only page numbers",
    "Preserve each figure's category, subject, country, unit, and time period", "Do not add a threshold",
)


class Model:
    """Gives the scripted answers in order and remembers every prompt."""

    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


class Embedding:
    """Places the question next to one of the guide's own questions."""

    def __init__(self, heading):
        self.heading = heading

    def generate_embeddings(self, texts):
        return [[1.0, 0.0] if not index or self.heading in text else [0.0, 1.0] for index, text in enumerate(texts)]


class Dense:
    def __init__(self, embedding_service):
        self.embedding_service = embedding_service

    def search(self, **kwargs):
        return []


@pytest.fixture(autouse=True)
def forget_embeddings():
    general_answers._EMBEDDED.clear()
    yield
    general_answers._EMBEDDED.clear()


def ask(shared, model, question, previous=(), heading=None):
    retriever = shared.retriever
    with pytest.MonkeyPatch.context() as patch:
        if heading:
            patch.setattr(retriever, "dense_retriever", Dense(Embedding(heading)))
        mine = AnswerGenerator(retriever, PromptBuilder(), model, max_context_chunks=4)
        resolved, asked = api._contextualize_question(question, list(previous), mine)
        return asked or mine.generate(resolved, source="guide.pdf")["answer"]


@pytest.fixture(scope="module")
def pdf():
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(Path(__file__).parents[1] / "knowledge" / "documents" / "guide.pdf") as document:
        return [re.sub(r"\s+", " ", page.get_text()) for page in document]


# --- Unsupported questions -------------------------------------------------

UNSUPPORTED = [
    (UN02, "أفضل شركة هي Orange ثم Play وPlus."),
    ("ما أفضل شركة هاتف محمول للطلاب في بولندا؟", "أفضل شركة هي زين أو موبايلي."),
    ("What is the best mobile phone company in Poland for students?", "- Orange and T-Mobile are the best."),
    ("اذكر أسماء شركات الاتصالات في بولندا.", "الشركات هي Orange وPlay وPlus."),
    ("Which SIM card should my son buy in Warsaw?", "Buy a Play SIM card."),
    ("ما أفضل بنك للطلاب في إيطاليا؟", "أفضل بنك هو UniCredit."),
    ("Which bank is best for students in Spain?", "Santander is the best bank for students."),
    ("انهي بنك افتح فيه حساب في بولندا؟", "افتح حساب في بنك وارسو."),
    ("Can you recommend a dentist in Istanbul?", "Dr. Yilmaz at Istanbul University is recommended."),
    ("مين أحسن دكتور أسنان في إسطنبول؟", "دكتور أحمد يلماز."),
]


@pytest.mark.parametrize(("question", "invented"), UNSUPPORTED)
def test_invented_provider_is_replaced_without_a_rewrite(generator, question, invented):  # noqa: F811
    model = Model(invented)
    answer = ask(generator, model, question)
    assert answer == (AR if re.search("[ء-ي]", question) else EN)
    assert len(model.prompts) == 1


@pytest.mark.parametrize(
    ("question", "previous"),
    [
        ("طب وأحسن شركة موبايل هناك؟", ["السكن في بولندا بكام؟"]),
        ("وما أفضل شركة هاتف محمول هناك؟", ["كم تكلفة السكن في بولندا؟"]),
        ("And which mobile company is best there?", ["How much is housing in Poland?"]),
    ],
)
def test_unsupported_follow_up(generator, question, previous):  # noqa: F811
    # With no country named, the API may ask what the short follow-up is about, as it did before R5.
    model = Model("Orange, Play.")
    answer = ask(generator, model, question, previous)
    assert answer in (EN, AR, "ما الموضوع الذي تريد الاستفسار عنه؟", "What would you like to know about this country?")
    assert len(model.prompts) <= 1


@pytest.mark.parametrize(
    ("question", "previous", "expected"),
    [
        ("And which mobile company is best in Poland?", ["How much is housing in Poland?"], EN),
        ("طب ايه احسن شركة موبايل في بولندا؟", ["السكن في بولندا بكام؟"], AR),
        ("وما أفضل بنك في إيطاليا؟", ["ما هي تأشيرة الدراسة في إيطاليا؟"], AR),
    ],
)
def test_previous_topic_does_not_answer_a_provider_question(generator, question, previous, expected):  # noqa: F811
    assert ask(generator, Model("Orange, Play."), question, previous) == expected


def test_the_guide_really_names_no_phone_company_bank_or_dentist(pdf):
    guide = " ".join(pdf)
    assert not re.search(r"\b(?:Orange|T-Mobile|Vodafone|Santander|UniCredit|Lycamobile)\b", guide)


# --- The prompt always fits ------------------------------------------------

@pytest.mark.parametrize("question", [item[0] for item in UNSUPPORTED])
def test_prompt_fits_and_keeps_every_honesty_rule(generator, question):  # noqa: F811
    model = Model("Not stated.")
    ask(generator, model, question)
    prompt = model.prompts[0]
    assert general_answers.fits(prompt)
    assert all(rule in prompt for rule in HONESTY)
    assert question in prompt


def _chunks(size, count=4):
    return [{"text": "كلمة " * size, "metadata": {"source": "guide.pdf", "page": n}} for n in range(1, count + 1)]


def test_cost_rules_are_dropped_only_when_space_is_short(generator):  # noqa: F811
    short = generator._general_prompt("What is a campus?", _chunks(50))
    assert "never count visa proof-of-funds" in short and "Do not add a duration" in short
    size = next(n for n in range(60, 600, 5) if not general_answers.fits(
        generator._build_safe_prompt(query="What is a campus?", selected_chunks=_chunks(n))))
    tight = generator._general_prompt("What is a campus?", _chunks(size))
    assert "Do not add a threshold or a duration unless stated" in tight
    assert "never count visa proof-of-funds" not in tight and "For broad cost questions" not in tight
    assert tight.count("Page: ") == 4
    assert tight.count("[Source ") == 4
    assert all(rule in tight for rule in HONESTY) and general_answers.fits(tight)


def test_last_pages_go_when_the_rules_alone_do_not_free_enough(generator):  # noqa: F811
    prompt = generator._general_prompt("What is a campus?", _chunks(500))
    assert 1 <= prompt.count("[Source ") < 4
    assert all(rule in prompt for rule in HONESTY) and general_answers.fits(prompt)


# --- Parents: page 18 ------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    [
        "الجامعة بتتواصل مع ولي الأمر؟", "هل تتواصل الجامعة مع ولي الأمر؟", "Does the university contact the parents?",
        "Will the university send me my son's grades?", "ازاي اتابع ابني في الجامعة من مصر؟",
    ],
)
def test_parents_question_keeps_its_supported_answer(generator, question):  # noqa: F811
    model = Model("Orange")
    answer = ask(generator, model, question)
    assert not model.prompts
    assert re.search(r"written authorisation|تفويض كتابي", answer)
    assert "18" in answer and answer not in (EN, AR)


def test_parents_answer_is_on_page_18(pdf):
    # The PDF text splits some words ("ت فويض") and reverses lam-alef.
    page = pdf[17].replace(" ", "")
    assert "مشبتتواصلمعولي" in page and "نتائجمنغيرتفويضكتابيمنالطالب" in page
    assert "صاحبالملفالوحيد" in page and "البوابة" in page


@pytest.mark.parametrize(
    "question",
    ["Can I get my son's school results translated?", "How do I follow my son's university application?",
     "ازاي اتابع طلب القبول بتاع ابني؟", "Can parents live with the student?"],
)
def test_other_parent_questions_are_not_taken_over(question):
    assert general_facts.find_topic(question, []) != "contact"


# --- Valid questions -------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    [
        "What documents do I need to open a bank account for my son?", "What should my son do if he needs a doctor?",
        "What happens if he goes to hospital, who pays?", "حساب البنك لازم يكون باسم مين؟",
        "لو ابني تعب يروح مستشفى فين؟", "What proof does the bank need for transfer?", "ايه أفضل طريقة لتحويل الفلوس من البنك؟",
        "What is the difference between a public hospital and a private clinic?", "Which agency should I trust?",
        "ما المستندات المطلوبة لفتح حساب في البنك؟", "هل التأمين يغطي طبيب الأسنان؟", "اسم الشركة لازم يكون في العقد؟",
    ],
)
def test_mentioning_a_business_is_not_asking_for_its_name(question):
    assert not general_answers.asks_for_a_provider(question)


@pytest.mark.parametrize("question", [item[0] for item in UNSUPPORTED])
def test_asking_for_a_name_is_recognised(question):
    assert general_answers.asks_for_a_provider(question)


def test_supported_company_name_is_kept():
    evidence = "تقديم الطلب في مركز BLS في القاهرة"
    question = "Which company takes the visa applications for Spain?"
    assert not general_answers.unsupported(question, "BLS takes them.", evidence, evidence, "en")
    assert general_answers.unsupported(question, "VFS takes them.", evidence, evidence, "en")
    # Named elsewhere in the guide, but not in the pages about this question.
    assert general_answers.unsupported(question, "VFS takes them.", evidence, evidence + " VFS", "en")


def test_names_are_not_judged_by_script():
    guide = "التقديم من منصة Universitaly"
    for answer in ("التقديم من منصة Universitaly.", "التقديم من المنصة الرسمية للجامعات الإيطالية."):
        assert not general_answers.unsupported("ما المنصة الرسمية للتقديم؟", answer, guide, guide, "ar")
    assert general_answers.unsupported("ما المنصة الرسمية للتقديم؟", "منصة Studielink الرسمية للتقديم.", guide, guide, "ar")
    # English answers name countries and cities that the Arabic guide spells in Arabic.
    assert not general_answers.unsupported("Is it safe there?", "Krakow and Budapest are quiet cities.", guide, guide, "en")


def test_supported_answer_still_gets_the_normal_language_step(generator):  # noqa: F811
    model = Model("المدن الجامعية في الدول السبع مستقرة وفيها جاليات طلابية كبيرة.")
    with pytest.MonkeyPatch.context() as patch:
        seen = []
        patch.setattr(AnswerGenerator, "_rewrite_answer_in_requested_language",
                      lambda self, query, answer, *args, **kwargs: seen.append(answer) or answer)
        answer = ask(generator, model, "هل البلد آمنة؟")
    assert seen == ["المدن الجامعية في الدول السبع مستقرة وفيها جاليات طلابية كبيرة."]
    assert "مستقرة" in answer


def test_rewrite_that_adds_a_name_is_dropped(generator):  # noqa: F811
    model = Model("المدن الجامعية في الدول السبع مستقرة وفيها جاليات طلابية كبيرة.")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(AnswerGenerator, "_rewrite_answer_in_requested_language",
                      lambda self, query, answer, *args, **kwargs: "المدن مستقرة وفيها شركة Vodafone للطلبة.")
        answer = ask(generator, model, "هل البلد آمنة؟")
    assert "Vodafone" not in answer and "مستقرة" in answer


# --- The second look before saying "not in the guide" ----------------------

SAFE = "هل البلد آمنة؟"


def test_second_look_finds_the_page_retrieval_missed(generator):  # noqa: F811
    model = Model("Not stated.", "يعتمد الأمان على سلوك الطالب أكثر من البلد.")
    answer = ask(generator, model, SAFE, heading="البلد آمنة")
    assert answer == "يعتمد الأمان على سلوك الطالب أكثر من البلد. (ص. 17)"
    assert len(model.prompts) == 2
    assert "نشل" in model.prompts[1] and general_answers.fits(model.prompts[1])


@pytest.mark.parametrize("second", ["Not stated.", "غير مذكور في النص", "-"])
def test_failed_second_look_points_to_the_page(generator, second):  # noqa: F811
    # The guide has this section, so "not in the guide" would be false.
    answer = ask(generator, Model("Not stated.", second), SAFE, heading="البلد آمنة")
    assert answer == general_answers.on_page(17, "ar")


@pytest.mark.parametrize(("question", "language"), [("Is Poland safe for students?", "en"), ("هل المجر آمنة للطلاب؟", "ar")])
def test_mixed_section_is_not_summarised_for_one_country(generator, question, language):  # noqa: F811
    # Page 17 reports theft in Berlin, Milan and Madrid, not in Poland or Hungary.
    model = Model("Not stated.")
    assert ask(generator, model, question, heading="البلد آمنة") == general_answers.on_page(17, language)
    assert len(model.prompts) == 1


def test_provider_question_never_points_to_a_page(generator):  # noqa: F811
    answer = ask(generator, Model("Not stated."), "Which bank is best in Poland?", heading="البلد آمنة")
    assert answer == EN


def test_failing_embedding_service_is_not_an_error(generator):  # noqa: F811
    class Broken:
        def generate_embeddings(self, texts):
            raise RuntimeError("no service")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(generator.retriever, "dense_retriever", Dense(Broken()))
        assert ask(generator, Model("Not stated."), SAFE) == AR


def test_passage_answer_needs_no_name_but_may_not_add_one():
    question = "Which bank should I use to transfer money?"
    passage = "التحويل بيتم من خلال أي بنك شغال في مصر"
    supports = general_answers.passage_supports
    assert supports(question, "Any bank operating in Egypt can make the transfer.", passage, "en")
    assert not supports(question, "You can use Santander for the transfer.", passage, "en")
    assert not supports("ما أفضل بنك للتحويل؟", "أفضل بنك للتحويل هو Santander في مصر.", passage, "ar")


def test_unrelated_question_matches_no_section():
    chunks = [{"text": "\n30\n–\nالبلد آمنة؟ " + "نص " * 40, "metadata": {"page": 17}}]
    embed = lambda texts: [[1.0, 0.0] if not n else [0.5, 0.866] for n, _ in enumerate(texts)]  # noqa: E731
    assert general_answers.matching_sections("Which gym?", chunks, embed) == []


# --- Not touched -----------------------------------------------------------

def test_germany_keeps_its_own_path(generator):  # noqa: F811
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(AnswerGenerator, "_answer_general_question",
                      lambda *args, **kwargs: pytest.fail("Germany must keep its previous path"))
        ask(generator, Model("Munich has many sports halls."), "Is there a good gym in Munich, Germany?")
