"""The direct opening above the verified guide facts (scripted model, no Ollama)."""

import json
from functools import lru_cache
from pathlib import Path

import pytest

from src import query_normalization
from src.generation import guide_facts
from src.generation.answer_generator import AnswerGenerator
from src.generation.ollama_llm import OllamaGenerationTimeout
from src.retrieval.bm25_retriever import BM25Retriever
from src.retrieval.hybrid_retriever import HybridRetriever
from src.retrieval.reranker import RRFFusion


class ScriptedModel:
    def __init__(self, reply=""):
        self.reply = reply
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class NoDense:
    def search(self, **kwargs):
        return []


class TextStore:
    def __init__(self, chunks):
        self.chunks = chunks

    def search_by_text(self, text, limit, source=None):
        return [c for c in self.chunks if text.casefold() in c["text"].casefold()][:limit]


@pytest.fixture(scope="module", autouse=True)
def fast_normalization():
    """Remember repeated normalizations of the same guide text (pure function)."""
    original = query_normalization._replace_variants
    cached = lru_cache(maxsize=None)(lambda text, variants: original(text, variants))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            query_normalization,
            "_replace_variants",
            lambda text, variants: cached(text, tuple(variants)),
        )
        yield


@pytest.fixture(scope="module")
def chunks():
    path = Path(__file__).with_name("guide_index_snapshot.json")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def ask(chunks):
    bm25 = BM25Retriever()
    bm25.index_documents(chunks)
    retriever = HybridRetriever(
        bm25, NoDense(), RRFFusion(), TextStore(chunks), required_source="guide.pdf"
    )

    def run(question, reply=""):
        model = ScriptedModel(reply)
        generator = AnswerGenerator(retriever, None, model)
        return generator.generate(question, source="guide.pdf"), model

    return run


def _facts(answer):
    return [line for line in answer.splitlines() if line.startswith("- ")]


ITALY = "Is there a minimum score for Egyptians in Italy?"


@pytest.mark.parametrize(
    ("question", "draft", "shown"),
    [
        ("Can I use my Egyptian secondary certificate for a bachelor's in Italy?",
         "Yes, the Egyptian general secondary certificate is accepted for a bachelor's at public universities.",
         None),
        ("Is the Egyptian five-year technical diploma accepted by public universities in Italy?",
         "Yes, the Egyptian five-year technical diploma is accepted by public universities in Italy.", None),
        (ITALY, "No, there is no national minimum score.", None),
        ("هل الثانوية العامة المصرية مقبولة للبكالوريوس في الجامعات الحكومية في إيطاليا؟",
         "نعم، الثانوية العامة مقبولة للبكالوريوس في جامعات حكومية.", None),
        ("هل يوجد حد أدنى للمجموع للقبول في إيطاليا؟", "لا، لا يوجد حد أدنى وطني للمجموع.", None),
        ("معايا دبلوم فني خمس سنين، ينفع اقدم في ايطاليا؟",
         "نعم، الدبلوم الفني (5 سنوات) مقبول للبكالوريوس في جامعات حكومية.",
         "أيوه، الدبلوم الفني (5 سنوات) مقبول للبكالوريوس في جامعات حكومية."),
        ("في حد أدنى للمجموع في ايطاليا؟", "لا، لا يوجد حد أدنى وطني للمجموع.",
         "لأ، مفيش حد أدنى وطني للمجموع."),
    ],
)
def test_specific_question_opens_with_its_own_answer(ask, question, draft, shown):
    plain, _ = ask(question, OllamaGenerationTimeout("slow"))
    result, model = ask(question, draft)

    assert result["answer"].split("\n\n")[0] == (shown or draft)
    # Everything verified is still there, untouched and in the same order.
    assert result["answer"].split("\n\n", 1)[1] == plain["answer"]
    assert result["sources"] == plain["sources"] == [{"source": "guide.pdf", "page": 26}]
    assert len(model.prompts) == 1


@pytest.mark.parametrize(
    ("question", "start"),
    [
        ("What are the admission requirements in Italy?", "These are the university admission conditions"),
        ("ما شروط القبول في جامعات إيطاليا؟", "هذه شروط القبول الجامعي في إيطاليا"),
        ("ايه شروط القبول في جامعات إيطاليا؟", "دي شروط القبول في جامعات إيطاليا"),
        ("ايه الورق المطلوب للتقديم في إسبانيا؟", "ده الورق المطلوب للدراسة في إسبانيا"),
        ("What are tuition fees at public universities in Italy?", "These are the tuition fees"),
    ],
)
def test_broad_question_introduces_the_whole_list_without_the_model(ask, question, start):
    result, model = ask(question, "Yes, everything is free.")
    lead, facts = result["answer"].split("\n\n", 1)
    assert lead.startswith(start) and lead.endswith(":")
    assert len(_facts(facts)) >= 3
    assert model.prompts == []


def test_question_with_several_parts_is_not_given_one_yes_or_no(ask):
    result, model = ask(
        "ينفع اقدم بالثانوية العامة في ايطاليا ولا لازم معادلة وهل في امتحان قبول؟", "نعم، كل شيء مقبول."
    )
    assert result["answer"].startswith("ده اللي الدليل ذكره")
    assert model.prompts == []


@pytest.mark.parametrize(
    ("question", "draft", "reason"),
    [
        (ITALY, "Yes, the national minimum score is 70 out of 100.", "unsupported_number"),
        (ITALY, "No, the general condition is 35 years of schooling before university.", "number_with_wrong_unit"),
        (ITALY, "لا، لا يوجد حد أدنى وطني للمجموع.", "foreign_word"),
        ("هل يوجد حد أدنى للمجموع للقبول في إيطاليا؟", "No, there is no national minimum score.", "foreign_word"),
        ("هل يوجد حد أدنى للمجموع للقبول في إيطاليا؟", "لا، لا يوجد حد أدنى وطني للمجموع pagina.", "foreign_word"),
        (ITALY, "No, there is no national minimum 分数.", "foreign_word"),
        (ITALY, "Yes, there is a national minimum score.", "contradicts_facts"),
        ("هل يوجد حد أدنى للمجموع للقبول في إيطاليا؟", "نعم، الماجستير متاح بمنحة كاملة للجميع.", "unsupported_claim"),
        (ITALY, "No, there is no national minimum score, and scholarships are guaranteed.", "unsupported_claim"),
        (ITALY, "No.", "does_not_answer"),
        (ITALY, "Is there a national minimum score?", "not_a_statement"),
        (ITALY, "- No, there is no national minimum score.", "not_plain_prose"),
        (ITALY, "No, there is no national minimum score. " * 9, "too_long"),
        (ITALY, "No, the guide does not state a national minimum score.", "false_claim_of_absence"),
        ("Can I work while studying in Georgia?", "Yes, student residence allows work.", "contradicts_facts"),
        ("Is medicine taught in English in Italy?", "Yes, medicine is taught in English in Italy.", "unsupported_claim"),
    ],
)
def test_unsafe_opening_is_dropped_and_the_facts_stay(ask, question, draft, reason):
    plain, _ = ask(question, OllamaGenerationTimeout("slow"))
    result, _ = ask(question, draft)
    language = "ar" if "؟" in question else "en"

    assert guide_facts.check_opening(
        question, plain["answer"], guide_facts.polish_opening(draft), language
    ) == reason
    assert result["answer"] == plain["answer"]


@pytest.mark.parametrize("error", [OllamaGenerationTimeout("slow"), RuntimeError("cut off"), None])
def test_model_failure_returns_the_verified_facts(ask, error):
    result, _ = ask(ITALY, error if error else "   ")
    assert result["answer"].startswith("- The Egyptian general secondary")
    assert "no national minimum score" in result["answer"]
    assert result["answer"].count("(p. 26)") == 4


def test_right_fact_with_the_wrong_yes_keeps_only_the_fact(ask):
    result, _ = ask(
        "هل يمكنني العمل أثناء الدراسة في تركيا؟",
        "نعم، إقامة الطالب وحدها لا تسمح بالعمل ويلزم تصريح عمل.",
    )
    assert result["answer"].startswith("إقامة الطالب وحدها لا تسمح بالعمل ويلزم تصريح عمل.\n\n- ")


def test_range_across_different_universities_is_not_presented_as_one():
    facts = "- Sapienza: 300 EUR per year. (p. 26)\n- Milano: up to 3,943 EUR per year. (p. 26)"
    assert guide_facts.check_opening(
        "How much is tuition in Italy?", facts, "Tuition is 300 to 3,943 EUR per year in Italy.", "en"
    ) == "unsupported_range"


@pytest.mark.parametrize(
    "question",
    ["Can I work while studying in Germany?", "Compare work rules in Italy and Hungary."],
)
def test_germany_and_country_comparisons_keep_their_existing_answers(ask, question):
    result, model = ask(question, "Yes, students may work 30 hours per week.")
    assert result["answer"].startswith("- ")
    assert model.prompts == []


def test_compound_question_gets_one_introduction_above_its_sections(ask):
    result, model = ask("Tuition fees and application deadline in Turkey")
    lead, rest = result["answer"].split("\n\n", 1)
    assert lead == "This is what the guide says about your question on Turkey:"
    assert "18,400" in rest and "13 to 20 July" in rest
    assert result["answer"].count("This is what the guide says") == 1
    assert "guide_facts" not in result


@pytest.mark.parametrize(
    ("question", "tuition"),
    [
        ("Is the Egyptian technical diploma accepted by public universities in Italy?", False),
        ("Can Egyptians apply to public universities in Italy?", False),
        ("هل تقبل الجامعات الحكومية في إيطاليا الثانوية المصرية؟", False),
        ("ينفع اقدم على جامعة حكومية في ايطاليا؟", False),
        ("How much do public universities cost in Italy?", True),
        ("What are public university fees in Italy?", True),
        ("كم رسوم الجامعات الحكومية في إيطاليا؟", True),
        ("الجامعات الحكومية في ايطاليا بكام؟", True),
    ],
)
def test_public_university_is_a_tuition_question_only_with_a_price(ask, question, tuition):
    generator = AnswerGenerator(None, None, None)
    assert generator._is_public_tuition_query(question) is tuition
    assert (generator._classify_question(question) in {"public_tuition", "study_cost"}) is tuition
    answer = ask(question)[0]["answer"]
    assert ("3,943" in answer) is tuition
    assert ("Universitaly" in answer) is not tuition


def test_only_the_displayed_facts_reach_the_model(ask):
    _, model = ask(ITALY, "No, there is no national minimum score.")
    prompt = model.prompts[0]
    assert "Sapienza" in prompt and ITALY in prompt
    assert "(p. " not in prompt and "guide.pdf" not in prompt


@pytest.mark.parametrize(
    ("question", "draft", "accepted"),
    [
        ("Do Polish universities require IELTS?", "Yes, universities require IELTS 5.5 or TOEFL 72.", False),
        ("Do Polish universities require IELTS?", "Yes, the University of Warsaw accepts IELTS 5.5 or TOEFL 72.", True),
        ("Is the Egyptian secondary certificate accepted in Georgia?",
         "Yes, the Egyptian secondary certificate is accepted by name in universities' lists.", True),
        ("هل الثانوية المصرية مقبولة في جورجيا؟", "نعم، الثانوية المصرية مقبولة بالاسم في قوائم الجامعات.", True),
        ("Is there a central application system in Turkey?", "No, there is no central application.", True),
    ],
)
def test_one_university_rule_is_not_generalised(ask, question, draft, accepted):
    result, _ = ask(question, draft)
    assert result["answer"].startswith(draft) is accepted
    if not accepted:
        assert result["answer"].startswith("- ")


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Is 55% enough to study in Italy?", "admission"),
        ("Is the recognition statement free in Poland?", "admission"),
        ("هل تقبل بولندا كشوف البنوك المصرية؟", "funds"),
        ("Can I study medicine in Georgia for free?", "tuition"),
        ("Is Spanish required for a bachelor's in Spain?", "language"),
        ("Is a sworn translation required in Spain?", "documents"),
        ("هل الترجمة الموثقة مطلوبة في تركيا؟", "documents"),
    ],
)
def test_questions_that_used_to_reach_the_free_model_path_use_guide_facts(ask, question, topic):
    # These wordings had no recognised topic, so the model answered them from
    # raw text and invented a claim about scholarships.
    assert topic in guide_facts.detect_topics(question)
    result, _ = ask(question, "No, 55% is not enough and scholarships are offered.")
    assert result["answer"].startswith("- ")


@pytest.mark.parametrize(
    ("question", "draft", "start"),
    [
        ("هل يحتاج الطالب تصريح عمل في بولندا؟",
         "نعم، الطالب المنتظم بتأشيرة أو إقامة طالب لا يحتاج تصريح عمل.",
         "الطالب المنتظم بتأشيرة أو إقامة طالب لا يحتاج تصريح عمل."),
        ("Do students need a work permit in Poland?",
         "Yes, a full-time student on a student visa needs no work permit.",
         "A full-time student on a student visa needs no work permit."),
        ("Can I work while studying in Hungary?",
         "Yes, students may work 30 hours per week during the study period.",
         "Yes, students may work 30 hours per week during the study period."),
    ],
)
def test_yes_is_removed_when_the_sentence_denies_what_was_asked(ask, question, draft, start):
    result, _ = ask(question, draft)
    assert result["answer"].split("\n\n")[0] == start
