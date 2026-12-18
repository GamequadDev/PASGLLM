"""Index business sections of annual reports for the thematic company search."""

import logging
import os
from dataclasses import dataclass
from http.client import HTTPException
from typing import Literal

from data.edgar import EdgarError, EdgarNotFound, fetch_company_profile, fetch_filing_document, find_business_filing
from data.filing_text import filing_passages
from topic_store import StoredChunk, TopicStore
from workflows.product_search import _embeddings


logger = logging.getLogger(__name__)
DEFAULT_TOPIC_EMBED_MODEL = "bge-m3"
IndexStatus = Literal["indexed", "not_found", "no_passages", "edgar_error", "embedding_failed"]


def topic_embed_model() -> str:
    return (
        os.getenv("TOPIC_EMBED_MODEL", "").strip()
        or os.getenv("OLLAMA_EMBED_MODEL", "").strip()
        or DEFAULT_TOPIC_EMBED_MODEL
    )


@dataclass(frozen=True)
class IndexResult:
    ticker: str
    status: IndexStatus
    name: str | None = None
    sic: int | None = None
    sic_description: str | None = None
    filing_form: str | None = None
    filing_date: str | None = None
    chunks: int = 0
    detail: str | None = None


def index_company(ticker: str, store: TopicStore, model: str | None = None) -> IndexResult:
    symbol = ticker.strip().upper().replace(".", "-")
    model = model or topic_embed_model()
    try:
        profile = fetch_company_profile(symbol)
        filing = find_business_filing(symbol)
        if filing is None:
            return IndexResult(symbol, "not_found", profile.name, profile.sic, profile.sic_description,
                               detail="No annual report or prospectus in SEC EDGAR.")
        document = fetch_filing_document(filing)
    except EdgarNotFound as exc:
        return IndexResult(symbol, "not_found", detail=str(exc))
    except EdgarError as exc:
        return IndexResult(symbol, "edgar_error", detail=str(exc))

    seen = set()
    passages = []
    for passage in filing_passages(document, filing.form):
        if passage.text not in seen and len(passage.text) >= 80:
            seen.add(passage.text)
            passages.append(passage)
    base = IndexResult(
        symbol, "no_passages", profile.name, profile.sic, profile.sic_description, filing.form, filing.filing_date,
    )
    if not passages:
        return base

    try:
        vectors = _embeddings(model, [f"{p.section}\n{p.text}" for p in passages])
    except (OSError, HTTPException, ValueError, TypeError, KeyError) as exc:
        logger.warning("Embedding failed for %s with %s: %s", symbol, model, exc)
        return IndexResult(**{**base.__dict__, "status": "embedding_failed", "detail": f"{model}: {exc}"})

    store.ensure_vector_index(len(vectors[0]))
    store.replace_company_chunks(
        symbol, name=profile.name, sic=profile.sic, sic_description=profile.sic_description,
        filing_form=filing.form, filing_date=filing.filing_date, filing_url=filing.source_url, model=model,
        chunks=[
            StoredChunk(f"{symbol}:{filing.accession_number}:{p.id}", p.section, p.text, vector)
            for p, vector in zip(passages, vectors, strict=True)
        ],
    )
    return IndexResult(**{**base.__dict__, "status": "indexed", "chunks": len(passages)})
