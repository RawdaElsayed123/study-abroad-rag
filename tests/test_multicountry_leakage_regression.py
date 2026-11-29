import pytest

from src.generation.answer_generator import AnswerGenerator
from src.generation.prompt_builder import PromptBuilder
from src.retrieval.hybrid_retriever import HybridRetriever


class Retriever:
    def __init__(self, chunks=None):
        self.chunks = chunks or []
        self.calls = 0

    def search(self, query, limit, retrieval_limit, **kwargs):
        self.calls += 1
        return self.chunks


class LLM:
    def __init__(self, answer="Grounded response."):
        self.answer = answer

    def generate(self, prompt):
        return self.answer


class SequenceLLM:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        if len(self.prompts) <= len(self.answers):
            return self.answers[len(self.prompts) - 1]
        return self.answers[-1]


def make_generator(chunks=None, answer="Grounded response."):
    retriever = Retriever(chunks)
    return AnswerGenerator(
        retriever=retriever,
        prompt_builder=PromptBuilder(),
        llm=LLM(answer),
    ), retriever


@pytest.mark.parametrize(
    ("query", "topic", "country"),
    [
        ("What documents are required for studying in Italy?", "documents", "إيطاليا"),
        ("What do I need to study in Poland?", "study_requirements", "بولندا"),
        ("What are the study costs in Hungary?", "study_cost", "المجر"),
        ("What are the visa requirements for Spain?", "visa", "إسبانيا"),
        ("What are the requirements for studying in Turkey?", "study_requirements", "تركيا"),
        ("What are study costs in Georgia?", "study_cost", "جورجيا"),
        ("الورق المطلوب لإيطاليا ايه؟", "documents", "إيطاليا"),
        ("محتاج ايه عشان ادرس في بولندا؟", "study_requirements", "بولندا"),
        ("الدراسة في المجر تكلف كام؟", "study_cost", "المجر"),
        ("الفيزا بتحتاج ايه في إسبانيا؟", "visa", "إسبانيا"),
        ("محتاج فلوس كام؟", "financial_proof", []),
        ("الورق المطلوب ايه؟", "documents", []),
    ],
)
def test_country_topic_classification(generator, query, topic, country):
    assert generator._classify_question(query) == topic
    assert generator._detect_countries(query) == ([country] if country else [])


@pytest.fixture
def generator():
    return make_generator()[0]


@pytest.mark.parametrize(
    "query",
    [
        "How much money do I need?",
        "What documents do I need?",
        "What are the visa requirements?",
        "محتاج فلوس كام؟",
        "الورق المطلوب ايه؟",
        "محتاج كام فلوس؟",
        "الورق المطلوب ايه عشان اقدم؟",
    ],
)
def test_generic_country_dependent_questions_ask_for_country_without_retrieving(query):
    generator, retriever = make_generator(
        [{"chunk_id": "germany", "text": "Sperrkonto 11,904 EUR per year."}]
    )

    result = generator.generate(query)

    assert retriever.calls == 0
    assert result["sources"] == []
    assert "Which country" in result["answer"] or "أي دولة" in result["answer"]
    assert "Sperrkonto" not in result["answer"]


@pytest.mark.parametrize(
    "leak",
    [
        "Sperrkonto: €11,904 per year and €992 per month.",
        "The Sperrkonto amount is €992 per month.",
        "VIDEX and TLScontact are required.",
        "Studienkolleg is required after Egyptian Thanaweya Amma.",
        "German DSH-2 / C1 is required.",
        "APS is required.",
    ],
)
def test_non_germany_final_answer_guard_removes_germany_only_facts(leak):
    chunks = [{
        "chunk_id": "italy-docs",
        "text": "Italy required documents include a passport and admission letter.",
        "metadata": {"source": "guide.pdf", "page": 22, "country": "Italy"},
    }]
    generator, _ = make_generator(chunks, f"Italy requires a passport.\n{leak}")

    result = generator.generate("What documents are required for studying in Italy?")

    assert "passport" in result["answer"].casefold()
    assert leak not in result["answer"]


def test_explicit_country_context_does_not_fill_with_other_country_chunks():
    chunks = [
        {
            "chunk_id": "italy",
            "text": "Italy study requirements: a recognized school qualification.",
            "metadata": {"country": "Italy"},
        },
        {
            "chunk_id": "germany",
            "text": "Germany study requirements: Studienkolleg and DSH-2.",
            "metadata": {"country": "Germany"},
        },
    ]
    generator, _ = make_generator(chunks)

    selected = generator._filter_context(
        "What are the requirements for studying in Italy?", chunks
    )
    context = generator._select_generation_context(
        "What are the requirements for studying in Italy?", selected
    )

    assert [chunk["chunk_id"] for chunk in context] == ["italy"]


def test_non_germany_visa_filter_excludes_shared_unscoped_chunks():
    chunks = [
        {
            "chunk_id": "shared",
            "text": "Visa requirements: Germany uses Sperrkonto and VIDEX; Poland requires a passport.",
            "metadata": {"source": "guide.pdf", "page": 14},
        },
        {
            "chunk_id": "poland-visa",
            "text": "Poland student visa requires a passport and admission letter.",
            "metadata": {"source": "guide.pdf", "page": 30},
        },
    ]
    generator, _ = make_generator(chunks)

    selected = generator._filter_context("What are the visa requirements for Poland?", chunks)

    assert selected
    assert all("poland" in chunk["text"].lower() for chunk in selected)
    assert all("Sperrkonto" not in chunk["text"] for chunk in selected)
    assert all("VIDEX" not in chunk["text"] for chunk in selected)


def test_hybrid_retrieval_removes_other_country_and_germany_only_evidence():
    candidates = [
        {"chunk_id": "poland", "text": "Poland study requirements: recognized school certificate."},
        {"chunk_id": "germany", "text": "Germany: Sperrkonto €11,904, VIDEX, TLScontact, Studienkolleg, DSH-2, APS."},
        {"chunk_id": "germany-unnamed", "text": "Sperrkonto €11,904 and VIDEX are required."},
    ]

    class CandidateSearch:
        def search(self, query, limit, **kwargs):
            return candidates

    class Fusion:
        def fuse(self, result_lists, limit):
            results = []
            for group in result_lists:
                results.extend(group)
            return results[:limit]

    retriever = HybridRetriever(CandidateSearch(), CandidateSearch(), Fusion())
    results = retriever.search("What do I need to study in Poland?", limit=5)

    assert [chunk["chunk_id"] for chunk in results] == ["poland"]


def test_visa_answer_does_not_relabel_insurance_coverage_as_funds():
    chunks = [{
        "chunk_id": "poland-visa",
        "text": "Poland visa: travel insurance coverage €30,000 for Schengen; proof of funds is separate.",
        "metadata": {"source": "guide.pdf", "page": 32, "country": "Poland"},
    }]
    generator, _ = make_generator(
        chunks,
        "Poland visa requires financial proof of €30,000.",
    )

    result = generator.generate("What are the visa requirements for Poland?")

    assert "financial proof of €30,000" not in result["answer"].lower()


def test_poland_study_requirements_do_not_use_germany_language_formatter():
    chunks = [{
        "chunk_id": "poland-profile",
        "text": "Poland: Bachelor's English requirements: IELTS 5.5–6.5.",
        "metadata": {"source": "guide.pdf", "page": 38, "country": "Poland"},
    }]
    generator, _ = make_generator(
        chunks,
        "Poland bachelor's English programs require IELTS 5.5–6.5.",
    )

    result = generator.generate("What do I need to study in Poland?")

    assert "IELTS 5.5–6.5" in result["answer"]
    assert "TOEFL around 85–87" not in result["answer"]
    assert "DSH-2" not in result["answer"]
    assert "Studienkolleg" not in result["answer"]



def test_poland_study_answer_adds_country_scoped_language_evidence_when_model_omits_it():
    chunks = [{
        "chunk_id": "poland-profile",
        "text": "Poland English bachelor's programs: IELTS 5.5-6.5.",
        "metadata": {"source": "guide.pdf", "page": 38, "country": "Poland"},
    }]
    generator, _ = make_generator(chunks, "Study costs vary by university.")

    result = generator.generate("What do I need to study in Poland?")

    assert "IELTS 5.5-6.5" in result["answer"]
    assert "TOEFL 85" not in result["answer"]
    assert "DSH-2" not in result["answer"]



def test_poland_study_retrieval_prefers_profile_language_over_visa_and_cost_chunks():
    chunks = [
        {
            "chunk_id": "guide.pdf_p32_c2",
            "text": "Poland visa checklist: e-Konsulat, passport, financial proof.",
            "metadata": {"source": "guide.pdf", "page": 32, "country": "Poland"},
        },
        {
            "chunk_id": "guide.pdf_p38_c6",
            "text": "Tuition: 2,000-5,500 EUR | Living: 330-900 EUR | Bachelor's English: IELTS 5.5-6.5 | Poland",
            "metadata": {"source": "guide.pdf", "page": 38, "country": "Poland"},
        },
        {
            "chunk_id": "guide.pdf_p33_c1",
            "text": "Poland living budget: 1,500-2,000 PLN per month.",
            "metadata": {"source": "guide.pdf", "page": 33, "country": "Poland"},
        },
    ]
    generator, _ = make_generator(chunks, "Tuition and living costs vary by university.")

    selected = generator._filter_context("What do I need to study in Poland?", chunks)
    result = generator.generate("What do I need to study in Poland?")

    assert [chunk["chunk_id"] for chunk in selected] == ["guide.pdf_p38_c6"]
    assert "IELTS 5.5-6.5" in result["answer"]
    assert "Tuition" not in result["answer"]
    assert "Living" not in result["answer"]
    assert "TOEFL 85" not in result["answer"]
    assert "DSH-2" not in result["answer"]


def test_spain_visa_numeric_labels_are_grounded_and_insurance_has_no_invented_amount():
    evidence = (
        "Visa application in Spain\n"
        "\u2022 BLS fee: approximately US$85; separate center fee may apply.\n"
        "\u2022 Financial proof: EUR 600/month, up to EUR 7,200.\n"
        "\u2022 University tuition payment proof; proof of 15 hours of study per week.\n"
        "\u2022 Health insurance from an accepted Spanish provider for the full period."
    )
    chunks = [{
        "chunk_id": "guide.pdf_p28_c2",
        "text": evidence,
        "metadata": {"source": "guide.pdf", "page": 28, "country": "Spain"},
    }]
    generator, _ = make_generator(
        chunks,
        "Visa fee: EUR 35. Financial proof: EUR 600/month. Health insurance: EUR 15.",
    )

    result = generator.generate("What are the visa requirements for Spain?")
    answer = result["answer"]

    assert "US$85" in answer
    assert "EUR 600/month" in answer
    assert "EUR 7,200" in answer
    assert "EUR 35" not in answer
    assert "EUR 15" not in answer
    assert "health insurance" in answer.casefold()


def test_arabic_spain_visa_numeric_labels_keep_the_source_currencies():
    evidence = (
        "Visa application in Spain\n"
        "\u2022 BLS fee: approximately US$85.\n"
        "\u2022 Financial proof: EUR 600/month, up to EUR 7,200.\n"
        "\u2022 Health insurance from an accepted Spanish provider for the full period."
    )
    chunks = [{
        "chunk_id": "guide.pdf_p28_c2",
        "text": evidence,
        "metadata": {"source": "guide.pdf", "page": 28, "country": "Spain"},
    }]
    generator, _ = make_generator(
        chunks,
        "\u0631\u0633\u0648\u0645 \u0627\u0644\u062a\u0623\u0634\u064a\u0631\u0629 35 \u064a\u0648\u0631\u0648. "
        "\u0627\u0644\u0625\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a 600 \u064a\u0648\u0631\u0648 \u0634\u0647\u0631\u064a\u0627. "
        "\u0627\u0644\u062a\u0623\u0645\u064a\u0646 \u0627\u0644\u0635\u062d\u064a 15 \u064a\u0648\u0631\u0648."
    )

    result = generator.generate(
        "\u0627\u0644\u0641\u064a\u0632\u0627 \u0628\u062a\u062d\u062a\u0627\u062c \u0627\u064a\u0647 \u0641\u064a \u0625\u0633\u0628\u0627\u0646\u064a\u0627\u061f"
    )
    answer = result["answer"]

    assert "US$85" in answer
    assert "EUR 600/month" in answer
    assert "EUR 7,200" in answer
    assert "35 \u064a\u0648\u0631\u0648" not in answer
    assert "15 \u064a\u0648\u0631\u0648" not in answer
    assert "Health insurance" in answer


def test_italy_document_filter_keeps_checklist_and_separates_financial_proof():
    checklist = (
        "Italy\n"
        "\u2022 Health/travel insurance for the full period.\n"
        "\u2022 Documents: passport; university registration letter; mandatory Universitaly pre-enrolment; "
        "CIMEA or Declaration of Value; previous certificates authenticated and translated; B2; "
        "confirmed accommodation; family registration; return ticket.\n"
        "\u2022 Financial proof: EUR 10,179.85 and original six-month bank statements.\n"
        "After arrival: apply for residence permit within 8 days.\n"
        "Living and accommodation: monthly costs vary."
    )
    chunks = [{
        "chunk_id": "guide.pdf_p27_c1",
        "text": checklist,
        "metadata": {"source": "guide.pdf", "page": 27, "country": "Italy"},
    }]
    generator, _ = make_generator(chunks, "Italy documents include a passport.")

    selected = generator._filter_context(
        "What documents are required for studying in Italy?", chunks
    )
    answer = selected[0]["text"]

    for item in ("passport", "Universitaly", "CIMEA", "Declaration of Value", "B2", "insurance", "bank statements"):
        assert item.casefold() in answer.casefold()
    assert "Financial proof (separate)" in answer
    assert "After arrival" not in answer
    assert "Living and accommodation" not in answer
    assert "residence permit within 8 days" not in answer


def test_italy_arabic_document_question_is_classified_and_filters_matrix_noise():
    chunks = [
        {"chunk_id": "guide.pdf_p27_c1", "text":
         "Travel medical insurance EUR 30,000 for the full period.\n"
         "• Documents: passport; university registration letter; confirmed accommodation; "
         "Universitaly pre-enrolment; B2 certificate; previous certificates translated.",
         "metadata": {"source": "guide.pdf", "page": 27, "country": "Italy"}},
        {"chunk_id": "guide.pdf_p26_c2", "text":
         "• Universitaly pre-enrolment is mandatory and must be approved by the university.\n"
         "• The certificate must include CIMEA verification or Declaration of Value.\n"
         "• Admission tests and the academic calendar vary by university.\n"
         "Visa: financial proof EUR 10,179.85 with original six-month bank statements.",
         "metadata": {"source": "guide.pdf", "page": 26, "country": "Italy"}},
        {"chunk_id": "guide.pdf_p38_c3", "text":
         "Italy language: bachelor's Italian B2; master's English B2 | tuition and costs.",
         "metadata": {"source": "guide.pdf", "page": 38, "country": "Italy"}},
    ]
    generator, _ = make_generator(chunks, "Passport, admission letter, and B2.")
    query = (
        "\u0627\u064a\u0647 \u0627\u0644\u0648\u0631\u0642 \u0627\u0644\u0645\u0637\u0644\u0648\u0628 "
        "\u0644\u0644\u062f\u0631\u0627\u0633\u0629 \u0641\u064a \u0625\u064a\u0637\u0627\u0644\u064a\u0627\u061f"
    )

    assert generator._classify_question(query) == "documents"
    selected = generator._filter_context(query, chunks)
    content = "\n".join(chunk["text"] for chunk in selected)

    assert [chunk["chunk_id"] for chunk in selected] == [
        "guide.pdf_p27_c1", "guide.pdf_p26_c2"
    ]
    assert "Universitaly" in content
    assert "CIMEA" in content
    assert "financial proof (separate)" in content.casefold()
    assert "Admission tests" not in content
    assert "language: bachelor's" not in content


def test_english_poland_study_answer_rewrites_arabic_evidence_and_keeps_ielts():
    chunk = {
        "chunk_id": "guide.pdf_p38_c6",
        "text": "\u0644\u063a\u0629 \u0627\u0644\u0628\u0643\u0627\u0644\u0648\u0631\u064a\u0648\u0633: IELTS 5.5\u20136.5",
        "metadata": {"source": "guide.pdf", "page": 38, "country": "Poland"},
    }
    llm = SequenceLLM(
        "The requirements are different by university.",
        "For bachelor's programs taught in English, Poland's guide lists IELTS 5.5\u20136.5. (p. 38)",
    )
    generator = AnswerGenerator(Retriever([chunk]), PromptBuilder(), llm)

    result = generator.generate("What do I need to study in Poland?")

    assert "IELTS 5.5\u20136.5" in result["answer"]
    assert "bachelor's programs" in result["answer"]
    assert not any("\u0600" <= char <= "\u06ff" for char in result["answer"])
    assert "IELTS 5.5\u20136.5" in llm.prompts[-1]
    assert "Do not include visa" in llm.prompts[-1]
    assert "guide.pdf_p38_c6" not in result["answer"]
    assert result["sources"] == [{"source": "guide.pdf", "page": 38}]


def test_english_arabic_evidence_uses_one_generation_call_for_translation():
    class CountingLLM:
        def __init__(self):
            self.prompts = []

        def generate(self, prompt):
            self.prompts.append(prompt)
            return "For bachelor's programs taught in English, Poland lists IELTS 5.5–6.5. (p. 38)"

    llm = CountingLLM()
    chunk = {
        "chunk_id": "guide.pdf_p38_c6",
        "text": "\u0644\u063a\u0629 \u0627\u0644\u0628\u0643\u0627\u0644\u0648\u0631\u064a\u0648\u0633: English IELTS 5.5-6.5",
        "metadata": {"source": "guide.pdf", "page": 38, "country": "Poland"},
    }
    generator = AnswerGenerator(Retriever([chunk]), PromptBuilder(), llm)

    result = generator.generate("What do I need to study in Poland?")

    assert len(llm.prompts) == 1
    assert llm.prompts[0].startswith("Rewrite the answer in English only.")
    assert "IELTS 5.5-6.5" in llm.prompts[0]
    assert "IELTS 5.5–6.5" in result["answer"]
    assert not any("\u0600" <= char <= "\u06ff" for char in result["answer"])


@pytest.mark.parametrize(
    ("query", "translated"),
    [
        (
            "What are the visa requirements for Spain?",
            "Visa fee: approximately USD 85, plus the BLS center fee.\n"
            "Financial proof: EUR 600 per month, up to EUR 7,200.\n"
            "Health insurance: accepted Spanish provider for the full period; no amount is stated.\n"
            "Tuition payment proof and at least 15 hours of study per week are required. (p. 28) (p. 38)",
        ),
        (
            "What documents are required for studying in Italy?",
            "Documents: passport, university registration letter, mandatory Universitaly pre-enrolment, "
            "CIMEA verification or Declaration of Value, authenticated and translated prior certificates, "
            "B2 language certificate, confirmed accommodation, family registration, return ticket, and health/travel insurance.\n"
            "Financial proof (separate): EUR 10,179.85 for the year and original stamped bank statements for six months. (p. 26) (p. 27)",
        ),
        (
            "What are the visa requirements for Poland?",
            "Apply for the national D visa through e-Konsulat. Submit the passport and photographs, "
            "accommodation proof, EUR 30,000 travel insurance, original university admission letter, "
            "tuition payment proof, language certificate, travel history where applicable, recognition decision, "
            "and translated documents. Financial proof: PLN 75 per day plus PLN 2,500 if there is no return ticket; "
            "Egyptian bank statements are not accepted. (p. 32)",
        ),
    ],
)
def test_english_checklist_answers_translate_source_and_preserve_country_facts(query, translated):
    if "Spain" in query:
        chunks = [{
            "chunk_id": "guide.pdf_p28_c2",
            "text": "Spain: \u0627\u0644\u062a\u0623\u0634\u064a\u0631\u0629 \u0645\u0646 \u0627\u0644\u0642\u0627\u0647\u0631\u0629\n"
                    "\u2022 BLS: \u0631\u0633\u0648\u0645 \u062d\u0648\u0627\u0644\u064a 85 \u062f\u0648\u0644\u0627\u0631.\n"
                    "\u2022 \u0625\u062b\u0628\u0627\u062a \u0645\u0627\u0644\u064a 600 \u064a\u0648\u0631\u0648/\u0634\u0647\u0631.\n"
                    "\u2022 \u062a\u0623\u0645\u064a\u0646 \u0635\u062d\u064a \u0645\u0646 \u0645\u0632\u0648\u062f \u0645\u0639\u062a\u0645\u062f \u0644\u0643\u0627\u0645\u0644 \u0627\u0644\u0645\u062f\u0629.\n"
                    "\u2022 \u0625\u062b\u0628\u0627\u062a \u062f\u0641\u0639 \u0627\u0644\u062c\u0627\u0645\u0639\u0629 \u0648\u062f\u0631\u0627\u0633\u0629 15 \u0633\u0627\u0639\u0629 \u0623\u0633\u0628\u0648\u0639\u064a\u0627.",
            "metadata": {"source": "guide.pdf", "page": 28, "country": "Spain"},
        }, {
            "chunk_id": "guide.pdf_p38_c4",
            "text": "Spain | \u0627\u0644\u0625\u062b\u0628\u0627\u062a \u0627\u0644\u0645\u0627\u0644\u064a \u0644\u0644\u062a\u0623\u0634\u064a\u0631\u0629: 600 \u064a\u0648\u0631\u0648/\u0634\u0647\u0631 (\u062d\u062f \u0623\u0642\u0635\u0649 7,200)",
            "metadata": {"source": "guide.pdf", "page": 38, "country": "Spain"},
        }]
        bad = "Visa fee EUR 35. Financial proof EUR 600/month. Health insurance EUR 15."
    elif "Italy" in query:
        chunks = [{
            "chunk_id": "guide.pdf_p27_c1",
            "text": "\u2022 \u062a\u0623\u0645\u064a\u0646 \u0633\u0641\u0631 \u0637\u0628\u064a 30,000 \u064a\u0648\u0631\u0648.\n"
                    "\u2022 \u0627\u0644\u0623\u0648\u0631\u0627\u0642: \u062c\u0648\u0627\u0632\u060c \u062e\u0637\u0627\u0628 \u062a\u0633\u062c\u064a\u0644 \u0627\u0644\u062c\u0627\u0645\u0639\u0629\u060c Universitaly\u060c B2\u060c \u0633\u0643\u0646 \u0645\u0624\u0643\u062f\u060c \u0648\u0634\u0647\u0627\u062f\u0627\u062a \u0645\u062a\u0631\u062c\u0645\u0629.",
            "metadata": {"source": "guide.pdf", "page": 27, "country": "Italy"},
        }, {
            "chunk_id": "guide.pdf_p26_c2",
            "text": "\u2022 Universitaly \u0625\u062c\u0628\u0627\u0631\u064a. CIMEA \u0623\u0648 Declaration of Value.\n"
                    "\u2022 \u0625\u062b\u0628\u0627\u062a \u0645\u0627\u0644\u064a 10,179.85 \u064a\u0648\u0631\u0648 \u0644\u0644\u0633\u0646\u0629 \u0648\u0643\u0634\u0648\u0641 \u062d\u0633\u0627\u0628 \u0623\u0635\u0644\u064a\u0629 6 \u0634\u0647\u0648\u0631.",
            "metadata": {"source": "guide.pdf", "page": 26, "country": "Italy"},
        }]
        bad = "Passport is required."
    else:
        chunks = [{
            "chunk_id": "guide.pdf_p32_c2",
            "text": "Poland national D visa via e-Konsulat.\n"
                    "\u2022 \u0627\u0644\u0623\u0648\u0631\u0627\u0642: \u062c\u0648\u0627\u0632 \u0648\u0635\u0648\u0631\u060c \u0625\u062b\u0628\u0627\u062a \u0633\u0643\u0646\u060c \u062a\u0623\u0645\u064a\u0646 30,000 \u064a\u0648\u0631\u0648\u060c \u062e\u0637\u0627\u0628 \u0642\u0628\u0648\u0644 \u0623\u0635\u0644\u064a\u060c \u0625\u062b\u0628\u0627\u062a \u062f\u0641\u0639 \u0627\u0644\u0645\u0635\u0627\u0631\u064a\u0641\u060c \u0634\u0647\u0627\u062f\u0629 \u0644\u063a\u0629\u060c \u0633\u062c\u0644 \u0645\u0633\u0627\u0641\u0631\u064a\u0646\u060c \u0642\u0631\u0627\u0631 \u0627\u0639\u062a\u0631\u0627\u0641\u060c \u0648\u062a\u0631\u062c\u0645\u0629.\n"
                    "\u2022 \u0625\u062b\u0628\u0627\u062a \u0645\u0627\u0644\u064a: 75 \u0632\u0644\u0648\u062a\u064a \u0644\u0643\u0644 \u064a\u0648\u0645 + 2,500 \u0632\u0644\u0648\u062a\u064a \u0628\u062f\u0648\u0646 \u062a\u0630\u0643\u0631\u0629 \u0639\u0648\u062f\u0629. \u0643\u0634\u0648\u0641 \u0627\u0644\u0628\u0646\u0648\u0643 \u0627\u0644\u0645\u0635\u0631\u064a\u0629 \u0645\u0634 \u0645\u0642\u0628\u0648\u0644\u0629.",
            "metadata": {"source": "guide.pdf", "page": 32, "country": "Poland"},
        }]
        bad = "Visa: 15."

    llm = SequenceLLM(bad, translated)
    generator = AnswerGenerator(Retriever(chunks), PromptBuilder(), llm)
    result = generator.generate(query)
    answer = result["answer"]

    assert " ".join(answer.split()) == " ".join(translated.split())
    assert not any("\u0600" <= char <= "\u06ff" for char in answer)
    assert "Evidence:" in llm.prompts[-1]
    assert not any(term in answer for term in ("Sperrkonto", "VIDEX", "TLScontact", "Studienkolleg", "DSH-2", "APS"))


@pytest.mark.parametrize(
    ("query", "answer", "expected_style"),
    [
        ("ما هي متطلبات تأشيرة إسبانيا؟", "Visa requirements are listed in the guide.", "Modern Standard Arabic"),
        ("الفيزا بتحتاج ايه في إسبانيا؟", "Visa requirements are listed in the guide.", "natural Egyptian Arabic"),
    ],
)
def test_arabic_rewrite_uses_msa_or_egyptian_style_and_retains_page_citation(query, answer, expected_style):
    chunk = {
        "chunk_id": "guide.pdf_p28_c2",
        "text": "Spain visa fee: USD 85.",
        "metadata": {"source": "guide.pdf", "page": 28, "country": "Spain"},
    }
    translated = (
        "\u0645\u062a\u0637\u0644\u0628\u0627\u062a \u0627\u0644\u062a\u0623\u0634\u064a\u0631\u0629: \u0627\u0644\u0631\u0633\u0648\u0645 85 \u062f\u0648\u0644\u0627\u0631\u064b\u0627 \u0623\u0645\u0631\u064a\u0643\u064a\u064b\u0627. (p. 28)"
        if expected_style == "Modern Standard Arabic"
        else "\u0627\u0644\u0641\u064a\u0632\u0627 \u0631\u0633\u0648\u0645\u0647\u0627 85 \u062f\u0648\u0644\u0627\u0631. (p. 28)"
    )
    llm = SequenceLLM(translated)
    generator = AnswerGenerator(Retriever([chunk]), PromptBuilder(), llm)

    result = generator._rewrite_answer_in_requested_language(
        query, answer, [chunk]
    )

    assert result == translated
    assert "(p. 28)" in result
    assert generator._query_arabic_variant(query) == (
        "msa" if expected_style == "Modern Standard Arabic" else "egyptian"
    )


def test_poland_visa_filter_drops_page33_and_keeps_the_complete_page32_checklist():
    checklist = (
        "Poland visa application from Cairo through e-Konsulat\n"
        "\u2022 Documents: passport and photographs; accommodation proof; travel insurance EUR 30,000; "
        "original admission letter; tuition payment proof; language certificate; travel history; "
        "recognition decision; translated documents.\n"
        "\u2022 Financial proof: 75 PLN per day plus 2,500 PLN without a return ticket; Egyptian bank statements are not accepted."
    )
    continuation = (
        "After arrival: temporary residence proof 1,010 PLN per month.\n"
        "Living costs: 1,500-2,000 PLN monthly; work and post-study rules."
    )
    chunks = [
        {"chunk_id": "guide.pdf_p32_c2", "text": checklist,
         "metadata": {"source": "guide.pdf", "page": 32, "country": "Poland"}},
        {"chunk_id": "guide.pdf_p33_c1", "text": continuation,
         "metadata": {"source": "guide.pdf", "page": 33, "country": "Poland"}},
    ]
    generator, _ = make_generator(chunks, "Visa: 15 days.")

    selected = generator._filter_context("What are the visa requirements for Poland?", chunks)

    assert [chunk["chunk_id"] for chunk in selected] == ["guide.pdf_p32_c2"]
    answer = selected[0]["text"]
    assert "e-Konsulat" in answer
    assert "75 PLN per day" in answer
    assert "2,500 PLN" in answer
    assert "After arrival" not in answer
    assert "1,010 PLN" not in answer
    assert "Living costs" not in answer


def test_poland_visa_incomplete_numeric_answer_falls_back_to_full_checklist_evidence():
    checklist = (
        "Poland national D visa via e-Konsulat. Documents: passport and photographs, "
        "accommodation proof, travel insurance €30,000 valid in Schengen, financial proof: "
        "75 PLN per day plus 2,500 PLN without a return ticket; Egyptian bank statements "
        "are not accepted. Original university admission letter, tuition payment proof, "
        "language certificate, travel history certificate where applicable, recognition "
        "decision, and translated documents are required. Decision within 15 days up to 30."
    )
    chunks = [{
        "chunk_id": "poland-visa",
        "text": checklist,
        "metadata": {"source": "guide.pdf", "page": 32, "country": "Poland"},
    }]
    generator, _ = make_generator(chunks, "Visa: 15.")

    result = generator.generate("What are the visa requirements for Poland?")
    answer = result["answer"]

    for required in (
        "e-Konsulat", "passport", "photographs", "accommodation", "30,000",
        "75 PLN per day", "2,500 PLN", "Egyptian bank statements",
        "admission letter", "tuition payment", "language certificate",
        "travel history", "recognition decision", "translated documents",
    ):
        assert required.casefold() in answer.casefold()
    assert "Sperrkonto" not in answer
    assert "VIDEX" not in answer
    assert "TLScontact" not in answer


def test_spain_visa_incomplete_answer_falls_back_with_fee_and_funds_units_labeled():
    evidence = (
        "Spain student visa fee: approximately $85. Financial proof: €600 per month, "
        "up to €7,200. University tuition payment proof is required before applying. "
        "Proof of 15 hours of study and health insurance from an accepted Spanish "
        "provider for the full period are required."
    )
    chunks = [{
        "chunk_id": "spain-visa",
        "text": evidence,
        "metadata": {"source": "guide.pdf", "page": 28, "country": "Spain"},
    }]
    generator, _ = make_generator(chunks, "The visa costs 85 euros.")

    result = generator.generate("What are the visa requirements for Spain?")
    answer = result["answer"]

    for required in (
        "$85", "€600 per month", "€7,200", "tuition payment proof",
        "15 hours", "health insurance", "accepted Spanish provider",
    ):
        assert required.casefold() in answer.casefold()
    assert "Sperrkonto" not in answer
    assert "TLScontact" not in answer


def test_spain_formatter_uses_money_cap_not_month_count_and_keeps_arabic_outputs():
    chunks = [{
        "chunk_id": "spain-visa",
        "text": (
            "Spain student visa fee: approximately $85. Financial proof: \u20ac600 per month, "
            "up to \u20ac7,200; the rule covers up to 12 months. University tuition payment "
            "proof is required before applying. Proof of at least 15 hours per week. "
            "Health insurance from an accepted Spanish provider for the full period."
        ),
        "metadata": {"source": "guide.pdf", "page": 28},
    }]
    generator, _ = make_generator(chunks)
    english = generator._format_source_checklist(
        "What are the visa requirements for Spain?", chunks
    )
    msa = generator._format_source_checklist(
        "\u0645\u0627 \u0645\u062a\u0637\u0644\u0628\u0627\u062a \u062a\u0623\u0634\u064a\u0631\u0629 \u0625\u0633\u0628\u0627\u0646\u064a\u0627\u061f",
        chunks,
    )
    egyptian = generator._format_source_checklist(
        "\u0627\u0644\u0641\u064a\u0632\u0627 \u0628\u062a\u062d\u062a\u0627\u062c \u0625\u064a\u0647 \u0641\u064a \u0625\u0633\u0628\u0627\u0646\u064a\u0627\u061f",
        chunks,
    )

    assert "\u20ac600 per month" in english
    assert "\n-\n" not in english
    assert "- Tuition payment proof:" in english
    assert "\u20ac7,200" in english
    assert "\u20ac12 (EUR)" not in english
    assert "12 months" in english
    assert "7,200" in msa
    assert "\u0634\u0647\u0631\u064a\u064b\u0627" in msa
    assert "7,200" in egyptian
    assert "??" not in egyptian

def test_spain_visa_coverage_detects_ocr_line_breaks_and_rejects_missing_tuition_or_study_hours():
    evidence = (
        "التأشيرة من القاهرة • رسوم حوالي 85 دوالر.\n"
        "إثبات مالي 600\nيورو شهريا بحد أقصى 7,200.\n"
        "إثبات دفع مصاريف الجامعة قبل التقديم، وإثبات دراسة 15\nساعة أسبوعيا على األقل.\n"
        "تأمين صحي من شركة معتمدة في إسبانيا لكل المدة."
    )
    chunks = [{"text": evidence, "metadata": {"source": "guide.pdf", "page": 28}}]
    generator = AnswerGenerator(Retriever(chunks), PromptBuilder(), LLM())

    complete = (
        "Visa fee: approximately USD 85. Financial proof: EUR 600/month, up to EUR 7,200. "
        "Tuition payment proof is required before applying. Proof of at least 15 hours of "
        "study per week is required. Health insurance from an approved Spanish provider "
        "is required for the full period."
    )
    assert generator._checklist_answer_is_complete(complete, chunks, "visa")
    assert not generator._checklist_answer_is_complete(
        complete.replace("up to EUR 7,200", "up to EUR 7,200 per month"),
        chunks,
        "visa",
    )
    assert not generator._checklist_answer_is_complete(
        complete.replace("Tuition payment proof is required before applying. ", ""),
        chunks,
        "visa",
    )
    assert not generator._checklist_answer_is_complete(
        complete.replace("Proof of at least 15 hours of study per week is required. ", ""),
        chunks,
        "visa",
    )


def test_italy_documents_fallback_includes_pre_enrolment_qualification_and_financial_records():
    evidence = (
        "Italy documents: passport; university admission/registration letter; mandatory "
        "Universitaly pre-enrolment; CIMEA comparability and verification or Declaration "
        "of Value; previous education certificates authenticated and translated; B2 "
        "language certificate; confirmed accommodation; health/travel insurance; "
        "financial proof of €10,179.85 and original bank statements for six months; "
        "family registration certificate and return flight ticket."
    )
    chunks = [{
        "chunk_id": "italy-documents",
        "text": evidence,
        "metadata": {"source": "guide.pdf", "page": 27, "country": "Italy"},
    }]
    generator, _ = make_generator(chunks, "Italy requires a passport and admission letter.")

    result = generator.generate("What documents are required for studying in Italy?")
    answer = result["answer"]

    for required in (
        "Universitaly", "CIMEA", "Declaration of Value", "authenticated",
        "translated", "B2", "accommodation", "insurance", "€10,179.85",
        "bank statements for six months", "family registration", "flight ticket",
    ):
        assert required.casefold() in answer.casefold()
    assert "Sperrkonto" not in answer
    assert "VIDEX" not in answer
    assert "APS" not in answer
