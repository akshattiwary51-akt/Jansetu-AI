"""ChromaDB index. It is derived data: PostgreSQL holds the chunk text and can rebuild it."""
from urllib.parse import urlparse

import chromadb
from chromadb.config import Settings


class ChromaStore:
    def __init__(self, collection: str, *, url: str = "", path: str = ""):
        settings = Settings(anonymized_telemetry=False)
        if url:
            parsed = urlparse(url)
            self.client = chromadb.HttpClient(host=parsed.hostname, port=parsed.port or 8000,
                                              settings=settings)
        elif path:
            self.client = chromadb.PersistentClient(path=path, settings=settings)
        else:
            self.client = chromadb.EphemeralClient(settings=settings)
        self.name = collection

    @property
    def collection(self):
        # Looked up on every use: another process (reset, reindex) may have recreated it.
        return self.client.get_or_create_collection(
            self.name, embedding_function=None, configuration={"hnsw": {"space": "cosine"}})

    def add(self, ids: list[int], vectors: list[list[float]], document_id: int) -> None:
        if ids:
            self.collection.upsert(ids=[str(i) for i in ids], embeddings=vectors,
                                   metadatas=[{"doc": document_id}] * len(ids))

    def query(self, vector: list[float], document_ids: list[int], limit: int = 12):
        """Returns (chunk id, cosine similarity) pairs."""
        if not document_ids:
            return []
        result = self.collection.query(query_embeddings=[vector], n_results=limit,
                                       where={"doc": {"$in": document_ids}})
        return [(int(i), 1.0 - d) for i, d in zip(result["ids"][0], result["distances"][0],
                                                  strict=True)]

    def clear(self) -> None:
        self.collection  # noqa: B018 (make sure it exists)
        self.client.delete_collection(self.name)
