"""Embedding providers. `relevance` turns a retrieval hit into a 0..1 support score."""
import hashlib
import math
import re
from typing import Protocol

STOPWORDS = set("""a an and are be can do does for from get how i in is it me my of on or the
there to what when where which who will with you your need required about any please tell
service sample guideline""".split()) | set("क्या है के का की में से को और या मुझे मेरा लिए कैसे".split())


def terms(text: str) -> list[str]:
    words = re.findall(r"[^\s.,;:!?()\[\]\"'।/\-]+", text.lower())
    out = []
    for word in words:
        if word in STOPWORDS or len(word) < 2:
            continue
        if word.isascii() and len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(word)
    return out


class Embedder(Protocol):
    name: str
    def embed(self, texts: list[str]) -> list[list[float]]: ...
    def relevance(self, query: str, passage: str, similarity: float) -> float: ...


class LexicalEmbedder:
    """Hashed bag of words. Needs no model, but matches words, not meaning."""
    name = "lexical"
    size = 512

    def embed(self, texts):
        vectors = []
        for text in texts:
            vector = [0.0] * self.size
            for term in terms(text):
                bucket = int.from_bytes(hashlib.sha256(term.encode()).digest()[:4]) % self.size
                vector[bucket] += 1.0
            norm = math.sqrt(sum(v * v for v in vector))
            if not norm:
                vector[0], norm = 1.0, 1.0
            vectors.append([v / norm for v in vector])
        return vectors

    def relevance(self, query, passage, similarity):
        wanted = set(terms(query))
        return len(wanted & set(terms(passage))) / len(wanted) if wanted else 0.0


class SentenceTransformerEmbedder:
    """Optional (requirements-ai.txt). NOT exercised by the test suite."""

    def __init__(self, model: str):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model)
        self.name = "st-" + re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")[-40:]

    def embed(self, texts):
        return self.model.encode(texts, normalize_embeddings=True).tolist()

    def relevance(self, query, passage, similarity):
        return max(0.0, min(1.0, similarity))  # thresholds need tuning for the chosen model
