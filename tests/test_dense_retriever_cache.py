from src.retrieval.dense_retriever import DenseRetriever


class CountingEmbeddingService:
    def __init__(self):
        self.calls = []

    def generate_embedding(self, text):
        self.calls.append(text)
        return [float(len(text)), 1.0]


class RecordingVectorStore:
    def __init__(self):
        self.embeddings = []

    def search(self, query_embedding, limit, source=None):
        self.embeddings.append(list(query_embedding))
        query_embedding[0] = -1.0  # A consumer must not mutate the cached value.
        return []


def test_dense_retriever_reuses_exact_query_embedding_without_reusing_results():
    embedding_service = CountingEmbeddingService()
    vector_store = RecordingVectorStore()
    retriever = DenseRetriever(embedding_service, vector_store)

    retriever.search("What are Italy's tuition fees?", source="guide.pdf")
    retriever.search("What are Italy's tuition fees?", source="guide.pdf")

    assert embedding_service.calls == ["What are Italy's tuition fees?"]
    assert vector_store.embeddings == [[30.0, 1.0], [30.0, 1.0]]


def test_dense_retriever_does_not_mix_embeddings_between_queries():
    embedding_service = CountingEmbeddingService()
    vector_store = RecordingVectorStore()
    retriever = DenseRetriever(embedding_service, vector_store)

    retriever.search("Study in Italy")
    retriever.search("Study in Poland")

    assert embedding_service.calls == ["Study in Italy", "Study in Poland"]
    assert vector_store.embeddings == [[14.0, 1.0], [15.0, 1.0]]
