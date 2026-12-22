# Bilingual RAG System — Arabic & English PDF Question Answering

A Retrieval-Augmented Generation (RAG) system that enables users to ask questions about PDF documents in Arabic and English and receive context-aware answers supported by document sources.

The system combines dense and sparse retrieval, vector search, and locally hosted language models to provide relevant answers while preserving document references.

## Key Features

- **Bilingual Question Answering:** Supports Arabic and English queries and answers.
- **PDF Processing:** Extracts, cleans, reconstructs, and chunks PDF content.
- **Hybrid Retrieval:** Combines BM25 keyword search with dense vector retrieval.
- **Reciprocal Rank Fusion (RRF):** Combines retrieval results to improve relevance.
- **Vector Database:** Stores document embeddings and metadata in Qdrant.
- **Source Tracking:** Retains document names and page numbers for retrieved content.
- **Local AI Models:** Uses Ollama to run embedding and language models locally.
- **Budget Estimation:** Includes budget extraction and calculation components.
- **REST API:** Provides question-answering functionality through FastAPI.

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
| PDF Processing | PyMuPDF, pypdf |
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
├── requirements.txt
└── README.md
```

## Getting Started

### 1. Clone the Repository

```bash
git clone https://github.com/RawdaElsayed123/study-abroad-rag.git
cd study-abroad-rag
```

### 2. Create a Virtual Environment

**Windows:**

```bash
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up Ollama Models

Install [Ollama](https://ollama.com/) and download the required models:

```bash
ollama pull bge-m3
ollama pull qwen2.5:3b-instruct
```

Make sure the Ollama service is running.

### 5. Start Qdrant

Qdrant is expected to be available locally at `http://127.0.0.1:6333`.

Using Docker:

```bash
docker run -p 127.0.0.1:6333:6333 -p 127.0.0.1:6334:6334 -v qdrant_storage:/qdrant/storage qdrant/qdrant
```

### 6. Ingest a PDF Document

The ingestion pipeline can be called programmatically:

```python
from src.application import RAGApplication

app = RAGApplication()
app.initialize()

result = app.ingest_pdf("knowledge/documents/guide.pdf")

print(result)
```

Over HTTP, `POST /ingest` is for administrators only. Set `STUDY_ABROAD_ADMIN_PASSWORD` on the API and send it as `Authorization: Bearer <password>`; until it is set, the endpoint refuses every upload.

The pipeline extracts the PDF content, creates chunks, generates embeddings, and stores them in Qdrant.

### 7. Run the API

```bash
uvicorn src.api.main:app --reload
```

The API will be available at:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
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

The returned sources and budget fields depend on the retrieved document content and generated result.

## Testing

Run the project tests using:

```bash
pytest
```

## Author

**Rawda Elsayed**

- GitHub: [RawdaElsayed123](https://github.com/RawdaElsayed123)
- LinkedIn: [Rawda Elsayed](https://www.linkedin.com/in/rawda-elsayed-0b7b33333/)

---

*Built to explore practical applications of Retrieval-Augmented Generation, hybrid information retrieval, and bilingual AI systems.*
