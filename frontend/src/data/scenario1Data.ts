export type MarketRegion = 'USA' | 'PL';
export type SentimentType = 'Pozytywny' | 'Neutralny' | 'Negatywny';
export type NewsWeight = 'Wysoka' | 'Średnia' | 'Niska';

export interface ProductSegment {
  name: string;
  sharePercent: number;
  description: string;
}

export interface MarketNewsItem {
  id: string;
  title: string;
  source: string;
  date: string;
  sentiment: SentimentType;
  weight: NewsWeight;
  excerpt: string;
  verificationRef: string;
}

export interface CompanyMetrics {
  price: string;
  changePercent: string;
  isPositiveChange: boolean;
  revenueYoY: string;
  netMargin: string;
  peRatio: string;
  debtToEquity: string;
  marketCap: string;
}

export interface CompanyAnalysis {
  id: string;
  ticker: string;
  shortName: string;
  name: string;
  exchange: string;
  market: MarketRegion;
  sector: string;
  shortDescription: string;
  phrases: string[];
  llmSummary: string;
  metrics: CompanyMetrics;
  products: ProductSegment[];
  news: MarketNewsItem[];
  overallSentiment: SentimentType;
}

export interface PresetPhrase {
  id: string;
  label: string;
  description: string;
}

export const PRESET_PHRASES: PresetPhrase[] = [
  {
    id: 'polprzewodniki',
    label: 'półprzewodniki',
    description: 'Projektowanie układów GPU/CPU, litografia EUV oraz fotonika przemysłowa (USA i GPW).',
  },
  {
    id: 'sztuczna inteligencja',
    label: 'sztuczna inteligencja',
    description: 'Modele fundamentowe, infrastruktura chmurowa i analityka danych w przedsiębiorstwach.',
  },
  {
    id: 'gpu',
    label: 'GPU',
    description: 'Układy graficzne i akceleratory obliczeniowe do gier, wizualizacji oraz centrów danych AI.',
  },
  {
    id: 'chmura',
    label: 'chmura',
    description: 'Infrastruktura chmury obliczeniowej (IaaS/PaaS), centra danych i usługi AI w chmurze.',
  },
];

export const COMPANIES_DATA: CompanyAnalysis[] = [
  // --- PÓŁPRZEWODNIKI ---
  {
    id: 'nvda',
    ticker: 'NVDA',
    shortName: 'NVIDIA',
    name: 'NVIDIA Corporation',
    exchange: 'NASDAQ',
    market: 'USA',
    sector: 'Półprzewodniki i akceleratory AI',
    shortDescription:
      'Globalny lider projektowania układów GPU, akceleratorów AI oraz platformy obliczeniowej CUDA dla centrów danych.',
    phrases: ['półprzewodniki', 'sztuczna inteligencja', 'GPU', 'chmura'],
    llmSummary:
      'Na podstawie raportu 10-K (SEC EDGAR) NVIDIA utrzymuje ponadprzeciętną rentowność netto dzięki wysokiemu popytowi na architekturę Blackwell oraz ekosystem CUDA. Ryzyko koncentracji odbiorców wśród hiperskalerów chmurowych pozostaje pod obserwacją.',
    metrics: {
      price: '$138.40',
      changePercent: '+2.4%',
      isPositiveChange: true,
      revenueYoY: '+94.2%',
      netMargin: '55.8%',
      peRatio: '46.2',
      debtToEquity: '0.15',
      marketCap: '$3.38 T',
    },
    products: [
      {
        name: 'Data Center (GPU AI & Sieci InfiniBand)',
        sharePercent: 78,
        description: 'Akceleratory obliczeniowe H200/Blackwell oraz przełączniki sieciowe dla klastrów treningowych.',
      },
      {
        name: 'Gaming & Wizualizacja AI',
        sharePercent: 15,
        description: 'Karty graficzne GeForce RTX oraz stacje robocze dla twórców i inżynierów.',
      },
      {
        name: 'Motoryzacja i Robotyka',
        sharePercent: 7,
        description: 'Platforma NVIDIA DRIVE oraz układy brzegowe Jetson dla systemów autonomicznych.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'nvda-1',
        title: 'Zwiększenie zamówień na układy Blackwell w kolejnym kwartale rozliczeniowym',
        source: 'SEC EDGAR · Raport 10-Q',
        date: '14.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Przychody segmentu Data Center wzrosły rok do roku w wyniku wdrożeń u głównych dostawców usług chmurowych.',
        verificationRef: 'SEC-EDGAR-0001045810-26-000112',
      },
      {
        id: 'nvda-2',
        title: 'Nowe ograniczenia eksportowe mogą wpłynąć na wybrane warianty akceleratorów',
        source: 'Finnhub API · Reuters',
        date: '10.11.2026',
        sentiment: 'Negatywny',
        weight: 'Średnia',
        excerpt: 'Analitycy wskazują na konieczność dalszego dostosowania specyfikacji chipów kierowanych na rynki azjatyckie.',
        verificationRef: 'FINNHUB-RTRS-884210',
      },
      {
        id: 'nvda-3',
        title: 'Rozszerzenie współpracy z producentami systemów chłodzenia cieczą',
        source: 'Google News RSS',
        date: '04.11.2026',
        sentiment: 'Neutralny',
        weight: 'Niska',
        excerpt: 'Standaryzacja projektów szaf serwerowych o wysokiej gęstości mocy ułatwia wdrożenia w centrach danych.',
        verificationRef: 'GNEWS-TECH-20261104',
      },
    ],
  },
  {
    id: 'tsm',
    ticker: 'TSM',
    shortName: 'TSMC',
    name: 'TSMC (Taiwan Semiconductor)',
    exchange: 'NYSE',
    market: 'USA',
    sector: 'Kontraktowa produkcja układów (Foundry)',
    shortDescription:
      'Największy na świecie niezależny producent układów scalonych na zlecenie (foundry), wytwarzający chipy w litografii 3 nm i 5 nm.',
    phrases: ['półprzewodniki', 'GPU'],
    llmSummary:
      'TSMC pozostaje kluczowym ogniwem globalnego łańcucha dostaw półprzewodników. Z danych Yahoo Finance i raportów okresowych wynika wysoka przewidywalność nakładów inwestycyjnych (CapEx) oraz poprawa wykorzystania mocy w węzłach poniżej 5 nm.',
    metrics: {
      price: '$194.15',
      changePercent: '+1.6%',
      isPositiveChange: true,
      revenueYoY: '+36.0%',
      netMargin: '42.1%',
      peRatio: '28.4',
      debtToEquity: '0.24',
      marketCap: '$1.01 T',
    },
    products: [
      {
        name: 'Węzły zaawansowane (3 nm / 5 nm)',
        sharePercent: 64,
        description: 'Produkcja wafli krzemowych dla procesorów mobilnych oraz akceleratorów serwerowych.',
      },
      {
        name: 'Zaawansowane pakowanie (CoWoS) i HPC',
        sharePercent: 26,
        description: 'Integracja pamięci HBM z układami logicznymi dla infrastruktury obliczeniowej.',
      },
      {
        name: 'Technologie dojrzałe i IoT',
        sharePercent: 10,
        description: 'Układy zasilania, sensory oraz komponenty dla motoryzacji i elektroniki użytkowej.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'tsm-1',
        title: 'Miesięczny raport sprzedażowy potwierdza utrzymanie wysokiego popytu na węzeł 3 nm',
        source: 'Finnhub API · Komunikat spółki',
        date: '15.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Skonsolidowane przychody w minionym miesiącu osiągnęły poziom o 31% wyższy względem analogicznego okresu roku ubiegłego.',
        verificationRef: 'FINNHUB-TSM-2026-11',
      },
      {
        id: 'tsm-2',
        title: 'Harmonogram rozruchu fabryki w Arizonie przebiega zgodnie z założeniami zarządu',
        source: 'SEC EDGAR · Form 6-K',
        date: '07.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Średnia',
        excerpt: 'Zakończono wstępne testy uzysku na pierwszej linii produkcyjnej w USA.',
        verificationRef: 'SEC-EDGAR-0001046179-26-0045',
      },
    ],
  },
  {
    id: 'asml',
    ticker: 'ASML',
    shortName: 'ASML',
    name: 'ASML Holding N.V.',
    exchange: 'NASDAQ',
    market: 'USA',
    sector: 'Maszyny litograficzne dla półprzewodników',
    shortDescription:
      'Holenderski dostawca zaawansowanych systemów litografii EUV i DUV niezbędnych do produkcji nowoczesnych półprzewodników.',
    phrases: ['półprzewodniki'],
    llmSummary:
      'ASML dostarcza krytyczne urządzenia litograficzne niezbędne do produkcji najnowszych układów scalonych. Krótkoterminowe wahania terminów dostaw u części klientów równoważy stabilny strumień przychodów serwisowych.',
    metrics: {
      price: '$712.80',
      changePercent: '+0.8%',
      isPositiveChange: true,
      revenueYoY: '+14.5%',
      netMargin: '27.4%',
      peRatio: '33.1',
      debtToEquity: '0.31',
      marketCap: '$284 B',
    },
    products: [
      {
        name: 'Systemy litografii EUV',
        sharePercent: 52,
        description: 'Maszyny skrajnego ultrafioletu (w tym High-NA EUV) dla najnowocześniejszych fabryk wafli.',
      },
      {
        name: 'Systemy DUV i metrologia',
        sharePercent: 35,
        description: 'Urządzenia immersyjne ArFi oraz systemy inspekcji precyzyjnej wafli krzemowych.',
      },
      {
        name: 'Serwis i aktualizacje oprogramowania',
        sharePercent: 13,
        description: 'Kontrakty utrzymaniowe i pakiety podnoszące wydajność zainstalowanych systemów.',
      },
    ],
    overallSentiment: 'Neutralny',
    news: [
      {
        id: 'asml-1',
        title: 'Dostawa kolejnego systemu High-NA EUV do testów badawczo-rozwojowych',
        source: 'Google News RSS',
        date: '12.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Nowa generacja maszyn umożliwia redukcję liczby kroków maskowania w produkcji układów poniżej 2 nm.',
        verificationRef: 'GNEWS-ASML-20261112',
      },
      {
        id: 'asml-2',
        title: 'Ostrożniejsze prognozy nakładów inwestycyjnych części producentów pamięci DRAM',
        source: 'Finnhub API',
        date: '03.11.2026',
        sentiment: 'Neutralny',
        weight: 'Średnia',
        excerpt: 'Zarząd podtrzymuje długoterminowy cel przychodowy, wskazując na przesunięcie części dostaw o 1–2 kwartały.',
        verificationRef: 'FINNHUB-ASML-9012',
      },
    ],
  },
  {
    id: 'amd',
    ticker: 'AMD',
    shortName: 'AMD',
    name: 'Advanced Micro Devices',
    exchange: 'NASDAQ',
    market: 'USA',
    sector: 'Procesory serwerowe i akceleratory',
    shortDescription:
      'Producent wysokowydajnych procesorów serwerowych EPYC, układów Ryzen oraz akceleratorów obliczeniowych Instinct.',
    phrases: ['półprzewodniki', 'sztuczna inteligencja', 'GPU', 'chmura'],
    llmSummary:
      'AMD systematycznie zwiększa udział rynkowy w centrach danych dzięki serii EPYC oraz akceleratorom Instinct MI325X. Słabsza dynamika w segmencie Embedded i konsolowym jest kompensowana przez wzrost segmentu serwerowego.',
    metrics: {
      price: '$146.90',
      changePercent: '-0.5%',
      isPositiveChange: false,
      revenueYoY: '+18.1%',
      netMargin: '16.9%',
      peRatio: '41.0',
      debtToEquity: '0.04',
      marketCap: '$238 B',
    },
    products: [
      {
        name: 'Data Center (EPYC & Instinct)',
        sharePercent: 48,
        description: 'Procesory serwerowe x86 oraz akceleratory obliczeniowe dla centrów danych.',
      },
      {
        name: 'Procesory klienckie Ryzen',
        sharePercent: 27,
        description: 'Układy dla komputerów stacjonarnych i laptopów z dedykowanymi jednostkami NPU.',
      },
      {
        name: 'Embedded & Gaming',
        sharePercent: 25,
        description: 'Układy FPGA (Xilinx) dla telekomunikacji i przemysłu oraz układy pół-niestandardowe do konsol.',
      },
    ],
    overallSentiment: 'Neutralny',
    news: [
      {
        id: 'amd-1',
        title: 'Nowe wdrożenia procesorów EPYC piątej generacji w chmurach publicznych',
        source: 'SEC EDGAR · Raport 10-Q',
        date: '11.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Segment Data Center odnotował rekordowy udział w skonsolidowanym wyniku operacyjnym spółki.',
        verificationRef: 'SEC-EDGAR-0000002488-26-0088',
      },
      {
        id: 'amd-2',
        title: 'Spadek popytu na układy do konsol gier obecnej generacji',
        source: 'Finnhub API',
        date: '02.11.2026',
        sentiment: 'Negatywny',
        weight: 'Średnia',
        excerpt: 'Zgodnie z cyklem życia sprzętu przychody z układów custom dla konsol obniżyły się w ujęciu rocznym.',
        verificationRef: 'FINNHUB-AMD-7710',
      },
    ],
  },
  {
    id: 'vgo',
    ticker: 'VGO',
    shortName: 'VIGO Photonics',
    name: 'VIGO Photonics S.A.',
    exchange: 'GPW',
    market: 'PL',
    sector: 'Fotonika i detektory półprzewodnikowe',
    shortDescription:
      'Polski producent zaawansowanych fotodetektorów podczerwieni oraz struktur półprzewodnikowych dla przemysłu i obronności.',
    phrases: ['półprzewodniki'],
    llmSummary:
      'Polski producent zaawansowanych detektorów podczerwieni oraz struktur półprzewodnikowych. Raporty ze źródeł GPW (StockWatch.pl, Przeglądarka RDF MS) wskazują na odbudowę portfela zamówień w segmencie przemysłowym i wojskowym przy wysokich nakładach na rozwój własnej linii epitaksji.',
    metrics: {
      price: '482.00 PLN',
      changePercent: '+1.9%',
      isPositiveChange: true,
      revenueYoY: '+12.4%',
      netMargin: '11.2%',
      peRatio: '29.8',
      debtToEquity: '0.42',
      marketCap: '351 mln PLN',
    },
    products: [
      {
        name: 'Detektory podczerwieni (MCT / III-V)',
        sharePercent: 68,
        description: 'Niechłodzone i chłodzone fotodetektory średniej oraz dalekiej podczerwieni.',
      },
      {
        name: 'Moduły i systemy detekcyjne',
        sharePercent: 21,
        description: 'Kompletne podzespoły optoelektroniczne do analizy gazów i kontroli procesów przemysłowych.',
      },
      {
        name: 'Zastosowania obronne i kosmiczne',
        sharePercent: 11,
        description: 'Specjalistyczne komponenty dostarczane do projektów europejskich agencji i przemysłu obronnego.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'vgo-1',
        title: 'Podpisanie nowej umowy ramowej na dostawy modułów dla klienta z Europy Zachodniej',
        source: 'StockWatch.pl · ESPI',
        date: '13.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Umowa obejmuje wieloletnie dostawy detektorów stosowanych w systemach wykrywania nieszczelności i bezpieczeństwa.',
        verificationRef: 'GPW-ESPI-2026-VGO-41',
      },
      {
        id: 'vgo-2',
        title: 'Publikacja sprawozdania za trzy kwartały i ocena kosztów finansowania',
        source: 'Przeglądarka RDF MS',
        date: '06.11.2026',
        sentiment: 'Neutralny',
        weight: 'Średnia',
        excerpt: 'Spółka utrzymuje płynność na bezpiecznym poziomie mimo kontynuacji inwestycji w rozbudowę linii produkcyjnych.',
        verificationRef: 'RDF-MS-KRS-0000113394',
      },
    ],
  },
  {
    id: 'intc',
    ticker: 'INTC',
    shortName: 'Intel',
    name: 'Intel Corporation',
    exchange: 'NASDAQ',
    market: 'USA',
    sector: 'Procesory x86 i usługi Foundry',
    shortDescription:
      'Amerykański projektant i producent procesorów x86 dla PC i serwerów, rozwijający własne usługi kontraktowej produkcji chipów.',
    phrases: ['półprzewodniki', 'GPU'],
    llmSummary:
      'Intel znajduje się w fazie głębokiej restrukturyzacji kosztowej oraz budowy mocy w litografii 18A. Z dokumentacji SEC EDGAR wynika presja na wolne przepływy pieniężne przy jednoczesnym wsparciu programów subsydiów przemysłowych.',
    metrics: {
      price: '$24.65',
      changePercent: '-1.8%',
      isPositiveChange: false,
      revenueYoY: '-4.2%',
      netMargin: '-3.1%',
      peRatio: 'n/d',
      debtToEquity: '0.51',
      marketCap: '$105 B',
    },
    products: [
      {
        name: 'Client Computing Group (PC)',
        sharePercent: 54,
        description: 'Procesory Intel Core Ultra dla notebooków i komputerów stacjonarnych.',
      },
      {
        name: 'Data Center & AI (Xeon)',
        sharePercent: 25,
        description: 'Procesory serwerowe Xeon oraz rozwiązania akcelerujące dla środowisk korporacyjnych.',
      },
      {
        name: 'Intel Foundry Services',
        sharePercent: 21,
        description: 'Kontraktowa produkcja wafli krzemowych i usługi pakowania dla podmiotów zewnętrznych.',
      },
    ],
    overallSentiment: 'Negatywny',
    news: [
      {
        id: 'intc-1',
        title: 'Program redukcji kosztów operacyjnych i przegląd harmonogramu nakładów CapEx',
        source: 'SEC EDGAR · Raport 8-K',
        date: '09.11.2026',
        sentiment: 'Neutralny',
        weight: 'Wysoka',
        excerpt: 'Zarząd koncentruje zasoby na wdrożeniu procesu 18A oraz optymalizacji struktury zatrudnienia.',
        verificationRef: 'SEC-EDGAR-0000050863-26-0102',
      },
      {
        id: 'intc-2',
        title: 'Utrata części udziałów w segmencie serwerowym na rzecz rozwiązań konkurencyjnych',
        source: 'Yahoo Finance · Analiza rynkowa',
        date: '01.11.2026',
        sentiment: 'Negatywny',
        weight: 'Wysoka',
        excerpt: 'Wydatki korporacji przenoszą się w stronę serwerów wyposażonych w wysokowydajne akceleratory GPU.',
        verificationRef: 'YF-INTC-20261101',
      },
    ],
  },

  // --- SZTUCZNA INTELIGENCJA ---
  {
    id: 'msft',
    ticker: 'MSFT',
    shortName: 'Microsoft',
    name: 'Microsoft Corporation',
    exchange: 'NASDAQ',
    market: 'USA',
    sector: 'Chmura obliczeniowa i oprogramowanie AI',
    shortDescription:
      'Globalny dostawca chmury obliczeniowej Azure, pakietu Microsoft 365 oraz rozwiązań sztucznej inteligencji dla biznesu.',
    phrases: ['sztuczna inteligencja', 'chmura'],
    llmSummary:
      'Microsoft skutecznie przekłada nakłady na centra danych na wzrost przychodów w segmencie Intelligent Cloud. Raportowanie SEC wskazuje na rosnący udział usług AI w dynamice Azure.',
    metrics: {
      price: '$428.50',
      changePercent: '+1.1%',
      isPositiveChange: true,
      revenueYoY: '+16.0%',
      netMargin: '35.6%',
      peRatio: '34.9',
      debtToEquity: '0.23',
      marketCap: '$3.18 T',
    },
    products: [
      {
        name: 'Intelligent Cloud (Azure & Serwery)',
        sharePercent: 43,
        description: 'Infrastruktura chmurowa, platformy danych oraz usługi hostingu modeli AI.',
      },
      {
        name: 'Productivity & Business Processes',
        sharePercent: 32,
        description: 'Pakiet Microsoft 365, Dynamics 365 oraz narzędzia Copilot dla firm.',
      },
      {
        name: 'More Personal Computing',
        sharePercent: 25,
        description: 'System Windows, urządzenia Surface, wyszukiwarka Bing oraz segment Xbox.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'msft-1',
        title: 'Wzrost przychodów Azure o 33% r/r napędzany popytem na infrastrukturę AI',
        source: 'SEC EDGAR · Raport 10-Q',
        date: '14.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Usługi sztucznej inteligencji odpowiadały za istotną część przyrostu zużycia mocy obliczeniowej w chmurze.',
        verificationRef: 'SEC-EDGAR-0000789019-26-0091',
      },
    ],
  },
  {
    id: 'googl',
    ticker: 'GOOGL',
    shortName: 'Alphabet',
    name: 'Alphabet Inc.',
    exchange: 'NASDAQ',
    market: 'USA',
    sector: 'Wyszukiwanie, chmura i badania AI',
    shortDescription:
      'Spółka matka Google, rozwijająca wyszukiwarkę, platformę YouTube, infrastrukturę Google Cloud oraz własne modele AI.',
    phrases: ['sztuczna inteligencja', 'chmura'],
    llmSummary:
      'Alphabet łączy stabilny biznes reklamowy z dynamicznie rosnącym segmentem Google Cloud i własną infrastrukturą akceleratorów TPU, co ogranicza koszty trenowania modeli.',
    metrics: {
      price: '$179.20',
      changePercent: '+0.9%',
      isPositiveChange: true,
      revenueYoY: '+15.1%',
      netMargin: '27.7%',
      peRatio: '23.4',
      debtToEquity: '0.09',
      marketCap: '$2.21 T',
    },
    products: [
      {
        name: 'Google Services (Wyszukiwarka i YouTube)',
        sharePercent: 85,
        description: 'Reklama cyfrowa, usługi subskrypcyjne oraz platforma wideo YouTube.',
      },
      {
        name: 'Google Cloud (Vertex AI & Workspace)',
        sharePercent: 14,
        description: 'Usługi chmurowe dla biznesu, analityka BigQuery oraz narzędzia deweloperskie.',
      },
      {
        name: 'Other Bets (Waymo, Verily)',
        sharePercent: 1,
        description: 'Projekty z zakresu pojazdów autonomicznych i nauk biologicznych.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'googl-1',
        title: 'Marża operacyjna Google Cloud osiągnęła rekordowy poziom w ujęciu kwartalnym',
        source: 'Finnhub API',
        date: '12.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Efekt skali w centrach danych przełożył się na wyraźną poprawę rentowności segmentu korporacyjnego.',
        verificationRef: 'FINNHUB-GOOGL-3341',
      },
    ],
  },
  {
    id: 'dat',
    ticker: 'DAT',
    shortName: 'DataWalk',
    name: 'DataWalk S.A.',
    exchange: 'GPW',
    market: 'PL',
    sector: 'Analityka grafowa i oprogramowanie OSINT',
    shortDescription:
      'Polska spółka technologiczna tworząca platformę analityki grafowej do wykrywania powiązań i nadużyć w dużych zbiorach danych.',
    phrases: ['sztuczna inteligencja', 'chmura'],
    llmSummary:
      'Polska spółka technologiczna rozwijająca platformę do analizy powiązań w dużych zbiorach danych. Analiza komunikatów GPW pokazuje koncentrację na pozyskiwaniu kontraktów rządowych i finansowych w USA i Europie.',
    metrics: {
      price: '61.40 PLN',
      changePercent: '-1.2%',
      isPositiveChange: false,
      revenueYoY: '+8.7%',
      netMargin: '-48.0%',
      peRatio: 'n/d',
      debtToEquity: '0.18',
      marketCap: '318 mln PLN',
    },
    products: [
      {
        name: 'Licencje platformy DataWalk',
        sharePercent: 72,
        description: 'Oprogramowanie do analizy grafowej powiązań i wykrywania nadużyć (AML/OSINT).',
      },
      {
        name: 'Usługi wdrożeniowe i utrzymaniowe',
        sharePercent: 28,
        description: 'Integracja systemów źródłowych oraz wsparcie techniczne dla klientów instytucjonalnych.',
      },
    ],
    overallSentiment: 'Neutralny',
    news: [
      {
        id: 'dat-1',
        title: 'Rozszerzenie licencji u amerykańskiego klienta z sektora finansowego',
        source: 'StockWatch.pl · ESPI',
        date: '08.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Średnia',
        excerpt: 'Kolejny etap wdrożenia obejmuje wykorzystanie modułów wspomaganych przez modele językowe.',
        verificationRef: 'GPW-ESPI-2026-DAT-19',
      },
    ],
  },

  // --- GAMING ---
  {
    id: 'cdr',
    ticker: 'CDR',
    shortName: 'CD PROJEKT',
    name: 'CD PROJEKT S.A.',
    exchange: 'GPW',
    market: 'PL',
    sector: 'Produkcja i wydawanie gier AAA',
    shortDescription:
      'Polski producent i wydawca wysokobudżetowych gier RPG (Wiedźmin, Cyberpunk 2077) oraz właściciel platformy GOG.com.',
    phrases: ['gaming'],
    llmSummary:
      'CD PROJEKT utrzymuje silny bilans bez istotnego zadłużenia odsetkowego, finansując równoległą produkcję kolejnych tytułów RPG ze środków własnych oraz sprzedaży Cyberpunk 2077 i Wiedźmina 3.',
    metrics: {
      price: '174.50 PLN',
      changePercent: '+2.1%',
      isPositiveChange: true,
      revenueYoY: '+14.8%',
      netMargin: '39.4%',
      peRatio: '38.2',
      debtToEquity: '0.02',
      marketCap: '17.4 mld PLN',
    },
    products: [
      {
        name: 'CD PROJEKT RED (gry własne)',
        sharePercent: 83,
        description: 'Sprzedaż cyfrowa i pudełkowa gier z uniwersów Cyberpunk oraz Wiedźmin.',
      },
      {
        name: 'Platforma GOG.com',
        sharePercent: 17,
        description: 'Globalny sklep z grami cyfrowymi bez zabezpieczeń DRM.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'cdr-1',
        title: 'Projekt Polaris wszedł w pełną fazę produkcyjną zgodnie z harmonogramem',
        source: 'StockWatch.pl · ESPI',
        date: '15.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Największy zespół deweloperski w historii studia koncentruje się obecnie na produkcji nowej sagi.',
        verificationRef: 'GPW-ESPI-2026-CDR-52',
      },
    ],
  },
  {
    id: '11b',
    ticker: '11B',
    shortName: '11 bit studios',
    name: '11 bit studios S.A.',
    exchange: 'GPW',
    market: 'PL',
    sector: 'Produkcja gier i wydawnictwo indie',
    shortDescription:
      'Warszawskie studio deweloperskie i wydawca gier strategiczno-narracyjnych (m.in. Frostpunk) oraz niezależnych produkcji zewnętrznych.',
    phrases: ['gaming'],
    llmSummary:
      'Spółka realizuje model łączenia dużych gier własnych z wydawnictwem tytułów zewnętrznych. Wyniki wykazują cykliczność typową dla okresów popremierowych.',
    metrics: {
      price: '286.00 PLN',
      changePercent: '+0.4%',
      isPositiveChange: true,
      revenueYoY: '+42.0%',
      netMargin: '22.5%',
      peRatio: '24.6',
      debtToEquity: '0.05',
      marketCap: '692 mln PLN',
    },
    products: [
      {
        name: 'Gry własne (Frostpunk, The Alters)',
        sharePercent: 71,
        description: 'Strategiczne i narracyjne tytuły tworzone przez wewnętrzne zespoły w Warszawie.',
      },
      {
        name: 'Dział wydawniczy 11 bit publishing',
        sharePercent: 29,
        description: 'Współfinansowanie i globalna dystrybucja gier niezależnych studiów zewnętrznych.',
      },
    ],
    overallSentiment: 'Neutralny',
    news: [
      {
        id: '11b-1',
        title: 'Aktualizacja mapy drogowej popremierowego wsparcia dla kluczowych tytułów',
        source: 'Google News RSS',
        date: '11.11.2026',
        sentiment: 'Neutralny',
        weight: 'Średnia',
        excerpt: 'Zapowiedziano kolejne dodatki oraz wydania konsolowe zaplanowane na nadchodzący rok.',
        verificationRef: 'GNEWS-11B-20261111',
      },
    ],
  },
  {
    id: 'ttwo',
    ticker: 'TTWO',
    shortName: 'Take-Two',
    name: 'Take-Two Interactive',
    exchange: 'NASDAQ',
    market: 'USA',
    sector: 'Wydawca gier AAA i mobilnych',
    shortDescription:
      'Międzynarodowy wydawca gier AAA i mobilnych, zarządzający takimi markami jak Rockstar Games, 2K oraz Zynga.',
    phrases: ['gaming'],
    llmSummary:
      'Take-Two utrzymuje stabilne przychody powtarzalne z serii NBA 2K, GTA Online oraz portfela Zynga, przygotowując się do największego okna premierowego w historii grupy.',
    metrics: {
      price: '$176.30',
      changePercent: '+1.3%',
      isPositiveChange: true,
      revenueYoY: '+4.6%',
      netMargin: '-6.8%',
      peRatio: 'n/d',
      debtToEquity: '0.58',
      marketCap: '$30.9 B',
    },
    products: [
      {
        name: 'Gry mobilne (Zynga)',
        sharePercent: 49,
        description: 'Gry free-to-play z mikropłatnościami na platformy iOS oraz Android.',
      },
      {
        name: 'Konsole i PC (Rockstar, 2K)',
        sharePercent: 51,
        description: 'Flagowe serie wydawnicze na konsole obecnej generacji oraz PC.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'ttwo-1',
        title: 'Potwierdzenie okna wydawniczego dla kluczowych premier fiskalnych',
        source: 'SEC EDGAR · Raport 10-Q',
        date: '10.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Zarząd podtrzymał prognozę skokowego wzrostu rezerwacji netto w kolejnym roku fiskalnym.',
        verificationRef: 'SEC-EDGAR-0000946581-26-0071',
      },
    ],
  },

  // --- ENERGETYKA ODNAWIALNA ---
  {
    id: 'pep',
    ticker: 'PEP',
    shortName: 'Polenergia',
    name: 'Polenergia S.A.',
    exchange: 'GPW',
    market: 'PL',
    sector: 'Odnawialne źródła energii (OZE)',
    shortDescription:
      'Największa prywatna polska grupa energetyczna inwestująca w lądowe i morskie farmy wiatrowe oraz fotowoltaikę.',
    phrases: ['energetyka odnawialna'],
    llmSummary:
      'Polenergia jest największą polską prywatną grupą energetyczną skupioną na OZE. Rozbudowa portfela wiatrowego i fotowoltaicznego wspiera długoterminowy wzrost EBITDA.',
    metrics: {
      price: '76.80 PLN',
      changePercent: '+1.5%',
      isPositiveChange: true,
      revenueYoY: '+9.3%',
      netMargin: '8.4%',
      peRatio: '16.5',
      debtToEquity: '0.67',
      marketCap: '5.9 mld PLN',
    },
    products: [
      {
        name: 'Lądowa energetyka wiatrowa i PV',
        sharePercent: 58,
        description: 'Wytwarzanie energii elektrycznej z farm wiatrowych oraz instalacji fotowoltaicznych.',
      },
      {
        name: 'Obrót i sprzedaż energii zielonej',
        sharePercent: 31,
        description: 'Kontrakty cPPA dla odbiorców przemysłowych i handel energią.',
      },
      {
        name: 'Rozwój morskiej energetyki (Offshore)',
        sharePercent: 11,
        description: 'Projekty Bałtyk II i III realizowane we współpracy z partnerem branżowym.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'pep-1',
        title: 'Zabezpieczenie finansowania dłużnego dla kolejnych etapów farm na Bałtyku',
        source: 'StockWatch.pl · ESPI',
        date: '14.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Konsorcjum instytucji finansowych zatwierdziło kluczowe warunki finansowania projektowego.',
        verificationRef: 'GPW-ESPI-2026-PEP-64',
      },
    ],
  },
  {
    id: 'pkn',
    ticker: 'PKN',
    shortName: 'ORLEN',
    name: 'ORLEN S.A.',
    exchange: 'GPW',
    market: 'PL',
    sector: 'Multienergetyka i transformacja OZE',
    shortDescription:
      'Koncern multienergetyczny łączący działalność rafineryjną i detaliczną z inwestycjami w OZE i morską energetykę wiatrową.',
    phrases: ['energetyka odnawialna'],
    llmSummary:
      'Grupa ORLEN przeznacza znaczącą część nakładów inwestycyjnych na energetykę odnawialną, dystrybucję oraz projekt Baltic Power, równoważąc cykliczność marż rafineryjnych.',
    metrics: {
      price: '58.90 PLN',
      changePercent: '+0.6%',
      isPositiveChange: true,
      revenueYoY: '-3.1%',
      netMargin: '5.1%',
      peRatio: '7.4',
      debtToEquity: '0.28',
      marketCap: '68.4 mld PLN',
    },
    products: [
      {
        name: 'Rafineria i Petrochemia',
        sharePercent: 47,
        description: 'Przerób ropy naftowej, paliwa oraz surowce chemiczne.',
      },
      {
        name: 'Energetyka (w tym OZE i dystrybucja)',
        sharePercent: 33,
        description: 'Produkcja energii elektrycznej, ciepła oraz budowa morskich farm wiatrowych.',
      },
      {
        name: 'Detal i Wydobycie',
        sharePercent: 20,
        description: 'Sieć stacji paliw, ładowarki EV oraz wydobycie gazu ziemnego.',
      },
    ],
    overallSentiment: 'Neutralny',
    news: [
      {
        id: 'pkn-1',
        title: 'Postęp prac instalacyjnych fundamentów dla farmy wiatrowej Baltic Power',
        source: 'Przeglądarka RDF MS / PAP',
        date: '12.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Średnia',
        excerpt: 'Harmonogram prac na morzu pozwala utrzymać planowany termin pierwszego przesyłu energii.',
        verificationRef: 'GPW-ESPI-2026-PKN-88',
      },
    ],
  },
  {
    id: 'nee',
    ticker: 'NEE',
    shortName: 'NextEra Energy',
    name: 'NextEra Energy Inc.',
    exchange: 'NYSE',
    market: 'USA',
    sector: 'Energetyka regulowana i OZE',
    shortDescription:
      'Największy w USA wytwórca energii odnawialnej z wiatru i słońca oraz operator regulowanej sieci elektroenergetycznej.',
    phrases: ['energetyka odnawialna'],
    llmSummary:
      'NextEra Energy jest największym w USA wytwórcą energii ze słońca i wiatru. Rosnące zapotrzebowanie na energię ze strony centrów danych AI wspiera portfel nowych projektów.',
    metrics: {
      price: '$79.10',
      changePercent: '+0.7%',
      isPositiveChange: true,
      revenueYoY: '+6.4%',
      netMargin: '25.8%',
      peRatio: '22.9',
      debtToEquity: '1.35',
      marketCap: '$162 B',
    },
    products: [
      {
        name: 'Florida Power & Light (regulowana)',
        sharePercent: 66,
        description: 'Dystrybucja i przesył energii dla odbiorców indywidualnych i biznesowych.',
      },
      {
        name: 'NextEra Energy Resources (OZE)',
        sharePercent: 34,
        description: 'Wielkoskalowe farmy wiatrowe, solarne oraz magazyny energii BESS.',
      },
    ],
    overallSentiment: 'Pozytywny',
    news: [
      {
        id: 'nee-1',
        title: 'Nowe umowy PPA na dostawy bezemisynej energii dla centrów danych',
        source: 'SEC EDGAR · Raport 10-Q',
        date: '13.11.2026',
        sentiment: 'Pozytywny',
        weight: 'Wysoka',
        excerpt: 'Portfel zakontraktowanych projektów OZE i magazynów energii wzrósł o 3 GW w ostatnim kwartale.',
        verificationRef: 'SEC-EDGAR-0000753308-26-0054',
      },
    ],
  },
];

export function searchCompaniesByPhrase(
  phrase: string,
  marketFilter: 'ALL' | MarketRegion
): CompanyAnalysis[] {
  const normalized = phrase.trim().toLowerCase();

  let matched = COMPANIES_DATA;
  if (normalized.length > 0) {
    matched = COMPANIES_DATA.filter((company) => {
      const phraseHit = company.phrases.some(
        (p) => p.toLowerCase().includes(normalized) || normalized.includes(p.toLowerCase())
      );
      const textHit =
        company.name.toLowerCase().includes(normalized) ||
        company.shortName.toLowerCase().includes(normalized) ||
        company.ticker.toLowerCase().includes(normalized) ||
        company.sector.toLowerCase().includes(normalized) ||
        company.products.some((prod) => prod.name.toLowerCase().includes(normalized));
      return phraseHit || textHit;
    });
  }

  if (marketFilter !== 'ALL') {
    matched = matched.filter((c) => c.market === marketFilter);
  }

  return matched;
}
