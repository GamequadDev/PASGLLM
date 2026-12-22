import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from data.edgar import CompanyFiling
from data.filing_text import PASSAGE_CHARS, FilingPassage, business_passages, filing_passages
from local_model import LocalModelResponseError, LocalModelTimeout
from workflows import filing_products, product_search


FILING = CompanyFiling(
    cik="0000000001",
    accession_number="0000000001-26-000001",
    form="10-K",
    filing_date="2026-02-01",
    report_date="2025-12-31",
    primary_document="filing.htm",
    source_url="https://www.sec.gov/Archives/edgar/data/1/000000000126000001/filing.htm",
)


def product(name, passage_id, first_sentence=1, last_sentence=None, **details):
    return {
        "name": name,
        "description": f"Opis {name}.",
        "kind": "product",
        "passage_id": passage_id,
        "first_sentence": first_sentence,
        "last_sentence": first_sentence if last_sentence is None else last_sentence,
        **details,
    }


def catalogue(names, sentence=1):
    return {"names": names, "description": "Programy dla sklepów.", "kind": "application", "first_sentence": sentence}


def positioned_line(text, top, left=72, weight="normal"):
    return (
        f'<div style="line-height:7.56pt;position:absolute;top:{top}pt;width:612pt">'
        f'<font style="font-weight:{weight};left:{left}pt">{text}</font></div>'
    )


class BusinessPassagesTests(unittest.TestCase):
    def test_longer_product_passages_leave_topic_index_boundaries_unchanged(self):
        sentences = ["We sell Alpha."] + ["We offer " + ("equipment " * 47) + "to hospitals."] * 3
        document = ("<h2>Item 1. Business</h2><p>" + " ".join(sentences) + "</p>").encode()
        indexed = filing_passages(document, "10-K")
        products = filing_passages(document, "10-K", max_chars=filing_products.PRODUCT_PASSAGE_CHARS)
        self.assertEqual(len(indexed), 2)
        self.assertEqual(len(products), 1)
        self.assertEqual(list(products[0].sentences), sentences)

    def test_retains_entire_catalogue_and_semicolon_lists(self):
        body = "".join(f"<li>Atlas {i}: A platform for shops;</li>" for i in range(18))
        document = f"<h2>Item 1. Business</h2><h3>Products</h3><ul>{body}</ul>".encode()
        passages = business_passages(document, "10-K")
        self.assertCountEqual(
            [n for p in passages for n in p.listed_products], [f"Atlas {i}" for i in range(18)]
        )
        self.assertTrue(all(None not in p.sentences for p in passages))

    def test_product_table_keeps_each_name_with_its_own_description(self):
        document = b"""
            <h2>Item 4. Information about Example</h2><h3>Products</h3>
            <table><tr><th>Product</th><th>Use</th></tr>
            <tr><td>Atlas Pro</td><td>Inventory management</td></tr>
            <tr><td>Nova</td><td>Customer support</td></tr></table>
            <h2>Item 4A. Other</h2>
        """
        passages = business_passages(document, "20-F")
        self.assertCountEqual(
            [(p.listed_products, p.sentences) for p in passages if p.listed_products],
            [(("Atlas Pro",), ("Atlas Pro Inventory management",)), (("Nova",), ("Nova Customer support",))],
        )

    def test_supplements_do_not_absorb_risk_factors(self):
        document = b"""
            <h2>Item 1. Business</h2><p>We sell CoreSuite.</p>
            <h2>Item 1A. Risk Factors</h2><p>We sell RiskSuite.</p>
            <h2>Revenue Recognition</h2><p>We license DeltaSuite to retailers.</p>
            <h2>Competition</h2><p>We sell UnrelatedSuite.</p>
        """
        self.assertCountEqual([p.text for p in business_passages(document, "10-K")], [
            "We sell CoreSuite.", "We license DeltaSuite to retailers.",
        ])

    def test_extracts_body_subsections_and_skips_navigation_and_hidden_text(self):
        document = b"""
            <table><tr><td>Item 1.</td><td>Business</td><td>1</td></tr>
                   <tr><td>Item 1A.</td><td>Risk Factors</td></tr></table>
            <h2>Item 1. Business</h2>
            <div><span style="font-weight: 700">Product Families</span></div>
            <p>We offer <span>AlphaSuite</span> for businesses.</p>
            <p hidden>We offer HiddenSuite.</p>
            <a href="#toc"><div>Table of Contents</div></a>
            <h3>Customer Services</h3>
            <p>We provide BravoCare for businesses.</p>
            <div>Item 1A. Risk Factors</div>
            <p>We sell OutsideSuite.</p>
        """
        self.assertEqual(
            [(passage.section, passage.text) for passage in business_passages(document, "10-K")],
            [
                ("Product Families", "We offer AlphaSuite for businesses."),
                ("Customer Services", "We provide BravoCare for businesses."),
            ],
        )

    def test_preserves_words_of_a_long_paragraph(self):
        words = [f"referenceword{i:04d}" for i in range(240)]
        document = f"<h2>Item 1. Business</h2><p>{' '.join(words)}</p><h2>Item 1A. Risk Factors</h2>"
        passages = business_passages(document.encode(), "10-K")
        self.assertGreater(len(passages), 1)
        self.assertEqual(" ".join(passage.text for passage in passages).split(), words)
        self.assertTrue(all(len(passage.text) <= PASSAGE_CHARS for passage in passages))

    def test_picks_passages_from_both_offer_subsections(self):
        repeated = "<p>We sell AlphaSuite. " + "Our products cover many requirements. " * 30 + "</p>"
        document = (
            "<h2>Item 4. Information on the Company</h2>"
            f"<h3>Main Products</h3>{repeated * 15}"
            "<h3>Field Services</h3><p>BravoCare handles equipment maintenance.</p>"
            "<h2>Item 4A. Unresolved Staff Comments</h2>"
        )
        passages = business_passages(document.encode(), "20-F")
        self.assertGreater(len(passages), 12)
        self.assertIn("Field Services", {passage.section for passage in passages[:4]})
        self.assertEqual(len({passage.id for passage in passages}), len(passages))

    def test_reads_business_section_of_a_prospectus(self):
        document = b"""
            <div>Our Business</div><h3>Services</h3><p>We provide AlphaCare.</p>
            <div>Management</div><p>Executive biographies.</p>
        """
        passages = business_passages(document, "S-1")
        self.assertEqual([passage.text for passage in passages], ["We provide AlphaCare."])

    def test_reserves_passages_for_markets_listed_in_the_filing(self):
        distractors = "".join(
            f"<h3>Technology Topic {index}</h3><p>We launched and sell TechSuite for teams.</p>"
            for index in range(20)
        )
        document = f"""
            <h2>Item 1. Business</h2>
            <h3>Our Markets</h3><p>Our two markets are Data Center and Gaming.</p>
            <h4>Data Center</h4><p>Blackwell Ultra accelerates compute-intensive tasks.</p>
            <h4>Gaming</h4><p>GeForce RTX 50 Series supports desktop and notebook PCs.</p>
            {distractors}
            <h2>Item 1A. Risk Factors</h2>
        """.encode()
        passages = business_passages(document, "10-K")

        self.assertEqual({passage.section for passage in passages if passage.business_line}, {"Data Center", "Gaming"})
        self.assertEqual(len(passages), 12)

    def test_joins_positioned_lines_without_merging_other_columns_or_paragraphs(self):
        lines = [
            positioned_line("Product Families", 100, weight="bold"),
            positioned_line("•AlphaSuite. Our platform supports long-", 121, left=90),
            positioned_line("running data jobs.", 132.4, left=108),
            positioned_line("Unrelated column.", 143.8, left=420),
            positioned_line("The next paragraph starts here.", 164.2),
        ]
        document = f"<h2>Business</h2><div>{''.join(lines)}</div><h2>Management</h2>".encode()
        passages = business_passages(document, "424B4")
        self.assertEqual(passages[0].listed_products, ("AlphaSuite",))
        self.assertEqual(passages[0].sentences, (
            "•AlphaSuite. Our platform supports long-running data jobs.",
            "Unrelated column.",
            "The next paragraph starts here.",
        ))


class FilingProductsTests(unittest.TestCase):
    def test_comparison_uses_normalized_names_without_inventing_discontinuations(self):
        previous = replace(FILING, filing_date="2025-01-31", report_date="2024-12-31")
        def item(name):
            return filing_products.FilingProduct(
                name=name, description="Opis.", kind="product", passage_id="p1", source_id="s1",
                section="Products", source_quote=f"We offer {name} to consumers.",
            )
        current = filing_products.FilingProducts("available", FILING, (item("CloudPro"), item("NewSuite")))
        with (
            patch.object(filing_products, "fetch_annual_filings", return_value=[FILING, previous]),
            patch.object(filing_products, "_read_products", return_value=(item("Cloud-Pro"), item("Legacy"))),
        ):
            comparison = filing_products.compare_previous_filing("TEST", current)
            self.assertEqual(comparison.in_both, ["CloudPro"])
            self.assertEqual(comparison.current_only, ["NewSuite"])
            self.assertEqual(comparison.previous_only, ["Legacy"])
            self.assertIsNone(filing_products.compare_previous_filing("TEST", replace(current, partial=True)))

    def test_filters_acquired_company_and_platform_targets(self):
        self.assertTrue(filing_products._incidental_name("Acme", "Our acquisition of Acme expanded our business."))
        self.assertTrue(filing_products._incidental_name("Fiber", "Our platforms for Copper and Fiber."))
        self.assertFalse(filing_products._incidental_name("Atlas", "We offer Atlas for enterprise customers."))

    def test_explicit_line_groups_verified_children_and_preserves_citations(self):
        body = "Atlas is a range of tools. The Atlas line includes Pro and Mini. Plus works with Atlas."
        passage = FilingPassage("p1", "Products", body, (body,), ())
        def item(name, source, quote):
            return filing_products.FilingProduct(
                name=name, description="Opis.", kind="product", passage_id="p1", source_id=source,
                section=passage.section, source_quote=quote,
            )
        products = [
            item("Atlas", "s1", "Atlas is a range of tools."),
            item("Pro", "s2", "The Atlas line includes Pro and Mini."),
            item("Plus", "s3", "Plus works with Atlas."),
        ]
        result = {p.name: p for p in filing_products._select_products(products, [passage])}
        self.assertEqual(set(result), {"Atlas", "Plus"})
        self.assertEqual(result["Atlas"].kind, "product_family")
        child, = result["Atlas"].variants
        self.assertEqual((child.name, child.source_id, child.source_quote), ("Pro", "s2", products[1].source_quote))

    def test_raw_material_requires_direct_sales_evidence(self):
        passage = FilingPassage("p1", "Raw Materials", "", (), ())
        item = filing_products.FilingProduct(
            name="Sugar", description="Opis.", kind="product", passage_id="p1", source_id="s1",
            section=passage.section, source_quote="Sugar is one of our main ingredients.",
        )
        self.assertFalse(filing_products._select_products([item], [passage]))
        sold = item.model_copy(update={"source_quote": "We also sell Sugar to customers."})
        self.assertEqual(filing_products._select_products([sold], [passage]), (sold,))

    @patch.dict("os.environ", OLLAMA_EMBED_MODEL="test")
    def test_semantic_passages_supplement_and_never_replace_lexical_hits(self):
        examples = [FilingPassage(f"p{i}", "Business", str(i), ("sentence",), ()) for i in range(5)]
        vectors = [[1, 0], [0, 1], [-1, -1], [1, 0], [0, 1], [0.7, 0.7]]
        with patch.object(product_search, "_embeddings", return_value=vectors):
            result = product_search.semantic_passages(examples, examples[:1])
        self.assertEqual(result, examples[2:])
        with (
            patch.object(product_search, "_embeddings", side_effect=OSError("offline")),
            self.assertLogs("workflows.product_search", level="WARNING"),
        ):
            self.assertEqual(product_search.semantic_passages(examples, examples[:1]), [])

    def test_header_evidence_is_in_quote_and_cross_references_reach_verifier(self):
        document = b"""
            <h2>Item 1. Business</h2><h3>Atlas Pro</h3><p>We offer this platform to retailers.</p>
            <h3>Services</h3><p>Atlas Pro is also available for schools.</p>
        """
        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=[
                ("test", json.dumps({"products": [product("Atlas Pro", "p1")]})),
                ("test", '{"product_ids":[1]}'),
            ]) as model,
        ):
            item, = filing_products._read_products(FILING)
        candidate = json.loads(model.call_args.args[0][1]["content"])["candidates"][0]
        self.assertEqual(candidate["other_mentions"], ["Atlas Pro is also available for schools."])
        self.assertEqual(item.mention_count, 2)
        self.assertEqual(item.source_quote, "Atlas Pro\nWe offer this platform to retailers.")
        self.assertGreater(item.evidence_score, 30)

    def test_dense_catalogue_splits_names_into_requests_and_rejects_inventions(self):
        names = [f"Suite{i}" for i in range(filing_products.CATALOGUE_BATCH_SIZE + 1)]
        document = ("<h2>Item 1. Business</h2><h3>Products</h3>We offer " + ", ".join(names) + ".").encode()
        requests = []

        def response(messages, schema):
            context = json.loads(messages[1]["content"])
            if "names" in schema["properties"]:
                return "test", json.dumps({"names": names + ["Fake", names[0]]})
            if "product_ids" in schema["properties"]:
                return "test", json.dumps({"product_ids": [c["id"] for c in context["candidates"]]})
            self.assertTrue(messages[0]["content"].startswith(filing_products.CATALOGUE_PROMPT))
            requests.append(context["expected_names"])
            extra = ["Fake", requests[-1][0]] if len(requests[-1]) == 1 else []
            return "test", json.dumps({"products": [catalogue(requests[-1] + extra)]})

        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=response),
        ):
            items = filing_products._read_products(FILING)
        self.assertEqual([len(r) for r in requests], [filing_products.CATALOGUE_BATCH_SIZE, 1])
        self.assertCountEqual([item.name for item in items], names)
        self.assertTrue(all(item.source_id == items[0].source_id for item in items))

    def test_pack_by_serialized_size_and_preserve_every_passage_and_name(self):
        requests = []
        for i in range(8):
            text = "a" * (1700 if i < 3 else 40)
            passage = FilingPassage(f"p{i+1}", "Products", text, (text,), ())
            requests.append((passage, (f"Item{i}", f"Suite{i}")))
        packed = list(filing_products._extraction_batches(requests))
        self.assertEqual([p for group, _ in packed for p in group], [p for p, _ in requests])
        self.assertEqual([n for _, group in packed for n in group], [n for _, names in requests for n in names])
        for group, names in packed:
            data = filing_products._prompt_data(filing_products._extraction_context(group, names))
            self.assertLessEqual(len(data), filing_products.EXTRACTION_DATA_CHARS)
            self.assertLessEqual(len(group), filing_products.BATCH_SIZE)
            self.assertLessEqual(len(names), filing_products.MAX_BATCH_PRODUCTS)

    def test_skip_procurement_and_feature_lists_unless_the_company_offers_them(self):
        def passage(index, text):
            label = (text[1:].split(".")[0],) if text.startswith("•") else ()
            return FilingPassage(f"p{index}", "Our Platform", text, (text if label else None,), label)

        corpus = [
            passage(1, "Platform Features"),
            passage(2, "•Alpha. Users can change their preferences."),
            passage(3, "•Beta. We offer Beta to developers."),
            passage(4, "Other Services"),
            passage(5, "•Gamma. Retailer billing software."),
            passage(6, "•Delta. We procure Delta from an outside vendor."),
            passage(7, "•Omega. We purchase inputs and we sell Omega."),
        ]
        features = filing_products._feature_lists(corpus)
        selected = [p.id for p in corpus[1:] if filing_products._possible_offer(p, features)]
        self.assertEqual(selected, ["p3", "p5", "p7"])

    def test_rule_checks_before_verification_keep_unique_supported_evidence(self):
        def evidence(name, text):
            passage = FilingPassage("p1", "Products", text, (text,), ())
            candidate = filing_products.ProductCandidate(**product(name, "p1"))
            return filing_products.ProductEvidence(candidate, passage, text)

        valid = evidence("Atlas", "We offer Atlas to hospitals.")
        future = evidence("Nova", "We will provide expanded access to Nova.")
        with patch.object(filing_products, "generate_json", return_value=("test", '{"product_ids":[1]}')) as model:
            result = filing_products._verify_products([future, valid, valid], [], filing_products._FilingBatches())
        model.assert_called_once()
        rows = json.loads(model.call_args.args[0][1]["content"])["candidates"]
        self.assertEqual([row["name"] for row in rows], ["Atlas"])
        self.assertEqual([item.name for item in result], ["Atlas"])

    def test_reporting_terms_do_not_displace_brands(self):
        text = '“Company Trademark Drinks” means drinks sold under our brands, including Alpha and Beta.'
        passage = FilingPassage("p1", "Products", text, (text,), ())
        names = ["Company Trademark Drinks", "Alpha", "Beta"]
        with patch.object(filing_products, "generate_json", return_value=("test", json.dumps({"names": names}))):
            self.assertEqual(filing_products._discover_names(passage), ("Alpha", "Beta"))

    def test_batched_retries_split_after_truncation_and_keep_original_citations(self):
        names = ["Atlas", "Bravo", "Charlie", "Delta", "Echo"]
        rows = "".join(f"<li>{name}. We offer this product to retailers.</li>" for name in names)
        document = f"<h2>Item 1. Business</h2><h3>Products</h3><ul>{rows}</ul>".encode()
        requests = []

        def respond(messages, schema):
            data = json.loads(messages[1]["content"])
            if "product_ids" in schema["properties"]:
                return "test", json.dumps({"product_ids": [c["id"] for c in data["candidates"]]})
            expected = data["expected_names"]
            requests.append(expected)
            if not expected:
                return "test", '{"products":[]}'
            if len(expected) == 5:
                raise LocalModelResponseError("Ollama reached the analysis output limit.")
            self.assertEqual(expected, [p["listed_products"][0] for p in data["passages"]])
            return "test", json.dumps({"products": [
                product(p["listed_products"][0], p["id"]) for p in data["passages"]
            ]})

        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=respond),
        ):
            products = filing_products._read_products(FILING)
        self.assertEqual(requests, [[], names, names[:2], names[2:]])
        self.assertCountEqual([p.name for p in products], names)
        self.assertTrue(all(p.source_quote.startswith(p.name) for p in products))

    def test_grouped_names_require_individual_evidence(self):
        sentences = ("We offer Alpha to retailers.", "We also sell Bravo to retailers.")
        passage = FilingPassage("p8", "Products", " ".join(sentences), sentences, ())
        groups = [catalogue(["Alpha®", "ALPHA", "Bravo", "Charlie"]), catalogue(["Bravo"], 2)]
        with patch.object(filing_products, "generate_json", return_value=("test", json.dumps({"products": groups}))):
            items, unmatched = filing_products._extract_batch((passage,), ("Alpha", "Bravo"), catalogue=True)
        self.assertFalse(unmatched)
        self.assertEqual([(i.candidate.name, i.quote) for i in items], [("Alpha", sentences[0]), ("Bravo", sentences[1])])

    def test_grouped_family_keeps_definition_and_variant_names_in_the_citation(self):
        sentences = ("Atlas is our range of printers.", "The Atlas line includes Pro, Mini and Plus.")
        passage = FilingPassage("p8", "Products", " ".join(sentences), sentences, ())
        names = ("Atlas", "Pro", "Mini", "Plus")
        for sentence in (1, 2):
            entry = {**catalogue(names, sentence), "kind": "product_family", "description": "Drukarki."}
            with (
                self.subTest(sentence=sentence),
                patch.object(filing_products, "generate_json", side_effect=[
                    ("test", json.dumps({"products": [entry]})),
                    ("test", '{"product_ids":[1,2,3,4]}'),
                ]),
            ):
                batches = filing_products._FilingBatches()
                items, unmatched = batches.extract((passage,), names, catalogue=True)
                self.assertFalse(unmatched)
                verified = filing_products._verify_products(items, [], batches)
                family, = filing_products._select_products(verified, [passage])
                self.assertEqual(family.name, "Atlas")
                self.assertEqual(family.source_quote, passage.text)
                self.assertCountEqual([v.name for v in family.variants], names[1:])
                self.assertTrue(all(v.kind == "product" for v in family.variants))

    def test_separate_model_descriptions_use_individual_citations(self):
        sentences = ("We offer Model 3, Y, S and X.", "Model Y and Model S are sedans.", "Model X is an SUV.")
        passage = FilingPassage("p1", "Vehicles", " ".join(sentences), sentences, ())
        self.assertFalse(filing_products._shared_listing(passage, ("Model 3", "Model Y", "Model S", "Model X")))

    def test_bad_group_retries_with_individual_products(self):
        names = [f"Suite{i}" for i in range(6)]
        document = ("<h2>Item 1. Business</h2><h3>Products</h3>We offer " + ", ".join(names) + ".").encode()
        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=[
                ("test", json.dumps({"names": names})),
                LocalModelResponseError("Ollama reached the analysis output limit."),
                ("test", json.dumps({"products": [product(n, "p1") for n in names[:5]]})),
                ("test", json.dumps({"products": [product(names[5], "p1")]})),
                ("test", '{"product_ids":[1,2,3,4,5,6]}'),
            ]),
            self.assertLogs("workflows.filing_products", level="WARNING"),
        ):
            items = filing_products._read_products(FILING)
        self.assertCountEqual([item.name for item in items], names)

    def test_avoid_supplier_catalogues_but_keep_direct_sales(self):
        document = b"""
            <h2>Item 1. Business</h2>
            <h3>Raw Materials</h3><p>We purchase inputs including Sugar, Water, Flour, Salt, Cocoa.</p>
            <h3>Suppliers</h3><p>We also sell Atlas to retailers.</p>
            <h3>Manufacturing</h3><p>We manufacture in Spain, Greece, Italy, France, Ireland.</p>
        """
        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", return_value=("test", '{"products":[]}')) as model,
        ):
            filing_products._read_products(FILING)
        model.assert_called_once()
        data = model.call_args.args[0][1]["content"]
        self.assertNotIn("Sugar", data)
        self.assertIn("Atlas", data)
        self.assertIn("Spain", data)

    def test_preserves_plus_and_ignores_trademarks_in_name_matching(self):
        self.assertTrue(filing_products._contains_name("Atlas® Pro", "Atlas Pro"))
        self.assertNotEqual(filing_products._product_key("Atlas+"), filing_products._product_key("Atlas"))

    def test_hundreds_of_unrelated_pages_do_not_increase_model_input(self):
        body = (
            b"<h2>Item 1. Business</h2><p>We offer Atlas to retailers.</p>"
            b"<h2>Item 1A. Risk Factors</h2>"
        )
        page = b"<div>" + b"<p>Risk disclosure about future costs and uncertainty.</p>" * 40 + b"</div>"
        calls = []
        for document in (body, body + page * 300):
            filing_products._read_products.cache_clear()
            with (
                patch.object(filing_products, "fetch_filing_document", return_value=document),
                patch.object(filing_products, "generate_json", side_effect=[
                    ("test", json.dumps({"products": [product("Atlas", "p1")]})),
                    ("test", '{"product_ids":[1]}'),
                ]) as model,
            ):
                item, = filing_products._read_products(FILING)
                self.assertEqual(item.name, "Atlas")
                calls.append(model.call_args_list)
        self.assertEqual(calls[0], calls[1])
        extraction, verification = calls[0]
        self.assertTrue(extraction.args[0][0]["content"].startswith(filing_products.PRODUCT_PROMPT))
        self.assertIn('"availability"', extraction.args[0][0]["content"])
        self.assertNotIn('"properties"', verification.args[0][0]["content"])
        self.assertIn("product_ids", verification.args[1]["properties"])

    def test_long_quotes_split_without_losing_text_or_changing_candidate_ids(self):
        batches = []
        candidates = []
        for i in range(7):
            name = f"Platform{i}"
            quote = f"We offer {name}. " + "x" * 1200
            passage = FilingPassage(f"p{i+1}", "Platforms", quote, (quote,), ())
            candidate = filing_products.ProductCandidate(**product(name, passage.id))
            candidates.append(filing_products.ProductEvidence(candidate, passage, quote, ("a" * 200, "b" * 200)))

        def verify(messages, schema):
            data = messages[1]["content"]
            self.assertLessEqual(len(data), filing_products.VERIFICATION_DATA_CHARS)
            items = json.loads(data)["candidates"]
            ids = [row["id"] for row in items]
            self.assertEqual(ids, schema["properties"]["product_ids"]["items"]["enum"])
            batches.append(ids)
            return "test", json.dumps({"product_ids": ids})

        failures = []
        with patch.object(filing_products, "generate_json", side_effect=verify):
            items = filing_products._verify_products(candidates, failures, filing_products._FilingBatches(), first_id=11)
        self.assertFalse(failures)
        self.assertGreater(len(batches), 2)
        self.assertEqual([i for batch in batches for i in batch], list(range(11, 18)))
        self.assertEqual([p.source_quote for p in items], [c.quote for c in candidates])

    def setUp(self):
        filing_products._read_products.cache_clear()
        self.addCleanup(filing_products._read_products.cache_clear)
        self.addCleanup(filing_products._interrupted.clear)

    def test_timeout_resumes_only_completed_batches_of_the_same_filing(self):
        names = [f"Suite{i}" for i in range(17)]
        document = ("<h2>Item 1. Business</h2><h3>Products</h3>We offer " + ", ".join(names) + ".").encode()
        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=[
                ("test", json.dumps({"names": names})),
                ("test", json.dumps({"products": [catalogue(names[:16])]})),
                ("test", json.dumps({"products": [catalogue(names[16:])]})),
                ("test", json.dumps({"product_ids": list(range(1, 15))})),
                LocalModelTimeout("timed out"),
                ("test", '{"product_ids":[15,16,17]}'),
            ]) as model,
        ):
            with self.assertRaises(LocalModelTimeout):
                filing_products._read_products(FILING)
            self.assertEqual(filing_products._read_products.cache_info().currsize, 0)
            items = filing_products._read_products(FILING)
        self.assertCountEqual([item.name for item in items], names)
        self.assertEqual(model.call_count, 6)
        self.assertEqual(model.call_args_list[-1], model.call_args_list[-2])
        self.assertNotIn(FILING, filing_products._interrupted)

    def test_timeout_does_not_reuse_evidence_if_the_text_changes(self):
        documents = [f"<h2>Item 1. Business</h2>We sell {name} to retailers.".encode() for name in ("Atlas", "Nova")]
        with (
            patch.object(filing_products, "fetch_filing_document", side_effect=documents),
            patch.object(filing_products, "generate_json", side_effect=[
                ("test", json.dumps({"products": [product("Atlas", "p1")]})),
                LocalModelTimeout("timed out"),
                ("test", json.dumps({"products": [product("Nova", "p1")]})),
                ("test", '{"product_ids":[1]}'),
            ]),
        ):
            with self.assertRaises(LocalModelTimeout):
                filing_products._read_products(FILING)
            item, = filing_products._read_products(FILING)
        self.assertEqual(item.name, "Nova")

    def test_batches_candidates_and_keeps_only_products_approved_by_verifier(self):
        document = b"""
            <h2>Item 1. Business</h2>
            <h3>Cloud Services</h3><p>We offer AlphaSuite to enterprise customers.</p>
            <h3>Data Products</h3><p>We sell Alpha-Suite as a hosted service.</p>
            <h3>Support Services</h3><p>We provide DeltaCare technical support.</p>
            <h3>Facilities</h3><p>The company introduced OfficePark as the name of its new office.</p>
            <h3>Competition</h3><p>Our competitor sells RivalSuite to enterprises.</p>
            <h3>Roadmap</h3><p>We plan to launch FutureSuite next year.</p>
            <h2>Item 1A. Risk Factors</h2>
        """
        examples = [
            ("AlphaSuite", "We offer AlphaSuite to enterprise customers."),
            ("Alpha-Suite", "We sell Alpha-Suite as a hosted service."),
            ("DeltaCare", "We provide DeltaCare technical support."),
            ("RivalSuite", "Our competitor sells RivalSuite to enterprises."),
            ("FutureSuite", "We plan to launch FutureSuite next year."),
        ]

        def response(messages, schema):
            context = json.loads(messages[1]["content"])
            if schema == filing_products.PRODUCT_SCHEMA:
                self.assertLessEqual(len(context["passages"]), filing_products.BATCH_SIZE)
                candidates = [
                    product(name, passage["id"], int(number))
                    for passage in context["passages"]
                    for number, sentence in passage["sentences"].items()
                    for name, quote in examples
                    if quote == sentence
                ]
                self.assertNotIn("RivalSuite", messages[1]["content"])
                return "test", json.dumps({"products": candidates})
            ids = schema["properties"]["product_ids"]["items"]["enum"]
            self.assertEqual(ids, [item["id"] for item in context["candidates"]])
            self.assertEqual({item["name"] for item in context["candidates"]}, {
                "AlphaSuite", "Alpha-Suite", "DeltaCare",
            })
            approved = [item["id"] for item in context["candidates"] if item["name"] in {"AlphaSuite", "DeltaCare"}]
            return "test", json.dumps({"product_ids": approved + approved[:1]})

        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=response) as model,
        ):
            result = filing_products._read_products(FILING)

        self.assertEqual(model.call_count, 2)
        self.assertEqual([item.name for item in result], ["AlphaSuite", "DeltaCare"])
        self.assertEqual(len({item.source_id for item in result}), 2)
        self.assertEqual(result[0].section, "Cloud Services")
        self.assertEqual(result[1].source_quote, examples[2][1])

    def test_rejects_a_product_name_absent_from_the_cited_sentences(self):
        document = b"""
            <h2>Item 1. Business</h2>
            <h3>Cloud Services</h3><p>We offer AlphaSuite to enterprises.</p>
            <h3>Support Services</h3><p>We provide DeltaCare technical support.</p>
        """
        content = json.dumps({"products": [product("DeltaCare", "p1")]})
        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", return_value=("test", content)) as model,
            self.assertRaisesRegex(LocalModelResponseError, "no verifiable quotes"),
        ):
            filing_products._read_products(FILING)
        self.assertEqual(model.call_count, 1)

    def test_expands_short_models_only_when_the_full_name_is_present(self):
        body = "We manufacture Model 3, Y, S and X. Model Y and Model S are sedans."
        passage = FilingPassage("p1", "Products", body, (body,), ())
        names = '{"names":["Model 3","Y","S","X"]}'
        with patch.object(filing_products, "generate_json", return_value=("test", names)):
            self.assertEqual(filing_products._discover_names(passage), ("Model 3", "Model Y", "Model S"))

    def test_development_in_a_separate_clause_does_not_remove_current_product(self):
        text = "We offer Atlas, as well as working to develop Nova."
        self.assertTrue(filing_products._planned_only("Nova", text))
        self.assertFalse(filing_products._planned_only("Atlas", text))
        self.assertTrue(filing_products._planned_only("Nova", "Nova is a robot in development."))

    def test_rejects_a_quote_that_includes_an_incomplete_sentence(self):
        document = b"""
            <h2>Item 1. Business</h2>
            <p>We offer AlphaSuite for teams. The latest edition is available through</p>
        """
        content = json.dumps({"products": [product("AlphaSuite", "p1", last_sentence=2)]})
        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", return_value=("test", content)) as model,
            self.assertRaisesRegex(LocalModelResponseError, "no verifiable quotes"),
        ):
            filing_products._read_products(FILING)
        self.assertEqual(model.call_count, 1)

    def test_rejects_a_verification_response_with_unknown_id(self):
        document = b"<h2>Item 1. Business</h2><p>We offer AlphaSuite to enterprises.</p>"
        content = json.dumps({"products": [product("AlphaSuite", "p1")]})
        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=[
                ("test", content),
                ("test", '{"product_ids": [999]}'),
            ]),
            self.assertRaisesRegex(LocalModelResponseError, "unknown candidate"),
        ):
            filing_products._read_products(FILING)

    def test_keeps_verified_products_after_another_batch_fails_without_caching_partial_results(self):
        data = [
            ("Cloud Services", "We provide AlphaSuite to businesses."),
            ("Storage Services", "We offer StorageBox for businesses."),
            ("Support Services", "We offer BravoCare to enterprise customers."),
            ("Facilities", "We offer DeltaCare for logistics teams."),
        ]
        sections = "".join(f"<h3>{section}</h3><p>{text}</p>" for section, text in data)
        document = f"<h2>Item 1. Business</h2>{sections}".encode()
        replies = [
            LocalModelResponseError("Ollama reached the analysis output limit."),
            ("test", json.dumps({"products": [product("DeltaCare", "p4")]})),
            ("test", '{"product_ids": [1, 999]}'),
        ]
        with (
            patch.object(filing_products, "BATCH_SIZE", 3),
            patch.object(filing_products, "find_business_filing", return_value=FILING),
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=replies),
            self.assertLogs("workflows.filing_products", level="WARNING") as logs,
        ):
            report = filing_products.extract_filing_products("SAMPLE")

        self.assertIn("Ollama reached the analysis output limit", logs.output[0])
        self.assertEqual(report.status, "available")
        self.assertEqual([item.name for item in report.items], ["DeltaCare"])
        self.assertEqual(filing_products._read_products.cache_info().currsize, 0)
        self.assertTrue(report.partial)

    def test_groups_explicit_variants_even_when_their_evidence_differs(self):
        section = "The Claude Model Family"
        family_name = "Mythos (including Fable)"
        mythos_quote = "Mythos is available by invitation."
        family_quote = f"•{family_name}. {mythos_quote} Fable is generally available."
        fable_quote = "Fable is generally available and supports document workflows."
        passages = [
            FilingPassage("p89", section, family_quote, (family_quote,), ()),
            FilingPassage("p90", section, fable_quote, (fable_quote,), ()),
        ]
        family = filing_products.FilingProduct(
            name=family_name, description="Dwa warianty.", kind="product_family",
            passage_id="p89", source_id="family", section=section, source_quote=family_quote,
        )
        mythos = filing_products.FilingProduct(
            name="Mythos", description="Dostęp na zaproszenie.", kind="model", availability="restricted",
            passage_id="p89", source_id="mythos", section=section, source_quote=mythos_quote,
        )
        fable = filing_products.FilingProduct(
            name="Fable", description="Ogólnodostępny model do pracy z dokumentami.", kind="model",
            availability="general", passage_id="p90", source_id="fable", section=section, source_quote=fable_quote,
        )

        items = filing_products._select_products([fable, mythos, family], passages)

        self.assertEqual([item.name for item in items], [family_name])
        self.assertEqual([(item.name, item.availability, item.source_id) for item in items[0].variants], [
            ("Mythos", "restricted", "family"), ("Fable", "general", "fable"),
        ])
        self.assertEqual([item.source_quote for item in items[0].variants], [None, fable_quote])
        self.assertNotIn("source_quote", items[0].model_dump()["variants"][1])

    def test_selects_named_market_products_before_repeating_the_company_overview(self):
        overview = "We offer the DRIVE stack, Clara, Omniverse, and AI Enterprise for different industries."
        quotes = {
            "Blackwell Ultra": "Blackwell Ultra accelerates demanding AI workloads.",
            "NVLink": "NVLink connects GPUs across data center systems.",
            "GeForce RTX 50 Series": "GeForce RTX 50 Series powers graphics on gaming PCs.",
            "GeForce NOW": "GeForce NOW provides cloud gaming.",
            "DRIVE stack": "The DRIVE stack supports automated driving in passenger vehicles.",
        }
        document = f"""
            <h2>Item 1. Business</h2>
            <h3>Our Company</h3><p>{overview}</p>
            <h3>Our Markets</h3><p>We serve Data Center, Gaming, and Automotive.</p>
            <h4>Data Center</h4><p>{quotes['Blackwell Ultra']} {quotes['NVLink']}</p>
            <h4>Gaming</h4><p>{quotes['GeForce RTX 50 Series']} {quotes['GeForce NOW']}</p>
            <h4>Automotive</h4><p>{quotes['DRIVE stack']}</p>
        """.encode()
        overview_names = ("DRIVE stack", "Clara", "Omniverse", "AI Enterprise")
        verified_overview_ids = []

        def response(messages, schema):
            context = json.loads(messages[1]["content"])
            if "product_ids" in schema["properties"]:
                sources = {item["id"]: item["source_quote"] for item in context["candidates"] if "source_quote" in item}
                verified_overview_ids.extend(
                    item["id"] for item in context["candidates"]
                    if sources[item.get("quote_from_id", item["id"])] == overview
                )
                return "test", json.dumps({"product_ids": [item["id"] for item in context["candidates"]]})

            candidates = []
            for passage in context["passages"]:
                for number, sentence in passage["sentences"].items():
                    names = overview_names if sentence == overview else [
                        name for name, quote in quotes.items() if quote == sentence
                    ]
                    candidates.extend(product(name, passage["id"], int(number)) for name in names)
            return "test", json.dumps({"products": candidates})

        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=response),
        ):
            items = filing_products._read_products(FILING)

        self.assertEqual(len(verified_overview_ids), 4)
        self.assertEqual({item.name for item in items[:5]}, set(quotes))
        self.assertEqual({item.name for item in items}, set(quotes) | set(overview_names))
        self.assertEqual(len(items), 8)
        self.assertEqual(sum(item.source_quote == overview for item in items[:6]), 1)

    def test_reuses_source_id_when_two_products_cite_the_same_sentences(self):
        document = b"<h2>Item 1. Business</h2><p>We provide AlphaSuite and BravoCare to teams.</p>"
        responses = [
            ("test", json.dumps({"products": [product("AlphaSuite", "p1"), product("BravoCare", "p1")]})),
            ("test", '{"product_ids": [1, 2]}'),
        ]
        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=responses),
        ):
            items = filing_products._read_products(FILING)

        self.assertEqual([item.name for item in items], ["AlphaSuite", "BravoCare"])
        self.assertEqual(items[0].source_id, items[1].source_id)

    def test_prioritizes_model_families_and_deduplicates_overlapping_citations(self):
        distraction = "".join(
            f"<h3>Platform Services {index}</h3><p>We provide TradeTools{index} to customers.</p>"
            for index in range(16)
        )
        model_section = "".join([
            positioned_line("The Claude Model Family", 361, weight="bold"),
            positioned_line("Claude models, including Sonnet, support text and code.", 382),
            positioned_line("•Mythos (including Fable). Fable is open to", 436.6, left=90),
            positioned_line("all customers. Access to Mythos is limited to", 448, left=108),
            positioned_line("approved users. Both moved to version 5.2 in November.", 459.4, left=108),
            positioned_line("•Opus. This class handles tasks requiring", 582.4, left=90),
            positioned_line("complex reasoning.", 593.8, left=108),
            positioned_line("•Sonnet: It balances speed and price", 637, left=90),
            positioned_line("for everyday work.", 648.4, left=108),
            positioned_line("•Haiku. Our fast, affordable model is built", 680.2, left=90),
            positioned_line("for high volumes.", 691.6, left=108),
        ])
        document = f"""
            <h2>Business</h2>
            {distraction}
            <div>{model_section}</div>
            <h3>Direct Applications and Integrations</h3>
            <p>•<b>Claude Code.</b> This application helps software developers with their code.</p>
            <h2>Management</h2>
        """.encode()
        filing = replace(FILING, form="424B4")
        expected_retries = []
        mythos_description = "Fable jest ogólnodostępny, a Mythos wymaga zgody."
        cut_description = f"{mythos_description} Warianty {('wyraz ' * 60)}"[:279] + "吾"

        def response(messages, schema):
            context = json.loads(messages[1]["content"])
            if "product_ids" in schema["properties"]:
                return "test", json.dumps({"product_ids": [item["id"] for item in reversed(context["candidates"])]})

            expected_retries.extend(context["expected_names"])
            candidates = []
            for passage in context["passages"]:
                if any(sentence.startswith("Claude models, including Sonnet") for sentence in passage["sentences"].values()):
                    candidates.append(product("Sonnet", passage["id"], kind="model"))
                for name in passage["listed_products"]:
                    if name in {"Haiku", "Sonnet"} and name not in context["expected_names"]:
                        continue
                    details = {"kind": "application" if name == "Claude Code" else "model"}
                    if name.startswith("Mythos"):
                        details.update(availability="mixed", description=cut_description)
                        candidates.append(product("Fable", passage["id"], kind="model"))
                        candidates.append(product("Mythos", passage["id"], first_sentence=2, kind="model"))
                    candidates.append(product(name, passage["id"], last_sentence=len(passage["sentences"]), **details))
            return "test", json.dumps({"products": candidates})

        with (
            patch.object(filing_products, "fetch_filing_document", return_value=document),
            patch.object(filing_products, "generate_json", side_effect=response),
        ):
            report = filing_products._read_products(filing)

        self.assertCountEqual(expected_retries, ["Haiku", "Sonnet"])
        self.assertEqual({item.name for item in report[:4]}, {"Mythos (including Fable)", "Opus", "Sonnet", "Haiku"})
        self.assertEqual(report[4].name, "Claude Code")
        self.assertEqual(len(report), 5)
        self.assertEqual(len({item.source_id for item in report}), len(report))
        sonnet = next(item for item in report if item.name == "Sonnet")
        self.assertEqual(sonnet.source_quote, "•Sonnet: It balances speed and price for everyday work.")
        mythos = next(item for item in report if item.name.startswith("Mythos"))
        self.assertEqual([item.name for item in mythos.variants], ["Mythos", "Fable"])
        self.assertTrue(all(item.source_id == mythos.source_id for item in mythos.variants))
        self.assertEqual(mythos.availability, "mixed")
        self.assertEqual(mythos.description, mythos_description)
        self.assertEqual(mythos.source_quote, (
            "•Mythos (including Fable). Fable is open to all customers. "
            "Access to Mythos is limited to approved users. Both moved to version 5.2 in November."
        ))
