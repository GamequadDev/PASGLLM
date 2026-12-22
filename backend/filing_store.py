"""Versioned SEC document views and completed analyses, shared by API workflows."""

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import TypeVar
from weakref import WeakValueDictionary

from pydantic import TypeAdapter
from sqlalchemy.dialects.postgresql import insert

from data.edgar import CompanyFiling, EdgarError, fetch_filing_document, find_business_filing
from data.filing_text import (
    PASSAGE_CHARS, SENTENCE_BOUNDARY, FilingPassage, TextBlock, filing_blocks, passages_from_blocks,
)
from database import FilingArtifactDB, LatestFilingDB, SessionLocal


PRODUCT_PASSAGE_CHARS = 1800
PARSER_VERSION = "sec-1"
T = TypeVar("T")
CATEGORIES = {
    "PRODUCTS": r"products?|services?|brands?|offerings?|platforms?",
    "COMPETITION": r"compet(?:e[sd]?|ition|itors?|ing|itive)",
    "SUPPLIERS": r"suppli(?:ers?|es|ed)|vendors?|purchas\w*|procur\w*|foundries|manufactur\w*|sourc\w*|buy|obtain|provides? us",
    "CUSTOMERS": r"customers?|clients?|sales to|sell\w*|distribut\w*",
    "PARTNERSHIPS": r"partners?\w*|collaborat\w*|joint venture\w*|licens\w*",
    "DEPENDENCIES": r"depend\w*|rel(?:y|iance)|supply chain|invest\w*|owns?|stake|ownership",
    "RISKS": r"risks?|uncertaint\w*",
}
PATTERNS = {key: re.compile(rf"\b(?:{pattern})\b", re.I) for key, pattern in CATEGORIES.items()}


@dataclass(frozen=True)
class Excerpt:
    id: str
    section: str
    text: str
    categories: tuple[str, ...]
    lead: str = ""


@dataclass
class PreparedFiling:
    filing: CompanyFiling
    products: list[FilingPassage]
    topics: list[FilingPassage]
    excerpts: list[Excerpt]


def classify(blocks: list[TextBlock]) -> list[Excerpt]:
    # Keep risk factors and supplier disclosures outside the business section.
    section = "SEC"
    lead = ""
    result = []
    for i, block in enumerate(blocks):
        if block.heading:
            section = block.text
            lead = ""
            if not block.text.endswith(":"):
                continue
        if not block.list_item:
            lead = ""
        # Legal suffixes such as "Co. Ltd." can otherwise split a competitor list in two.
        sentences = [block.text] if lead and block.list_item else SENTENCE_BOUNDARY.split(block.text)
        for j, sentence in enumerate(sentences):
            tags = tuple(k for k, pattern in PATTERNS.items() if pattern.search(f"{section} {lead} {sentence}"))
            if tags and len(sentence) >= 12:
                result.append(Excerpt(f"b{i+1}_{j+1}", section, sentence, tags, lead))
        if block.text.endswith(":"):
            lead = block.text.splitlines()[-1][-400:]
    return result


def prepare_filing(filing: CompanyFiling) -> PreparedFiling:
    blocks = filing_blocks(fetch_filing_document(filing), PRODUCT_PASSAGE_CHARS)
    if not blocks:
        raise EdgarError("SEC filing contained no readable text.")
    # Keep the existing shorter topic chunks. Long table rows are still available for product analysis.
    topics = [b for b in blocks if not b.table_label or len(b.text) <= PASSAGE_CHARS]
    return PreparedFiling(
        filing, passages_from_blocks(blocks, filing.form, PRODUCT_PASSAGE_CHARS),
        passages_from_blocks(topics, filing.form), classify(blocks),
    )


DOCUMENT = TypeAdapter(PreparedFiling)


class FilingStore:
    def __init__(self, sessions=SessionLocal):
        self.sessions = sessions
        self._guard = Lock()
        self._locks = WeakValueDictionary()

    def _lock(self, key: tuple):
        # A long product analysis must not block other uses of the same prepared filing.
        with self._guard:
            return self._locks.setdefault(key, Lock())

    def latest(self, ticker: str, *, refresh: bool = False) -> CompanyFiling | None:
        ticker = ticker.strip().upper().replace(".", "-")
        with self._lock(("latest", ticker)):
            now = datetime.now(timezone.utc)
            if not refresh:
                with self.sessions() as db:
                    row = db.get(LatestFilingDB, ticker)
                    if row and now - row.checked_at.replace(tzinfo=timezone.utc) < timedelta(minutes=5):
                        return CompanyFiling(**row.payload)
            filing = find_business_filing(ticker)
            if filing:
                with self.sessions.begin() as db:
                    db.merge(LatestFilingDB(ticker=ticker, checked_at=now, payload=asdict(filing)))
            return filing

    def cached(
        self, filing: CompanyFiling, kind: str, version: str, adapter: TypeAdapter[T], build: Callable[[], T],
        *, refresh: bool = False,
    ) -> T:
        key = (filing.accession_number, kind, f"{PARSER_VERSION}:{filing.primary_document}:{version}")
        with self._lock(key):
            if not refresh:
                with self.sessions() as db:
                    record = db.get(FilingArtifactDB, key)
                    if record is not None:
                        return adapter.validate_python(record.payload)
            value = build()
            if value is None:
                return value
            values = dict(accession=key[0], kind=kind, version=key[2], payload=adapter.dump_python(value, mode="json"))
            with self.sessions.begin() as db:
                if db.get_bind().dialect.name == "postgresql":
                    stmt = insert(FilingArtifactDB).values(**values)
                    db.execute(stmt.on_conflict_do_update(
                        index_elements=["accession", "kind", "version"],
                        set_={"payload": stmt.excluded.payload, "created_at": stmt.excluded.created_at},
                    ))
                else:
                    db.merge(FilingArtifactDB(**values))
            return value

    def document(self, filing: CompanyFiling) -> PreparedFiling:
        return self.cached(filing, "document", "2", DOCUMENT, lambda: prepare_filing(filing))


filings = FilingStore()
