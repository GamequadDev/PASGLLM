"""Neo4j storage of filing passages used by the thematic company search."""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from neo4j import Driver


logger = logging.getLogger(__name__)
VECTOR_INDEX = "chunk_embedding"
FULLTEXT_INDEX = "chunk_text"


@dataclass(frozen=True)
class StoredChunk:
    id: str
    section: str
    text: str
    embedding: list[float]


@dataclass(frozen=True)
class CompanyTopicInfo:
    ticker: str
    name: str
    sector: str | None
    sic: int | None
    sic_description: str | None
    indexed: bool
    filing_form: str | None = None
    filing_date: str | None = None
    filing_url: str | None = None


class TopicStore:
    def __init__(self, driver: Driver):
        self.driver = driver
        with self.driver.session() as session:
            session.run("CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE")
            session.run(
                f"CREATE FULLTEXT INDEX {FULLTEXT_INDEX} IF NOT EXISTS FOR (c:Chunk) ON EACH [c.text, c.section] "
                "OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}"
            )

    def ensure_vector_index(self, dimensions: int) -> None:
        """Create the vector index or rebuild it when the embedding model changes its size."""
        dimensions = int(dimensions)
        with self.driver.session() as session:
            record = session.run(
                "SHOW VECTOR INDEXES YIELD name, options WHERE name = $name RETURN options", name=VECTOR_INDEX,
            ).single()
            if record:
                config = (record["options"] or {}).get("indexConfig") or {}
                if int(config.get("vector.dimensions") or 0) == dimensions:
                    return
                logger.warning("Rebuilding %s for %d dimensions", VECTOR_INDEX, dimensions)
                session.run(f"DROP INDEX {VECTOR_INDEX} IF EXISTS")
            session.run(
                f"CREATE VECTOR INDEX {VECTOR_INDEX} IF NOT EXISTS FOR (c:Chunk) ON (c.embedding) "
                f"OPTIONS {{indexConfig: {{`vector.dimensions`: {dimensions}, "
                "`vector.similarity_function`: 'cosine'}}"
            )
            session.run("CALL db.awaitIndexes(300)")

    def replace_company_chunks(
        self, ticker: str, *, name: str, sic: int | None, sic_description: str | None,
        filing_form: str, filing_date: str, filing_url: str, model: str, chunks: list[StoredChunk],
    ) -> None:
        with self.driver.session() as session:
            session.execute_write(self._replace, ticker, name, sic, sic_description, filing_form, filing_date,
                                  filing_url, model, chunks)

    @staticmethod
    def _replace(tx, ticker, name, sic, sic_description, filing_form, filing_date, filing_url, model, chunks):
        tx.run(
            """
            MERGE (c:Company {ticker: $ticker})
            ON CREATE SET c.name = $name, c.market = 'US', c.score = 0.0, c.products = [],
                          c.sector = coalesce($sic_description, 'Nieznany')
            SET c.sic = $sic, c.sic_description = $sic_description,
                c.sector = CASE WHEN c.sector IS NULL OR c.sector = 'Nieznany'
                                THEN coalesce($sic_description, 'Nieznany') ELSE c.sector END,
                c.topic_model = $model, c.topic_indexed_at = $now, c.topic_chunks = $count,
                c.topic_filing_form = $form, c.topic_filing_date = $date, c.topic_filing_url = $url
            WITH c
            OPTIONAL MATCH (c)-[:HAS_CHUNK]->(old:Chunk)
            DETACH DELETE old
            """,
            ticker=ticker, name=name, sic=sic, sic_description=sic_description, model=model,
            now=datetime.now(timezone.utc).isoformat(), count=len(chunks),
            form=filing_form, date=filing_date, url=filing_url,
        )
        tx.run(
            """
            MATCH (c:Company {ticker: $ticker})
            UNWIND $chunks AS chunk
            CREATE (c)-[:HAS_CHUNK]->(:Chunk {
                id: chunk.id, section: chunk.section, text: chunk.text,
                embedding: chunk.embedding, embed_model: $model
            })
            """,
            ticker=ticker, model=model,
            chunks=[{"id": c.id, "section": c.section, "text": c.text, "embedding": c.embedding} for c in chunks],
        )

    def indexed_model(self) -> str | None:
        """Embedding model used by most indexed companies."""
        with self.driver.session() as session:
            record = session.run(
                "MATCH (c:Company) WHERE c.topic_model IS NOT NULL "
                "RETURN c.topic_model AS model, count(*) AS n ORDER BY n DESC LIMIT 1"
            ).single()
        return record["model"] if record else None

    def vector_hits(self, vectors: list[list[float]], model: str, k: int) -> dict[str, tuple[str, float]]:
        """Best cosine similarity (-1..1) per chunk id across all query vectors."""
        hits: dict[str, tuple[str, float]] = {}
        with self.driver.session() as session:
            if not session.run("SHOW VECTOR INDEXES YIELD name WHERE name = $name RETURN name",
                               name=VECTOR_INDEX).single():
                return hits
            for vector in vectors:
                records = session.run(
                    f"""
                    CALL db.index.vector.queryNodes('{VECTOR_INDEX}', $k, $vector) YIELD node, score
                    WHERE node.embed_model = $model
                    MATCH (c:Company)-[:HAS_CHUNK]->(node)
                    RETURN node.id AS id, c.ticker AS ticker, score
                    """,
                    k=k, vector=vector, model=model,
                )
                for r in records:
                    similarity = 2 * r["score"] - 1
                    if r["id"] not in hits or hits[r["id"]][1] < similarity:
                        hits[r["id"]] = (r["ticker"], similarity)
        return hits

    def fulltext_hits(self, query: str, limit: int = 5000) -> dict[str, tuple[str, float]]:
        if not query:
            return {}
        with self.driver.session() as session:
            records = session.run(
                f"""
                CALL db.index.fulltext.queryNodes('{FULLTEXT_INDEX}', $search, {{limit: $limit}}) YIELD node, score
                MATCH (c:Company)-[:HAS_CHUNK]->(node)
                RETURN node.id AS id, c.ticker AS ticker, score
                """,
                search=query, limit=limit,
            )
            return {r["id"]: (r["ticker"], r["score"]) for r in records}

    def chunk_similarities(
        self, tickers: list[str], vectors: list[list[float]], model: str | None,
    ) -> dict[str, list[tuple[str, float | None]]]:
        """Exact similarity of every stored passage of the given companies (None without query vectors)."""
        with self.driver.session() as session:
            records = session.run(
                """
                MATCH (c:Company)-[:HAS_CHUNK]->(ch:Chunk)
                WHERE c.ticker IN $tickers AND ($model IS NULL OR ch.embed_model = $model)
                RETURN c.ticker AS ticker, ch.id AS id,
                       [v IN $vectors | vector.similarity.cosine(ch.embedding, v)] AS scores
                """,
                tickers=tickers, vectors=vectors, model=model,
            )
            result: dict[str, list[tuple[str, float | None]]] = {}
            for r in records:
                scores = r["scores"]
                similarity = 2 * max(scores) - 1 if scores else None
                result.setdefault(r["ticker"], []).append((r["id"], similarity))
        return result

    def chunk_texts(self, ids: list[str]) -> dict[str, tuple[str, str]]:
        with self.driver.session() as session:
            records = session.run(
                "MATCH (ch:Chunk) WHERE ch.id IN $ids RETURN ch.id AS id, ch.section AS section, ch.text AS text",
                ids=ids,
            )
            return {r["id"]: (r["section"], r["text"]) for r in records}

    def companies(self) -> list[CompanyTopicInfo]:
        with self.driver.session() as session:
            records = session.run(
                """
                MATCH (c:Company)
                RETURN c.ticker AS ticker, c.name AS name, c.sector AS sector, c.sic AS sic,
                       c.sic_description AS sic_description, coalesce(c.topic_chunks, 0) > 0 AS indexed,
                       c.topic_filing_form AS form, c.topic_filing_date AS date, c.topic_filing_url AS url
                """
            )
            return [
                CompanyTopicInfo(
                    ticker=r["ticker"], name=r["name"] or r["ticker"], sector=r["sector"], sic=r["sic"],
                    sic_description=r["sic_description"], indexed=r["indexed"],
                    filing_form=r["form"], filing_date=r["date"], filing_url=r["url"],
                )
                for r in records
            ]

    def neighbours(self, tickers: list[str]) -> dict[str, list[tuple[str, str, float]]]:
        with self.driver.session() as session:
            records = session.run(
                """
                MATCH (a:Company)-[r:CONNECTED]-(b:Company)
                WHERE a.ticker IN $tickers
                RETURN a.ticker AS ticker, b.ticker AS other, r.relation_type AS type, coalesce(r.weight, 1.0) AS weight
                """,
                tickers=tickers,
            )
            result: dict[str, list[tuple[str, str, float]]] = {}
            for r in records:
                result.setdefault(r["ticker"], []).append((r["other"], r["type"], float(r["weight"])))
        return result
