"""One place that turns configuration into AI components (created on first use)."""
from flask import current_app

from ..adapters.embeddings import LexicalEmbedder, SentenceTransformerEmbedder
from ..adapters.llm import build_llm
from ..adapters.ocr import TesseractOCR
from ..adapters.vectorstore import ChromaStore


def _cached(name, build):
    if name not in current_app.extensions:
        current_app.extensions[name] = build()
    return current_app.extensions[name]


def embedder():
    config = current_app.config
    return _cached("embedder", lambda: (
        SentenceTransformerEmbedder(config["EMBEDDING_MODEL"])
        if config["EMBEDDINGS"] == "sentence-transformers" else LexicalEmbedder()))


def vector_store():
    config = current_app.config
    return _cached("vectors", lambda: ChromaStore(
        f"{config['CHROMA_COLLECTION']}-{embedder().name}",
        url=config["CHROMA_URL"], path=config["CHROMA_PATH"]))


def ocr():
    return _cached("ocr", lambda: TesseractOCR(current_app.config["OCR_LANGUAGES"]))


def llm():
    return _cached("llm", lambda: build_llm(current_app.config))
