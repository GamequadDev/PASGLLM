import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from data.edgar import CompanyFiling
from database import FilingArtifactDB, LatestFilingDB
from filing_store import FilingStore, classify, filing_blocks
from local_model import LocalModelResponseError, LocalModelTimeout
from workflows import filing_products as products
from workflows.company_report import filing_analysis_sources
from workflows.relationships import analyze, explicit_relations

FILING = CompanyFiling("123", "0000000123-26-000001", "10-K", "2026-02-01", "2025-12-31",
                       "x.htm", "https://www.sec.gov/x.htm")
COMPANIES = {"AAA": "Alpha Inc.", "BBB": "Bravo Inc.", "CCC": "Charlie Corp.", "DDD": "Delta Ltd."}
DOCUMENT = b"""
<h2>Item 1. Business</h2><h3>Products</h3>
<p>We offer Atlas to retailers.</p><p>We offer Atlas to healthcare providers.</p>
<h3>Competition</h3><p>Our current competitors include:</p>
<ul><li>Bravo Inc. and Charlie Corp. in the GPU market.</li><li>Delta Ltd. in the CPU market.</li></ul>
<h2>Item 1A. Risk Factors</h2><p>We purchase components from Charlie Corp.</p>
"""


class FilingServiceTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        FilingArtifactDB.__table__.create(engine)
        LatestFilingDB.__table__.create(engine)
        self.sessions = sessionmaker(bind=engine)
        self.store = FilingStore(self.sessions)
        self.fetch = self.enterContext(patch("filing_store.fetch_filing_document", return_value=DOCUMENT))
        self.enterContext(patch.object(products, "configured_model", return_value="model-a"))
        self.lookup = self.enterContext(patch("filing_store.find_business_filing", return_value=FILING))

    def test_one_download_across_workflows_and_restarts(self):
        report = analyze("AAA", FILING, "competitors", COMPANIES, self.store)
        self.assertEqual([r.target for r in report.relations], ["BBB", "CCC", "DDD"])
        self.assertIn("Our current competitors include:", report.relations[1].source_quote)
        self.assertEqual(report.relations[2].segments, ["CPU"])
        restarted = FilingStore(self.sessions)
        dependencies = analyze("AAA", FILING, "dependencies", COMPANIES, restarted)
        dep, = dependencies.relations
        self.assertEqual((dep.source, dep.target, dep.relation_type), ("CCC", "AAA", "SUPPLIES"))
        doc = restarted.document(FILING)
        self.assertFalse(any("components" in p.text for p in doc.products))
        self.assertFalse(any("components" in p.text for p in doc.topics))
        self.assertTrue(any("RISKS" in p.categories for p in doc.excerpts))
        self.assertEqual(analyze("AAA", FILING, "competitors", COMPANIES, restarted), report)
        self.fetch.assert_called_once()
        restarted.document(replace(FILING, accession_number="0000000123-27-000002"))
        self.assertEqual(self.fetch.call_count, 2)

    def test_registry_change_recomputes_facts_without_parsing_again(self):
        first = analyze("AAA", FILING, "competitors", {"AAA": "Alpha Inc."}, self.store)
        self.assertFalse(first.relations)
        second = analyze("AAA", FILING, "competitors", COMPANIES, self.store)
        self.assertEqual(len(second.relations), 3)
        self.fetch.assert_called_once()

    def test_slow_product_generation_does_not_block_relations_or_duplicate_inference(self):
        entered, release = Event(), Event()

        def delayed(*args):
            entered.set()
            release.wait(5)
            return ()

        with patch.object(products, "_compute_products", side_effect=delayed) as compute, ThreadPoolExecutor(3) as pool:
            first = pool.submit(products.extract_filing_products, "AAA", store=self.store)
            self.assertTrue(entered.wait(2))
            second = pool.submit(products.extract_filing_products, "AAA", store=self.store)
            peers = pool.submit(analyze, "AAA", FILING, "competitors", COMPANIES, self.store)
            try:
                self.assertEqual(len(peers.result(timeout=2).relations), 3)
                self.assertFalse(first.done())
            finally:
                release.set()
            self.assertEqual(first.result(), second.result())
            compute.assert_called_once()
            self.fetch.assert_called_once()

    def test_complete_result_survives_restart_and_retains_private_variant_quote(self):
        child = products.FilingProductVariant(name="Atlas Pro", description="Model", kind="model", source_id="v",
                                               source_quote="Atlas Pro is available to retailers.")
        item = products.FilingProduct(name="Atlas", description="Family", kind="product_family", source_id="p",
                                      passage_id="p1", section="Products", source_quote="We sell Atlas.", variants=(child,))
        with patch.object(products, "_compute_products", return_value=(item,)) as compute:
            result = products.extract_filing_products("AAA", store=self.store)
            cached = products.extract_filing_products("AAA", store=FilingStore(self.sessions))
            self.assertEqual(cached, result)
            self.lookup.assert_called_once_with("AAA")
            self.assertEqual(filing_analysis_sources(cached)[-1].source_quote, child.source_quote)
            self.assertNotIn("source_quote", cached.items[0].variants[0].model_dump())
            compute.assert_called_once()
            products.extract_filing_products("AAA", store=self.store, refresh=True)
            with patch.object(products, "configured_model", return_value="different"):
                products.extract_filing_products("AAA", store=self.store)
            self.assertEqual(compute.call_count, 3)
        self.fetch.assert_called_once()

    def test_timeouts_and_partial_failures_do_not_poison_cache(self):
        with patch.object(products, "_compute_products", side_effect=[
            LocalModelTimeout(), products.PartialProductExtraction(()), (), LocalModelTimeout(),
        ]) as compute:
            with self.assertRaises(LocalModelTimeout):
                products.extract_filing_products("AAA", store=self.store)
            self.assertTrue(products.extract_filing_products("AAA", store=self.store).partial)
            self.assertEqual(products.extract_filing_products("AAA", store=self.store).status, "empty")
            with self.assertRaises(LocalModelTimeout):
                products.extract_filing_products("AAA", store=self.store, refresh=True)
            self.assertEqual(products.extract_filing_products("AAA", store=self.store).status, "empty")
            self.assertEqual(compute.call_count, 4)

    def test_compact_mode_grounding_and_separate_cache(self):
        replies = [
            ("test", '{"names":["Atlas","Atlas","Imaginary"]}'),
            ("test", '{"products":[{"id":1,"kind":"product","description":"Dla handlu."}]}'),
        ]
        with patch.object(products, "generate_json", side_effect=replies) as model:
            result = products.extract_filing_products("AAA", store=self.store, fast=True)
            self.assertEqual([p.name for p in result.items], ["Atlas"])
            self.assertIn("Atlas", result.items[0].source_quote)
            offers = json.loads(model.call_args.args[0][1]["content"])["offers"]
            self.assertEqual(len(offers), 1)
            self.assertEqual(products.extract_filing_products("AAA", store=self.store, fast=True), result)
            self.assertEqual(model.call_count, 2)
        with patch.object(products, "_compute_products", return_value=()) as standard:
            products.extract_filing_products("AAA", store=self.store)
            standard.assert_called_once()

    def test_no_unknown_evidence_reference(self):
        with patch.object(products, "generate_json", side_effect=[
            ("test", '{"names":["Atlas"]}'),
            ("test", '{"products":[{"id":3,"kind":"product","description":"Unknown."}]}'),
        ]), self.assertRaises(LocalModelResponseError):
            products._fast_products(self.store.document(FILING).products)

    def test_external_formats_access_channels_and_standards_are_not_products(self):
        for name, quote in [
            ("Excel", "Atlas runs inside the tools people use, such as Excel and Word."),
            ("Alpha", "•Alpha. We recently launched an AI services company with two partners."),
            ("Excel", "We provide skills for common formats like Word, Excel, and PDF."),
            ("Vendor Cloud", "Customers can access Atlas through Vendor Cloud."),
            ("ABC", "ABC is an open standard we introduced."),
        ]:
            self.assertTrue(products._secondary_reference(name, quote))
        self.assertFalse(products._secondary_reference("Atlas", "Customers can access Atlas via Vendor Cloud."))


class RelationTests(unittest.TestCase):
    def test_role_from_list_introduction_ends_at_next_paragraph(self):
        body = b"<p>Our suppliers include:</p><ul><li>Bravo and Charlie for memory.</li></ul><p>We met Delta yesterday.</p>"
        rows = explicit_relations("AAA", FILING, classify(filing_blocks(body)), COMPANIES, "dependencies")
        self.assertEqual([(r.source, r.target) for r in rows], [("BBB", "AAA"), ("CCC", "AAA")])

    def extract(self, text, scope="dependencies"):
        return explicit_relations("AAA", FILING, classify(filing_blocks(f"<p>{text}</p>".encode())), COMPANIES, scope)

    def test_direction_and_provenance(self):
        for text, kind, src, dst in [
            ("We purchase memory from Bravo.", "SUPPLIES", "BBB", "AAA"),
            ("We buy goods from Bravo.", "SUPPLIES", "BBB", "AAA"),
            ("Bravo provides us with components.", "SUPPLIES", "BBB", "AAA"),
            ("We sell memory to Bravo.", "SUPPLIES", "AAA", "BBB"),
            ("We license patents from Bravo.", "LICENSES_TO", "BBB", "AAA"),
            ("We license patents to Bravo.", "LICENSES_TO", "AAA", "BBB"),
            ("We utilize foundries such as Bravo.", "MANUFACTURES_FOR", "BBB", "AAA"),
            ("We manufacture processors for Bravo.", "MANUFACTURES_FOR", "AAA", "BBB"),
            ("Our strategic partnership with Bravo is ongoing.", "PARTNERS_WITH", "AAA", "BBB"),
            ("We have invested in Bravo.", "INVESTS_IN", "AAA", "BBB"),
            ("We own a 20% stake in Bravo.", "OWNS", "AAA", "BBB"),
            ("We distribute products for Bravo.", "DISTRIBUTES_FOR", "AAA", "BBB"),
        ]:
            with self.subTest(text=text):
                edge, = self.extract(text)
                self.assertEqual((edge.relation_type, edge.source, edge.target), (kind, src, dst))
                self.assertEqual(edge.source_quote, text)
                self.assertEqual(edge.source_url, FILING.source_url)
                self.assertEqual(edge.evidence_type, "EXPLICIT")

    def test_no_self_link_negation_or_merely_mentioned_company(self):
        for sentence in ("We buy goods from Alpha.", "We no longer purchase chips from Bravo.",
                         "We have met with Charlie.", "We buy products from Bravox."):
            self.assertEqual(self.extract(sentence), [])
        self.assertEqual(self.extract("Bravo is not a competitor.", "competitors"), [])
        self.assertEqual(self.extract("We compete against Charlie.", "dependencies"), [])
        self.assertFalse(self.extract("We purchase chips from Bravo.", "competitors"))
