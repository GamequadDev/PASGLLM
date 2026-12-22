from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, model_serializer
from sqlalchemy.orm import Session

from data.edgar import (
    CompanyFiling, EdgarError, EdgarNotFound, download_annual_filing, fetch_annual_filings,
    fetch_company_profile,
)
from filing_store import filings
from data.market_data import fetch_stock_data, fetch_stock_identity, MarketDataError
from database import (
    CompanyDB, MarketSnapshotDB, ProductDB, QuarterlyFinancialDB, RelationDB, SessionLocal, get_db, init_db,
)
from graph_engine import CompanyNode, RelationEdge
from local_model import LocalModelResponseError, LocalModelTimeout, LocalModelUnavailable
from neo4j_engine import Neo4jStockGraph
from workflows.company_report import (
    CompanyAnalysisResponse, CompanyProductsAnalysisResponse, company_report_workflow, filing_analysis_sources,
)
from workflows.filing_products import compare_previous_filing, extract_filing_products
from workflows.news_sentiment import (
    CompanyNewsAnalysisResponse, classify_news_sentiment, fetch_company_news, translate_news_to_polish,
)
from topic_store import TopicStore
from workflows.product_search import _embeddings
from workflows.relationships import RelationAnalysis, RelationType, SavedRelations, Scope, analyze
from workflows.topic_index import IndexResult, index_company
from workflows.topic_search import TopicSearchResponse, get_expansion, search_topic

router = APIRouter(prefix="/api")
graph = Neo4jStockGraph()
topic_store = TopicStore(graph.driver)
CACHE_TTL_MINUTES = 60

def init_and_load_graph():
    init_db()
    db = SessionLocal()
    try:
        if db.query(CompanyDB).count() == 0:
            db.add_all([
                CompanyDB(ticker="NVDA", name="NVIDIA Corp.", sector="Półprzewodniki", market="US", score=9.2),
                CompanyDB(ticker="TSM", name="TSMC", sector="Półprzewodniki", market="US", score=8.8),
                CompanyDB(ticker="ASML", name="ASML Holding", sector="Półprzewodniki", market="US", score=8.5),
                CompanyDB(ticker="AMD", name="Advanced Micro Devices", sector="Półprzewodniki", market="US", score=8.4),
                CompanyDB(ticker="INTC", name="Intel Corporation", sector="Półprzewodniki", market="US", score=6.8),
            ])
            db.add_all([
                ProductDB(company_ticker="NVDA", name="GPU", revenue_share_pct=85.0),
                ProductDB(company_ticker="NVDA", name="Układy AI"),
                ProductDB(company_ticker="TSM", name="Wafery krzemowe", revenue_share_pct=90.0),
                ProductDB(company_ticker="TSM", name="Litografia"),
                ProductDB(company_ticker="ASML", name="Maszyny EUV", revenue_share_pct=75.0),
                ProductDB(company_ticker="AMD", name="GPU", revenue_share_pct=70.0),
                ProductDB(company_ticker="AMD", name="Procesory serwerowe"),
                ProductDB(company_ticker="INTC", name="Procesory x86", revenue_share_pct=54.0),
                ProductDB(company_ticker="INTC", name="Usługi Foundry"),
            ])
            db.add_all([
                RelationDB(source_ticker="ASML", target_ticker="TSM", relation_type="DOSTAWCA", description="Dostarcza systemy litografii EUV"),
                RelationDB(source_ticker="TSM", target_ticker="NVDA", relation_type="DOSTAWCA", description="Produkuje układy GPU dla NVIDIA"),
                RelationDB(source_ticker="NVDA", target_ticker="AMD", relation_type="KONKURENT", description="Główny konkurent w segmencie GPU i AI"),
                RelationDB(source_ticker="ASML", target_ticker="INTC", relation_type="DOSTAWCA", description="Dostarcza maszyny litograficzne EUV/High-NA EUV"),
                RelationDB(source_ticker="INTC", target_ticker="AMD", relation_type="KONKURENT", description="Główny konkurent na rynku procesorów x86 i serwerowych"),
                RelationDB(source_ticker="INTC", target_ticker="TSM", relation_type="KONKURENT", description="Konkuruje w segmencie kontraktowej produkcji układów (Foundry)"),
            ])
            db.commit()

        for c in db.query(CompanyDB).all():
            graph.add_company(CompanyNode(
                ticker=c.ticker,
                name=c.name,
                sector=c.sector or "Nieznany",
                market=c.market,
                score=c.score,
                products=[p.name for p in c.products]
            ))
        for r in db.query(RelationDB).all():
            graph.add_relation(RelationEdge(
                source=r.source_ticker,
                target=r.target_ticker,
                relation_type=r.relation_type,
                weight=r.weight,
                description=r.description
            ))
    finally:
        db.close()

init_and_load_graph()

def _run_topic_search(phrase: str, limit: int, min_score: int) -> TopicSearchResponse:
    phrase = phrase.strip()
    expansion, source = get_expansion(phrase)
    db = SessionLocal()
    try:
        products: dict[str, list[tuple[str, float | None]]] = {}
        for product in db.query(ProductDB).all():
            products.setdefault(product.company_ticker, []).append((product.name, product.revenue_share_pct))
    finally:
        db.close()
    results, model = search_topic(
        phrase, topic_store, expansion, products=products, embed=_embeddings, limit=limit, min_score=min_score,
    )
    return TopicSearchResponse(
        phrase=phrase,
        expansion=expansion,
        expansion_source=source,
        embed_model=model,
        semantic_available=model is not None,
        indexed_companies=sum(c.indexed for c in topic_store.companies()),
        results=results,
        graph=graph.get_subgraph_for_tickers([r.ticker for r in results]),
    )


@router.get(
    "/topic/search",
    response_model=TopicSearchResponse,
    tags=["Wyszukiwanie tematyczne"],
    summary="Spółki powiązane z frazą wraz z oceną siły powiązania",
)
def topic_search(
    phrase: str = Query(..., min_length=2, max_length=120, description="Np. półprzewodniki"),
    limit: int = Query(default=20, ge=1, le=100),
    min_score: int = Query(default=15, ge=0, le=100, description="Minimalna ocena powiązania 0-100"),
) -> TopicSearchResponse:
    """Przeszukuje zindeksowane opisy działalności z raportów SEC (wektorowo i pełnotekstowo).

    Ocena 0-100 łączy podobieństwo i pokrycie opisu działalności, udział przychodów z pasujących
    produktów, kod SIC/sektor oraz powiązania w grafie. Spółki trzeba najpierw zindeksować
    przez `POST /api/topic/index`.
    """
    return _run_topic_search(phrase, limit, min_score)


def _remember_company(result: IndexResult) -> None:
    """Keep indexed companies in PostgreSQL so that the graph reload at startup includes them."""
    db = SessionLocal()
    try:
        company = db.get(CompanyDB, result.ticker)
        sector = (result.sic_description or "Nieznany")[:64]
        if company is None:
            db.add(CompanyDB(ticker=result.ticker, name=(result.name or result.ticker)[:128], sector=sector, market="US"))
        elif not company.sector or company.sector == "Nieznany":
            company.sector = sector
        db.commit()
    finally:
        db.close()


@router.post(
    "/topic/index",
    tags=["Wyszukiwanie tematyczne"],
    summary="Indeksowanie raportów rocznych spółek do wyszukiwania tematycznego",
)
def index_topic_companies(
    tickers: List[str] | None = Query(default=None, description="Np. NVDA,AMD,AAPL. Puste = wszystkie spółki w grafie."),
    only_missing: bool = Query(default=False, description="Pomiń spółki, które są już zindeksowane."),
) -> list[IndexResult]:
    companies = topic_store.companies()
    indexed = {c.ticker for c in companies if c.indexed}
    if tickers:
        symbols = [s.strip().upper() for value in tickers for s in value.split(",") if s.strip()]
    else:
        symbols = [c.ticker for c in companies]
    results = []
    for symbol in dict.fromkeys(symbols):
        if only_missing and symbol in indexed:
            continue
        result = index_company(symbol, topic_store)
        if result.status == "indexed":
            _remember_company(result)
        results.append(result)
    return results


@router.get("/scenario1/search")
def search_by_phrase(phrase: str = Query(..., description="Np. półprzewodniki")):
    topic = _run_topic_search(phrase, limit=50, min_score=15)
    if topic.results:
        ranking = [node for r in topic.results if (node := graph.get_company(r.ticker))]
        return {"phrase": phrase, "ranking": ranking, "results": topic.results, "graph": topic.graph}
    matched_companies = graph.search_and_sort_by_phrase(phrase.strip())
    tickers = [c.ticker for c in matched_companies]
    return {
        "phrase": phrase,
        "ranking": matched_companies,
        "results": [],
        "graph": graph.get_subgraph_for_tickers(tickers)
    }

@router.get("/scenario2/connections")
def analyze_connections(
    tickers: List[str] = Query(..., description="Lista tickerów USA, np. ASML, NVDA"),
    directed: bool = False, relation_type: RelationType | None = None,
):
    """Przy directed=true szukaj od pierwszej spółki do drugiej. Konkurencja i partnerstwa są symetryczne."""
    normalized = [t.strip().upper().replace(".", "-") for t in tickers]
    paths = []
    for i in range(len(normalized)):
        for j in range(i + 1, len(normalized)):
            path = graph.find_connection_path(normalized[i], normalized[j], directed=directed, relation_type=relation_type)
            paths.append({
                "from": normalized[i],
                "to": normalized[j],
                "connected": path is not None,
                "path": path or []
            })
    return {
        "requested_tickers": normalized,
        "connections_analysis": paths,
        "graph": graph.get_subgraph_for_tickers(list(dict.fromkeys(
            normalized + [t for row in paths for t in row["path"]]
        )))
    }

@router.get("/graph")
def get_full_graph():
    return graph.get_full_graph()


@router.get("/company/{ticker}")
def get_company_report(
    ticker: str,
    force_refresh: bool = Query(default=False, description="Force refresh of market data"),
    db: Session = Depends(get_db),
):
    ticker_clean = ticker.strip().upper().replace(".", "-")
    node = graph.get_company(ticker_clean)
    now = datetime.now(timezone.utc)

    latest_snapshot = db.query(MarketSnapshotDB).filter_by(company_ticker=ticker_clean).order_by(MarketSnapshotDB.id.desc()).first()
    if latest_snapshot and not force_refresh:
        fetched_at = latest_snapshot.fetched_at
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=timezone.utc)

        if now - fetched_at < timedelta(minutes=CACHE_TTL_MINUTES):
            company_db = db.query(CompanyDB).filter(CompanyDB.ticker == ticker_clean).first()
            quarters_db = db.query(QuarterlyFinancialDB).filter(QuarterlyFinancialDB.company_ticker == ticker_clean).order_by(QuarterlyFinancialDB.period_end.desc()).all()
            return {
                "ticker": ticker_clean,
                "cached": True,
                "fetched_at": fetched_at.isoformat(),
                "graph_profile": node,
                "market_data": {
                    "symbol": ticker_clean,
                    "name": company_db.name if company_db else ticker_clean,
                    "exchange": company_db.exchange if company_db else None,
                    "session_date": latest_snapshot.session_date,
                    "latest_session_price": latest_snapshot.latest_session_price,
                    "session_change_pct": latest_snapshot.session_change_pct,
                    "sma_50": latest_snapshot.sma_50,
                    "market_cap": latest_snapshot.market_cap,
                    "trailing_pe": latest_snapshot.trailing_pe,
                    "revenue_qoq_pct": latest_snapshot.revenue_qoq_pct,
                    "price_currency": latest_snapshot.price_currency,
                    "financial_currency": quarters_db[0].currency if quarters_db else None,
                    "quarterly_financials": [
                        {
                            "period_end": q.period_end,
                            "revenue": q.revenue,
                            "net_income": q.net_income
                        }
                        for q in quarters_db
                    ],
                },
            }
    try:
        financials = fetch_stock_data(ticker_clean)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    company_db = db.query(CompanyDB).filter(CompanyDB.ticker == ticker_clean).first()
    if not company_db:
        company_db = CompanyDB(
            ticker=ticker_clean,
            name=financials.get("name") or ticker_clean,
            exchange=financials.get("exchange"),
            market="US"
        )
        db.add(company_db)
    else:
        if financials.get("exchange"):
            company_db.exchange = financials["exchange"]
        company_db.updated_at = now

    snapshot = MarketSnapshotDB(
        company_ticker=ticker_clean,
        session_date=str(financials.get("session_date") or ""),
        latest_session_price=financials.get("latest_session_price"),
        session_change_pct=financials.get("session_change_pct"),
        sma_50=financials.get("sma_50"),
        market_cap=financials.get("market_cap"),
        trailing_pe=financials.get("trailing_pe"),
        revenue_qoq_pct=financials.get("revenue_qoq_pct"),
        price_currency=financials.get("price_currency") or "USD",
        fetched_at=now
    )
    db.add(snapshot)

    fin_currency = financials.get("financial_currency") or "USD"
    for q in financials.get("quarterly_financials") or []:
        period_end = str(q.get("period_end") or "")
        if not period_end:
            continue
        existing_q = db.query(QuarterlyFinancialDB).filter_by(company_ticker=ticker_clean, period_end=period_end).first()
        if existing_q:
            existing_q.revenue = q.get("revenue")
            existing_q.net_income = q.get("net_income")
            existing_q.currency = fin_currency
        else:
            db.add(QuarterlyFinancialDB(
                company_ticker=ticker_clean,
                period_end=period_end,
                revenue=q.get("revenue"),
                net_income=q.get("net_income"),
                currency=fin_currency
            ))
    db.commit()

    return {
        "ticker": financials["symbol"],
        "cached": False,
        "fetched_at": now.isoformat(),
        "graph_profile": node,
        "market_data": financials
    }


@router.get("/company/{ticker}/filings")
def list_company_filings(ticker: str, limit: int = Query(default=5, ge=1, le=20)) -> list[CompanyFiling]:
    """List recent annual 10-K and 20-F filings from SEC EDGAR."""
    try:
        return fetch_annual_filings(ticker, limit)
    except EdgarNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except EdgarError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get(
    "/company/{ticker}/filings/download",
    response_class=Response,
    responses={200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}},
)
def download_company_filing(ticker: str, accession_number: str | None = None) -> Response:
    """Download a specific annual filing or the latest one if no accession number is provided."""
    try:
        filing, document = download_annual_filing(ticker, accession_number)
    except EdgarNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except EdgarError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return Response(
        content=document,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filing.primary_document}"'},
    )


@router.post(
    "/company/{ticker}/news/analysis",
    response_model=CompanyNewsAnalysisResponse,
    tags=["Wiadomości"],
    summary="Analiza sentymentu i tłumaczenie wiadomości o spółce",
    responses={
        400: {"description": "Nieprawidłowy ticker spółki z rynku USA."},
        502: {"description": "Nie udało się pobrać profilu spółki."},
    },
)
def analyze_company_news(ticker: str) -> CompanyNewsAnalysisResponse:
    try:
        symbol, company = fetch_stock_identity(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    news_status, articles = fetch_company_news(company)
    news_sentiment = classify_news_sentiment(symbol, company, news_status, articles)
    translation_status, sources = translate_news_to_polish(news_status, articles)
    return CompanyNewsAnalysisResponse(
        ticker=symbol,
        company=company,
        news_status=news_status,
        translation_status=translation_status,
        sources=sources,
        news_sentiment=news_sentiment,
    )


@router.post(
    "/company/{ticker}/products/analysis",
    response_model=CompanyProductsAnalysisResponse,
    tags=["Produkty"],
    summary="Analiza produktów i usług spółki",
    responses={
        400: {"description": "Brak tickera."},
        503: {"description": "Model lokalny jest niedostępny."},
        504: {"description": "Model lokalny przekroczył limit czasu."},
    },
)
def analyze_company_products(
    ticker: str, compare_previous: bool = False, force_refresh: bool = False, fast: bool = False,
) -> CompanyProductsAnalysisResponse:
    """fast=true łączy opis z weryfikacją i może pominąć warianty. force_refresh ponawia analizę.

    Opcjonalnie porównaj nazwy z poprzednim raportem. Brak wzmianki nie oznacza wycofania produktu.
    """
    symbol = ticker.strip().upper().replace(".", "-")
    if not symbol:
        raise HTTPException(status_code=400, detail="A ticker is required.")

    try:
        result = extract_filing_products(symbol, store=filings, refresh=force_refresh, fast=fast)
        comparison = compare_previous_filing(
            symbol, result, store=filings, refresh=force_refresh, fast=fast,
        ) if compare_previous else None
    except LocalModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LocalModelTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc

    return CompanyProductsAnalysisResponse(
        ticker=symbol,
        products_status=result.status,
        products_partial=result.partial,
        comparison=comparison,
        filing=result.filing,
        products=list(result.items),
        sources=filing_analysis_sources(result),
    )


def _symbol(ticker: str) -> str:
    symbol = ticker.strip().upper().replace(".", "-")
    if not symbol:
        raise HTTPException(400, "A ticker is required.")
    return symbol


def _relations(
    symbol: str, scope: Scope, include_inferred: bool = False, refresh: bool = False,
    filing: CompanyFiling | None = None,
) -> RelationAnalysis:
    try:
        filing = filing or filings.latest(symbol, refresh=refresh)
        if not filing:
            raise HTTPException(404, "Brak raportu SEC dla spółki.")
        companies = {c.ticker: c.name for c in topic_store.companies()}
        if symbol not in companies:
            companies[symbol] = fetch_company_profile(symbol).name
        result = analyze(symbol, filing, scope, companies, filings, refresh)
        graph.publish_relations(result, scope, companies[symbol])
        if scope == "competitors" and include_inferred:
            excluded = [r.target for r in result.relations]
            result.relations.extend(graph.similar_companies(symbol, excluded))
        return result
    except EdgarNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except EdgarError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/company/{ticker}/competitors/analysis", tags=["Relacje"],
             summary="Konkurenci wymienieni w raporcie SEC i opcjonalnie podobne spółki")
def analyze_competitors(ticker: str, include_inferred: bool = False, force_refresh: bool = False) -> RelationAnalysis:
    """Porównaj z katalogiem spółek w grafie. Tylko jawne relacje są zapisywane jako krawędzie."""
    return _relations(_symbol(ticker), "competitors", include_inferred, force_refresh)


@router.post("/company/{ticker}/dependencies/analysis", tags=["Relacje"],
             summary="Dostawcy, klienci, partnerzy i zależności kapitałowe z raportu SEC")
def analyze_dependencies(ticker: str, force_refresh: bool = False) -> RelationAnalysis:
    """Kierunek source → target oznacza np. dostawcę i odbiorcę. Zakres obejmuje spółki znane w grafie."""
    return _relations(_symbol(ticker), "dependencies", refresh=force_refresh)


@router.get("/company/{ticker}/relations", tags=["Relacje"], summary="Zapisane powiązania przychodzące i wychodzące")
def saved_relations(ticker: str) -> SavedRelations:
    symbol = _symbol(ticker)
    if graph.get_company(symbol) is None:
        raise HTTPException(404, "Brak spółki w grafie.")
    return SavedRelations(ticker=symbol, relations=graph.saved_relations(symbol))


class SelectedAnalysis(BaseModel):
    ticker: str
    products: CompanyProductsAnalysisResponse | None = None
    competitors: RelationAnalysis | None = None
    dependencies: RelationAnalysis | None = None
    news: CompanyNewsAnalysisResponse | None = None
    market: dict | None = None

    @model_serializer(mode="wrap")
    def selected_only(self, handler):
        return {key: value for key, value in handler(self).items() if value is not None}


@router.post(
    "/company/{ticker}/analysis",
    response_model=CompanyAnalysisResponse | SelectedAnalysis,
    tags=["Analiza spółki"],
    summary="Pełna analiza spółki",
    responses={502: {"description": "Market data or local model response error."}},
)
def generate_company_report(
    ticker: str,
    include: str | None = Query(None, description="Sekcje oddzielone przecinkiem, np. products,competitors,dependencies,news,market"),
    include_inferred: bool = False,
    fast: bool = False,
) -> CompanyAnalysisResponse | SelectedAnalysis:
    """Bez include generuje dotychczasowe podsumowanie. Z include wykonuje tylko wskazane analizy."""
    try:
        if include is not None:
            symbol = _symbol(ticker)
            sections = {s.strip().lower() for s in include.split(",")}
            allowed = {"products", "competitors", "dependencies", "news", "market"}
            if not sections <= allowed:
                raise HTTPException(422, "Dostępne sekcje: " + ", ".join(sorted(allowed)))
            result = SelectedAnalysis(ticker=symbol)
            if "products" in sections:
                result.products = analyze_company_products(symbol, fast=fast)
            filing = result.products.filing if result.products else None
            if "competitors" in sections:
                result.competitors = _relations(symbol, "competitors", include_inferred, filing=filing)
                filing = result.competitors.filing
            if "dependencies" in sections:
                result.dependencies = _relations(symbol, "dependencies", filing=filing)
            if "news" in sections:
                result.news = analyze_company_news(symbol)
            if "market" in sections:
                result.market = fetch_stock_data(symbol)
            return result
        return company_report_workflow.invoke({"ticker": ticker, "fast": fast})["report"]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (MarketDataError, LocalModelResponseError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except LocalModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LocalModelTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
