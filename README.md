# Study Abroad RAG — Arabic & English Question Answering

A Retrieval-Augmented Generation (RAG) system that answers questions in Arabic and English about one document: the study-abroad guide in `knowledge/documents/guide.pdf`, which covers seven countries.

> **Read [HANDOVER.md](HANDOVER.md) before using this system.** It covers accuracy, licences, security, backup and maintenance. In short: answers need human review, the system must not be exposed to the internet, and commercial use is blocked until the Qwen and PyMuPDF licences are settled.

The system combines dense and sparse retrieval, vector search, and locally hosted language models to provide relevant answers while preserving document references.

## Key Features

- **Reviewed Answers First:** The guide's own 46 questions have stored answers with page numbers. A visitor's question is compared with them, the three nearest are offered, and the chosen answer is shown without any model writing it.
- **Country Facts:** A question that names a country gets a stored answer or the nearest of 249 stored facts about that country.
- **Guide Browser:** All 46 questions can be opened by topic.
- **Bilingual Question Answering:** Supports Arabic and English queries and answers.
- **PDF Processing:** Extracts, cleans, reconstructs, and chunks PDF content.
- **Hybrid Retrieval:** Combines BM25 keyword search with dense vector retrieval.
- **Reciprocal Rank Fusion (RRF):** Combines retrieval results to improve relevance.
- **Vector Database:** Stores document embeddings and metadata in Qdrant.
- **Source Tracking:** Retains document names and page numbers for retrieved content.
- **Local AI Models:** Uses Ollama to run embedding and language models locally.
- **Budget Estimation:** Includes budget extraction and calculation components.
- **REST API:** Provides question-answering functionality through FastAPI.
- **Web Interface:** A Streamlit page in Arabic and English.

## Architecture

```mermaid
flowchart TD
    A[PDF Documents] --> B[PDF Loading]
    B --> C[Text Reconstruction]
    C --> D[Text Cleaning]
    D --> E[Chunking]
    E --> F[BGE-M3 Embeddings]
    F --> G[(Qdrant Vector Database)]
    E --> H[BM25 Index]

    U[User Question] --> I[Query Processing]
    I --> J[Dense Retrieval]
    I --> K[BM25 Retrieval]
    G --> J
    H --> K
    J --> L[RRF Fusion]
    K --> L
    L --> M[Relevant Context]
    M --> N[Prompt Builder]
    U --> N
    N --> O[Qwen2.5 LLM]
    O --> P[Answer Generation]
    P --> Q[Answer and Sources]
```

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| Embedding Model | BGE-M3 |
| Language Model | Qwen2.5 3B Instruct |
| Model Runtime | Ollama |
| Vector Database | Qdrant |
| Sparse Retrieval | BM25 |
| Dense Retrieval | Vector Similarity Search |
| Result Fusion | Reciprocal Rank Fusion |
| API Framework | FastAPI |
| Web Interface | Streamlit |
| PDF Processing | PyMuPDF |
| Testing | Pytest |

## Project Structure

```text
rag-system/
│
├── knowledge/
│   └── documents/
│       └── guide.pdf
│
├── src/
│   ├── api/
│   │   └── main.py
│   │
│   ├── embeddings/
│   │   ├── base.py
│   │   ├── embedding_service.py
│   │   └── ollama_provider.py
│   │
│   ├── generation/
│   │   ├── answer_generator.py
│   │   ├── budget_calculator.py
│   │   ├── budget_extractor.py
│   │   ├── guide_facts.py           # stored country facts
│   │   ├── guide_questions.py       # the 46 questions and nearest facts
│   │   ├── guide_questions_data/    # their texts and search vectors
│   │   ├── ollama_llm.py
│   │   └── prompt_builder.py
│   │
│   ├── retrieval/
│   │   ├── bm25_retriever.py
│   │   ├── dense_retriever.py
│   │   ├── hybrid_retriever.py
│   │   └── reranker.py
│   │
│   ├── vector_store/
│   │   └── qdrant_store.py
│   │
│   ├── application.py
│   ├── chunker.py
│   ├── ingestion_pipeline.py
│   ├── pdf_loader.py
│   ├── pdf_text_reconstructor.py
│   └── text_cleaner.py
│
├── tests/
│   └── guide_index_snapshot.json   # approved copy of the guide's text
├── ui.py                            # web interface
├── load_guide_index.py              # loads the approved copy into Qdrant
├── rebuild_guide_questions.py       # run after editing a stored answer
├── compose.yaml                     # Qdrant
├── requirements.txt
├── HANDOVER.md
└── README.md
```

## Getting Started

Tested on Windows 11 with Python 3.12.10, Qdrant 1.20.0 and Ollama 0.40.23. Other systems have not been tested. Run every command from the project folder.

### 1. Get the Project

Unpack the delivered files, or clone the repository and check out the delivered version.

### 2. Create a Virtual Environment

Python 3.12 or later is required. If several versions are installed, use `py -3.12 -m venv .venv` instead.

```powershell
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 4. Set Up Ollama Models

Install [Ollama](https://ollama.com/), make sure it is running, and download the two models (about 3 GB):

```powershell
ollama pull bge-m3
ollama pull qwen2.5:3b-instruct
```

### 5. Start Qdrant

With Docker running:

```powershell
docker compose up -d
```

Qdrant must run on the same computer as the API, at `http://127.0.0.1:6333`.

### 6. Load the Guide (once)

```powershell
python load_guide_index.py
```

This loads the approved copy of the guide into an empty Qdrant and checks it. If Qdrant already holds data, it changes nothing.

**Do not process `guide.pdf` again, in code or through `POST /ingest`.** The current code splits the PDF differently from the approved copy, and 18 of the 257 facts used in answers would no longer be found.

### 7. Run the System

In one terminal, start the API:

```powershell
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, start the web interface:

```powershell
python -m streamlit run ui.py --server.address 127.0.0.1
```

| Address | What it is |
|---|---|
| `http://127.0.0.1:8501` | Web interface |
| `http://127.0.0.1:8000/health` | Status; `documents_count` should be 66 |
| `http://127.0.0.1:8000/docs` | API documentation |

### 8. Stop the System

Press `Ctrl+C` in both terminals, then stop Qdrant. The loaded guide is kept:

```powershell
docker compose stop
```

## API Usage

### Health Check

```http
GET /health
```

Returns the application initialization status and the number of stored document chunks.

### Ask a Question

```http
POST /ask
```

Request body:

```json
{
  "question": "What are the admission requirements?"
}
```

Example response:

```json
{
  "answer": "The answer generated from the retrieved document context.",
  "sources": [],
  "budget_estimates": null,
  "tuition_estimate": null
}
```

### Stored Questions

| Endpoint | Purpose |
|---|---|
| `GET /guide-questions?language=ar` | The 46 questions by topic |
| `POST /guide-questions/match` | For `{"question", "language"}`: a stored answer or the nearest facts, and up to three similar questions |
| `POST /guide-questions/answer` | For `{"id", "language", "question"}`: the stored answer, limited to the countries named in `question` |

None of these uses the language model.

In `POST /ask`, `sources` is always empty for public requests; page numbers, when available, are part of the answer text. The budget fields depend on the question.

## Testing

```powershell
python -m pytest
```

These tests check the code. They do not measure how accurate the answers are; see [HANDOVER.md](HANDOVER.md).

## Author

**Rawda Elsayed**

- GitHub: [RawdaElsayed123](https://github.com/RawdaElsayed123)
- LinkedIn: [Rawda Elsayed](https://www.linkedin.com/in/rawda-elsayed-0b7b33333/)

---

*Built to explore practical applications of Retrieval-Augmented Generation, hybrid information retrieval, and bilingual AI systems.*
