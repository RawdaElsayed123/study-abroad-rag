from src.generation.answer_generator import AnswerGenerator


class EvidenceRetriever:
    def __init__(self, chunks_by_country=None):
        self.chunks_by_country = chunks_by_country or {}
        self.calls = []

    def search(self, query, limit, retrieval_limit, source=None, progress_callback=None):
        self.calls.append(query)
        countries = ("Germany", "Spain", "Italy", "Hungary", "Poland", "Turkey", "Georgia")
        for country in countries:
            if country.casefold() in query.casefold():
                return self.chunks_by_country.get(country, [])
        return []


class EvidencePromptBuilder:
    def build(self, query, retrieved_chunks):
        evidence = "\n".join(chunk.get("text", "") for chunk in retrieved_chunks)
        return f"Question: {query}\nEvidence:\n{evidence}"


class EvidenceLLM:
    def __init__(self, answer="Evidence-based answer."):
        self.answer = answer
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return self.answer


def _chunk(text, page, country=None, chunk_id=None):
    metadata = {"source": "guide.pdf", "page": page}
    if country:
        metadata["country"] = country
    return {
        "chunk_id": chunk_id or f"guide.pdf_p{page}_c1",
        "text": text,
        "metadata": metadata,
    }


def _generator(chunks=None, answer="Evidence-based answer."):
    llm = EvidenceLLM(answer)
    retriever = EvidenceRetriever(chunks)
    generator = AnswerGenerator(
        retriever=retriever,
        prompt_builder=EvidencePromptBuilder(),
        llm=llm,
    )
    return generator, retriever, llm


def test_non_germany_admission_formatter_never_injects_germany_rules():
    generator, _, _ = _generator()
    chunks = [
        _chunk(
            "Turkey: كل جامعة بتحدد شروطها وبتقبل YÖS-TR أو YÖS الخاص بها أو SAT.",
            34,
            country="Turkey",
        )
    ]

    answer = generator._format_admission_answer(
        chunks,
        "en",
        "What admission routes can Turkish universities use?",
    )

    assert "YÖS-TR" in answer
    assert "Studienkolleg" not in answer
    assert "Thanaweya Amma" not in answer
    assert "IELTS 6.5" not in answer


def test_non_germany_admission_synthesis_receives_scoped_evidence():
    evidence = "Hungary: مفيش حد أدنى موحد معلن لمجموع الثانوية، وكل جامعة بتقرر."
    generator, _, llm = _generator(
        {"Hungary": [_chunk(evidence, 30, country="Hungary")]},
        "The guide says Hungary has no uniform published minimum secondary-school score; each university decides.",
    )

    result = generator.generate(
        "Does Hungary set a national minimum high-school score for admission?",
        source="guide.pdf",
    )

    assert "no uniform published minimum" in result["answer"]
    assert len(llm.prompts) == 1
    assert evidence in llm.prompts[0]
    assert "Studienkolleg" not in result["answer"]


def test_housing_context_is_limited_to_the_relevant_page_section():
    generator, _, _ = _generator()
    text = (
        "Insurance and documents.\n"
        "المعيشة والسكن\n"
        "ميلانو الأغلى: سكن بوليتكنيكو من 395 لـ 705 يورو شهريا، "
        "والميزانية الشهرية الكاملة في ميلانو حوالي 1,700 يورو حسب تقدير بوكوني. "
        "تورينو أرخص بكثير: غرفة من 400 لـ 600.\n"
        "الشغل أثناء الدراسة وبعد التخرج\n20 ساعة أسبوعيا بحد أقصى 1,040 ساعة في السنة."
    )
    query = "السكن في ميلانو بكام والميزانية الشهرية كلها توصل لكام؟"

    selected = generator._filter_context(
        query,
        [_chunk(text, 27, country="Italy")],
    )

    assert len(selected) == 1
    assert "395" in selected[0]["text"]
    assert "1,700" in selected[0]["text"]
    assert "الشغل أثناء الدراسة" not in selected[0]["text"]
    assert "1,040" not in selected[0]["text"]
    assert "Insurance and documents" not in selected[0]["text"]


def test_post_arrival_residence_query_retrieves_residence_section_only():
    generator, _, _ = _generator()
    text = (
        "Turkey visa checklist: passport and admission letter.\n"
        "بعد الوصول: التسجيل في الجامعة بيدي رقم أجنبي (YKN) تلقائي، "
        "ثم طلب الإقامة عبر e-ikamet من خلال مكتب الطالب الدوليين. "
        "رسوم البطاقة 964 ليرة والطالب معفي من الضريبة.\n"
        "المعيشة والسكن\nDorm costs vary."
    )
    query = "And how do I apply for residence after I arrive?\nStudy country context: Turkey."

    assert generator._classify_question(query) == "residence_permit"
    selected = generator._filter_context(
        query,
        [_chunk(text, 34, country="Turkey")],
    )

    assert len(selected) == 1
    assert "e-ikamet" in selected[0]["text"]
    assert "964 ليرة" in selected[0]["text"]
    assert "passport" not in selected[0]["text"]
    assert "Dorm costs" not in selected[0]["text"]


def test_single_topic_comparison_retrieves_each_country_separately():
    generator, retriever, _ = _generator(
        {
            "Italy": [
                _chunk("Italy: 20 ساعة أسبوعيا بحد أقصى 1,040 ساعة في السنة.", 27, "Italy")
            ],
            "Hungary": [
                _chunk("Hungary: 30 ساعة أسبوعيا أثناء الدراسة.", 31, "Hungary")
            ],
        },
        "Students may work up to 20 hours per week.",
    )

    result = generator.generate(
        "Compare the permitted student work in Italy and Hungary.",
        source="guide.pdf",
    )

    assert len(retriever.calls) == 2
    assert any("Italy" in call and "Hungary" not in call for call in retriever.calls)
    assert any("Hungary" in call and "Italy" not in call for call in retriever.calls)
    assert "Italy:" in result["answer"]
    assert "Hungary:" in result["answer"]
    assert result["sources"]


def test_spain_tasa_079_source_is_retained_without_relabeling_as_amount():
    generator, _, llm = _generator(
        {
            "Spain": [
                _chunk(
                    "Spain admission: Homologación uses the administrative fee Tasa 079.",
                    28,
                    "Spain",
                )
            ]
        },
        "The guide says the equivalency process uses the Tasa 079 administrative fee.",
    )

    result = generator.generate(
        "How does Egyptian secondary-school admission work in Spain?",
        source="guide.pdf",
    )

    assert "Tasa 079 administrative fee" in result["answer"]
    assert "fee of 079" not in result["answer"].casefold()
    assert any("Tasa 079" in prompt for prompt in llm.prompts)


def test_admission_score_focus_excludes_neighboring_deadlines_and_fees():
    generator, _, _ = _generator()
    chunk = _chunk(
        "مفيش حد أدنى موحد معلن لمجموع الثانوية، وكل جامعة بتقرر: IBS بتطلب متوسط 50% على الأقل.\n"
        "الجدول الزمني: التقديم حتى 15 مايو 2027.\n"
        "رسوم امتحان القبول 350 دولار.",
        30,
        country="Hungary",
    )

    filtered = generator._filter_context(
        "Does Hungary set a national minimum high-school score for admission?",
        [chunk],
    )

    assert len(filtered) == 1
    assert "50%" in filtered[0]["text"]
    assert "15 مايو" not in filtered[0]["text"]
    assert "350 دولار" not in filtered[0]["text"]


def test_english_work_answer_is_synthesized_from_country_scoped_arabic_evidence():
    evidence = "Hungary: 30 ساعة أسبوعيا أثناء الدراسة، ودوام كامل حتى 90 يوما خارج فترة الدراسة."
    generator, _, llm = _generator(
        {"Hungary": [_chunk(evidence, 31, country="Hungary")]},
        "In Hungary, students may work 30 hours per week during term and full time for up to 90 days outside study periods.",
    )

    result = generator.generate("What are the student work rules in Hungary?", source="guide.pdf")

    assert "30 hours per week" in result["answer"]
    assert "90 days" in result["answer"]
    assert not any("\u0600" <= char <= "\u06ff" for char in result["answer"])
    assert llm.prompts


def test_milan_housing_crop_does_not_keep_turin_costs():
    text = (
        "المعيشة والسكن\nميلانو: سكن من 395 لـ 705 يورو، والميزانية 1,700 يورو.\n"
        "تورينو أرخص: غرفة من 400 لـ 600 يورو."
    )

    milan = AnswerGenerator._extract_housing_section(text, "What is accommodation like in Milan?")

    assert "395" in milan and "1,700" in milan
    assert "تورينو" not in milan
    assert "400" not in milan


def test_multi_intent_focus_preserves_explicit_city_for_housing_costs():
    generator, _, _ = _generator()
    query = "What is required accommodation like in Milan, and what is the overall monthly budget?"
    intents = generator._multi_intent_parts(query)

    assert intents == [("housing", "what is required accommodation like in")]

    focused = generator._focused_intent_query(
        query,
        "monthly_living",
        "overall monthly budget",
        {"housing", "monthly_living"},
    )

    assert "Milan" in focused
    assert "for accommodation in Milan only" in focused
    assert generator._multi_intent_parts(focused) == []


def test_country_work_filter_keeps_only_the_work_section_and_correct_hours():
    generator, _, _ = _generator()
    text = (
        "Hungary tuition 8,000 EUR.\n"
        "الشغل أثناء الدراسة وبعد التخرج\n"
        "30 ساعة أسبوعيا أثناء الدراسة، ودوام كامل لحد 90 يوم في السنة خارج فترة الدراسة. "
        "بعد التخرج: إقامة بحث عن عمل 9 شهور.\n"
        "الخلاصة لولي الأمر: ميزانية 500 EUR."
    )

    selected = generator._filter_context(
        "What are the student work rules in Hungary?",
        [_chunk(text, 31, country="Hungary")],
    )

    assert generator._classify_question("What are the student work rules in Hungary?") == "work"
    assert len(selected) == 1
    assert "30 ساعة" in selected[0]["text"]
    assert "90 يوم" in selected[0]["text"]
    assert "وبعد التخرج" not in selected[0]["text"]
    assert "8,000" not in selected[0]["text"]
    assert "9 شهور" not in selected[0]["text"]
    assert "500 EUR" not in selected[0]["text"]


def test_reported_failing_question_intents_are_reusable_not_hardcoded():
    generator, _, _ = _generator()

    assert generator._classify_question(
        "Can international students work while studying in Germany?"
    ) == "work"
    assert generator._classify_question(
        "How much does student accommodation cost in Georgia?"
    ) == "housing"
    assert generator._classify_question(
        "What documents do I need to apply for a student visa in Spain?"
    ) == "documents"
    assert generator._classify_question(
        "ينفع أشتغل جنب الدراسة في بولندا؟"
    ) == "work"
    assert generator._classify_question(
        "محتاج أثبت إن معايا فلوس قد إيه عشان أدرس في المجر؟"
    ) == "financial_proof"
    assert generator._classify_question(
        "الطالب في إيطاليا مسموح له يشتغل كام ساعة؟"
    ) == "work"
    assert generator._classify_question(
        "لو عايز أدرس طب في جورجيا، المصاريف بتبقى كام؟"
    ) == "study_cost"


def test_hungary_and_italy_clues_do_not_override_negative_controls():
    generator, _, _ = _generator()

    assert generator._classify_question(
        "How much is private university tuition in Hungary?"
    ) != "financial_proof"
    assert generator._classify_question(
        "What documents do I need for admission to Italy?"
    ) == "documents"
    assert generator._classify_question(
        "What is the work permit fee in Italy?"
    ) != "documents"


def test_medicine_georgia_cost_is_tuition_focused():
    query = "لو عايز أدرس طب في جورجيا، المصاريف بتبقى كام؟"

    assert AnswerGenerator._is_tuition_focus_query(query)


def test_successful_manual_control_questions_keep_their_country_and_intent():
    generator, _, _ = _generator()

    controls = [
        ("أنا لو عايز أدرس في ألمانيا، محتاج أجهز ورق إيه؟", "documents", ["ألمانيا"]),
        ("إثبات القدرة المالية في إسبانيا محتاج فلوس قد إيه؟", "financial_proof", ["إسبانيا"]),
        ("الجامعات الحكومية في ألمانيا ببلاش ولا لازم أدفع مصاريف؟", "public_tuition", ["ألمانيا"]),
        ("بولندا محتاجة لغة إيه عشان أدرس فيها؟", "language", ["بولندا"]),
        ("لو عايز أدرس بكالوريوس في ألمانيا، إيه الورق اللي محتاج أجهزه؟", "documents", ["ألمانيا"]),
    ]

    for query, expected_topic, expected_countries in controls:
        assert generator._classify_question(query) == expected_topic
        assert generator._detect_countries(query) == expected_countries
