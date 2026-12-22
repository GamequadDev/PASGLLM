import os
from typing import List, Optional, Dict, Any
from neo4j import GraphDatabase, Driver
from graph_engine import CompanyNode, RelationEdge
from workflows.relationships import LEGACY_TYPES, SYMMETRIC, Relation, RelationAnalysis, Scope, segments

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "pasgllm_password")

class Neo4jStockGraph:
    def __init__(self, uri: str = NEO4J_URI, user: str = NEO4J_USER, password: str = NEO4J_PASSWORD):
        self.driver: Driver = GraphDatabase.driver(uri, auth=(user, password))
        self._ensure_constraints()

    def close(self):
        self.driver.close()

    def _ensure_constraints(self):
        with self.driver.session() as session:
            session.run("CREATE CONSTRAINT company_ticker_unique IF NOT EXISTS FOR (c:Company) REQUIRE c.ticker IS UNIQUE")

    def add_company(self, company: CompanyNode):
        query = """
        MERGE (c:Company {ticker: $ticker})
            SET c.name = $name,
                c.sector = $sector,
                c.market = $market,
                c.score = $score,
                c.products = $products
        """
        with self.driver.session() as session:
            session.run(query, {
                "ticker": company.ticker,
                "name": company.name,
                "sector": company.sector or "Nieznany",
                "market": company.market,
                "score": company.score,
                "products": company.products
            })

    def add_relation(self, relation: RelationEdge):
        query = """
        MATCH (a:Company {ticker: $source})
        MATCH (b:Company {ticker: $target})
        MERGE (a)-[r:CONNECTED {relation_type: $relation_type}]->(b)
        SET r.weight = $weight,
            r.description = $description
        """
        with self.driver.session() as session:
            session.run(query, {
                "source": relation.source,
                "target": relation.target,
                "relation_type": relation.relation_type,
                "weight": relation.weight,
                "description": relation.description
            })

    def get_company(self, ticker: str) -> Optional[CompanyNode]:
        query = "MATCH (c:Company {ticker: $ticker}) RETURN c"
        with self.driver.session() as session:
            record = session.run(query, ticker=ticker.upper()).single()
            if not record:
                return None
            c = record["c"]
            return CompanyNode(
                ticker=c["ticker"],
                name=c["name"],
                sector=c.get("sector") or "Nieznany",
                market=c.get("market") or "US",
                score=c.get("score") or 0.0,
                products=list(c.get("products") or [])
            )

    def search_and_sort_by_phrase(self, phrase: str) -> List[CompanyNode]:
        query = """
        MATCH (c:Company)
        WHERE toLower(c.ticker) CONTAINS $q OR toLower(c.name) CONTAINS $q or toLower(c.sector) CONTAINS $q OR any(p IN coalesce(c.products, []) WHERE toLower(p) CONTAINS $q)
        RETURN c
        ORDER BY c.score DESC
        """
        with self.driver.session() as session:
            records = session.run(query, q=phrase.lower())
            return [
                CompanyNode(
                    ticker=r["c"]["ticker"],
                    name=r["c"]["name"],
                    sector=r["c"].get("sector") or "Nieznany",
                    market=r["c"].get("market") or "US",
                    score=r["c"].get("score") or 0.0,
                    products=list(r["c"].get("products") or [])
                )
                for r in records
            ]

    def publish_relations(self, report: RelationAnalysis, scope: Scope, company_name: str):
        """Replace only the reporting company's own SEC edges for the requested scope."""
        rows = [r.model_dump(exclude={"symmetric"}) for r in report.relations if r.evidence_type == "EXPLICIT"]
        query = """
        MERGE (c:Company {ticker:$ticker})
        ON CREATE SET c.name=$name, c.sector='Nieznany', c.products=[], c.score=0.0, c.market='US'
        MERGE (c)-[:HAS_SEC_ANALYSIS]->(s:SecAnalysis {scope:$scope})
        SET s.updated_at=datetime()
        WITH s WHERE s.filing_date IS NULL OR s.filing_date <= $date
        SET s.filing_date=$date, s.accession=$accession
        WITH s
        OPTIONAL MATCH ()-[old:CONNECTED {origin:'SEC',reported_by:$ticker,scope:$scope}]->()
        DELETE old
        WITH DISTINCT s
        UNWIND $rows AS row
        MATCH (a:Company {ticker:row.source}), (b:Company {ticker:row.target})
        CREATE (a)-[r:CONNECTED]->(b)
        SET r = row, r.origin='SEC', r.scope=$scope, r.weight=1.0
        """
        with self.driver.session() as session:
            session.run(query, ticker=report.ticker, name=company_name, scope=scope, rows=rows,
                        date=report.filing.filing_date, accession=report.filing.accession_number).consume()

    def saved_relations(self, ticker: str) -> list[Relation]:
        with self.driver.session() as session:
            records = session.run("""
                MATCH (a:Company)-[r:CONNECTED]->(b:Company)
                WHERE a.ticker=$ticker OR b.ticker=$ticker
                RETURN properties(r) AS edge, a.ticker AS source, b.ticker AS target,
                       a.name AS source_name, b.name AS target_name
                ORDER BY source, target, r.relation_type
            """, ticker=ticker)
            result = []
            for record in records:
                data = record.data()
                edge = data.pop("edge")
                edge.setdefault("evidence_type", "MANUAL")
                edge.setdefault("description", "")
                result.append(Relation.model_validate({**edge, **data}))
            return result

    def similar_companies(self, ticker: str, excluded: list[str], limit: int = 5) -> list[Relation]:
        # Compare indexed descriptions, without asking the LLM to manufacture a competitive relationship.
        with self.driver.session() as session:
            if not session.run("SHOW VECTOR INDEXES YIELD name,state WHERE name='chunk_embedding' AND state='ONLINE' RETURN name").single():
                return []
            records = session.run("""
                MATCH (c:Company {ticker:$ticker})-[:HAS_CHUNK]->(ch:Chunk)
                WHERE ch.embedding IS NOT NULL AND ch.embed_model=c.topic_model
                WITH c,ch ORDER BY CASE WHEN toLower(ch.section) CONTAINS 'product' THEN 0 ELSE 1 END, ch.id LIMIT 20
                CALL db.index.vector.queryNodes('chunk_embedding',40,ch.embedding) YIELD node,score
                MATCH (peer:Company)-[:HAS_CHUNK]->(node)
                WHERE peer <> c AND NOT peer.ticker IN $excluded AND node.embed_model=ch.embed_model
                    AND score >= 0.85 AND (peer.sic=c.sic OR (peer.sector=c.sector AND c.sector <> 'Nieznany'))
                WITH c,peer,ch,node,score ORDER BY score DESC
                WITH c,peer,collect({a:ch.text,b:node.text,score:score,id:ch.id})[0..8] AS matches
                RETURN c.name AS company, peer.name AS name, peer.ticker AS ticker, matches,
                       c.topic_filing_url AS url, peer.topic_filing_url AS other_url, c.topic_filing_date AS date
            """, ticker=ticker, excluded=excluded)
            result = []
            for row in records:
                for match in row["matches"]:
                    shared = sorted(set(segments(match["a"])) & set(segments(match["b"])))
                    if not shared:
                        continue
                    result.append(Relation(
                        source=ticker, target=row["ticker"], source_name=row["company"], target_name=row["name"],
                        relation_type="COMPETES_WITH", evidence_type="INFERRED", segments=shared,
                        description="Możliwa konkurencja na podstawie podobieństwa opisów działalności.",
                        similarity=round(2 * match["score"] - 1, 4), source_id=match["id"],
                        source_url=row["url"], related_url=row["other_url"], filing_date=row["date"],
                        source_quote=match["a"], related_quote=match["b"],
                    ))
                    break
        return sorted(result, key=lambda x: (-x.similarity, x.target))[:limit]

    def find_connection_path(self, start_ticker: str, end_ticker: str, *, directed: bool = False,
                             relation_type: str | None = None) -> Optional[List[str]]:
        if start_ticker == end_ticker:
            return [start_ticker]
        query = """
        MATCH (a:Company {ticker: $start}), (b:Company {ticker: $end})
        MATCH p = shortestPath((a)-[:CONNECTED*1..6]-(b))
        WHERE all(r IN relationships(p) WHERE $types IS NULL OR r.relation_type IN $types)
          AND ($directed=false OR all(i IN range(0,length(p)-1)
              WHERE relationships(p)[i].relation_type IN $symmetric
                 OR startNode(relationships(p)[i]) = nodes(p)[i]))
        RETURN [node IN nodes(p) | node.ticker] AS path
        """
        with self.driver.session() as session:
            kinds = None
            if relation_type:
                normalized = LEGACY_TYPES.get(relation_type, relation_type)
                kinds = [normalized, *(k for k, v in LEGACY_TYPES.items() if v == normalized)]
            record = session.run(query, start=start_ticker, end=end_ticker, directed=directed,
                                 types=kinds, symmetric=[*SYMMETRIC, "KONKURENT"]).single()
            return record["path"] if record else None

    def get_subgraph_for_tickers(self, tickers: List[str]) -> Dict[str, Any]:
        nodes_query = """
        MATCH (c:Company)
        WHERE c.ticker IN $tickers
        RETURN c
        """
        edges_query = """
        MATCH (a:Company)-[r:CONNECTED]->(b:Company)
        WHERE a.ticker IN $tickers AND b.ticker IN $tickers
        RETURN a.ticker AS source,
               b.ticker AS target,
               r.relation_type AS relation_type,
               r.weight AS weight,
               r.description AS description, r.reported_by AS reported_by, r.source_id AS source_id,
               r.source_url AS source_url, r.filing_date AS filing_date
        """
        with self.driver.session() as session:
            node_records = list(session.run(nodes_query, tickers=tickers))
            edge_records = list(session.run(edges_query, tickers=tickers))
        return self._format_cytoscape(node_records, edge_records)

    def get_full_graph(self) -> Dict[str, Any]:
        nodes_query = "MATCH (c:Company) RETURN c"
        edges_query = """
        MATCH (a:Company)-[r:CONNECTED]->(b:Company)
        RETURN a.ticker AS source,
               b.ticker AS target,
               r.relation_type AS relation_type,
               r.weight AS weight,
               r.description AS description, r.reported_by AS reported_by, r.source_id AS source_id,
               r.source_url AS source_url, r.filing_date AS filing_date
        """
        with self.driver.session() as session:
            node_records = list(session.run(nodes_query))
            edge_records = list(session.run(edges_query))
        return self._format_cytoscape(node_records, edge_records)

    def _format_cytoscape(self, node_records, edge_records) -> Dict[str, Any]:
        nodes = [
            {
                "data": {
                    "id": r["c"]["ticker"],
                    "label": r["c"]["name"],
                    "sector": r["c"].get("sector"),
                    "score": r["c"].get("score"),
                }
            }
            for r in node_records
        ]
        edges = [
            {
                "data": {
                    "id": f"{r['source']}_{r['target']}_{r['relation_type']}" + (
                        f"_SEC_{r['reported_by']}" if r["reported_by"] else ""
                    ),
                    "reported_by": r["reported_by"], "source_id": r["source_id"],
                    "source_url": r["source_url"], "filing_date": r["filing_date"],
                    "source": r["source"],
                    "target": r["target"],
                    "label": r["relation_type"],
                    "weight": r["weight"],
                    "description": r["description"],
                }
            }
            for r in edge_records
        ]
        return {"nodes": nodes, "edges": edges}
