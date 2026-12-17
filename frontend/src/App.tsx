import { FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import {
  Search,
  Download,
  X,
  Home,
  Network,
  LayoutGrid,
  Table2,
  BookOpen,
  ArrowRight,
  Globe,
  Loader2,
  Cpu,
} from 'lucide-react';
import {
  MarketRegion,
  PRESET_PHRASES,
  searchCompaniesByPhrase,
} from './data/scenario1Data';
import { ScenarioGraph } from './components/ScenarioGraph';
import { CompanyInspector } from './components/CompanyInspector';
import { CompanyTable } from './components/CompanyTable';
import { SourcesModal } from './components/SourcesModal';
import { exportSegmentPdfReport } from './utils/exportPdfReport';

type NavSectionId = 'wyszukiwarka' | 'graf' | 'analiza-spolek' | 'lista-spolek';

export default function App() {
  const [inputValue, setInputValue] = useState('półprzewodniki');
  const [activePhrase, setActivePhrase] = useState('półprzewodniki');
  const [marketFilter, setMarketFilter] = useState<'ALL' | MarketRegion>('ALL');
  const [isSourcesOpen, setIsSourcesOpen] = useState(false);
  const [selectedCompanyId, setSelectedCompanyId] = useState<string | null>(null);
  const [focusRequestTick, setFocusRequestTick] = useState(0);
  const [activeNav, setActiveNav] = useState<NavSectionId>('wyszukiwarka');
  const [isExporting, setIsExporting] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [generationPhrase, setGenerationPhrase] = useState('półprzewodniki');

  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const navLockUntilRef = useRef<number>(0);
  const generationTimerRef = useRef<number | null>(null);

  const allMarketMatches = useMemo(
    () => searchCompaniesByPhrase(activePhrase, 'ALL'),
    [activePhrase]
  );

  const matchedCompanies = useMemo(
    () =>
      marketFilter === 'ALL'
        ? allMarketMatches
        : allMarketMatches.filter((c) => c.market === marketFilter),
    [allMarketMatches, marketFilter]
  );

  const marketCounts = useMemo(() => {
    const usa = allMarketMatches.filter((c) => c.market === 'USA').length;
    const pl = allMarketMatches.filter((c) => c.market === 'PL').length;
    return {
      ALL: allMarketMatches.length,
      USA: usa,
      PL: pl,
    };
  }, [allMarketMatches]);

  useEffect(() => {
    return () => {
      if (generationTimerRef.current !== null) {
        window.clearTimeout(generationTimerRef.current);
      }
    };
  }, []);

  const triggerGeneration = (
    nextPhrase: string,
    nextMarket?: 'ALL' | MarketRegion
  ) => {
    const cleaned = nextPhrase.trim();
    setInputValue(nextPhrase);
    setGenerationPhrase(cleaned || 'Wszystkie spółki');
    setIsGenerating(true);

    if (generationTimerRef.current !== null) {
      window.clearTimeout(generationTimerRef.current);
    }

    generationTimerRef.current = window.setTimeout(() => {
      setActivePhrase(cleaned);
      if (nextMarket !== undefined) {
        setMarketFilter(nextMarket);
      }
      setSelectedCompanyId(null);
      setIsGenerating(false);
      generationTimerRef.current = null;
    }, 850);
  };

  const applyPhrase = (phrase: string) => {
    triggerGeneration(phrase);
  };

  const selectMarketFilter = (nextMarket: 'ALL' | MarketRegion) => {
    if (nextMarket === marketFilter && !isGenerating) return;
    triggerGeneration(inputValue, nextMarket);
  };

  const navigateToSection = (sectionId: NavSectionId) => {
    navLockUntilRef.current = Date.now() + 700;
    setActiveNav(sectionId);
    const el = document.getElementById(sectionId);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    if (sectionId === 'wyszukiwarka') {
      searchInputRef.current?.focus({ preventScroll: true });
    }
  };

  const handleFocusCompanyOnGraph = (companyId: string) => {
    navLockUntilRef.current = Date.now() + 700;
    setSelectedCompanyId(companyId);
    setFocusRequestTick((t) => t + 1);
    setActiveNav('graf');
    const graphEl = document.getElementById('graf');
    if (graphEl) {
      graphEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  useEffect(() => {
    const sectionOrder: NavSectionId[] = [
      'wyszukiwarka',
      'graf',
      'analiza-spolek',
      'lista-spolek',
    ];
    let rafId = 0;

    const updateActiveSection = () => {
      if (Date.now() < navLockUntilRef.current) return;

      if (window.scrollY < 80) {
        setActiveNav('wyszukiwarka');
        return;
      }

      const nearBottom =
        window.innerHeight + window.scrollY >=
        document.documentElement.scrollHeight - 28;
      if (nearBottom) {
        setActiveNav('lista-spolek');
        return;
      }

      const triggerY = window.innerHeight * 0.35;
      let current: NavSectionId = 'wyszukiwarka';
      for (const id of sectionOrder) {
        const el = document.getElementById(id);
        if (!el) continue;
        const rect = el.getBoundingClientRect();
        if (rect.top <= triggerY) {
          current = id;
        }
      }
      setActiveNav(current);
    };

    const handleScroll = () => {
      cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(updateActiveSection);
    };

    window.addEventListener('scroll', handleScroll, { passive: true });
    window.addEventListener('resize', handleScroll, { passive: true });
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', handleScroll);
      window.removeEventListener('resize', handleScroll);
    };
  }, []);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    applyPhrase(inputValue);
  };

  const handleExportReport = async () => {
    if (matchedCompanies.length === 0 || isExporting) return;
    setIsExporting(true);
    try {
      await exportSegmentPdfReport({
        phrase: activePhrase,
        marketFilter,
        companies: matchedCompanies,
      });
    } finally {
      setIsExporting(false);
    }
  };

  const navItems: Array<{
    id: NavSectionId;
    label: string;
    icon: typeof Home;
  }> = [
    { id: 'wyszukiwarka', label: 'Wyszukiwarka', icon: Home },
    { id: 'graf', label: 'Graf powiązań', icon: Network },
    { id: 'analiza-spolek', label: 'Analiza spółek', icon: LayoutGrid },
    { id: 'lista-spolek', label: 'Zestawienie', icon: Table2 },
  ];

  const activeSectionLabel =
    navItems.find((item) => item.id === activeNav)?.label ?? 'Wyszukiwarka';

  return (
    <div className="min-h-screen flex bg-[#070A19] text-slate-100">
      {/* Desktop Left Sidebar matching Midnight Indigo reference */}
      <aside
        aria-label="Menu boczne"
        className="hidden lg:flex lg:flex-col lg:w-60 lg:shrink-0 sticky top-0 h-screen bg-[#090D22] border-r border-[#1E2547] px-4 py-5 justify-between select-none"
      >
        <div className="space-y-7">
          {/* Brand Logo */}
          <a
            href="#wyszukiwarka"
            onClick={(e) => {
              e.preventDefault();
              navigateToSection('wyszukiwarka');
            }}
            className="flex items-center gap-3 px-2 group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 rounded-lg"
          >
            <svg
              width="32"
              height="32"
              viewBox="0 0 36 36"
              fill="none"
              aria-hidden="true"
              className="shrink-0"
            >
              <line x1="18" y1="6" x2="8" y2="16" stroke="#818CF8" strokeWidth="1.75" />
              <line x1="18" y1="6" x2="29" y2="14" stroke="#818CF8" strokeWidth="1.75" />
              <line x1="8" y1="16" x2="12" y2="29" stroke="#6366F1" strokeWidth="1.75" />
              <line x1="29" y1="14" x2="25" y2="28" stroke="#6366F1" strokeWidth="1.75" />
              <line x1="12" y1="29" x2="25" y2="28" stroke="#6366F1" strokeWidth="1.75" />
              <line x1="8" y1="16" x2="29" y2="14" stroke="#4F46E5" strokeWidth="1.25" strokeOpacity="0.6" />
              <circle cx="18" cy="6" r="3.5" fill="#A5B4FC" />
              <circle cx="8" cy="16" r="3.2" fill="#818CF8" />
              <circle cx="29" cy="14" r="3.2" fill="#818CF8" />
              <circle cx="12" cy="29" r="3.2" fill="#6366F1" />
              <circle cx="25" cy="28" r="3.2" fill="#6366F1" />
            </svg>
            <span className="font-display text-lg font-bold tracking-tight text-white whitespace-nowrap">
              PAS<span className="text-indigo-400">GLLM</span>
            </span>
          </a>

          {/* Primary Navigation */}
          <nav aria-label="Nawigacja główna" className="space-y-1.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeNav === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => navigateToSection(item.id)}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 text-sm font-medium rounded-xl transition-all cursor-pointer whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${
                    isActive
                      ? 'bg-gradient-to-r from-[#5B5CE6]/25 to-[#5B5CE6]/5 text-white border border-indigo-400/25 shadow-sm shadow-indigo-950/50'
                      : 'text-slate-400 hover:text-slate-100 hover:bg-white/[0.04] border border-transparent'
                  }`}
                >
                  <Icon
                    className={`w-4 h-4 shrink-0 ${
                      isActive ? 'text-indigo-300' : 'text-slate-400'
                    }`}
                  />
                  <span>{item.label}</span>
                </button>
              );
            })}

            <button
              type="button"
              onClick={() => setIsSourcesOpen(true)}
              className="w-full flex items-center gap-3 px-3.5 py-2.5 text-sm font-medium rounded-xl text-slate-400 hover:text-slate-100 hover:bg-white/[0.04] border border-transparent transition-all cursor-pointer whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
            >
              <BookOpen className="w-4 h-4 shrink-0 text-slate-400" />
              <span>Źródła i założenia</span>
            </button>
          </nav>
        </div>

      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col relative">
        {/* Atmospheric background glow + delicate subtle wave motif */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-[440px] hero-indigo-glow overflow-hidden"
        >
          <svg
            viewBox="0 0 1440 360"
            fill="none"
            preserveAspectRatio="none"
            className="w-full h-full opacity-35"
          >
            <path
              d="M-80 240 C 260 120, 560 320, 920 180 C 1180 80, 1340 120, 1520 60"
              stroke="url(#waveGrad1)"
              strokeWidth="1.25"
            />
            <path
              d="M-80 270 C 290 155, 590 345, 950 205 C 1200 105, 1360 145, 1520 90"
              stroke="url(#waveGrad2)"
              strokeWidth="1"
            />
            <path
              d="M-80 300 C 320 190, 620 365, 980 230 C 1220 130, 1380 170, 1520 120"
              stroke="url(#waveGrad2)"
              strokeWidth="0.8"
            />
            <defs>
              <linearGradient id="waveGrad1" x1="0" y1="0" x2="1440" y2="0" gradientUnits="userSpaceOnUse">
                <stop stopColor="#4F46E5" stopOpacity="0" />
                <stop offset="0.45" stopColor="#818CF8" stopOpacity="0.45" />
                <stop offset="0.85" stopColor="#A5B4FC" stopOpacity="0.6" />
                <stop offset="1" stopColor="#6366F1" stopOpacity="0" />
              </linearGradient>
              <linearGradient id="waveGrad2" x1="0" y1="0" x2="1440" y2="0" gradientUnits="userSpaceOnUse">
                <stop stopColor="#4F46E5" stopOpacity="0" />
                <stop offset="0.5" stopColor="#6366F1" stopOpacity="0.3" />
                <stop offset="1" stopColor="#818CF8" stopOpacity="0" />
              </linearGradient>
            </defs>
          </svg>
        </div>

        {/* Mobile / Tablet Sticky Header (<= 15% mobile height) */}
        <header className="lg:hidden sticky top-0 z-30 bg-[#090D22]/95 backdrop-blur-md border-b border-[#1E2547]">
          <div className="px-4 h-14 flex items-center justify-between gap-4">
            <a
              href="#wyszukiwarka"
              className="font-display text-base font-bold tracking-tight text-white whitespace-nowrap shrink-0"
            >
              PAS<span className="text-indigo-400">GLLM</span>
            </a>

            <nav
              aria-label="Nawigacja mobilna"
              className="hidden sm:flex items-center gap-4 text-xs font-medium text-slate-300"
            >
              <a href="#wyszukiwarka" className="hover:text-white whitespace-nowrap">
                Wyszukiwarka
              </a>
              <a href="#graf" className="hover:text-white whitespace-nowrap">
                Graf
              </a>
              <a href="#analiza-spolek" className="hover:text-white whitespace-nowrap">
                Spółki
              </a>
              <button
                type="button"
                onClick={() => setIsSourcesOpen(true)}
                className="hover:text-white whitespace-nowrap cursor-pointer"
              >
                Źródła
              </button>
            </nav>

            <button
              type="button"
              onClick={handleExportReport}
              disabled={matchedCompanies.length === 0 || isExporting}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-gradient-to-r from-[#5B5CE6] to-[#7468F7] hover:from-[#6869F0] hover:to-[#8277FF] disabled:opacity-40 disabled:cursor-not-allowed rounded-lg transition-all whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              {isExporting ? 'Generowanie...' : 'Eksportuj'}
            </button>
          </div>
        </header>

        {/* Desktop Top Utility Bar */}
        <div className="hidden lg:flex relative z-10 max-w-[1280px] w-full mx-auto px-8 pt-5 items-center justify-end gap-8">
          <button
            type="button"
            onClick={handleExportReport}
            disabled={matchedCompanies.length === 0 || isExporting}
            className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-slate-100 bg-[#121838] hover:bg-[#1A224D] border border-[#2B356A] disabled:opacity-40 disabled:cursor-not-allowed rounded-xl transition-colors whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
          >
            <Download className="w-3.5 h-3.5 text-indigo-300" />
            {isExporting ? 'Generowanie PDF...' : 'Eksportuj raport'}
          </button>
        </div>

        <main className="relative z-10 flex-1 max-w-[1280px] w-full mx-auto px-4 sm:px-6 lg:px-8 pt-6 pb-10 space-y-7">
          {/* Hero Search Section */}
          <section
            id="wyszukiwarka"
            aria-label="Wyszukiwanie spółek po frazie"
            className="py-2 sm:py-4 text-center"
          >
            <h1 className="font-display text-2xl sm:text-4xl font-bold tracking-tight text-white [text-wrap:balance]">
              Analizuj spółki{' '}
              <span className="text-[#8B8DF8]">giełdowe po frazie</span>
            </h1>

            {/* Centered Search Bar */}
            <form
              onSubmit={handleSubmit}
              className="mt-6 max-w-2xl mx-auto flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5"
            >
              <div className="relative flex-1">
                <Search className="w-4 h-4 text-indigo-300/80 absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  ref={searchInputRef}
                  type="text"
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  placeholder="Wpisz frazę, np. półprzewodniki, sztuczna inteligencja, gaming..."
                  aria-label="Fraza wyszukiwania"
                  className="w-full h-12 pl-11 pr-10 text-sm bg-[#0C1128]/95 border border-[#293366] rounded-full text-white placeholder:text-slate-400 focus:bg-[#101633] focus:outline-none focus:ring-2 focus:ring-indigo-500/40 focus:border-indigo-400 transition-colors"
                />
                {inputValue && (
                  <button
                    type="button"
                    onClick={() => {
                      setInputValue('');
                      triggerGeneration('');
                      searchInputRef.current?.focus();
                    }}
                    aria-label="Wyczyść frazę"
                    className="absolute right-3 top-1/2 -translate-y-1/2 p-1.5 text-slate-400 hover:text-white rounded-full hover:bg-white/10 transition-colors cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </div>

              <button
                type="submit"
                disabled={isGenerating}
                className="h-12 px-6 inline-flex items-center justify-center gap-2 text-sm font-semibold text-white bg-gradient-to-r from-[#5B5CE6] to-[#7C6FFF] hover:from-[#6768F2] hover:to-[#8A7EFF] disabled:opacity-75 disabled:cursor-wait rounded-full shadow-lg shadow-indigo-600/25 transition-all whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300"
              >
                {isGenerating ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Generowanie...</span>
                  </>
                ) : (
                  <>
                    <span>Szukaj</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>

            {/* Quick Preset Phrases (top) & Market Segmented Filter (bottom) */}
            <div className="mt-5 flex flex-col items-center gap-3.5">
              {/* Preset Phrases */}
              <div className="flex flex-wrap items-center justify-center gap-2">
                <span className="text-xs text-slate-400 mr-1">
                  Przykładowe frazy:
                </span>
                {PRESET_PHRASES.map((preset) => {
                  const isActive =
                    activePhrase.toLowerCase() === preset.label.toLowerCase();
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => applyPhrase(preset.label)}
                      className={`px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                        isActive
                          ? 'bg-indigo-500/20 text-indigo-200 border-indigo-400/50'
                          : 'bg-[#0E132B] text-slate-300 border-[#242C56] hover:bg-[#151C3D] hover:text-white'
                      }`}
                    >
                      {preset.label}
                    </button>
                  );
                })}
                {matchedCompanies.length === 0 && !isGenerating && (
                  <button
                    type="button"
                    onClick={() => {
                      triggerGeneration('półprzewodniki', 'ALL');
                    }}
                    className="text-xs font-medium text-indigo-300 hover:text-indigo-200 hover:underline cursor-pointer ml-2"
                  >
                    Przywróć domyślny przykład (półprzewodniki)
                  </button>
                )}
              </div>

              {/* Market Selector — Larger 3-column structured bar */}
              <div
                role="group"
                aria-label="Filtr rynku"
                className="w-full max-w-2xl mx-auto grid grid-cols-1 sm:grid-cols-3 gap-3 text-left pt-1"
              >
                <button
                  type="button"
                  aria-pressed={marketFilter === 'ALL'}
                  onClick={() => selectMarketFilter('ALL')}
                  className={`group flex flex-col justify-between gap-2.5 p-3.5 rounded-2xl border transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${
                    marketFilter === 'ALL'
                      ? 'bg-gradient-to-br from-[#5B5CE6]/30 via-[#1B2354] to-[#111738] border-[#7879F1] ring-1 ring-[#7879F1]/40 shadow-lg shadow-indigo-950/50'
                      : 'bg-[#0C1128]/90 border-[#242D5C] hover:bg-[#12193A] hover:border-[#3A4684]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 w-full">
                    <span
                      className={`inline-flex items-center justify-center w-8 h-6 rounded-md border ${
                        marketFilter === 'ALL'
                          ? 'bg-[#5B5CE6]/30 border-indigo-400/50 text-indigo-200'
                          : 'bg-[#141B3C] border-[#2C376E] text-slate-300 group-hover:text-white'
                      }`}
                    >
                      <Globe className="w-4 h-4" aria-hidden="true" />
                    </span>
                    <span
                      className={`font-mono text-xs font-semibold tabular-nums px-2 py-0.5 rounded-md ${
                        marketFilter === 'ALL'
                          ? 'bg-[#5B5CE6] text-white'
                          : 'bg-[#141B3C] text-slate-300'
                      }`}
                    >
                      {marketCounts.ALL} sp.
                    </span>
                  </div>
                  <div>
                    <div className="text-sm font-bold text-white leading-snug">
                      Wszystkie rynki
                    </div>
                    <div
                      className={`text-xs mt-0.5 ${
                        marketFilter === 'ALL' ? 'text-indigo-200' : 'text-slate-400'
                      }`}
                    >
                      NASDAQ · NYSE · GPW
                    </div>
                  </div>
                </button>

                <button
                  type="button"
                  aria-pressed={marketFilter === 'USA'}
                  onClick={() => selectMarketFilter('USA')}
                  className={`group flex flex-col justify-between gap-2.5 p-3.5 rounded-2xl border transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${
                    marketFilter === 'USA'
                      ? 'bg-gradient-to-br from-[#5B5CE6]/30 via-[#1B2354] to-[#111738] border-[#7879F1] ring-1 ring-[#7879F1]/40 shadow-lg shadow-indigo-950/50'
                      : 'bg-[#0C1128]/90 border-[#242D5C] hover:bg-[#12193A] hover:border-[#3A4684]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 w-full">
                    <svg
                      width="32"
                      height="24"
                      viewBox="0 0 16 12"
                      aria-hidden="true"
                      className="rounded-[4px] shrink-0 ring-1 ring-white/20 shadow-xs"
                    >
                      <rect width="16" height="12" fill="#B22234" />
                      <path
                        d="M0 1.85h16M0 3.7h16M0 5.55h16M0 7.4h16M0 9.25h16M0 11.1h16"
                        stroke="#FFFFFF"
                        strokeWidth="0.92"
                      />
                      <rect width="7" height="6.5" fill="#3C3B6E" />
                      <circle cx="1.8" cy="1.8" r="0.5" fill="#FFFFFF" />
                      <circle cx="3.6" cy="1.8" r="0.5" fill="#FFFFFF" />
                      <circle cx="5.4" cy="1.8" r="0.5" fill="#FFFFFF" />
                      <circle cx="2.7" cy="3.2" r="0.5" fill="#FFFFFF" />
                      <circle cx="4.5" cy="3.2" r="0.5" fill="#FFFFFF" />
                      <circle cx="1.8" cy="4.6" r="0.5" fill="#FFFFFF" />
                      <circle cx="3.6" cy="4.6" r="0.5" fill="#FFFFFF" />
                      <circle cx="5.4" cy="4.6" r="0.5" fill="#FFFFFF" />
                    </svg>
                    <span
                      className={`font-mono text-xs font-semibold tabular-nums px-2 py-0.5 rounded-md ${
                        marketFilter === 'USA'
                          ? 'bg-[#5B5CE6] text-white'
                          : 'bg-[#141B3C] text-slate-300'
                      }`}
                    >
                      {marketCounts.USA} sp.
                    </span>
                  </div>
                  <div>
                    <div className="text-sm font-bold text-white leading-snug">
                      Stany Zjednoczone
                    </div>
                    <div
                      className={`text-xs mt-0.5 ${
                        marketFilter === 'USA' ? 'text-indigo-200' : 'text-slate-400'
                      }`}
                    >
                      USA · NASDAQ / NYSE
                    </div>
                  </div>
                </button>

                <button
                  type="button"
                  aria-pressed={marketFilter === 'PL'}
                  onClick={() => selectMarketFilter('PL')}
                  className={`group flex flex-col justify-between gap-2.5 p-3.5 rounded-2xl border transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${
                    marketFilter === 'PL'
                      ? 'bg-gradient-to-br from-[#5B5CE6]/30 via-[#1B2354] to-[#111738] border-[#7879F1] ring-1 ring-[#7879F1]/40 shadow-lg shadow-indigo-950/50'
                      : 'bg-[#0C1128]/90 border-[#242D5C] hover:bg-[#12193A] hover:border-[#3A4684]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 w-full">
                    <svg
                      width="32"
                      height="24"
                      viewBox="0 0 16 12"
                      aria-hidden="true"
                      className="rounded-[4px] shrink-0 ring-1 ring-white/20 shadow-xs"
                    >
                      <rect width="16" height="6" fill="#FFFFFF" />
                      <rect y="6" width="16" height="6" fill="#DC143C" />
                    </svg>
                    <span
                      className={`font-mono text-xs font-semibold tabular-nums px-2 py-0.5 rounded-md ${
                        marketFilter === 'PL'
                          ? 'bg-[#5B5CE6] text-white'
                          : 'bg-[#141B3C] text-slate-300'
                      }`}
                    >
                      {marketCounts.PL} sp.
                    </span>
                  </div>
                  <div>
                    <div className="text-sm font-bold text-white leading-snug">
                      Polska
                    </div>
                    <div
                      className={`text-xs mt-0.5 ${
                        marketFilter === 'PL' ? 'text-indigo-200' : 'text-slate-400'
                      }`}
                    >
                      GPW Warszawa
                    </div>
                  </div>
                </button>
              </div>
            </div>
          </section>

          {/* Local Model Generation Loader */}
          {isGenerating && (
            <div
              role="status"
              aria-live="polite"
              className="max-w-2xl mx-auto bg-[#0E1432]/95 border border-indigo-400/45 rounded-2xl p-4 shadow-xl shadow-indigo-950/50 space-y-3"
            >
              <div className="flex items-center gap-3.5">
                <div className="w-10 h-10 rounded-xl bg-[#5B5CE6]/20 border border-indigo-400/40 flex items-center justify-center shrink-0">
                  <Loader2 className="w-5 h-5 text-indigo-300 animate-spin" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-sm font-semibold text-white">
                    <Cpu className="w-4 h-4 text-indigo-300 shrink-0" aria-hidden="true" />
                    <span>Generowanie analizy przez lokalny model...</span>
                  </div>
                  <p className="text-xs text-slate-300 mt-0.5 truncate">
                    Przetwarzanie odpowiedzi, wskaźników i sentymentu dla frazy „{generationPhrase}”
                  </p>
                </div>
              </div>
              <div className="h-1.5 w-full bg-[#182046] rounded-full overflow-hidden">
                <div className="h-full w-1/3 bg-gradient-to-r from-[#5B5CE6] via-[#8B8DF8] to-[#5B5CE6] rounded-full animate-loader-slide" />
              </div>
            </div>
          )}

          {/* Results Sections */}
          <div
            aria-busy={isGenerating}
            className={`space-y-7 transition-opacity duration-200 ${
              isGenerating ? 'opacity-45 pointer-events-none select-none' : 'opacity-100'
            }`}
          >
            {/* Full-Width Interactive Cytoscape Graph (Graph behavior & nodes preserved) */}
            <ScenarioGraph
              phrase={activePhrase}
              companies={matchedCompanies}
              selectedCompanyId={selectedCompanyId}
              focusRequestTick={focusRequestTick}
              onSelectCompany={setSelectedCompanyId}
            />

            {/* All Companies Full Analysis Grid */}
            <CompanyInspector
              companies={matchedCompanies}
              selectedCompanyId={selectedCompanyId}
              onFocusOnGraph={handleFocusCompanyOnGraph}
            />

            {/* Summary Comparison Table */}
            <CompanyTable
              companies={matchedCompanies}
              selectedCompanyId={selectedCompanyId}
              onFocusOnGraph={handleFocusCompanyOnGraph}
            />
          </div>
        </main>

        {/* Sticky Bottom Current Location Bar */}
        <footer className="sticky bottom-0 z-20 border-t border-[#1D2445] bg-[#080C1F]/95 backdrop-blur-md">
          <div className="max-w-[1280px] mx-auto px-4 sm:px-6 lg:px-8 py-2.5 flex items-center justify-center text-xs text-slate-300">
            <span className="font-medium text-white">{activeSectionLabel}</span>
          </div>
        </footer>
      </div>

      <SourcesModal
        isOpen={isSourcesOpen}
        onClose={() => setIsSourcesOpen(false)}
      />
    </div>
  );
}
