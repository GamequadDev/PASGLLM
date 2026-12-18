"""Thematic search: a phrase such as "półprzewodniki" -> listed companies ranked by strength of the link."""

import logging
import os
import re
from collections.abc import Callable, Sequence
from http.client import HTTPException
from statistics import mean
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy.exc import SQLAlchemyError

from database import SessionLocal, TopicExpansionDB
from local_model import LocalModelResponseError, LocalModelTimeout, LocalModelUnavailable, generate_json
from topic_store import CompanyTopicInfo, TopicStore
from workflows.topic_index import topic_embed_model


logger = logging.getLogger(__name__)

# Weights of independent signals. Missing signals are left out and the rest renormalised,
# but never below MIN_WEIGHT so that a company known only from one weak signal cannot reach 100.
WEIGHTS = {"semantic": 0.45, "exposure": 0.30, "classification": 0.15, "graph": 0.10}
MIN_WEIGHT = 0.6
VECTOR_K = 300
COVERAGE_FULL = 0.35  # share of business-section passages on the topic that counts as full coverage
RRF_K = 60
EVIDENCE_PER_COMPANY = 2
LEVELS = ((70, "bezpośrednie"), (40, "istotne"), (15, "pośrednie"), (0, "marginalne"))
ExpansionSource = Literal["cache", "llm", "fallback"]
Embedder = Callable[[str, list[str]], list[list[float]]]


def _similarity_bounds() -> tuple[float, float]:
    """Cosine similarity treated as unrelated (low) and clearly on-topic (high) for the embedding model."""
    try:
        low = float(os.getenv("TOPIC_SIM_LOW", "0.40"))
        high = float(os.getenv("TOPIC_SIM_HIGH", "0.60"))
    except ValueError:
        low, high = 0.40, 0.60
    return (low, high) if high > low else (0.40, 0.60)


class TopicExpansion(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True, title="TopicExpansion")

    canonical_en: str = Field(min_length=2, max_length=60)
    synonyms: list[str] = Field(default_factory=list, max_length=12)
    value_chain: list[str] = Field(default_factory=list, max_length=12)
    sic_codes: list[int] = Field(default_factory=list, max_length=6)

    @field_validator("synonyms", "value_chain")
    @classmethod
    def _clean_terms(cls, values: list[str]) -> list[str]:
        seen, result = set(), []
        for value in values:
            value = " ".join(str(value).split())
            if 2 <= len(value) <= 60 and value.lower() not in seen:
                seen.add(value.lower())
                result.append(value)
        return result

    @field_validator("sic_codes")
    @classmethod
    def _clean_codes(cls, values: list[int]) -> list[int]:
        return list(dict.fromkeys(v for v in values if 100 <= v <= 9999))


class TopicEvidence(BaseModel):
    chunk_id: str
    section: str
    snippet: str
    similarity: float | None = None


class TopicSignals(BaseModel):
    semantic: float | None = Field(None, description="Podobieństwo i pokrycie opisu działalności (0-1).")
    exposure: float | None = Field(None, description="Udział przychodów z pasujących produktów (0-1).")
    classification: float | None = Field(None, description="Zgodność kodu SIC lub sektora (0-1).")
    graph: float | None = Field(None, description="Siła powiązań z innymi spółkami tematu (0-1).")


class TopicCompanyResult(BaseModel):
    ticker: str
    name: str
    sector: str | None = None
    sic: int | None = None
    sic_description: str | None = None
    score: int = Field(ge=0, le=100)
    level: str
    signals: TopicSignals
    coverage: float | None = Field(None, description="Udział fragmentów opisu działalności dotyczących tematu.")
    indexed: bool
    filing: str | None = None
    matched_products: list[str] = []
    related_via: list[str] = []
    evidence: list[TopicEvidence] = []


class TopicSearchResponse(BaseModel):
    phrase: str
    expansion: TopicExpansion
    expansion_source: ExpansionSource
    embed_model: str | None
    semantic_available: bool
    indexed_companies: int
    results: list[TopicCompanyResult]
    graph: dict = {}


def normalize_phrase(phrase: str) -> str:
    return " ".join(phrase.lower().split())[:128]


def expand_phrase(phrase: str) -> tuple[str, TopicExpansion]:
    schema = TopicExpansion.model_json_schema()
    messages = [
        {"role": "system", "content": (
            "You map a short search phrase (usually Polish) describing an industry, technology or theme "
            "to English vocabulary used in the business sections of SEC 10-K reports. Return JSON with: "
            "canonical_en - the standard English name of the theme; "
            "synonyms - up to 10 specific English terms and product categories that companies whose main "
            "business is this theme use (avoid ambiguous everyday words, e.g. prefer 'microchip' to 'chip'); "
            "value_chain - up to 10 English terms for key inputs, equipment, software or services sold to "
            "this industry; sic_codes - up to 4 four-digit US SIC codes typical for companies whose main "
            "business is this theme, empty if unsure."
        )},
        {"role": "user", "content": phrase},
    ]
    model, content = generate_json(messages, schema, max_output_tokens=512)
    try:
        return model, TopicExpansion.model_validate_json(content)
    except ValidationError as exc:
        raise LocalModelResponseError("Invalid phrase expansion.") from exc


def fallback_expansion(phrase: str) -> TopicExpansion:
    return TopicExpansion(canonical_en=" ".join(phrase.split())[:60] or "unknown")


def get_expansion(phrase: str, session_factory=SessionLocal) -> tuple[TopicExpansion, ExpansionSource]:
    key = normalize_phrase(phrase)
    try:
        with session_factory() as db:
            row = db.get(TopicExpansionDB, key)
            if row:
                return TopicExpansion.model_validate_json(row.payload), "cache"
    except (SQLAlchemyError, ValidationError) as exc:
        logger.warning("Topic expansion cache unavailable: %s", exc)
    try:
        model, expansion = expand_phrase(phrase)
    except (LocalModelUnavailable, LocalModelTimeout, LocalModelResponseError) as exc:
        logger.warning("Phrase expansion unavailable, searching for the phrase itself: %s", exc)
        return fallback_expansion(phrase), "fallback"
    try:
        with session_factory() as db:
            db.merge(TopicExpansionDB(phrase_key=key, payload=expansion.model_dump_json(), model=model))
            db.commit()
    except SQLAlchemyError as exc:
        logger.warning("Could not cache topic expansion: %s", exc)
    return expansion, "llm"


def _terms(values: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(" ".join(v.lower().split()) for v in values if v and len(v.strip()) >= 2))


def _term_pattern(terms: Sequence[str]) -> re.Pattern | None:
    stems = []
    for term in terms:
        stem = term[:-1] if len(term) > 4 and term.endswith("s") else term
        stems.append(re.escape(stem).replace(r"\ ", r"[\s-]+"))
    return re.compile(rf"(?<!\w)(?:{'|'.join(stems)})", re.IGNORECASE) if stems else None


def lucene_query(terms: Sequence[str]) -> str:
    escaped = [re.sub(r'(["\\])', r"\\\1", t) for t in terms]
    return " OR ".join(f'"{t}"' for t in escaped if t.strip())


def _calibrate(similarity: float, low: float, high: float) -> float:
    return min(1.0, max(0.0, (similarity - low) / (high - low)))


def _weighted(signals: dict[str, float | None]) -> float:
    available = {k: v for k, v in signals.items() if v is not None}
    total = sum(WEIGHTS[k] for k in available)
    if not total:
        return 0.0
    return sum(WEIGHTS[k] * v for k, v in available.items()) / max(total, MIN_WEIGHT)


def _level(score: int) -> str:
    return next(label for threshold, label in LEVELS if score >= threshold)


def _snippet(text: str, pattern: re.Pattern | None, limit: int = 360) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chosen = next((s for s in sentences if pattern and pattern.search(s)), sentences[0] if sentences else text)
    return chosen if len(chosen) <= limit else chosen[:limit].rsplit(" ", 1)[0] + "…"


def _classification(info: CompanyTopicInfo, sic_codes: list[int], pattern: re.Pattern | None,
                    phrase: str) -> float | None:
    sector = info.sector if info.sector and info.sector != "Nieznany" else None
    if info.sic is None and not sector:
        return None
    if info.sic is not None and info.sic in sic_codes:
        return 1.0
    labels = " ".join(filter(None, [info.sic_description, sector])).lower()
    if phrase in labels or (pattern and pattern.search(labels)):
        return 0.8
    if info.sic is not None and any(info.sic // 10 == code // 10 for code in sic_codes):
        return 0.5
    return 0.0


def search_topic(
    phrase: str,
    store: TopicStore,
    expansion: TopicExpansion,
    *,
    products: dict[str, list[tuple[str, float | None]]] | None = None,
    embed: Embedder | None = None,
    limit: int = 20,
    min_score: int = 15,
) -> tuple[list[TopicCompanyResult], str | None]:
    """Rank companies by their link to the phrase. Returns results and the embedding model used."""
    phrase_key = normalize_phrase(phrase)
    products = products or {}
    low, high = _similarity_bounds()
    core_terms = _terms([expansion.canonical_en, *expansion.synonyms, phrase_key])
    chain_terms = [t for t in _terms(expansion.value_chain) if t not in core_terms]
    core_pattern, chain_pattern = _term_pattern(core_terms), _term_pattern(chain_terms)
    companies = {c.ticker: c for c in store.companies()}

    model = store.indexed_model() or topic_embed_model()
    query_texts = list(dict.fromkeys([
        phrase.strip(), expansion.canonical_en,
        f"{expansion.canonical_en}: {', '.join(expansion.synonyms[:8])}",
    ]))
    product_names = sorted({name for items in products.values() for name, _ in items})
    vectors: list[list[float]] = []
    product_vectors: dict[str, list[float]] = {}
    if embed is not None:
        try:
            all_vectors = embed(model, query_texts + product_names)
            vectors = all_vectors[:len(query_texts)]
            product_vectors = dict(zip(product_names, all_vectors[len(query_texts):], strict=True))
        except (OSError, HTTPException, ValueError, TypeError, KeyError) as exc:
            logger.warning("Query embedding unavailable, using lexical search only: %s", exc)
    semantic = bool(vectors)

    vector_hits = store.vector_hits(vectors, model, VECTOR_K) if semantic else {}
    core_hits = store.fulltext_hits(lucene_query(core_terms))
    chain_hits = store.fulltext_hits(lucene_query(chain_terms))

    def product_matches(ticker: str) -> tuple[list[str], float | None]:
        items = [(name, pct) for name, pct in products.get(ticker, []) if pct is not None]
        if not items:
            return [], None
        matched = []
        for name, pct in items:
            vector = product_vectors.get(name)
            similar = vector is not None and max(sum(a * b for a, b in zip(vector, q)) for q in vectors) >= high
            if similar or (core_pattern and core_pattern.search(name)) or phrase_key in name.lower():
                matched.append((name, pct))
        if not matched:
            return [], None
        return [n for n, _ in matched], min(1.0, sum(p for _, p in matched) / 100)

    candidates = {t for t, s in vector_hits.values() if s >= low}
    candidates |= {t for t, _ in core_hits.values()} | {t for t, _ in chain_hits.values()}
    classification = {
        t: _classification(info, expansion.sic_codes, core_pattern, phrase_key) for t, info in companies.items()
    }
    exposure = {t: product_matches(t) for t in companies}
    candidates |= {t for t, c in classification.items() if c}
    candidates |= {t for t, (_, e) in exposure.items() if e}
    candidates &= companies.keys()

    indexed = [t for t in candidates if companies[t].indexed]
    chunk_scores = store.chunk_similarities(indexed, vectors, model if semantic else None) if indexed else {}
    lexical_rank = {cid: i for i, cid in enumerate(sorted(core_hits, key=lambda c: -core_hits[c][1]))}
    offset = len(lexical_rank)
    for i, cid in enumerate(sorted(chain_hits, key=lambda c: -chain_hits[c][1])):
        lexical_rank.setdefault(cid, offset + i)

    semantic_signal: dict[str, float | None] = {}
    coverage: dict[str, float | None] = {}
    best_chunks: dict[str, list[tuple[str, float | None]]] = {}
    for ticker in candidates:
        chunks = chunk_scores.get(ticker, [])
        if not chunks:
            semantic_signal[ticker] = coverage[ticker] = None
            continue
        weights, sims = [], [s for _, s in chunks if s is not None]
        for cid, sim in chunks:
            core, chain = cid in core_hits, cid in chain_hits
            if sim is None:
                weights.append(1.0 if core else 0.5 if chain else 0.0)
            else:
                weights.append(1.0 if (core and sim >= low) or sim >= high else 0.5 if chain and sim >= low else 0.0)
        coverage[ticker] = sum(weights) / len(chunks)
        covered = min(1.0, coverage[ticker] / COVERAGE_FULL)
        if sims:
            top = mean(sorted(sims, reverse=True)[:3])
            semantic_signal[ticker] = 0.5 * _calibrate(top, low, high) + 0.5 * covered
        else:
            semantic_signal[ticker] = covered
        vector_rank = {cid: i for i, (cid, _) in enumerate(sorted(chunks, key=lambda c: -(c[1] or -1)))}
        ranked = sorted(
            ((cid, sim, w) for (cid, sim), w in zip(chunks, weights)),
            key=lambda c: -(1 / (RRF_K + vector_rank[c[0]]) + (1 / (RRF_K + lexical_rank[c[0]])
                                                               if c[0] in lexical_rank else 0)),
        )
        best_chunks[ticker] = [(cid, sim) for cid, sim, w in ranked if w > 0 or (sim or 0) >= low][
            :EVIDENCE_PER_COMPANY]

    preliminary = {
        t: _weighted({"semantic": semantic_signal[t], "exposure": exposure[t][1],
                      "classification": classification[t]})
        for t in candidates
    }
    neighbours = store.neighbours(sorted(candidates))
    texts = store.chunk_texts([cid for chunks in best_chunks.values() for cid, _ in chunks])

    results = []
    for ticker in candidates:
        info = companies[ticker]
        links = neighbours.get(ticker, [])
        graph_signal = max((preliminary.get(other, 0.0) for other, _, _ in links), default=0.0) if links else None
        signals = TopicSignals(
            semantic=semantic_signal[ticker], exposure=exposure[ticker][1],
            classification=classification[ticker], graph=graph_signal,
        )
        score = round(100 * _weighted(signals.model_dump()))
        if score < min_score:
            continue
        evidence = []
        for cid, sim in best_chunks.get(ticker, []):
            if cid in texts:
                section, text = texts[cid]
                evidence.append(TopicEvidence(
                    chunk_id=cid, section=section, similarity=None if sim is None else round(sim, 3),
                    snippet=_snippet(text, core_pattern if core_pattern and core_pattern.search(text)
                                     else chain_pattern),
                ))
        results.append(TopicCompanyResult(
            ticker=ticker, name=info.name, sector=info.sector, sic=info.sic, sic_description=info.sic_description,
            score=score, level=_level(score), signals=TopicSignals(**{
                k: None if v is None else round(v, 3) for k, v in signals.model_dump().items()
            }),
            coverage=None if coverage[ticker] is None else round(coverage[ticker], 3),
            indexed=info.indexed,
            filing=f"{info.filing_form} {info.filing_date}" if info.filing_form else None,
            matched_products=exposure[ticker][0],
            related_via=[f"{other} ({kind})" for other, kind, _ in links if preliminary.get(other, 0) >= 0.4],
            evidence=evidence,
        ))
    results.sort(key=lambda r: (-r.score, r.ticker))
    return results[:limit], model if semantic else None
