import pdfMakeModule from 'pdfmake/build/pdfmake';
import robotoFontContainerModule from 'pdfmake/build/fonts/Roboto';
import type {
  Content,
  TableCell,
  TDocumentDefinitions,
  TFontContainer,
} from 'pdfmake/interfaces';
import {
  CompanyAnalysis,
  MarketNewsItem,
  MarketRegion,
  PRESET_PHRASES,
  SentimentType,
} from '../data/scenario1Data';

interface ExportSegmentReportParams {
  phrase: string;
  marketFilter: 'ALL' | MarketRegion;
  companies: CompanyAnalysis[];
}

type PdfMakeInstance = typeof pdfMakeModule;

let fontsRegistered = false;

function getPdfMake(): PdfMakeInstance {
  const instance =
    (pdfMakeModule as unknown as { default?: PdfMakeInstance }).default ??
    pdfMakeModule;

  if (!fontsRegistered) {
    const fontContainer =
      (
        robotoFontContainerModule as unknown as {
          default?: TFontContainer;
        }
      ).default ?? (robotoFontContainerModule as TFontContainer);

    if (typeof instance.addFontContainer === 'function' && fontContainer) {
      instance.addFontContainer(fontContainer);
    } else if (
      typeof instance.addVirtualFileSystem === 'function' &&
      fontContainer?.vfs
    ) {
      instance.addVirtualFileSystem(fontContainer.vfs);
      if (typeof instance.addFonts === 'function' && fontContainer.fonts) {
        instance.addFonts(fontContainer.fonts);
      }
    }
    fontsRegistered = true;
  }

  return instance;
}

function formatMarketFilterLabel(filter: 'ALL' | MarketRegion): string {
  if (filter === 'USA') return 'Stany Zjednoczone (USA)';
  if (filter === 'PL') return 'Polska (GPW)';
  return 'Wszystkie rynki (USA i Polska)';
}

function getSentimentColor(sentiment: SentimentType): string {
  if (sentiment === 'Pozytywny') return '#047857';
  if (sentiment === 'Negatywny') return '#DC2626';
  return '#B45309';
}

function getSentimentBg(sentiment: SentimentType): string {
  if (sentiment === 'Pozytywny') return '#ECFDF5';
  if (sentiment === 'Negatywny') return '#FEF2F2';
  return '#FFFBEB';
}

function getSentimentBorder(sentiment: SentimentType): string {
  if (sentiment === 'Pozytywny') return '#34D399';
  if (sentiment === 'Negatywny') return '#F87171';
  return '#FBBF24';
}

function parseNumericPercent(value: string): number | null {
  const normalized = value.replace('%', '').replace(',', '.').trim();
  const num = Number.parseFloat(normalized);
  return Number.isFinite(num) ? num : null;
}

function formatSignedPercent(value: number): string {
  const rounded = value.toFixed(1).replace('.', ',');
  return `${value > 0 ? '+' : ''}${rounded}%`;
}

function createSlug(text: string): string {
  const ascii = text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ł/g, 'l')
    .replace(/Ł/g, 'L')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return ascii || 'wszystkie-spolki';
}

function buildSegmentOverviewContent(
  phraseLabel: string,
  marketLabel: string,
  companies: CompanyAnalysis[]
): Content[] {
  const usaCount = companies.filter((c) => c.market === 'USA').length;
  const plCount = companies.filter((c) => c.market === 'PL').length;

  const posCount = companies.filter(
    (c) => c.overallSentiment === 'Pozytywny'
  ).length;
  const neuCount = companies.filter(
    (c) => c.overallSentiment === 'Neutralny'
  ).length;
  const negCount = companies.filter(
    (c) => c.overallSentiment === 'Negatywny'
  ).length;

  const allNews: MarketNewsItem[] = companies.flatMap((c) => c.news);
  const newsPos = allNews.filter((n) => n.sentiment === 'Pozytywny').length;
  const newsNeu = allNews.filter((n) => n.sentiment === 'Neutralny').length;
  const newsNeg = allNews.filter((n) => n.sentiment === 'Negatywny').length;

  const dominantSentiment =
    posCount >= neuCount && posCount >= negCount
      ? 'Pozytywny'
      : neuCount >= negCount
      ? 'Neutralny'
      : 'Negatywny';

  const revValues = companies
    .map((c) => ({
      company: c,
      val: parseNumericPercent(c.metrics.revenueYoY),
    }))
    .filter((x): x is { company: CompanyAnalysis; val: number } => x.val !== null);

  const marginValues = companies
    .map((c) => ({
      company: c,
      val: parseNumericPercent(c.metrics.netMargin),
    }))
    .filter((x): x is { company: CompanyAnalysis; val: number } => x.val !== null);

  const avgRev =
    revValues.length > 0
      ? revValues.reduce((acc, cur) => acc + cur.val, 0) / revValues.length
      : null;
  const avgMargin =
    marginValues.length > 0
      ? marginValues.reduce((acc, cur) => acc + cur.val, 0) /
        marginValues.length
      : null;

  const topGrowth =
    revValues.length > 0
      ? [...revValues].sort((a, b) => b.val - a.val)[0]
      : null;
  const topMargin =
    marginValues.length > 0
      ? [...marginValues].sort((a, b) => b.val - a.val)[0]
      : null;

  const positivePriceCount = companies.filter(
    (c) => c.metrics.isPositiveChange
  ).length;
  const exchanges = Array.from(new Set(companies.map((c) => c.exchange)));
  const sectors = Array.from(new Set(companies.map((c) => c.sector)));

  const kpiCards: Content = {
    table: {
      widths: ['*', '*', '*', '*'],
      body: [
        [
          {
            stack: [
              { text: 'SPÓŁKI W SEGMENCIE', style: 'kpiLabel' },
              { text: `${companies.length}`, style: 'kpiValue' },
              {
                text: `USA: ${usaCount} · Polska (GPW): ${plCount}`,
                style: 'kpiSub',
              },
            ],
            fillColor: '#F1F5F9',
            margin: [8, 7, 8, 7],
          },
          {
            stack: [
              { text: 'SENTYMENT SEGMENTU', style: 'kpiLabel' },
              {
                text: dominantSentiment,
                style: 'kpiValue',
                color: getSentimentColor(dominantSentiment),
              },
              {
                text: `Poz: ${posCount} · Neu: ${neuCount} · Neg: ${negCount}`,
                style: 'kpiSub',
              },
            ],
            fillColor: '#F1F5F9',
            margin: [8, 7, 8, 7],
          },
          {
            stack: [
              { text: 'ŚR. DYNAMIKA / MARŻA', style: 'kpiLabel' },
              {
                text: `${avgRev !== null ? formatSignedPercent(avgRev) : '—'} / ${
                  avgMargin !== null ? `${avgMargin.toFixed(1).replace('.', ',')}%` : '—'
                }`,
                style: 'kpiValue',
              },
              {
                text: `Wzrost kursu: ${positivePriceCount}/${companies.length} spółek`,
                style: 'kpiSub',
              },
            ],
            fillColor: '#F1F5F9',
            margin: [8, 7, 8, 7],
          },
          {
            stack: [
              { text: 'WIADOMOŚCI ŹRÓDŁOWE', style: 'kpiLabel' },
              { text: `${allNews.length}`, style: 'kpiValue' },
              {
                text: `Poz: ${newsPos} · Neu: ${newsNeu} · Neg: ${newsNeg}`,
                style: 'kpiSub',
              },
            ],
            fillColor: '#F1F5F9',
            margin: [8, 7, 8, 7],
          },
        ],
      ],
    },
    layout: {
      hLineWidth: () => 0.75,
      vLineWidth: () => 0.75,
      hLineColor: () => '#CBD5E1',
      vLineColor: () => '#CBD5E1',
    },
    margin: [0, 0, 0, 10],
  };

  const narrativeParts: string[] = [
    `Segment powiązany z frazą „${phraseLabel}” (filtr: ${marketLabel}) obejmuje ${companies.length} ${
      companies.length === 1 ? 'spółkę' : companies.length < 5 ? 'spółki' : 'spółek'
    } notowanych na ${
      exchanges.length > 1 ? 'giełdach' : 'giełdzie'
    } ${exchanges.join(', ')}.`,
    `Reprezentowane sektory: ${sectors.join('; ')}.`,
  ];

  if (topGrowth) {
    narrativeParts.push(
      `Najwyższą dynamikę przychodów r/r w segmencie notuje ${topGrowth.company.name} (${topGrowth.company.ticker}: ${topGrowth.company.metrics.revenueYoY}).`
    );
  }
  if (topMargin) {
    narrativeParts.push(
      `Najwyższą rentownością netto wyróżnia się ${topMargin.company.name} (${topMargin.company.ticker}: ${topMargin.company.metrics.netMargin}).`
    );
  }
  narrativeParts.push(
    `Analiza ${allNews.length} komunikatów rynkowych wskazuje przewagę wydźwięku ${
      newsPos >= newsNeu && newsPos >= newsNeg
        ? 'pozytywnego'
        : newsNeu >= newsNeg
        ? 'neutralnego'
        : 'negatywnego'
    } (${newsPos} pozytywnych, ${newsNeu} neutralnych, ${newsNeg} negatywnych).`
  );

  const productHighlights = companies.map((company) => {
    const prodList = company.products
      .map((p) => `${p.name} (${p.sharePercent}%)`)
      .join(', ');
    return {
      text: [
        { text: `${company.shortName} (${company.ticker}): `, bold: true },
        { text: prodList },
      ],
      fontSize: 8.5,
      color: '#334155',
      margin: [0, 1.5, 0, 1.5] as [number, number, number, number],
    };
  });

  return [
    { text: '1. Podsumowanie całego segmentu rynku', style: 'sectionHeading' },
    kpiCards,
    {
      text: narrativeParts.join(' '),
      style: 'bodyText',
      margin: [0, 0, 0, 8],
    },
    {
      text: 'Kluczowe linie produktowe w segmencie:',
      fontSize: 9,
      bold: true,
      color: '#0F172A',
      margin: [0, 0, 0, 3],
    },
    {
      ul: productHighlights,
      margin: [0, 0, 0, 12],
    },
  ];
}

function buildComparisonTableContent(companies: CompanyAnalysis[]): Content[] {
  const headerRow: TableCell[] = [
    { text: 'Spółka i sektor', style: 'tableHeader' },
    { text: 'Giełda / Rynek', style: 'tableHeader' },
    { text: 'Kurs', style: 'tableHeader', alignment: 'right' },
    { text: 'Przych. r/r', style: 'tableHeader', alignment: 'right' },
    { text: 'Marża', style: 'tableHeader', alignment: 'right' },
    { text: 'P/E', style: 'tableHeader', alignment: 'right' },
    { text: 'Dług/Kap.', style: 'tableHeader', alignment: 'right' },
    { text: 'Kapitalizacja', style: 'tableHeader', alignment: 'right' },
    { text: 'Główny produkt', style: 'tableHeader' },
    { text: 'Sentyment', style: 'tableHeader' },
  ];

  const rows: TableCell[][] = companies.map((company, idx) => {
    const bg = idx % 2 === 1 ? '#F8FAFC' : '#FFFFFF';
    const leadProduct = company.products[0];
    return [
      {
        stack: [
          { text: company.name, bold: true, fontSize: 7.5, color: '#0F172A' },
          { text: company.sector, fontSize: 6.8, color: '#64748B' },
        ],
        fillColor: bg,
      },
      {
        stack: [
          { text: company.ticker, bold: true, fontSize: 7.5, color: '#3730A3' },
          {
            text: `${company.exchange} (${company.market})`,
            fontSize: 6.8,
            color: '#475569',
          },
        ],
        fillColor: bg,
      },
      {
        stack: [
          {
            text: company.metrics.price,
            bold: true,
            fontSize: 7.5,
            alignment: 'right',
            color: '#0F172A',
          },
          {
            text: company.metrics.changePercent,
            fontSize: 6.8,
            alignment: 'right',
            bold: true,
            color: company.metrics.isPositiveChange ? '#047857' : '#DC2626',
          },
        ],
        fillColor: bg,
      },
      {
        text: company.metrics.revenueYoY,
        fontSize: 7.5,
        alignment: 'right',
        color: '#0F172A',
        fillColor: bg,
      },
      {
        text: company.metrics.netMargin,
        fontSize: 7.5,
        alignment: 'right',
        color: '#0F172A',
        fillColor: bg,
      },
      {
        text: company.metrics.peRatio,
        fontSize: 7.5,
        alignment: 'right',
        color: '#0F172A',
        fillColor: bg,
      },
      {
        text: company.metrics.debtToEquity,
        fontSize: 7.5,
        alignment: 'right',
        color: '#0F172A',
        fillColor: bg,
      },
      {
        text: company.metrics.marketCap,
        fontSize: 7.5,
        alignment: 'right',
        color: '#0F172A',
        fillColor: bg,
      },
      {
        text: leadProduct
          ? `${leadProduct.name} (${leadProduct.sharePercent}%)`
          : '—',
        fontSize: 7,
        color: '#334155',
        fillColor: bg,
      },
      {
        text: company.overallSentiment,
        fontSize: 7.5,
        bold: true,
        color: getSentimentColor(company.overallSentiment),
        fillColor: bg,
      },
    ];
  });

  return [
    { text: '2. Zestawienie porównawcze spółek', style: 'sectionHeading' },
    {
      table: {
        headerRows: 1,
        dontBreakRows: true,
        widths: ['*', 48, 42, 38, 34, 26, 34, 42, 70, 44],
        body: [headerRow, ...rows],
      },
      layout: {
        hLineWidth: (i) => (i === 0 || i === 1 ? 1 : 0.5),
        vLineWidth: () => 0,
        hLineColor: (i) => (i <= 1 ? '#4338CA' : '#E2E8F0'),
        paddingLeft: () => 3,
        paddingRight: () => 3,
        paddingTop: () => 4,
        paddingBottom: () => 4,
      },
      margin: [0, 0, 0, 14],
    },
  ];
}

function buildGraphOverviewContent(
  phraseLabel: string,
  companies: CompanyAnalysis[]
): Content[] {
  const headerRow: TableCell[] = [
    { text: 'Węzeł spółki', style: 'tableHeader' },
    { text: 'Gałąź: Finanse', style: 'tableHeader' },
    { text: 'Gałąź: Produkty', style: 'tableHeader' },
    { text: 'Gałąź: Wiadomości', style: 'tableHeader' },
  ];

  const rows: TableCell[][] = companies.map((company, idx) => {
    const bg = idx % 2 === 1 ? '#F8FAFC' : '#FFFFFF';
    return [
      {
        text: `${company.shortName} (${company.ticker})`,
        bold: true,
        fontSize: 8,
        color: '#1E1B4B',
        fillColor: bg,
      },
      {
        text: `Kurs ${company.metrics.price} (${company.metrics.changePercent}) · Przych. ${company.metrics.revenueYoY} · Marża ${company.metrics.netMargin} · P/E ${company.metrics.peRatio}`,
        fontSize: 7.5,
        color: '#334155',
        fillColor: bg,
      },
      {
        text: `${company.products.length} segmenty (główny: ${
          company.products[0]?.name ?? '—'
        })`,
        fontSize: 7.5,
        color: '#334155',
        fillColor: bg,
      },
      {
        text: `${company.news.length} komunikat(y) · Wydźwięk: ${company.overallSentiment}`,
        fontSize: 7.5,
        bold: true,
        color: getSentimentColor(company.overallSentiment),
        fillColor: bg,
      },
    ];
  });

  return [
    {
      text: '3. Struktura grafu powiązań (Scenariusz 1)',
      style: 'sectionHeading',
    },
    {
      text: `Centralny węzeł „${phraseLabel}” łączy się bezpośrednio z ${companies.length} węzłami spółek, a każda spółka rozwija 3 gałęzie analityczne: Finanse, Produkty oraz Wiadomości. Zgodnie z założeniami Scenariusza 1 pominięto krawędzie kapitałowo-transakcyjne między spółkami.`,
      style: 'bodyText',
      margin: [0, 0, 0, 6],
    },
    {
      table: {
        headerRows: 1,
        dontBreakRows: true,
        widths: [105, '*', 135, 110],
        body: [headerRow, ...rows],
      },
      layout: {
        hLineWidth: (i) => (i === 0 || i === 1 ? 1 : 0.5),
        vLineWidth: () => 0,
        hLineColor: (i) => (i <= 1 ? '#4338CA' : '#E2E8F0'),
        paddingLeft: () => 5,
        paddingRight: () => 5,
        paddingTop: () => 4,
        paddingBottom: () => 4,
      },
      margin: [0, 0, 0, 14],
    },
  ];
}

function buildCompanyDetailCard(
  company: CompanyAnalysis,
  index: number
): Content {
  const headerBanner: Content = {
    table: {
      widths: ['*', 'auto'],
      body: [
        [
          {
            stack: [
              {
                text: `${company.exchange}: ${company.ticker} · ${
                  company.market === 'USA' ? 'Stany Zjednoczone' : 'Polska (GPW)'
                } · Kapit.: ${company.metrics.marketCap}`,
                fontSize: 7.5,
                color: '#C7D2FE',
                bold: true,
              },
              {
                text: `${index + 1}. ${company.name}`,
                fontSize: 12,
                bold: true,
                color: '#FFFFFF',
                margin: [0, 2, 0, 1],
              },
              {
                text: company.sector,
                fontSize: 8.5,
                color: '#A5B4FC',
              },
            ],
            fillColor: '#111735',
            margin: [10, 8, 8, 8],
          },
          {
            stack: [
              {
                text: company.metrics.price,
                fontSize: 12,
                bold: true,
                color: '#FFFFFF',
                alignment: 'right',
              },
              {
                text: company.metrics.changePercent,
                fontSize: 8.5,
                bold: true,
                color: company.metrics.isPositiveChange ? '#6EE7B7' : '#FDA4AF',
                alignment: 'right',
                margin: [0, 1, 0, 3],
              },
              {
                text: `Sentyment: ${company.overallSentiment}`,
                fontSize: 8,
                bold: true,
                color:
                  company.overallSentiment === 'Pozytywny'
                    ? '#6EE7B7'
                    : company.overallSentiment === 'Negatywny'
                    ? '#FCA5A5'
                    : '#FDE68A',
                alignment: 'right',
              },
            ],
            fillColor: '#111735',
            margin: [8, 8, 10, 8],
          },
        ],
      ],
    },
    layout: 'noBorders',
    margin: [0, 0, 0, 6],
  };

  const metricsGrid: Content = {
    table: {
      widths: ['*', '*', '*', '*', '*'],
      body: [
        [
          {
            stack: [
              { text: 'Przychody r/r', style: 'metricLabel' },
              { text: company.metrics.revenueYoY, style: 'metricVal' },
            ],
            fillColor: '#F8FAFC',
          },
          {
            stack: [
              { text: 'Marża netto', style: 'metricLabel' },
              { text: company.metrics.netMargin, style: 'metricVal' },
            ],
            fillColor: '#F8FAFC',
          },
          {
            stack: [
              { text: 'Wskaźnik P/E', style: 'metricLabel' },
              { text: company.metrics.peRatio, style: 'metricVal' },
            ],
            fillColor: '#F8FAFC',
          },
          {
            stack: [
              { text: 'Dług / Kapitał', style: 'metricLabel' },
              { text: company.metrics.debtToEquity, style: 'metricVal' },
            ],
            fillColor: '#F8FAFC',
          },
          {
            stack: [
              { text: 'Kapitalizacja', style: 'metricLabel' },
              { text: company.metrics.marketCap, style: 'metricVal' },
            ],
            fillColor: '#F8FAFC',
          },
        ],
      ],
    },
    layout: {
      hLineWidth: () => 0.5,
      vLineWidth: () => 0.5,
      hLineColor: () => '#CBD5E1',
      vLineColor: () => '#CBD5E1',
      paddingTop: () => 5,
      paddingBottom: () => 5,
      paddingLeft: () => 6,
      paddingRight: () => 6,
    },
    margin: [0, 0, 0, 8],
  };

  const productsTable: Content = {
    table: {
      headerRows: 1,
      dontBreakRows: true,
      widths: [145, 48, '*'],
      body: [
        [
          { text: 'Produkt / segment', style: 'subTableHeader' },
          { text: 'Udział', style: 'subTableHeader', alignment: 'right' },
          { text: 'Opis produktu', style: 'subTableHeader' },
        ],
        ...company.products.map((product) => [
          {
            text: product.name,
            fontSize: 8,
            bold: true,
            color: '#1E293B',
          },
          {
            text: `${product.sharePercent}%`,
            fontSize: 8,
            bold: true,
            color: '#4338CA',
            alignment: 'right' as const,
          },
          {
            text: product.description,
            fontSize: 8,
            color: '#334155',
          },
        ]),
      ],
    },
    layout: {
      hLineWidth: (i) => (i === 0 || i === 1 ? 0.8 : 0.5),
      vLineWidth: () => 0,
      hLineColor: (i) => (i <= 1 ? '#94A3B8' : '#E2E8F0'),
      paddingTop: () => 4,
      paddingBottom: () => 4,
      paddingLeft: () => 4,
      paddingRight: () => 4,
    },
    margin: [0, 0, 0, 8],
  };

  const newsBlocks: Content[] = company.news.map((item) => ({
    table: {
      widths: ['*'],
      body: [
        [
          {
            stack: [
              {
                columns: [
                  {
                    text: `${item.source} · ${item.date} · Waga: ${item.weight}`,
                    fontSize: 7.5,
                    color: '#475569',
                    width: '*',
                  },
                  {
                    text: item.sentiment,
                    fontSize: 8,
                    bold: true,
                    color: getSentimentColor(item.sentiment),
                    alignment: 'right',
                    width: 'auto',
                  },
                ],
              },
              {
                text: item.title,
                fontSize: 8.5,
                bold: true,
                color: '#0F172A',
                margin: [0, 2, 0, 2],
              },
              {
                text: item.excerpt,
                fontSize: 8,
                color: '#334155',
                margin: [0, 0, 0, 3],
              },
              {
                text: `ID weryfikacji źródła: ${item.verificationRef}`,
                fontSize: 7.2,
                color: '#64748B',
                italics: true,
              },
            ],
            fillColor: getSentimentBg(item.sentiment),
            border: [true, true, true, true],
            borderColor: [
              getSentimentBorder(item.sentiment),
              getSentimentBorder(item.sentiment),
              getSentimentBorder(item.sentiment),
              getSentimentBorder(item.sentiment),
            ],
            margin: [7, 5, 7, 5],
          },
        ],
      ],
    },
    layout: {
      hLineWidth: () => 0.8,
      vLineWidth: (col) => (col === 0 ? 3 : 0.8),
    },
    margin: [0, 0, 0, 5],
  }));

  return {
    stack: [
      headerBanner,
      {
        text: company.shortDescription,
        fontSize: 8.8,
        color: '#1E293B',
        margin: [0, 0, 0, 6],
      },
      metricsGrid,
      {
        text: 'Synteza analityczna (LLM):',
        fontSize: 8.5,
        bold: true,
        color: '#312E81',
        margin: [0, 0, 0, 2],
      },
      {
        text: company.llmSummary,
        fontSize: 8.2,
        color: '#334155',
        margin: [0, 0, 0, 7],
      },
      {
        text: 'Produkty i segmenty działalności:',
        fontSize: 8.5,
        bold: true,
        color: '#0F172A',
        margin: [0, 0, 0, 3],
      },
      productsTable,
      {
        text: 'Wiadomości rynkowe i weryfikacja sentymentu:',
        fontSize: 8.5,
        bold: true,
        color: '#0F172A',
        margin: [0, 0, 0, 3],
      },
      ...newsBlocks,
    ],
    margin: [0, 0, 0, 14],
    unbreakable: false,
  };
}

function buildSourcesSection(): Content[] {
  return [
    {
      text: '5. Założenia projektu i źródła danych (Scenariusz 1)',
      style: 'sectionHeading',
      margin: [0, 6, 0, 6],
    },
    {
      stack: [
        {
          text: 'Zakres Scenariusza 1: Fraza → Lista spółek → Analiza',
          fontSize: 9,
          bold: true,
          color: '#0F172A',
          margin: [0, 0, 0, 2],
        },
        {
          text: 'Raport prezentuje podmioty giełdowe (rynki USA i GPW) powiązane z wyszukaną frazą tematyczną. Graf Cytoscape.js oraz niniejsze zestawienie pomijają krawędzie kapitałowo-transakcyjne między spółkami, koncentrując się na relacji frazy ze spółkami i ich modułami analizy (finanse, produkty, wiadomości).',
          style: 'bodyText',
          margin: [0, 0, 0, 6],
        },
        {
          text: 'Docelowe interfejsy API i serwisy źródłowe:',
          fontSize: 9,
          bold: true,
          color: '#0F172A',
          margin: [0, 0, 0, 2],
        },
        {
          ul: [
            'Raporty finansowe USA: SEC EDGAR (formularze 10-K, 10-Q, 8-K)',
            'Notowania giełdowe i wskaźniki: Yahoo Finance',
            'Wiadomości rynkowe i sentyment: Finnhub API oraz Google News RSS',
            'Rynek polski (GPW): StockWatch.pl, BizRaport, Przeglądarka RDF MS',
          ],
          fontSize: 8.3,
          color: '#334155',
          margin: [0, 0, 0, 6],
        },
        {
          text: 'Ograniczanie halucynacji modeli LLM:',
          fontSize: 9,
          bold: true,
          color: '#0F172A',
          margin: [0, 0, 0, 2],
        },
        {
          text: 'Każda synteza finansowa, udział produktów oraz klasyfikacja wydźwięku wiadomości jest powiązana z identyfikatorem dokumentu źródłowego (verificationRef), co umożliwia bezpośrednią weryfikację odpowiedzi.',
          style: 'bodyText',
        },
      ],
      margin: [0, 0, 0, 8],
    },
  ];
}

export async function exportSegmentPdfReport({
  phrase,
  marketFilter,
  companies,
}: ExportSegmentReportParams): Promise<void> {
  if (companies.length === 0) return;

  const pdfMake = getPdfMake();
  const phraseLabel = phrase.trim() || 'Wszystkie spółki';
  const marketLabel = formatMarketFilterLabel(marketFilter);
  const presetMatch = PRESET_PHRASES.find(
    (p) => p.label.toLowerCase() === phraseLabel.toLowerCase()
  );
  const segmentDescription =
    presetMatch?.description ??
    `Zestawienie spółek giełdowych dopasowanych do zapytania „${phraseLabel}”, obejmujące wskaźniki finansowe, strukturę produktów, analizę syntetyczną oraz sentyment wiadomości rynkowych.`;

  const now = new Date();
  const formattedDate = now.toLocaleString('pl-PL', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });

  const companyDetails: Content[] = [
    {
      text: `4. Szczegółowa analiza spółek (${companies.length})`,
      style: 'sectionHeading',
      pageBreak: 'before',
    },
    ...companies.map((company, idx) => buildCompanyDetailCard(company, idx)),
  ];

  const docDefinition: TDocumentDefinitions = {
    pageSize: 'A4',
    pageOrientation: 'portrait',
    pageMargins: [36, 48, 36, 42],
    info: {
      title: `PASGLLM — Raport segmentu: ${phraseLabel}`,
      author: 'PASGLLM',
      subject: `Analiza segmentu rynku dla frazy: ${phraseLabel}`,
      keywords: `PASGLLM, giełda, analiza spółek, ${phraseLabel}, ${marketLabel}`,
    },
    defaultStyle: {
      font: 'Roboto',
      fontSize: 9,
      color: '#1E293B',
      lineHeight: 1.32,
    },
    styles: {
      sectionHeading: {
        fontSize: 12,
        bold: true,
        color: '#1E1B4B',
        margin: [0, 4, 0, 7],
      },
      bodyText: {
        fontSize: 8.6,
        color: '#334155',
        lineHeight: 1.38,
      },
      kpiLabel: {
        fontSize: 7,
        bold: true,
        color: '#475569',
        margin: [0, 0, 0, 2],
      },
      kpiValue: {
        fontSize: 12.5,
        bold: true,
        color: '#0F172A',
        margin: [0, 0, 0, 2],
      },
      kpiSub: {
        fontSize: 7.2,
        color: '#64748B',
      },
      tableHeader: {
        fontSize: 7.2,
        bold: true,
        color: '#312E81',
        fillColor: '#EEF2FF',
      },
      subTableHeader: {
        fontSize: 7.5,
        bold: true,
        color: '#334155',
        fillColor: '#F1F5F9',
      },
      metricLabel: {
        fontSize: 7,
        color: '#64748B',
        alignment: 'center',
      },
      metricVal: {
        fontSize: 9,
        bold: true,
        color: '#0F172A',
        alignment: 'center',
        margin: [0, 1, 0, 0],
      },
    },
    header: (currentPage) => {
      if (currentPage === 1) return null;
      return {
        margin: [36, 18, 36, 0],
        stack: [
          {
            columns: [
              {
                text: `PASGLLM · Raport segmentu: ${phraseLabel}`,
                fontSize: 7.5,
                bold: true,
                color: '#4338CA',
                width: '*',
              },
              {
                text: marketLabel,
                fontSize: 7.5,
                color: '#64748B',
                alignment: 'right',
                width: 'auto',
              },
            ],
          },
          {
            canvas: [
              {
                type: 'line',
                x1: 0,
                y1: 4,
                x2: 523,
                y2: 4,
                lineWidth: 0.5,
                lineColor: '#CBD5E1',
              },
            ],
          },
        ],
      };
    },
    footer: (currentPage, pageCount) => ({
      margin: [36, 10, 36, 0],
      stack: [
        {
          canvas: [
            {
              type: 'line',
              x1: 0,
              y1: 0,
              x2: 523,
              y2: 0,
              lineWidth: 0.5,
              lineColor: '#CBD5E1',
            },
          ],
          margin: [0, 0, 0, 5],
        },
        {
          columns: [
            {
              text: `PASGLLM · Scenariusz 1 · Wygenerowano: ${formattedDate}`,
              fontSize: 7.2,
              color: '#64748B',
              width: '*',
            },
            {
              text: `Strona ${currentPage} z ${pageCount}`,
              fontSize: 7.2,
              bold: true,
              color: '#475569',
              alignment: 'right',
              width: 'auto',
            },
          ],
        },
      ],
    }),
    content: [
      {
        table: {
          widths: ['*'],
          body: [
            [
              {
                stack: [
                  {
                    text: 'PASGLLM · RAPORT SEGMENTU RYNKU (SCENARIUSZ 1)',
                    fontSize: 8,
                    bold: true,
                    color: '#A5B4FC',
                    margin: [0, 0, 0, 4],
                  },
                  {
                    text: `Podsumowanie segmentu: ${phraseLabel}`,
                    fontSize: 17,
                    bold: true,
                    color: '#FFFFFF',
                    margin: [0, 0, 0, 4],
                  },
                  {
                    text: segmentDescription,
                    fontSize: 8.8,
                    color: '#CBD5E1',
                    margin: [0, 0, 0, 10],
                  },
                  {
                    columns: [
                      {
                        stack: [
                          {
                            text: 'WYSZUKANA FRAZA',
                            fontSize: 6.8,
                            color: '#94A3B8',
                          },
                          {
                            text: phraseLabel,
                            fontSize: 8.8,
                            bold: true,
                            color: '#FFFFFF',
                          },
                        ],
                        width: '*',
                      },
                      {
                        stack: [
                          {
                            text: 'ZAKRES RYNKU',
                            fontSize: 6.8,
                            color: '#94A3B8',
                          },
                          {
                            text: marketLabel,
                            fontSize: 8.8,
                            bold: true,
                            color: '#FFFFFF',
                          },
                        ],
                        width: '*',
                      },
                      {
                        stack: [
                          {
                            text: 'DATA RAPORTU',
                            fontSize: 6.8,
                            color: '#94A3B8',
                          },
                          {
                            text: formattedDate,
                            fontSize: 8.8,
                            bold: true,
                            color: '#FFFFFF',
                          },
                        ],
                        width: 'auto',
                      },
                    ],
                  },
                ],
                fillColor: '#0E132B',
                margin: [14, 12, 14, 12],
              },
            ],
          ],
        },
        layout: 'noBorders',
        margin: [0, -18, 0, 14],
      },
      ...buildSegmentOverviewContent(phraseLabel, marketLabel, companies),
      ...buildComparisonTableContent(companies),
      ...buildGraphOverviewContent(phraseLabel, companies),
      ...companyDetails,
      ...buildSourcesSection(),
    ],
  };

  const slug = createSlug(phraseLabel);
  await pdfMake.createPdf(docDefinition).download(`raport-pasgllm-${slug}.pdf`);
}
