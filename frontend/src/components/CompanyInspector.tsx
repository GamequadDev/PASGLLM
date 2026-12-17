import { useState } from 'react';
import {
  TrendingUp,
  TrendingDown,
  FileCheck2,
  BarChart3,
  Crosshair,
  Package,
} from 'lucide-react';
import {
  CompanyAnalysis,
  MarketNewsItem,
  ProductSegment,
  SentimentType,
} from '../data/scenario1Data';

interface CompanyOverviewGridProps {
  companies: CompanyAnalysis[];
  selectedCompanyId: string | null;
  onFocusOnGraph: (companyId: string) => void;
}

function getSentimentTextClass(sentiment: SentimentType) {
  if (sentiment === 'Pozytywny') return 'text-emerald-400';
  if (sentiment === 'Negatywny') return 'text-red-400';
  return 'text-yellow-300';
}

function getSentimentBorderClass(sentiment: SentimentType) {
  if (sentiment === 'Pozytywny') return 'border-emerald-400/70';
  if (sentiment === 'Negatywny') return 'border-red-400/70';
  return 'border-yellow-400/70';
}

function getNewsTileClasses(sentiment: SentimentType, isActive: boolean) {
  if (sentiment === 'Pozytywny') {
    return isActive
      ? 'border-emerald-400 bg-emerald-500/20 shadow-sm shadow-emerald-950/60'
      : 'border-emerald-500/65 bg-emerald-500/10 hover:border-emerald-400 hover:bg-emerald-500/18';
  }
  if (sentiment === 'Negatywny') {
    return isActive
      ? 'border-red-400 bg-red-500/20 shadow-sm shadow-red-950/60'
      : 'border-red-500/65 bg-red-500/10 hover:border-red-400 hover:bg-red-500/18';
  }
  return isActive
    ? 'border-yellow-300 bg-yellow-400/20 shadow-sm shadow-yellow-950/60'
    : 'border-yellow-400/65 bg-yellow-400/10 hover:border-yellow-300 hover:bg-yellow-400/18';
}

export function CompanyInspector({
  companies,
  selectedCompanyId,
  onFocusOnGraph,
}: CompanyOverviewGridProps) {
  const [hoveredProduct, setHoveredProduct] = useState<{
    companyId: string;
    product: ProductSegment;
  } | null>(null);
  const [hoveredNews, setHoveredNews] = useState<{
    companyId: string;
    item: MarketNewsItem;
  } | null>(null);

  if (companies.length === 0) {
    return (
      <section
        id="analiza-spolek"
        aria-label="Szczegóły wszystkich spółek"
        className="bg-[#0E132B]/95 border border-[#242D5C] rounded-2xl p-10 text-center"
      >
        <BarChart3 className="w-8 h-8 text-indigo-300/70 mx-auto mb-3" />
        <h2 className="text-sm font-semibold text-white">
          Brak pasujących spółek
        </h2>
        <p className="text-xs text-slate-400 mt-1">
          Wpisz inną frazę wyszukiwania lub zmień filtr rynku.
        </p>
      </section>
    );
  }

  return (
    <section
      id="analiza-spolek"
      aria-label="Analiza wszystkich spółek"
      className="space-y-4"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 className="text-base sm:text-lg font-bold text-white">
            Wszystkie spółki ({companies.length})
          </h2>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {companies.map((company) => {
          const isSelected = selectedCompanyId === company.id;
          const activeHoverProduct =
            hoveredProduct?.companyId === company.id ? hoveredProduct.product : null;
          const activeHoverNews =
            hoveredNews?.companyId === company.id ? hoveredNews.item : null;

          return (
            <article
              key={company.id}
              id={`company-card-${company.id}`}
              className={`relative flex flex-col bg-[#0E132B]/95 border rounded-2xl transition-all ${
                activeHoverProduct || activeHoverNews ? 'z-20' : ''
              } ${
                isSelected
                  ? 'border-indigo-400 ring-2 ring-indigo-500/25 shadow-lg shadow-indigo-950/60'
                  : 'border-[#242D5C] hover:border-[#344080]'
              }`}
            >
              {/* Nagłówek spółki, krótki opis i kwadratowe kafelki produktów */}
              <div className="px-5 pt-4 pb-4 border-b border-[#1E264E] space-y-3 rounded-t-2xl">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 text-xs text-slate-400">
                      <span className="font-mono font-semibold text-indigo-300">
                        {company.exchange}: {company.ticker}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>{company.market}</span>
                      <span aria-hidden="true">·</span>
                      <span className="truncate">{company.metrics.marketCap}</span>
                    </div>
                    <h3 className="text-base font-bold text-white mt-1 truncate">
                      {company.name}
                    </h3>
                    <p className="text-xs text-indigo-300/80 mt-0.5 truncate">
                      {company.sector}
                    </p>
                  </div>

                  <div className="text-right shrink-0 flex flex-col items-end">
                    <div className="font-mono text-sm font-semibold text-white tabular-nums">
                      {company.metrics.price}
                    </div>
                    <div
                      className={`inline-flex items-center gap-1 font-mono text-xs font-medium tabular-nums mt-0.5 ${
                        company.metrics.isPositiveChange
                          ? 'text-emerald-400'
                          : 'text-rose-400'
                      }`}
                    >
                      {company.metrics.isPositiveChange ? (
                        <TrendingUp className="w-3 h-3" />
                      ) : (
                        <TrendingDown className="w-3 h-3" />
                      )}
                      {company.metrics.changePercent}
                    </div>
                    <button
                      type="button"
                      onClick={() => onFocusOnGraph(company.id)}
                      className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-indigo-300 hover:text-indigo-200 hover:underline whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      <Crosshair className="w-3 h-3" />
                      Pokaż na grafie
                    </button>
                  </div>
                </div>

                {/* Krótki opis spółki (zawsze widoczny pod nazwą) */}
                <p className="text-xs text-slate-300 leading-relaxed">
                  {company.shortDescription}
                </p>

                {/* Kwadratowe interaktywne kafelki z produktami obok siebie w rzędzie */}
                <div className="relative pt-0.5">
                  <div className="text-[11px] font-medium text-slate-400 mb-2">
                    Produkty (dotknij, aby sprawdzić):
                  </div>
                  <div className="grid grid-cols-3 gap-2.5">
                    {company.products.map((product) => {
                      const isHovered =
                        activeHoverProduct?.name === product.name;
                      return (
                        <button
                          key={product.name}
                          type="button"
                          onMouseEnter={() =>
                            setHoveredProduct({ companyId: company.id, product })
                          }
                          onMouseLeave={() =>
                            setHoveredProduct((prev) =>
                              prev?.companyId === company.id &&
                              prev.product.name === product.name
                                ? null
                                : prev
                            )
                          }
                          onFocus={() =>
                            setHoveredProduct({ companyId: company.id, product })
                          }
                          onBlur={() =>
                            setHoveredProduct((prev) =>
                              prev?.companyId === company.id &&
                              prev.product.name === product.name
                                ? null
                                : prev
                            )
                          }
                          aria-describedby={
                            isHovered
                              ? `product-popover-${company.id}`
                              : undefined
                          }
                          className={`aspect-square w-full flex flex-col items-center justify-center text-center p-2.5 rounded-xl border transition-all cursor-default focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${
                            isHovered
                              ? 'bg-[#5B5CE6]/25 border-indigo-400 text-white shadow-sm shadow-indigo-950/60'
                              : 'bg-[#12193B] border-[#29346B] text-slate-200 hover:bg-[#19224E] hover:border-indigo-400/60 hover:text-white'
                          }`}
                        >
                          <Package
                            className="w-4 h-4 text-indigo-300 shrink-0 mb-1.5"
                            aria-hidden="true"
                          />
                          <span className="text-[11px] font-medium leading-tight line-clamp-3">
                            {product.name}
                          </span>
                        </button>
                      );
                    })}
                  </div>

                  {/* Okno z informacjami o produkcie po najechaniu myszką */}
                  {activeHoverProduct && (
                    <div
                      id={`product-popover-${company.id}`}
                      role="tooltip"
                      className="pointer-events-none absolute left-0 right-0 top-full mt-2 z-30 rounded-xl bg-[#141C44] border border-indigo-400/60 shadow-2xl shadow-black/75 p-3.5 space-y-1.5"
                    >
                      <p className="text-[11px] font-medium text-indigo-300">
                        {company.shortName} · Produkt
                      </p>
                      <h4 className="text-xs font-bold text-white leading-snug">
                        {activeHoverProduct.name}
                      </h4>
                      <p className="text-xs text-slate-200 leading-relaxed">
                        {activeHoverProduct.description}
                      </p>
                    </div>
                  )}
                </div>
              </div>

              {/* Wskaźniki finansowe */}
              <div className="grid grid-cols-4 border-b border-[#1E264E] divide-x divide-[#1E264E] text-center bg-[#0A0F24]/70">
                <div className="py-2.5 px-2">
                  <div className="text-[11px] text-slate-400">Przych. r/r</div>
                  <div className="font-mono text-xs font-semibold text-white tabular-nums mt-0.5">
                    {company.metrics.revenueYoY}
                  </div>
                </div>
                <div className="py-2.5 px-2">
                  <div className="text-[11px] text-slate-400">Marża</div>
                  <div className="font-mono text-xs font-semibold text-white tabular-nums mt-0.5">
                    {company.metrics.netMargin}
                  </div>
                </div>
                <div className="py-2.5 px-2">
                  <div className="text-[11px] text-slate-400">P/E</div>
                  <div className="font-mono text-xs font-semibold text-white tabular-nums mt-0.5">
                    {company.metrics.peRatio}
                  </div>
                </div>
                <div className="py-2.5 px-2">
                  <div className="text-[11px] text-slate-400">Dług/Kap.</div>
                  <div className="font-mono text-xs font-semibold text-white tabular-nums mt-0.5">
                    {company.metrics.debtToEquity}
                  </div>
                </div>
              </div>

              {/* Zawsze widoczne kolorowe kafelki wiadomości */}
              <div className="relative mt-auto px-5 py-4 rounded-b-2xl">
                {/* Kolorowe kafelki wiadomości widoczne od razu — najazd pokazuje więcej informacji */}
                <div className="space-y-2">
                  {company.news.map((item) => {
                    const isItemHovered = activeHoverNews?.id === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onMouseEnter={() =>
                          setHoveredNews({ companyId: company.id, item })
                        }
                        onMouseLeave={() =>
                          setHoveredNews((prev) =>
                            prev?.companyId === company.id &&
                            prev.item.id === item.id
                              ? null
                              : prev
                          )
                        }
                        onFocus={() =>
                          setHoveredNews({ companyId: company.id, item })
                        }
                        onBlur={() =>
                          setHoveredNews((prev) =>
                            prev?.companyId === company.id &&
                            prev.item.id === item.id
                              ? null
                              : prev
                          )
                        }
                        aria-describedby={
                          isItemHovered
                            ? `news-popover-${company.id}`
                            : undefined
                        }
                        className={`w-full text-left rounded-xl border p-2.5 space-y-1 transition-all cursor-default focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${getNewsTileClasses(
                          item.sentiment,
                          isItemHovered
                        )}`}
                      >
                        <div className="flex items-center justify-between gap-2 text-[11px]">
                          <span className="text-slate-300 truncate">
                            {item.source} · {item.date}
                          </span>
                          <span
                            className={`font-semibold shrink-0 ${getSentimentTextClass(
                              item.sentiment
                            )}`}
                          >
                            {item.sentiment}
                          </span>
                        </div>
                        <p className="text-xs font-medium text-white leading-snug">
                          {item.title}
                        </p>
                      </button>
                    );
                  })}
                </div>

                {/* Okno szczegółów po najechaniu myszką na konkretny kolorowy kafelek wiadomości */}
                {activeHoverNews && (
                  <div
                    id={`news-popover-${company.id}`}
                    role="tooltip"
                    className={`pointer-events-none absolute left-4 right-4 bottom-full mb-2 z-30 rounded-xl bg-[#141C44] border ${getSentimentBorderClass(
                      activeHoverNews.sentiment
                    )} shadow-2xl shadow-black/80 p-3.5 space-y-2`}
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="text-slate-300 truncate">
                        {activeHoverNews.source} · {activeHoverNews.date} · Waga:{' '}
                        <span className="font-semibold text-white">
                          {activeHoverNews.weight}
                        </span>
                      </span>
                      <span
                        className={`font-semibold shrink-0 ${getSentimentTextClass(
                          activeHoverNews.sentiment
                        )}`}
                      >
                        {activeHoverNews.sentiment}
                      </span>
                    </div>

                    <h4 className="text-xs font-bold text-white leading-snug">
                      {activeHoverNews.title}
                    </h4>

                    <p className="text-xs text-slate-200 leading-relaxed">
                      {activeHoverNews.excerpt}
                    </p>

                    <div className="pt-1.5 border-t border-[#263166] flex items-center gap-1.5 text-[11px] font-mono text-slate-400">
                      <FileCheck2
                        className="w-3.5 h-3.5 text-indigo-400 shrink-0"
                        aria-hidden="true"
                      />
                      <span className="truncate">
                        {activeHoverNews.verificationRef}
                      </span>
                    </div>
                  </div>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
