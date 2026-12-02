import json
import unittest
from unittest.mock import patch

from data.edgar import CompanyFiling
from workflows.company_report import generate_company_analysis
from workflows.filing_products import FilingProduct, FilingProducts, FilingProductVariant


class CompanyAnalysisCitationTests(unittest.TestCase):
    def test_discards_only_unsupported_claims_and_constrains_the_model_schema(self):
        filing = CompanyFiling(
            cik="0000000001",
            accession_number="0000000001-26-000001",
            form="10-K",
            filing_date="2026-02-01",
            report_date="2025-12-31",
            primary_document="filing.htm",
            source_url="https://www.sec.gov/Archives/edgar/data/1/000000000126000001/filing.htm",
        )
        item = FilingProduct(
            name="AlphaSuite", description="Aplikacja dla zespołów.", kind="application", passage_id="p90",
            source_id="sec_filing_p90_1", section="Products", source_quote="We provide AlphaSuite to teams.",
            variants=(
                FilingProductVariant(
                    name="AlphaSuite", description="Dla zespołów.", kind="application", source_id="sec_filing_p90_1",
                ),
                FilingProductVariant(
                    name="AlphaCloud", description="Wariant hostowany.", kind="application",
                    source_id="sec_filing_p91_2", source_quote="AlphaCloud is hosted by the company.",
                ),
            ),
        )
        companion = item.model_copy(update={"name": "Alpha Companion", "variants": ()})
        response = {
            "summary": {"text": "Spółka oferuje hostowany wariant.", "source_ids": [item.variants[1].source_id]},
            "observations": [
                {"text": "Obserwacja z nieznanym identyfikatorem.", "source_ids": ["news_1", "p90"]},
                {"text": "Obserwacja z danych rynkowych.", "source_ids": ["market"]},
            ],
        }
        with (
            patch("workflows.company_report.generate_json", return_value=("test", json.dumps(response))) as model,
            self.assertLogs("workflows.company_report", level="WARNING") as logs,
        ):
            report = generate_company_analysis({
                "ticker": "ANT",
                "market_data": {"symbol": "ANT"},
                "news_status": "available",
                "news": [{
                    "id": "news_1", "title": "Wiadomość", "published_at": None,
                    "url": "https://example.com/news", "publisher": "Example", "description": "",
                }],
                "filing_products": FilingProducts("available", filing, (item, companion)),
            })["report"]

        schema = model.call_args.args[1]
        ids = schema["$defs"]["AnalysisClaim"]["properties"]["source_ids"]["items"]["enum"]
        self.assertEqual(ids, ["market", "news_1", item.source_id, item.variants[1].source_id])
        context = json.loads(model.call_args.args[0][1]["content"])
        self.assertEqual(context["products"][0]["variants"][1]["name"], "AlphaCloud")
        self.assertIn("p90", logs.output[0])
        self.assertEqual(report.analysis.summary.source_ids, [item.variants[1].source_id])
        self.assertEqual([claim.source_ids for claim in report.analysis.observations], [["market"], [item.source_id]])
        self.assertIn("sec_filing", {source.id for source in report.sources})
        self.assertEqual(sum(source.id == item.source_id for source in report.sources), 1)
        variant_source = next(source for source in report.sources if source.id == item.variants[1].source_id)
        self.assertEqual(variant_source.source_quote, item.variants[1].source_quote)

    def test_builds_summary_from_market_data_when_its_citation_is_invalid(self):
        response = {
            "summary": {"text": "Niepoparta teza.", "source_ids": ["news_1"]},
            "observations": [{"text": "Poprawna obserwacja.", "source_ids": ["market"]}],
        }
        with (
            patch("workflows.company_report.generate_json", return_value=("test", json.dumps(response))) as model,
            self.assertLogs("workflows.company_report", level="WARNING"),
        ):
            report = generate_company_analysis({
                "ticker": "NVDA",
                "market_data": {"symbol": "NVDA", "session_date": "2026-12-01", "session_change_pct": -1.25},
                "news_status": "empty",
                "news": [],
                "filing_products": FilingProducts("empty"),
            })["report"]

        schema = model.call_args.args[1]
        self.assertEqual(schema["$defs"]["AnalysisClaim"]["properties"]["source_ids"]["items"]["enum"], ["market"])
        self.assertEqual(report.analysis.summary.source_ids, ["market"])
        self.assertIn("2026-12-01", report.analysis.summary.text)
        self.assertIn("-1.25%", report.analysis.summary.text)
        self.assertEqual(report.analysis.observations[0].text, "Poprawna obserwacja.")
