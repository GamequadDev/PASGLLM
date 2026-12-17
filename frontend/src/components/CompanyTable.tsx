import { CompanyAnalysis } from '../data/scenario1Data';

interface CompanyTableProps {
  companies: CompanyAnalysis[];
  selectedCompanyId: string | null;
  onFocusOnGraph: (companyId: string) => void;
}

export function CompanyTable({
  companies,
  selectedCompanyId,
  onFocusOnGraph,
}: CompanyTableProps) {
  return (
    <section
      id="lista-spolek"
      aria-label="Zestawienie spółek dla wyszukanej frazy"
      className="bg-[#0E132B]/95 border border-[#242D5C] rounded-2xl overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 border-b border-[#242D5C] bg-[#111735]">
        <div>
          <h2 className="text-sm font-semibold text-white">
            Zestawienie porównawcze spółek ({companies.length})
          </h2>
        </div>
      </div>

      {companies.length === 0 ? (
        <div className="px-5 py-10 text-center text-xs text-slate-400">
          Brak wyników spełniających wybrane kryteria wyszukiwania.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#242D5C] bg-[#0B1026] text-xs font-medium text-slate-400">
                <th className="py-3 px-5 whitespace-nowrap">Spółka</th>
                <th className="py-3 px-4 whitespace-nowrap">Giełda / Rynek</th>
                <th className="py-3 px-4 whitespace-nowrap text-right">Kurs</th>
                <th className="py-3 px-4 whitespace-nowrap text-right">Przychody r/r</th>
                <th className="py-3 px-4 whitespace-nowrap text-right">Marża netto</th>
                <th className="py-3 px-4 whitespace-nowrap">Główny produkt</th>
                <th className="py-3 px-5 whitespace-nowrap">Sentyment</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1D254B] text-sm">
              {companies.map((company) => {
                const leadProduct = company.products[0];
                const isSelected = selectedCompanyId === company.id;

                return (
                  <tr
                    key={company.id}
                    onClick={() => onFocusOnGraph(company.id)}
                    className={`transition-colors cursor-pointer ${
                      isSelected
                        ? 'bg-indigo-500/15 hover:bg-indigo-500/20'
                        : 'hover:bg-white/[0.03]'
                    }`}
                  >
                    <td className="py-3 px-5 whitespace-nowrap">
                      <div className="font-semibold text-white text-xs sm:text-sm">
                        {company.name}
                      </div>
                      <div className="text-xs text-slate-400 truncate max-w-[240px]">
                        {company.sector}
                      </div>
                    </td>

                    <td className="py-3 px-4 whitespace-nowrap">
                      <span className="font-mono text-xs font-semibold text-indigo-300">
                        {company.ticker}
                      </span>
                      <span className="text-xs text-slate-400 ml-1.5">
                        · {company.exchange} ({company.market})
                      </span>
                    </td>

                    <td className="py-3 px-4 whitespace-nowrap text-right font-mono text-xs tabular-nums">
                      <div className="font-semibold text-white">
                        {company.metrics.price}
                      </div>
                      <div
                        className={
                          company.metrics.isPositiveChange
                            ? 'text-emerald-400'
                            : 'text-rose-400'
                        }
                      >
                        {company.metrics.changePercent}
                      </div>
                    </td>

                    <td className="py-3 px-4 whitespace-nowrap text-right font-mono text-xs font-medium text-slate-200 tabular-nums">
                      {company.metrics.revenueYoY}
                    </td>

                    <td className="py-3 px-4 whitespace-nowrap text-right font-mono text-xs font-medium text-slate-200 tabular-nums">
                      {company.metrics.netMargin}
                    </td>

                    <td className="py-3 px-4 whitespace-nowrap text-xs text-slate-300">
                      {leadProduct ? (
                        <span className="truncate inline-block max-w-[220px] align-bottom">
                          {leadProduct.name}{' '}
                          <span className="font-mono text-indigo-300 tabular-nums">
                            ({leadProduct.sharePercent}%)
                          </span>
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>

                    <td className="py-3 px-5 whitespace-nowrap text-xs font-semibold">
                      <span
                        className={
                          company.overallSentiment === 'Pozytywny'
                            ? 'text-emerald-400'
                            : company.overallSentiment === 'Negatywny'
                            ? 'text-rose-400'
                            : 'text-amber-400'
                        }
                      >
                        {company.overallSentiment}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
