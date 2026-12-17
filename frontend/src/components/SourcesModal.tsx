import { X, Database, ShieldAlert, GitBranch } from 'lucide-react';

interface SourcesModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export function SourcesModal({ isOpen, onClose }: SourcesModalProps) {
  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="sources-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#040612]/75 backdrop-blur-xs p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-xl bg-[#0E132B] border border-[#2A3465] rounded-2xl shadow-2xl shadow-black/60 overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-6 py-4 border-b border-[#242D5C] bg-[#111735]">
          <h2 id="sources-modal-title" className="text-base font-bold text-white">
            Założenia projektu i źródła danych (Scenariusz 1)
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Zamknij okno"
            className="p-1.5 text-slate-400 hover:text-white hover:bg-white/10 rounded-lg transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-6 py-5 space-y-5 text-sm text-slate-300 max-h-[75vh] overflow-y-auto">
          <div className="flex gap-3">
            <GitBranch className="w-5 h-5 text-indigo-400 shrink-0 mt-0.5" />
            <div>
              <h3 className="font-semibold text-white">
                Zakres Scenariusza 1: Fraza → Lista spółek → Analiza
              </h3>
              <p className="text-xs text-slate-300 mt-1 leading-relaxed">
                Widok prezentuje wyszukiwanie podmiotów giełdowych (rynki USA i GPW) powiązanych z wpisaną frazą tematyczną w formie przejrzystego grafu kołowego. W tym scenariuszu graf Cytoscape.js pomija krawędzie kapitałowo-transakcyjne między spółkami, skupiając się na relacji frazy ze spółkami i ich modułami analizy.
              </p>
            </div>
          </div>

          <div className="pt-4 border-t border-[#1E264E] flex gap-3">
            <Database className="w-5 h-5 text-indigo-400 shrink-0 mt-0.5" />
            <div>
              <h3 className="font-semibold text-white">
                Docelowe interfejsy API i serwisy źródłowe
              </h3>
              <ul className="mt-1.5 space-y-1 text-xs text-slate-300 list-disc list-inside">
                <li>Raporty finansowe USA: SEC EDGAR (formularze 10-K, 10-Q, 8-K)</li>
                <li>Notowania giełdowe i wskaźniki: Yahoo Finance</li>
                <li>Wiadomości rynkowe i sentyment: Finnhub API oraz Google News RSS</li>
                <li>Rynek polski (GPW): StockWatch.pl, BizRaport, Przeglądarka RDF MS</li>
              </ul>
            </div>
          </div>

          <div className="pt-4 border-t border-[#1E264E] flex gap-3">
            <ShieldAlert className="w-5 h-5 text-indigo-400 shrink-0 mt-0.5" />
            <div>
              <h3 className="font-semibold text-white">
                Ograniczanie halucynacji modeli LLM
              </h3>
              <p className="text-xs text-slate-300 mt-1 leading-relaxed">
                Każda synteza finansowa, udział produktów oraz klasyfikacja wydźwięku wiadomości jest powiązana z identyfikatorem dokumentu źródłowego, co umożliwia użytkownikowi bezpośrednią weryfikację odpowiedzi modelu.
              </p>
            </div>
          </div>
        </div>

        <div className="px-6 py-3.5 border-t border-[#242D5C] bg-[#0B1026] flex items-center justify-between text-xs text-slate-400">
          <span>Projekt inżynierski · UKEN Kraków · PASGLLM</span>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 font-medium text-white bg-gradient-to-r from-[#5B5CE6] to-[#7468F7] hover:from-[#6768F2] hover:to-[#8277FF] rounded-lg transition-colors cursor-pointer"
          >
            Zamknij
          </button>
        </div>
      </div>
    </div>
  );
}
