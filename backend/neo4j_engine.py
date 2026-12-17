import os
from typing import List, Optional, Dict, Any
from neo4j import GraphDatabase, Driver
from graph_engine import CompanyNode, RelationEdge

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

    def find_connection_path(self, start_ticker: str, end_ticker: str) -> Optional[List[str]]:
        if start_ticker == end_ticker:
            return [start_ticker]
        query = """
        MATCH (a:Company {ticker: $start}), (b:Company {ticker: $end})
        MATCH p = shortestPath((a)-[:CONNECTED*1..6]-(b))
        RETURN [node IN nodes(p) | node.ticker] AS path
        """
        with self.driver.session() as session:
            record = session.run(query, start=start_ticker, end=end_ticker).single()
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
               r.description AS description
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
               r.description AS description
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
                    "id": f"{r['source']}_{r['target']}_{r['relation_type']}",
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