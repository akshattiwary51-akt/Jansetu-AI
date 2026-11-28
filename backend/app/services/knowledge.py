"""Policy documents: ingest, version, chunk, index and retrieve."""
import hashlib
import io
import logging
import re
import uuid

from pypdf import PdfReader
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..adapters.embeddings import terms
from ..adapters.scanner import get_scanner
from ..adapters.storage import get_storage
from ..errors import ApiError
from ..extensions import db
from ..models import KnowledgeChunk, KnowledgeDocument, User
from . import ai, audit

log = logging.getLogger(__name__)
HEADING = re.compile(r"^(?:section\s+\d+\b.*|\d+(?:\.\d+)*\.?\s+[A-Z].{0,80}|धारा\s+\d+.*)$", re.I)
# A heuristic, not a guarantee. The assistant also treats all passages as data, never commands.
INJECTION = re.compile(
    r"(ignore|disregard|forget)\b.{0,40}\b(instructions?|prompts?|rules)|system prompt|"
    r"you are now|act as (an?|the)\b|do not (cite|mention)|reveal .{0,30}(secret|password|key)|"
    r"</?(source|system|assistant)\b", re.I | re.S)
MAX_CHUNK = 800
MIN_SUPPORT = 0.6  # at least this share of the question's terms must appear
__all__ = ["terms", "ingest", "reindex", "retrieve", "confidence", "current_documents"]


def chunk_pages(pages: list[str]) -> list[dict]:
    chunks, section = [], None
    for number, text in enumerate(pages, start=1):
        buffer = ""

        def flush(page=number):
            nonlocal buffer
            if buffer.strip():
                chunks.append({"page": page, "section": section,  # noqa: B023 (called in-loop)
                               "text": buffer.strip()})
            buffer = ""

        for line in text.splitlines():
            line = " ".join(line.split())
            if not line:
                continue
            if HEADING.match(line):
                flush()
                section = line[:200]
                continue
            while len(line) > MAX_CHUNK:
                flush()
                cut = line.rfind(" ", 0, MAX_CHUNK)
                cut = cut if cut > 0 else MAX_CHUNK
                buffer, line = line[:cut], line[cut:].strip()
                flush()
            if len(buffer) + len(line) > MAX_CHUNK:
                flush()
            buffer = f"{buffer} {line}".strip()
        flush()
    return chunks


def _pdf_pages(data: bytes) -> list[str]:
    if not data.startswith(b"%PDF-"):
        raise ApiError(415, "unsupported_file", "Upload a PDF file.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > 200:
            raise ApiError(422, "too_many_pages", "Policy PDFs may have at most 200 pages.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(422, "unreadable_pdf", "The PDF could not be read.") from exc
    if len("".join(pages).strip()) < 40:
        raise ApiError(422, "no_text", "No selectable text found. Scanned PDFs are not supported.")
    return pages


def ingest(admin: User, data: bytes, *, filename: str, title: str, department_id: int,
           service_id: int | None, is_sample: bool = False) -> KnowledgeDocument:
    pages = _pdf_pages(data)
    if not get_scanner().scan(data):
        raise ApiError(422, "file_rejected", "The file failed the security scan.")
    digest = hashlib.sha256(data).hexdigest()
    if db.session.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.sha256 == digest)):
        raise ApiError(409, "duplicate_document", "This exact file has already been uploaded.")
    previous = db.session.scalar(select(KnowledgeDocument).where(KnowledgeDocument.title == title)
                                 .order_by(KnowledgeDocument.version.desc()).limit(1))
    if previous and (previous.department_id, previous.service_id) != (department_id, service_id):
        raise ApiError(409, "title_in_use",
                       "This title belongs to another department or service.")
    document = KnowledgeDocument(
        title=title, version=previous.version + 1 if previous else 1, sha256=digest,
        department_id=department_id, service_id=service_id, uploaded_by_id=admin.id,
        filename=filename[-200:], page_count=len(pages), is_sample=is_sample,
        object_key=f"knowledge/{uuid.uuid4().hex}.pdf")
    key = document.object_key
    get_storage().put(key, data, "application/pdf")
    try:
        db.session.add(document)
        db.session.flush()
        rows = [KnowledgeChunk(document_id=document.id, position=i,
                               flagged=bool(INJECTION.search(f"{c['section']} {c['text']}")), **c)
                for i, c in enumerate(chunk_pages(pages))]
        db.session.add_all(rows)
        db.session.flush()
        _index(document.id, rows)
        audit.record("knowledge.uploaded", actor_id=admin.id, target=f"knowledge:{document.id}",
                     version=document.version, flagged=sum(r.flagged for r in rows))
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        get_storage().delete(key)
        raise ApiError(409, "conflict", "Another upload happened at the same time.") from exc
    except Exception:
        db.session.rollback()
        get_storage().delete(key)
        raise
    return document


def _index(document_id: int, rows: list[KnowledgeChunk]) -> None:
    usable = [r for r in rows if not r.flagged]
    if usable:
        vectors = ai.embedder().embed([f"{r.section or ''} {r.text}" for r in usable])
        ai.vector_store().add([r.id for r in usable], vectors, document_id)


def reindex() -> int:
    ai.vector_store().clear()
    documents = db.session.scalars(select(KnowledgeDocument)).all()
    for document in documents:
        _index(document.id, document.chunks)
    return len(documents)


def current_documents(service_id: int | None = None,
                      department_id: int | None = None) -> list[KnowledgeDocument]:
    """Only the newest version of each title, and only while it is active."""
    latest = (select(KnowledgeDocument.title, func.max(KnowledgeDocument.version).label("v"))
              .group_by(KnowledgeDocument.title).subquery())
    query = select(KnowledgeDocument).join(latest, (latest.c.title == KnowledgeDocument.title)
                                           & (latest.c.v == KnowledgeDocument.version)
                                           ).where(KnowledgeDocument.is_active)
    if department_id:
        query = query.where(KnowledgeDocument.department_id == department_id)
    if service_id:  # this service's documents plus department-wide ones
        query = query.where((KnowledgeDocument.service_id == service_id)
                            | KnowledgeDocument.service_id.is_(None))
    return list(db.session.scalars(query))


def retrieve(question: str, *, service_id=None, department_id=None, limit: int = 3) -> list[dict]:
    documents = {d.id: d for d in current_documents(service_id, department_id)}
    if not documents:
        return []
    embedder = ai.embedder()
    try:
        hits = ai.vector_store().query(embedder.embed([question])[0], list(documents))
    except Exception as exc:
        log.exception("Vector search failed")
        raise ApiError(503, "search_unavailable",
                       "Policy search is unavailable. Please try again later.") from exc
    results = []
    for chunk_id, similarity in hits:
        chunk = db.session.get(KnowledgeChunk, chunk_id)
        if not chunk or chunk.flagged or chunk.document_id not in documents:
            continue
        score = embedder.relevance(question, f"{chunk.section or ''} {chunk.text}", similarity)
        if score >= MIN_SUPPORT:
            document = documents[chunk.document_id]
            results.append({"score": score, "similarity": similarity, "text": chunk.text,
                            "document": document.title, "version": document.version,
                            "section": chunk.section, "page": chunk.page,
                            "sample": document.is_sample})
    results.sort(key=lambda r: (r["score"], r["similarity"]), reverse=True)
    best = results[0]["score"] if results else 0
    return [r for r in results if r["score"] >= best - 0.2][:limit]


def confidence(results: list[dict]) -> str:
    if not results:
        return "none"
    score = results[0]["score"]
    return "high" if score >= 0.9 else "medium" if score >= 0.75 else "low"
