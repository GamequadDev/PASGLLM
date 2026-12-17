import json
import unittest
from unittest.mock import patch

from data.edgar import CompanyFiling
from data.market_data import fetch_stock_identity
from local_model import LocalModelTimeout
from workflows.company_report import company_report_workflow, fetch_report_data, generate_company_analysis
from workflows.filing_products import FilingProduct, FilingProducts, FilingProductVariant
from workflows.news_sentiment import (
    HTTP_URL, NewsSentimentReport, classify_news_sentiment, fetch_company_news, translate_news_to_polish,
)


class CompanyAnalysisCitationTests(unittest.TestCase):
    def test_summary_is_bounded_but_the_response_keeps_every_product_and_source(self):
        filing = CompanyFiling(
            cik="0000000001", accession_number="0000000001-26-000001", form="10-K",
            filing_date="2026-02-01", report_date="2025-12-31", primary_document="filing.htm",
            source_url="https://www.sec.gov/Archives/edgar/data/1/000000000126000001/filing.htm",
        )
        products = tuple(FilingProduct(
            name=f"Suite {i}", description="Pakiet usług.", kind="platform", passage_id=f"p{i}",
            source_id=f"sec_filing_p{i}", section="Products", source_quote=f"Our offer includes Suite {i}.",
        ) for i in range(1, 21))
        response = {"summary": {"text": "Dane rynkowe.", "source_ids": ["market"]}, "observations": []}
        with patch("workflows.company_report.generate_json", return_value=("test", json.dumps(response))) as model:
            report = generate_company_analysis({
                "ticker": "TEST", "market_data": {"symbol": "TEST"}, "news_status": "empty", "news": [],
                "news_sentiment": NewsSentimentReport(status="empty"),
                "filing_products": FilingProducts("available", filing, products, partial=True),
            })["report"]
        context = json.loads(model.call_args.args[0][1]["content"])
        self.assertEqual(len(context["products"]), 6)
        ids = model.call_args.args[1]["$defs"]["AnalysisClaim"]["properties"]["source_ids"]["items"]["enum"]
        self.assertNotIn(products[-1].source_id, ids)
        self.assertEqual(tuple(report.products), products)
        self.assertTrue(report.products_partial)
        self.assertIn(products[-1].source_id, {source.id for source in report.sources})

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
                "news_sentiment": NewsSentimentReport(status="unavailable"),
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
                "news_sentiment": NewsSentimentReport(status="empty"),
                "news": [],
                "filing_products": FilingProducts("empty"),
            })["report"]

        schema = model.call_args.args[1]
        self.assertEqual(schema["$defs"]["AnalysisClaim"]["properties"]["source_ids"]["items"]["enum"], ["market"])
        self.assertEqual(report.analysis.summary.source_ids, ["market"])
        self.assertIn("2026-12-01", report.analysis.summary.text)
        self.assertIn("-1.25%", report.analysis.summary.text)
        self.assertEqual(report.analysis.observations[0].text, "Poprawna obserwacja.")


def rss_article(title, path, date=None):
    return {"title": title, "link": f"https://example.com/{path}", "published_at": date}


class CompanyNewsSentimentTests(unittest.TestCase):
    def test_resolves_company_identity_without_fetching_history_or_financial_statements(self):
        with patch("data.market_data.yf.Ticker") as ticker:
            ticker.return_value.get_info.return_value = {
                "market": "us_market", "quoteType": "EQUITY", "shortName": "Berkshire Hathaway",
            }
            identity = fetch_stock_identity(" brk.b ")

        self.assertEqual(identity, ("BRK-B", "Berkshire Hathaway"))
        ticker.assert_called_once_with("BRK-B")
        ticker.return_value.get_info.assert_called_once_with()
        ticker.return_value.history.assert_not_called()
        ticker.return_value.get_income_stmt.assert_not_called()

    def test_selects_five_newest_valid_unique_articles(self):
        articles = [
            rss_article("Undated", "undated", "invalid date"),
            rss_article("Contract win", "contract", "2026-12-04T10:00:00+01:00"),
            rss_article(" CONTRACT  WIN ", "duplicate_title", "2026-12-03T06:00:00Z"),
            rss_article("Contract win: update", "contract", "2026-12-03T05:00:00Z"),
            {"title": "Invalid link", "link": "ftp://example.com", "published_at": "2026-12-05T00:00:00Z"},
            rss_article("Analyst update", "analyst", "2026-12-04T09:30:00Z"),
            rss_article("Company earnings", "earnings", "2026-12-03T07:00:00"),
            rss_article("New factory", "factory", "2026-12-02T00:00:00Z"),
            rss_article("Annual meeting", "meeting", "2026-12-01T00:00:00Z"),
        ]
        with (
            patch("workflows.company_report.fetch_stock_data", return_value={"symbol": "NVDA", "name": "NVIDIA"}),
            patch("workflows.news_sentiment.fetch_stock_news", return_value={"articles": articles}) as fetch,
        ):
            result = fetch_report_data({"ticker": "NVDA"})

        self.assertEqual(fetch.call_args.args, ("NVIDIA stock",))
        self.assertGreater(fetch.call_args.kwargs["limit"], 5)
        self.assertEqual(result["news_status"], "available")
        self.assertEqual([item["title"] for item in result["news"]], [
            "Analyst update", "Contract win", "Company earnings", "New factory", "Annual meeting",
        ])
        self.assertEqual([item["id"] for item in result["news"]], [f"news_{index}" for index in range(1, 6)])

    def test_graph_returns_grounded_sentiment_and_passes_labels_to_report_model(self):
        classification = {"items": [
            {"source_id": "news_2", "label": "unclear", "evidence": None},
            {"source_id": "news_1", "label": "negative", "evidence": "displaces NVIDIA"},
        ]}
        summary = {"summary": {"text": "Wzmianka o kontrakcie.", "source_ids": ["news_1"]}, "observations": []}
        articles = [rss_article("AMD displaces NVIDIA on a contract", "contract"), rss_article("Sector news", "sector")]
        with (
            patch("workflows.company_report.fetch_stock_data", return_value={"symbol": "NVDA", "name": "NVIDIA"}),
            patch("workflows.news_sentiment.fetch_stock_news", return_value={"articles": articles}),
            patch("workflows.company_report.extract_filing_products", return_value=FilingProducts("empty")),
            patch("workflows.news_sentiment.generate_json", return_value=("test", json.dumps(classification))) as model,
            patch("workflows.company_report.generate_json", return_value=("test", json.dumps(summary))) as report_model,
        ):
            report = company_report_workflow.invoke({"ticker": " nvda "})["report"].model_dump(mode="json")

        model.assert_called_once()
        messages, schema = model.call_args.args
        context = json.loads(messages[1]["content"])
        self.assertEqual((context["ticker"], context["company"]), ("NVDA", "NVIDIA"))
        self.assertEqual(schema["$defs"]["NewsSentimentItem"]["properties"]["source_id"]["enum"], ["news_1", "news_2"])
        self.assertEqual(report["news_sentiment"], {
            "status": "available",
            "items": list(reversed(classification["items"])),
            "counts": {"positive": 0, "negative": 1, "neutral": 0, "unclear": 1},
        })
        self.assertEqual([source["id"] for source in report["sources"]], ["market", "news_1", "news_2"])
        report_context = json.loads(report_model.call_args.args[0][1]["content"])
        self.assertEqual([item["sentiment"] for item in report_context["news"]], ["negative", "unclear"])

    def test_rejects_unverifiable_results(self):
        articles = [{
            "id": "news_1", "title": "NVIDIA wins contract", "description": "", "publisher": "",
            "url": HTTP_URL.validate_python("https://example.com/contract"), "published_at": None,
        }]
        valid = {"source_id": "news_1", "label": "positive", "evidence": "wins contract"}
        for items in ([], [valid, valid], [{**valid, "source_id": "news_2"}],
                      [{**valid, "evidence": "raises prices"}], [{**valid, "evidence": None}]):
            with (
                self.subTest(items=items),
                patch("workflows.news_sentiment.generate_json", return_value=("test", json.dumps({"items": items}))),
                self.assertLogs("workflows.news_sentiment", level="WARNING"),
            ):
                result = classify_news_sentiment("NVDA", "NVIDIA", "available", articles)
                self.assertEqual(result.status, "unavailable")
                self.assertEqual(result.items, [])

    def test_skips_model_when_no_news_can_be_classified(self):
        with patch("workflows.news_sentiment.generate_json") as model:
            for status in ("empty", "unavailable"):
                with self.subTest(status=status):
                    result = classify_news_sentiment("NVDA", "NVIDIA", status, [])
                    self.assertEqual(result.status, status)
                    self.assertEqual(result.items, [])
            model.assert_not_called()

    def test_graph_keeps_sources_after_sentiment_timeout(self):
        summary = {"summary": {"text": "Dostępna jest wiadomość o kontrakcie.", "source_ids": ["news_1"]}, "observations": []}
        with (
            patch("workflows.company_report.fetch_stock_data", return_value={"symbol": "NVDA"}),
            patch("workflows.news_sentiment.fetch_stock_news", return_value={"articles": [rss_article("Contract", "contract")]}),
            patch("workflows.company_report.extract_filing_products", return_value=FilingProducts("empty")),
            patch("workflows.news_sentiment.generate_json", side_effect=LocalModelTimeout),
            patch("workflows.company_report.generate_json", return_value=("test", json.dumps(summary))),
            self.assertLogs("workflows.news_sentiment", level="WARNING"),
        ):
            report = company_report_workflow.invoke({"ticker": "NVDA"})["report"]

        self.assertEqual(report.news_status, "available")
        self.assertEqual(report.news_sentiment.status, "unavailable")
        self.assertEqual([source.id for source in report.sources], ["market", "news_1"])
        self.assertEqual(report.analysis.summary.source_ids, ["news_1"])


class CompanyNewsTranslationTests(unittest.TestCase):
    def setUp(self):
        rss = [
            {**rss_article("NVIDIA wins a contract", "contract"), "summary": "The company confirmed it on Friday."},
            rss_article("Chip supply update", "supply"),
        ]
        with patch("workflows.news_sentiment.fetch_stock_news", return_value={"articles": rss}):
            self.status, self.articles = fetch_company_news("NVIDIA")

    def test_attaches_translated_titles_and_existing_descriptions_by_source_id(self):
        translated = {"items": [
            {"source_id": "news_2", "title_pl": "Informacja o dostawach chipów", "description_pl": "Zmyślony opis"},
            {"source_id": "news_1", "title_pl": "NVIDIA zdobywa kontrakt",
             "description_pl": "Spółka potwierdziła to w piątek."},
        ]}
        with patch("workflows.news_sentiment.generate_json", return_value=("test", json.dumps(translated))) as model:
            status, sources = translate_news_to_polish(self.status, self.articles)

        self.assertEqual(status, "available")
        self.assertEqual([source["title_pl"] for source in sources], [
            "NVIDIA zdobywa kontrakt", "Informacja o dostawach chipów",
        ])
        self.assertEqual([source["description_pl"] for source in sources], ["Spółka potwierdziła to w piątek.", None])
        self.assertEqual(sources[0]["title"], "NVIDIA wins a contract")
        self.assertEqual(sources[0]["description"], "The company confirmed it on Friday.")
        self.assertEqual(sources[0]["url"], self.articles[0]["url"])
        self.assertNotIn("title_pl", self.articles[0])
        schema = model.call_args.args[1]
        self.assertEqual(schema["$defs"]["NewsTranslationItem"]["properties"]["source_id"]["enum"], ["news_1", "news_2"])

    def test_preserves_originals_when_translation_fails(self):
        for error in (LocalModelTimeout, None):
            with (
                self.subTest(error=error),
                patch("workflows.news_sentiment.generate_json", side_effect=error, return_value=("test", '{"items":[]}')),
                self.assertLogs("workflows.news_sentiment", level="WARNING"),
            ):
                status, sources = translate_news_to_polish(self.status, self.articles)

            self.assertEqual(status, "unavailable")
            self.assertEqual(sources, [
                {**article, "title_pl": None, "description_pl": None} for article in self.articles
            ])

    def test_does_not_call_model_for_empty_or_unavailable_feed(self):
        with patch("workflows.news_sentiment.generate_json") as model:
            self.assertEqual(translate_news_to_polish("empty", []), ("empty", []))
            self.assertEqual(translate_news_to_polish("unavailable", []), ("unavailable", []))
            model.assert_not_called()
