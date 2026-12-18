import unittest
from unittest.mock import patch

from local_model import LocalModelUnavailable
from topic_store import CompanyTopicInfo
from workflows import topic_search
from workflows.topic_search import TopicExpansion, lucene_query, search_topic


SEMIS = "Semiconductors\nWe design and sell semiconductor devices and microchips for data centers."
SODA = "Beverages\nWe produce soft drinks and potato chips sold in grocery stores."


class FakeStore:
    """In-memory stand-in for TopicStore. Chunk similarities are fixed per chunk id."""

    def __init__(self, companies, chunks, edges=()):
        self._companies = companies
        self._chunks = chunks  # ticker -> [(id, text, similarity)]
        self._edges = edges

    def companies(self):
        return self._companies

    def indexed_model(self):
        return "test-embed"

    def vector_hits(self, vectors, model, k):
        return {cid: (t, sim) for t, items in self._chunks.items() for cid, _, sim in items}

    def fulltext_hits(self, query, limit=5000):
        terms = [t.strip('"').lower() for t in query.split(" OR ") if t]
        return {
            cid: (t, 1.0) for t, items in self._chunks.items() for cid, text, _ in items
            if any(term in text.lower() for term in terms)
        }

    def chunk_similarities(self, tickers, vectors, model):
        return {t: [(cid, sim if vectors else None) for cid, _, sim in self._chunks.get(t, [])] for t in tickers}

    def chunk_texts(self, ids):
        return {cid: ("Business", text) for items in self._chunks.values() for cid, text, _ in items if cid in ids}

    def neighbours(self, tickers):
        result = {}
        for a, b, kind in self._edges:
            if a in tickers:
                result.setdefault(a, []).append((b, kind, 1.0))
            if b in tickers:
                result.setdefault(b, []).append((a, kind, 1.0))
        return result


def company(ticker, sic=None, description=None, sector=None, indexed=True):
    return CompanyTopicInfo(ticker, ticker, sector, sic, description, indexed, "10-K", "2026-02-01", None)


EXPANSION = TopicExpansion(
    canonical_en="semiconductors", synonyms=["semiconductor", "microchip"], value_chain=["wafer"], sic_codes=[3674],
)


def embed(model, texts):
    return [[1.0, 0.0] for _ in texts]


class TopicSearchTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeStore(
            [
                company("NVDA", 3674, "SEMICONDUCTORS & RELATED DEVICES"),
                company("PEP", 2080, "BEVERAGES"),
                company("AAPL", 3571, "ELECTRONIC COMPUTERS"),
            ],
            {
                "NVDA": [("n1", SEMIS, 0.72), ("n2", SEMIS, 0.68), ("n3", "Employees\nWe have staff.", 0.2)],
                "PEP": [("p1", SODA, 0.30), ("p2", "Bottling plants and distribution.", 0.1)],
                "AAPL": [("a1", "Products\nWe sell phones.", 0.35), ("a2", "We buy semiconductor parts.", 0.52)],
            },
            edges=[("NVDA", "AAPL", "DOSTAWCA")],
        )

    def test_core_company_ranks_first_with_evidence(self):
        results, model = search_topic("półprzewodniki", self.store, EXPANSION, embed=embed, min_score=0)
        self.assertEqual(model, "test-embed")
        self.assertEqual([r.ticker for r in results][:2], ["NVDA", "AAPL"])
        nvda = results[0]
        self.assertGreaterEqual(nvda.score, 70)
        self.assertEqual(nvda.level, "bezpośrednie")
        self.assertEqual(nvda.signals.classification, 1.0)
        self.assertIn("semiconductor", nvda.evidence[0].snippet)
        self.assertIn("NVDA (DOSTAWCA)", results[1].related_via)

    def test_ambiguous_keyword_without_semantic_support_is_filtered(self):
        expansion = EXPANSION.model_copy(update={"synonyms": ["semiconductor", "chips"]})
        results, _ = search_topic("półprzewodniki", self.store, expansion, embed=embed)
        self.assertNotIn("PEP", [r.ticker for r in results])

    def test_revenue_exposure_from_matching_products(self):
        products = {"NVDA": [("Semiconductor GPUs", 85.0), ("Software", 15.0)], "PEP": [("Snacks", 60.0)]}

        def embed_products(model, texts):
            return [[0.0, 1.0] if t in {"Software", "Snacks", "Semiconductor GPUs"} else [1.0, 0.0] for t in texts]

        results, _ = search_topic("półprzewodniki", self.store, EXPANSION, products=products, embed=embed_products)
        nvda = next(r for r in results if r.ticker == "NVDA")
        self.assertEqual(nvda.signals.exposure, 0.85)
        self.assertEqual(nvda.matched_products, ["Semiconductor GPUs"])

    def test_unmatched_products_do_not_penalize_company(self):
        products = {"NVDA": [("GPU", 85.0)]}

        def embed_products(model, texts):
            return [[0.0, 1.0] if t == "GPU" else [1.0, 0.0] for t in texts]

        results, _ = search_topic("półprzewodniki", self.store, EXPANSION, products=products, embed=embed_products)
        nvda = next(r for r in results if r.ticker == "NVDA")
        self.assertIsNone(nvda.signals.exposure)
        self.assertGreaterEqual(nvda.score, 70)

    def test_lexical_fallback_without_embeddings(self):
        def offline(model, texts):
            raise OSError("offline")

        with self.assertLogs("workflows.topic_search", level="WARNING"):
            results, model = search_topic("półprzewodniki", self.store, EXPANSION, embed=offline)
        self.assertIsNone(model)
        self.assertEqual(results[0].ticker, "NVDA")

    def test_single_weak_signal_cannot_reach_full_score(self):
        store = FakeStore([company("XYZ", sector="Półprzewodniki", indexed=False)], {})
        results, _ = search_topic("półprzewodniki", store, EXPANSION, embed=embed)
        self.assertEqual(len(results), 1)
        self.assertLess(results[0].score, 40)

    def test_lucene_query_quotes_terms(self):
        self.assertEqual(lucene_query(['a "b"', "c\\d"]), '"a \\"b\\"" OR "c\\\\d"')


class ExpansionTests(unittest.TestCase):
    def test_terms_are_cleaned(self):
        expansion = TopicExpansion(
            canonical_en=" semiconductors ", synonyms=["Chip", "chip", "x", "integrated   circuit"],
            sic_codes=[3674, 3674, 12],
        )
        self.assertEqual(expansion.synonyms, ["Chip", "integrated circuit"])
        self.assertEqual(expansion.sic_codes, [3674])

    def test_fallback_when_model_unavailable(self):
        class NoCache:
            def __enter__(self):
                raise topic_search.SQLAlchemyError("no db")

            def __exit__(self, *args):
                return False

        with (
            patch.object(topic_search, "expand_phrase", side_effect=LocalModelUnavailable("down")),
            self.assertLogs("workflows.topic_search", level="WARNING"),
        ):
            expansion, source = topic_search.get_expansion("półprzewodniki", session_factory=NoCache)
        self.assertEqual(source, "fallback")
        self.assertEqual(expansion.canonical_en, "półprzewodniki")


if __name__ == "__main__":
    unittest.main()
