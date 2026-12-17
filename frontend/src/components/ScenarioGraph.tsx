import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import cytoscape, {
  Core,
  ElementDefinition,
  LayoutOptions,
  Layouts,
  NodeSingular,
  Position,
} from 'cytoscape';
import cola from 'cytoscape-cola';
import {
  Crosshair,
  Lock,
  Maximize2,
  Minus,
  Plus,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Unlock,
  X,
  ArrowDownRight,
} from 'lucide-react';
import { CompanyAnalysis } from '../data/scenario1Data';

let colaRegistered = false;
if (!colaRegistered) {
  cytoscape.use(cola);
  colaRegistered = true;
}

type AnalysisKey = 'finanse' | 'produkty' | 'wiadomosci';

interface SelectedNodeInfo {
  id: string;
  nodeType: 'phrase' | 'company' | 'analysis';
  companyId?: string;
  analysisKey?: AnalysisKey;
  locked: boolean;
}

interface ScenarioGraphProps {
  phrase: string;
  companies: CompanyAnalysis[];
  selectedCompanyId: string | null;
  focusRequestTick: number;
  onSelectCompany: (companyId: string | null) => void;
}

interface CircularLayoutPositions {
  companyPositions: Record<string, Position>;
  analysisPositions: Record<string, Position>;
}

function computeCircularPositions(companies: CompanyAnalysis[]): CircularLayoutPositions {
  const count = companies.length;

  const spreadStep =
    count <= 3
      ? 0.38
      : count <= 6
      ? 0.31
      : (2 * Math.PI) / (count * 3.6);

  const outerRadius =
    count <= 3
      ? 315
      : count <= 6
      ? 345
      : Math.ceil(106 / Math.max(0.1, spreadStep));

  const innerRadius =
    count <= 3
      ? 172
      : count <= 6
      ? 192
      : Math.max(195, Math.round(outerRadius * 0.56));

  const startAngle = -Math.PI / 2;

  const companyPositions: Record<string, Position> = {};
  const analysisPositions: Record<string, Position> = {};

  companies.forEach((company, index) => {
    const angle = startAngle + (index * 2 * Math.PI) / Math.max(1, count);
    companyPositions[company.id] = {
      x: Math.cos(angle) * innerRadius,
      y: Math.sin(angle) * innerRadius,
    };

    const offsets: Array<{ key: AnalysisKey; offset: number }> = [
      { key: 'finanse', offset: -spreadStep },
      { key: 'produkty', offset: 0 },
      { key: 'wiadomosci', offset: spreadStep },
    ];

    offsets.forEach(({ key, offset }) => {
      const nodeAngle = angle + offset;
      analysisPositions[`analysis-${company.id}-${key}`] = {
        x: Math.cos(nodeAngle) * outerRadius,
        y: Math.sin(nodeAngle) * outerRadius,
      };
    });
  });

  return { companyPositions, analysisPositions };
}

function buildGraphElements(
  phrase: string,
  companies: CompanyAnalysis[]
): ElementDefinition[] {
  const elements: ElementDefinition[] = [];
  const phraseText = phrase.trim() ? `„${phrase.trim()}”` : 'Wszystkie';
  const count = companies.length;
  const countLabel = `${count} ${
    count === 1 ? 'spółka' : count >= 2 && count <= 4 ? 'spółki' : 'spółek'
  }`;
  const layout = computeCircularPositions(companies);

  elements.push({
    data: {
      id: 'phrase-root',
      label: `${phraseText}\n${countLabel}`,
      nodeType: 'phrase',
    },
    position: { x: 0, y: 0 },
  });

  if (count === 0) {
    return elements;
  }

  companies.forEach((company) => {
    const pos = layout.companyPositions[company.id];
    const topProduct = company.products[0];

    elements.push({
      data: {
        id: `company-${company.id}`,
        companyId: company.id,
        label: `${company.ticker}\n${company.shortName}\n${company.metrics.price}`,
        nodeType: 'company',
        sentiment: company.overallSentiment,
      },
      position: pos,
    });

    // Krawędź WYŁĄCZNIE Fraza -> Spółka (brak relacji między spółkami)
    elements.push({
      data: {
        id: `edge-phrase-${company.id}`,
        source: 'phrase-root',
        target: `company-${company.id}`,
        edgeType: 'primary',
        sentiment: company.overallSentiment,
      },
    });

    const analysisItems: Array<{
      key: AnalysisKey;
      title: string;
      subtitle: string;
    }> = [
      {
        key: 'finanse',
        title: 'Finanse',
        subtitle: `${company.metrics.revenueYoY} r/r`,
      },
      {
        key: 'produkty',
        title: 'Produkty',
        subtitle: topProduct ? `${topProduct.sharePercent}% główny` : 'Segmenty',
      },
      {
        key: 'wiadomosci',
        title: 'Wiadomości',
        subtitle: `${company.overallSentiment} (${company.news.length})`,
      },
    ];

    analysisItems.forEach((item) => {
      const nodeId = `analysis-${company.id}-${item.key}`;
      elements.push({
        data: {
          id: nodeId,
          companyId: company.id,
          analysisKey: item.key,
          sentiment: item.key === 'wiadomosci' ? company.overallSentiment : undefined,
          label: `${item.title}\n${item.subtitle}`,
          nodeType: 'analysis',
        },
        position: layout.analysisPositions[nodeId],
      });

      elements.push({
        data: {
          id: `edge-analysis-${company.id}-${item.key}`,
          source: `company-${company.id}`,
          target: nodeId,
          edgeType: 'analysis',
          analysisKey: item.key,
          sentiment: item.key === 'wiadomosci' ? company.overallSentiment : undefined,
        },
      });
    });
  });

  return elements;
}

function getFocusNeighborhood(cy: Core, node: NodeSingular) {
  const nodeType = node.data('nodeType');
  if (nodeType === 'analysis') {
    const companyNode = node.incomers('node');
    const phraseEdges = companyNode.incomers('edge');
    const phraseNode = companyNode.incomers('node');
    return node
      .closedNeighborhood()
      .union(companyNode)
      .union(phraseEdges)
      .union(phraseNode);
  }
  return node.closedNeighborhood();
}

export function ScenarioGraph({
  phrase,
  companies,
  selectedCompanyId,
  focusRequestTick,
  onSelectCompany,
}: ScenarioGraphProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<Core | null>(null);
  const activeLayoutRef = useRef<Layouts | null>(null);
  const onSelectCompanyRef = useRef(onSelectCompany);

  const [livePhysics, setLivePhysics] = useState(true);
  const [zoomPercent, setZoomPercent] = useState(100);
  const [selectedNode, setSelectedNode] = useState<SelectedNodeInfo | null>(null);
  const [isDraggingCanvas, setIsDraggingCanvas] = useState(false);
  const [isRefreshingCompany, setIsRefreshingCompany] = useState(false);
  const [lastRefreshedTime, setLastRefreshedTime] = useState<string | null>(null);
  const refreshTimerRef = useRef<number | null>(null);

  onSelectCompanyRef.current = onSelectCompany;

  const selectedCompany = useMemo(() => {
    if (!selectedNode?.companyId) return null;
    return companies.find((c) => c.id === selectedNode.companyId) ?? null;
  }, [companies, selectedNode]);

  const stopActiveLayout = useCallback(() => {
    if (activeLayoutRef.current) {
      try {
        activeLayoutRef.current.stop();
      } catch {
        // Ignore already-stopped layout instances
      }
      activeLayoutRef.current = null;
    }
  }, []);

  const clearHighlight = useCallback((cy: Core) => {
    cy.elements().removeClass('highlighted faded hovered');
    cy.elements().unselect();
    setSelectedNode(null);
    setLastRefreshedTime(null);
    onSelectCompanyRef.current(null);
  }, []);

  const applyNodeHighlight = useCallback((cy: Core, node: NodeSingular) => {
    const neighborhood = getFocusNeighborhood(cy, node);

    cy.batch(() => {
      cy.elements().removeClass('highlighted faded');
      cy.elements().difference(neighborhood).addClass('faded');
      neighborhood.addClass('highlighted');
    });

    const nodeType = node.data('nodeType') as 'phrase' | 'company' | 'analysis';
    const companyId = node.data('companyId') as string | undefined;
    const analysisKey = node.data('analysisKey') as AnalysisKey | undefined;

    setSelectedNode({
      id: node.id(),
      nodeType,
      companyId,
      analysisKey,
      locked: node.locked(),
    });
    setLastRefreshedTime(null);
    onSelectCompanyRef.current(companyId ?? null);
  }, []);

  const runGraphLayout = useCallback(
    (
      cy: Core,
      isLive: boolean,
      options?: { shouldFitFirst?: boolean }
    ) => {
      stopActiveLayout();
      if (cy.elements().length === 0) return;

      // Live spring-physics behavior ('cola') matching cytoscape.js-tutorial-demo
      if (options?.shouldFitFirst) {
        cy.fit(undefined, 44);
      }

      const colaOptions: Record<string, unknown> = {
        name: 'cola',
        animate: true,
        refresh: 1,
        infinite: isLive,
        fit: !isLive,
        padding: 44,
        randomize: false,
        centerGraph: false,
        avoidOverlap: true,
        handleDisconnected: true,
        ungrabifyWhileSimulating: false,
        maxSimulationTime: 3500,
        convergenceThreshold: 0.01,
        nodeSpacing: () => 18,
        edgeLength: (edge: { data: (key: string) => string }) =>
          edge.data('edgeType') === 'primary' ? 190 : 122,
      };

      const layout = cy.layout(colaOptions as unknown as LayoutOptions);
      activeLayoutRef.current = layout;
      layout.run();
    },
    [stopActiveLayout]
  );

  // Initialize Cytoscape instance once
  useEffect(() => {
    if (!containerRef.current) return;

    const cy = cytoscape({
      container: containerRef.current,
      elements: [],
      minZoom: 0.3,
      maxZoom: 2.6,
      userZoomingEnabled: true,
      userPanningEnabled: true,
      boxSelectionEnabled: true,
      autoungrabify: false,
      autounselectify: false,
      style: [
        {
          selector: 'node',
          style: {
            shape: 'ellipse',
            'font-family': '"DM Sans", system-ui, sans-serif',
            'text-wrap': 'wrap',
            'text-valign': 'center',
            'text-halign': 'center',
            'overlay-color': '#2563eb',
            'overlay-opacity': 0,
            'transition-property':
              'opacity, background-color, border-color, border-width, color',
            'transition-duration': 200,
          },
        },
        {
          selector: 'node[nodeType = "phrase"]',
          style: {
            width: 120,
            height: 120,
            'background-color': '#4338ca',
            'border-width': 3,
            'border-color': '#a5b4fc',
            color: '#ffffff',
            'font-size': 12.5,
            'font-weight': 700,
            'line-height': 1.35,
            'text-max-width': '98px',
            label: 'data(label)',
          },
        },
        {
          selector: 'node[nodeType = "company"]',
          style: {
            width: 104,
            height: 104,
            'background-color': '#334155',
            'border-width': 2.5,
            'border-color': '#94a3b8',
            color: '#ffffff',
            'font-size': 11.5,
            'font-weight': 700,
            'line-height': 1.3,
            'text-max-width': '88px',
            label: 'data(label)',
          },
        },
        {
          selector: 'node[nodeType = "company"][sentiment = "Pozytywny"]',
          style: {
            'background-color': '#15803d',
            'border-color': '#4ade80',
            color: '#ffffff',
          },
        },
        {
          selector: 'node[nodeType = "company"][sentiment = "Neutralny"]',
          style: {
            'background-color': '#b45309',
            'border-color': '#fbbf24',
            color: '#ffffff',
          },
        },
        {
          selector: 'node[nodeType = "company"][sentiment = "Negatywny"]',
          style: {
            'background-color': '#b91c1c',
            'border-color': '#f87171',
            color: '#ffffff',
          },
        },
        {
          selector: 'node[nodeType = "analysis"]',
          style: {
            width: 88,
            height: 88,
            'background-color': '#1e293b',
            'border-width': 2,
            'border-color': '#64748b',
            color: '#ffffff',
            'font-size': 10.5,
            'font-weight': 600,
            'line-height': 1.25,
            'text-max-width': '76px',
            label: 'data(label)',
          },
        },
        {
          selector: 'node[nodeType = "analysis"][analysisKey = "finanse"]',
          style: {
            'background-color': '#1d4ed8',
            'border-color': '#60a5fa',
            color: '#ffffff',
          },
        },
        {
          selector: 'node[nodeType = "analysis"][analysisKey = "produkty"]',
          style: {
            'background-color': '#6d28d9',
            'border-color': '#a78bfa',
            color: '#ffffff',
          },
        },
        {
          selector: 'node[nodeType = "analysis"][analysisKey = "wiadomosci"][sentiment = "Pozytywny"]',
          style: {
            'background-color': '#166534',
            'border-width': 2,
            'border-color': '#4ade80',
            color: '#ffffff',
            'font-weight': 600,
          },
        },
        {
          selector: 'node[nodeType = "analysis"][analysisKey = "wiadomosci"][sentiment = "Neutralny"]',
          style: {
            'background-color': '#92400e',
            'border-width': 2,
            'border-color': '#fbbf24',
            color: '#ffffff',
            'font-weight': 600,
          },
        },
        {
          selector: 'node[nodeType = "analysis"][analysisKey = "wiadomosci"][sentiment = "Negatywny"]',
          style: {
            'background-color': '#991b1b',
            'border-width': 2,
            'border-color': '#f87171',
            color: '#ffffff',
            'font-weight': 600,
          },
        },
        {
          selector: 'edge',
          style: {
            width: 1.85,
            'line-color': '#cbd5e1',
            'target-arrow-color': '#94a3b8',
            'target-arrow-shape': 'triangle',
            'arrow-scale': 0.85,
            'curve-style': 'bezier',
            'transition-property': 'opacity, line-color, target-arrow-color, width',
            'transition-duration': 200,
          },
        },
        {
          selector: 'edge[edgeType = "primary"][sentiment = "Pozytywny"]',
          style: {
            'line-color': '#4ade80',
            'target-arrow-color': '#16a34a',
          },
        },
        {
          selector: 'edge[edgeType = "primary"][sentiment = "Neutralny"]',
          style: {
            'line-color': '#fbbf24',
            'target-arrow-color': '#d97706',
          },
        },
        {
          selector: 'edge[edgeType = "primary"][sentiment = "Negatywny"]',
          style: {
            'line-color': '#f87171',
            'target-arrow-color': '#dc2626',
          },
        },
        {
          selector: 'edge[edgeType = "analysis"]',
          style: {
            width: 1.45,
            'line-style': 'dashed',
            'line-dash-pattern': [5, 4],
            'line-color': '#cbd5e1',
            'target-arrow-color': '#94a3b8',
          },
        },
        {
          selector: 'edge[edgeType = "analysis"][analysisKey = "finanse"]',
          style: {
            'line-color': '#93c5fd',
            'target-arrow-color': '#3b82f6',
          },
        },
        {
          selector: 'edge[edgeType = "analysis"][analysisKey = "produkty"]',
          style: {
            'line-color': '#a5b4fc',
            'target-arrow-color': '#6366f1',
          },
        },
        {
          selector: 'edge[edgeType = "analysis"][analysisKey = "wiadomosci"][sentiment = "Pozytywny"]',
          style: {
            'line-color': '#22c55e',
            'target-arrow-color': '#16a34a',
          },
        },
        {
          selector: 'edge[edgeType = "analysis"][analysisKey = "wiadomosci"][sentiment = "Neutralny"]',
          style: {
            'line-color': '#f59e0b',
            'target-arrow-color': '#d97706',
          },
        },
        {
          selector: 'edge[edgeType = "analysis"][analysisKey = "wiadomosci"][sentiment = "Negatywny"]',
          style: {
            'line-color': '#ef4444',
            'target-arrow-color': '#dc2626',
          },
        },
        {
          selector: 'node.hovered',
          style: {
            'border-width': 3.5,
          },
        },
        {
          selector: 'node:grabbed',
          style: {
            'border-width': 4,
            'overlay-opacity': 0.08,
          },
        },
        {
          selector: 'node:locked',
          style: {
            'border-style': 'double',
            'border-width': 4.5,
          },
        },
        {
          selector: 'node.highlighted',
          style: {
            opacity: 1,
            'border-width': 3.5,
          },
        },
        {
          selector: 'node:selected',
          style: {
            'border-width': 4,
            'overlay-opacity': 0.1,
          },
        },
        {
          selector: 'edge.highlighted',
          style: {
            opacity: 1,
            width: 2.75,
          },
        },
        {
          selector: 'edge[sentiment = "Pozytywny"].highlighted',
          style: {
            'line-color': '#16a34a',
            'target-arrow-color': '#15803d',
          },
        },
        {
          selector: 'edge[sentiment = "Neutralny"].highlighted',
          style: {
            'line-color': '#d97706',
            'target-arrow-color': '#b45309',
          },
        },
        {
          selector: 'edge[sentiment = "Negatywny"].highlighted',
          style: {
            'line-color': '#dc2626',
            'target-arrow-color': '#b91c1c',
          },
        },
        {
          selector: 'edge[analysisKey = "finanse"].highlighted',
          style: {
            'line-color': '#2563eb',
            'target-arrow-color': '#1d4ed8',
          },
        },
        {
          selector: 'edge[analysisKey = "produkty"].highlighted',
          style: {
            'line-color': '#4f46e5',
            'target-arrow-color': '#4338ca',
          },
        },
        {
          selector: '.faded',
          style: {
            opacity: 0.18,
          },
        },
      ],
    });

    cyRef.current = cy;

    const updateZoom = () => {
      setZoomPercent(Math.round(cy.zoom() * 100));
    };

    cy.on('zoom', updateZoom);

    cy.on('mouseover', 'node', (evt) => {
      const node = evt.target as NodeSingular;
      node.addClass('hovered');
      if (containerRef.current) {
        containerRef.current.style.cursor = 'grab';
      }
    });

    cy.on('mouseout', 'node', (evt) => {
      const node = evt.target as NodeSingular;
      node.removeClass('hovered');
      if (containerRef.current) {
        containerRef.current.style.cursor = 'default';
      }
    });

    cy.on('grab', 'node', () => {
      if (containerRef.current) {
        containerRef.current.style.cursor = 'grabbing';
      }
    });

    cy.on('free', 'node', () => {
      if (containerRef.current) {
        containerRef.current.style.cursor = 'grab';
      }
    });

    cy.on('mousedown', (evt) => {
      if (evt.target === cy) {
        setIsDraggingCanvas(true);
      }
    });

    cy.on('mouseup', () => {
      setIsDraggingCanvas(false);
    });

    cy.on('tap', 'node', (evt) => {
      const node = evt.target as NodeSingular;
      applyNodeHighlight(cy, node);
    });

    cy.on('dbltap', 'node', (evt) => {
      const node = evt.target as NodeSingular;
      const neighborhood = getFocusNeighborhood(cy, node);
      cy.animate({
        fit: {
          eles: neighborhood,
          padding: 72,
        },
        duration: 360,
        easing: 'ease-out-cubic',
      });
    });

    cy.on('tap', (evt) => {
      if (evt.target === cy) {
        clearHighlight(cy);
      }
    });

    cy.on('dbltap', (evt) => {
      if (evt.target === cy && cy.elements().length > 0) {
        cy.animate({
          fit: {
            eles: cy.elements(),
            padding: 44,
          },
          duration: 350,
          easing: 'ease-out-cubic',
        });
      }
    });

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && cyRef.current) {
        clearHighlight(cyRef.current);
      }
    };
    window.addEventListener('keydown', handleKeyDown);

    const resizeObserver = new ResizeObserver(() => {
      if (cyRef.current) {
        cyRef.current.resize();
      }
    });
    resizeObserver.observe(containerRef.current);

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      resizeObserver.disconnect();
      if (refreshTimerRef.current !== null) {
        window.clearTimeout(refreshTimerRef.current);
      }
      stopActiveLayout();
      cy.destroy();
      cyRef.current = null;
    };
  }, [applyNodeHighlight, clearHighlight, stopActiveLayout]);

  // Rebuild graph elements whenever phrase or filtered companies change
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;

    stopActiveLayout();
    setSelectedNode(null);

    cy.batch(() => {
      cy.elements().remove();
      if (companies.length > 0) {
        cy.add(buildGraphElements(phrase, companies));
      }
    });

    if (companies.length > 0) {
      cy.resize();
      cy.fit(undefined, 44);
      setZoomPercent(Math.round(cy.zoom() * 100));
      runGraphLayout(cy, livePhysics, {
        shouldFitFirst: true,
      });
    }
    // Intentionally rebuild elements only when phrase/companies change;
    // livePhysics changes are handled in their own effect below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phrase, companies]);

  // Re-run layout when livePhysics toggle changes (without rebuilding nodes)
  const isFirstLayoutEffectRef = useRef(true);
  useEffect(() => {
    if (isFirstLayoutEffectRef.current) {
      isFirstLayoutEffectRef.current = false;
      return;
    }
    const cy = cyRef.current;
    if (!cy || cy.elements().length === 0) return;

    runGraphLayout(cy, livePhysics, {
      shouldFitFirst: false,
    });
  }, [livePhysics, runGraphLayout]);

  // External focus request (e.g., clicking a company card or table row)
  useEffect(() => {
    if (focusRequestTick === 0 || !selectedCompanyId) return;
    const cy = cyRef.current;
    if (!cy) return;

    const targetNode = cy.getElementById(`company-${selectedCompanyId}`);
    if (targetNode.length === 0 || !targetNode.isNode()) return;

    const node = targetNode as NodeSingular;
    applyNodeHighlight(cy, node);

    const neighborhood = getFocusNeighborhood(cy, node);
    cy.animate({
      fit: {
        eles: neighborhood,
        padding: 76,
      },
      duration: 420,
      easing: 'ease-out-cubic',
    });
  }, [focusRequestTick, selectedCompanyId, applyNodeHighlight]);

  const handleZoomBy = (factor: number) => {
    const cy = cyRef.current;
    if (!cy) return;
    const nextZoom = Math.min(cy.maxZoom(), Math.max(cy.minZoom(), cy.zoom() * factor));
    const container = containerRef.current;
    const renderedPosition = container
      ? { x: container.clientWidth / 2, y: container.clientHeight / 2 }
      : { x: 0, y: 0 };

    cy.animate({
      zoom: {
        level: nextZoom,
        renderedPosition,
      },
      duration: 180,
      easing: 'ease-out-cubic',
    });
  };

  const handleFitAll = () => {
    const cy = cyRef.current;
    if (!cy || cy.elements().length === 0) return;
    cy.animate({
      fit: {
        eles: cy.elements(),
        padding: 44,
      },
      duration: 320,
      easing: 'ease-out-cubic',
    });
  };

  const handleResetLayout = () => {
    const cy = cyRef.current;
    if (!cy || cy.elements().length === 0) return;

    stopActiveLayout();
    cy.nodes().unlock();
    clearHighlight(cy);

    const circular = computeCircularPositions(companies);
    cy.batch(() => {
      cy.nodes().forEach((n) => {
        const id = n.id();
        if (id === 'phrase-root') {
          n.position({ x: 0, y: 0 });
        } else if (id.startsWith('company-')) {
          const cId = id.replace('company-', '');
          if (circular.companyPositions[cId]) {
            n.position(circular.companyPositions[cId]);
          }
        } else if (circular.analysisPositions[id]) {
          n.position(circular.analysisPositions[id]);
        }
      });
    });

    cy.fit(undefined, 44);
    runGraphLayout(cy, livePhysics, {
      shouldFitFirst: true,
    });
  };

  const handleToggleLockSelected = () => {
    const cy = cyRef.current;
    if (!cy || !selectedNode) return;
    const node = cy.getElementById(selectedNode.id);
    if (node.length === 0 || !node.isNode()) return;

    if (node.locked()) {
      node.unlock();
      setSelectedNode({ ...selectedNode, locked: false });
    } else {
      node.lock();
      setSelectedNode({ ...selectedNode, locked: true });
    }
  };

  const handleFocusSelected = () => {
    const cy = cyRef.current;
    if (!cy || !selectedNode) return;
    const node = cy.getElementById(selectedNode.id);
    if (node.length === 0 || !node.isNode()) return;

    const neighborhood = getFocusNeighborhood(cy, node as NodeSingular);
    cy.animate({
      fit: {
        eles: neighborhood,
        padding: 72,
      },
      duration: 360,
      easing: 'ease-out-cubic',
    });
  };

  const handleScrollToCard = (companyId: string) => {
    const el = document.getElementById(`company-card-${companyId}`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };

  const handleRefreshSelectedCompany = () => {
    if (!selectedNode || !selectedCompany) return;

    setIsRefreshingCompany(true);
    if (refreshTimerRef.current !== null) {
      window.clearTimeout(refreshTimerRef.current);
    }

    const cy = cyRef.current;
    if (cy) {
      const node = cy.getElementById(selectedNode.id);
      if (node.length > 0 && node.isNode()) {
        const nodeSingular = node as NodeSingular;
        const neighborhood = getFocusNeighborhood(cy, nodeSingular);
        cy.batch(() => {
          cy.elements().removeClass('highlighted faded');
          cy.elements().difference(neighborhood).addClass('faded');
          neighborhood.addClass('highlighted');
        });
        setSelectedNode((prev) =>
          prev ? { ...prev, locked: nodeSingular.locked() } : prev
        );
        cy.animate({
          fit: {
            eles: neighborhood,
            padding: 72,
          },
          duration: 320,
          easing: 'ease-out-cubic',
        });
      }
    }

    setLastRefreshedTime(
      new Date().toLocaleTimeString('pl-PL', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      })
    );

    refreshTimerRef.current = window.setTimeout(() => {
      setIsRefreshingCompany(false);
    }, 450);
  };

  return (
    <section
      id="graf"
      aria-label="Interaktywna wizualizacja grafu Cytoscape.js"
      className="flex flex-col bg-[#0E132B]/95 border border-[#242D5C] rounded-2xl overflow-hidden shadow-xl shadow-black/30"
    >
      {/* Header & Layout Controls */}
      <div className="px-5 py-3 border-b border-[#242D5C] bg-[#111735] flex flex-wrap items-center justify-end gap-3">
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => {
              if (cyRef.current) {
                runGraphLayout(cyRef.current, livePhysics, {
                  shouldFitFirst: false,
                });
              }
            }}
            title="Uruchom ponownie układ sprężynowy"
            className="px-3 py-1.5 text-xs font-medium rounded-xl bg-[#5B5CE6] hover:bg-[#6869F0] text-white shadow-xs transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            Sprężynowy (Cola)
          </button>

          {/* Live Spring Physics Toggle */}
          <button
            type="button"
            onClick={() => setLivePhysics((prev) => !prev)}
            aria-pressed={livePhysics}
            title="Włącz lub wyłącz aktywną fizykę sprężynową podczas przeciągania węzłów"
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-xl border transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              livePhysics
                ? 'bg-indigo-500/20 text-indigo-200 border-indigo-400/45 hover:bg-indigo-500/30'
                : 'bg-[#080C1F] text-slate-300 border-[#222B56] hover:text-white hover:bg-[#151C3D]'
            }`}
          >
            <Sparkles className="w-3.5 h-3.5" />
            {livePhysics ? 'Fizyka na żywo: Wł.' : 'Fizyka na żywo: Wył.'}
          </button>
        </div>
      </div>

      {/* Interactive Cytoscape Canvas */}
      <div
        className={`relative w-full h-[580px] sm:h-[650px] bg-[radial-gradient(#242D58_1px,transparent_1px)] [background-size:22px_22px] bg-[#080C1F] select-none ${
          isDraggingCanvas ? 'cursor-grabbing' : ''
        }`}
      >
        <div
          ref={containerRef}
          className={`w-full h-full ${companies.length === 0 ? 'invisible pointer-events-none' : ''}`}
        />

        {companies.length > 0 && (
          <>

            {/* Selected Node Contextual Inspector (Top-Right) */}
            {selectedNode && (
              <aside
                aria-label="Szczegóły zaznaczonego węzła"
                className="absolute top-4 right-4 z-10 w-72 sm:w-80 bg-[#111736]/95 backdrop-blur-md border border-[#2F3A73] rounded-xl shadow-2xl shadow-black/50 p-4 space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    {selectedNode.nodeType === 'phrase' ? (
                      <>
                        <p className="text-[11px] font-medium text-indigo-300">
                          Węzeł główny · Fraza
                        </p>
                        <h3 className="text-sm font-bold text-white truncate mt-0.5">
                          {phrase.trim() ? `„${phrase.trim()}”` : 'Wszystkie spółki'}
                        </h3>
                      </>
                    ) : selectedCompany ? (
                      <>
                        <p className="text-[11px] font-mono text-slate-400">
                          {selectedCompany.exchange}: {selectedCompany.ticker} ·{' '}
                          {selectedNode.nodeType === 'analysis'
                            ? selectedNode.analysisKey === 'finanse'
                              ? 'Moduł: Finanse'
                              : selectedNode.analysisKey === 'produkty'
                              ? 'Moduł: Produkty'
                              : 'Moduł: Wiadomości'
                            : selectedCompany.market}
                        </p>
                        <h3 className="text-sm font-bold text-white truncate mt-0.5">
                          {selectedCompany.name}
                        </h3>
                        {lastRefreshedTime && (
                          <p className="text-[10px] text-indigo-300/90 mt-0.5">
                            Odświeżono: {lastRefreshedTime}
                          </p>
                        )}
                      </>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    {selectedCompany && (
                      <button
                        type="button"
                        onClick={handleRefreshSelectedCompany}
                        aria-label="Odśwież szczegóły wybranej spółki"
                        title="Odśwież"
                        className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium text-slate-300 hover:text-white bg-white/[0.06] hover:bg-white/[0.12] border border-[#2F3A73] rounded-md transition-colors cursor-pointer whitespace-nowrap shrink-0"
                      >
                        <RefreshCw
                          className={`w-3 h-3 ${isRefreshingCompany ? 'animate-spin' : ''}`}
                        />
                        <span>Odśwież</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        if (cyRef.current) clearHighlight(cyRef.current);
                      }}
                      aria-label="Zamknij podgląd węzła"
                      className="p-1 text-slate-400 hover:text-white rounded-md hover:bg-white/10 transition-colors cursor-pointer shrink-0"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {/* Contextual Body */}
                {selectedNode.nodeType === 'phrase' && (
                  <div className="text-xs text-slate-300 space-y-1.5 border-t border-[#242D5C] pt-2.5">
                    <div className="flex items-center justify-between">
                      <span>Dopasowane spółki</span>
                      <span className="font-mono font-semibold text-white tabular-nums">
                        {companies.length}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span>USA / Polska (GPW)</span>
                      <span className="font-mono font-semibold text-white tabular-nums">
                        {companies.filter((c) => c.market === 'USA').length} /{' '}
                        {companies.filter((c) => c.market === 'PL').length}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-400 pt-1">
                      Kliknij dowolną spółkę lub moduł analizy na grafie, aby podświetlić jego gałąź.
                    </p>
                  </div>
                )}

                {selectedCompany && selectedNode.nodeType === 'company' && (
                  <div className="space-y-2.5 border-t border-[#242D5C] pt-2.5">
                    <div className="grid grid-cols-2 gap-2 text-xs">
                      <div>
                        <div className="text-[11px] text-slate-400">Kurs</div>
                        <div className="font-mono font-semibold text-white tabular-nums">
                          {selectedCompany.metrics.price}{' '}
                          <span
                            className={
                              selectedCompany.metrics.isPositiveChange
                                ? 'text-emerald-400'
                                : 'text-rose-400'
                            }
                          >
                            ({selectedCompany.metrics.changePercent})
                          </span>
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-slate-400">Przychody r/r</div>
                        <div className="font-mono font-semibold text-white tabular-nums">
                          {selectedCompany.metrics.revenueYoY}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-slate-400">Marża netto</div>
                        <div className="font-mono font-semibold text-white tabular-nums">
                          {selectedCompany.metrics.netMargin}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-slate-400">Sentyment LLM</div>
                        <div
                          className={`font-semibold ${
                            selectedCompany.overallSentiment === 'Pozytywny'
                              ? 'text-emerald-400'
                              : selectedCompany.overallSentiment === 'Negatywny'
                              ? 'text-rose-400'
                              : 'text-amber-400'
                          }`}
                        >
                          {selectedCompany.overallSentiment}
                        </div>
                      </div>
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed line-clamp-3">
                      {selectedCompany.llmSummary}
                    </p>
                  </div>
                )}

                {selectedCompany &&
                  selectedNode.nodeType === 'analysis' &&
                  selectedNode.analysisKey === 'finanse' && (
                    <div className="grid grid-cols-2 gap-2 text-xs border-t border-[#242D5C] pt-2.5">
                      <div>
                        <div className="text-[11px] text-slate-400">Przychody r/r</div>
                        <div className="font-mono font-semibold text-white tabular-nums">
                          {selectedCompany.metrics.revenueYoY}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-slate-400">Marża netto</div>
                        <div className="font-mono font-semibold text-white tabular-nums">
                          {selectedCompany.metrics.netMargin}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-slate-400">P/E</div>
                        <div className="font-mono font-semibold text-white tabular-nums">
                          {selectedCompany.metrics.peRatio}
                        </div>
                      </div>
                      <div>
                        <div className="text-[11px] text-slate-400">Dług / Kapitał</div>
                        <div className="font-mono font-semibold text-white tabular-nums">
                          {selectedCompany.metrics.debtToEquity}
                        </div>
                      </div>
                    </div>
                  )}

                {selectedCompany &&
                  selectedNode.nodeType === 'analysis' &&
                  selectedNode.analysisKey === 'produkty' && (
                    <div className="space-y-2 border-t border-[#242D5C] pt-2.5">
                      {selectedCompany.products.map((prod) => (
                        <div key={prod.name} className="text-xs">
                          <div className="flex justify-between gap-2">
                            <span className="text-slate-200 truncate">{prod.name}</span>
                            <span className="font-mono font-semibold text-indigo-300 tabular-nums shrink-0">
                              {prod.sharePercent}%
                            </span>
                          </div>
                          <div className="w-full h-1.5 bg-[#1B234A] rounded-full overflow-hidden mt-1">
                            <div
                              className="h-full bg-gradient-to-r from-[#5B5CE6] to-[#818CF8] rounded-full"
                              style={{ width: `${prod.sharePercent}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                {selectedCompany &&
                  selectedNode.nodeType === 'analysis' &&
                  selectedNode.analysisKey === 'wiadomosci' && (
                    <div className="space-y-2 border-t border-[#242D5C] pt-2.5 text-xs">
                      {selectedCompany.news.slice(0, 2).map((item) => (
                        <div key={item.id} className="space-y-0.5">
                          <div className="text-[11px] text-slate-400">
                            {item.source} · {item.date} ·{' '}
                            <span
                              className={`font-semibold ${
                                item.sentiment === 'Pozytywny'
                                  ? 'text-emerald-400'
                                  : item.sentiment === 'Negatywny'
                                  ? 'text-rose-400'
                                  : 'text-amber-400'
                              }`}
                            >
                              {item.sentiment}
                            </span>
                          </div>
                          <div className="font-medium text-slate-200 leading-snug">
                            {item.title}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                {/* Node Actions */}
                <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-[#242D5C]">
                  <button
                    type="button"
                    onClick={handleFocusSelected}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-slate-200 bg-[#1A224B] hover:bg-[#232D62] rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <Crosshair className="w-3.5 h-3.5" />
                    Wyśrodkuj
                  </button>
                  <button
                    type="button"
                    onClick={handleToggleLockSelected}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-slate-200 bg-[#1A224B] hover:bg-[#232D62] rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    {selectedNode.locked ? (
                      <>
                        <Unlock className="w-3.5 h-3.5" />
                        Odepnij
                      </>
                    ) : (
                      <>
                        <Lock className="w-3.5 h-3.5" />
                        Przypnij
                      </>
                    )}
                  </button>
                  {selectedCompany && (
                    <button
                      type="button"
                      onClick={() => handleScrollToCard(selectedCompany.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-indigo-200 bg-indigo-500/20 hover:bg-indigo-500/30 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ml-auto"
                    >
                      Pełna karta
                      <ArrowDownRight className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </aside>
            )}

            {/* Floating Viewport Controls (Bottom-Right) */}
            <div
              role="toolbar"
              aria-label="Sterowanie widokiem grafu"
              className="absolute bottom-4 right-4 z-10 flex items-center gap-1 p-1 bg-[#111736]/95 backdrop-blur-md border border-[#2F3A73] rounded-xl shadow-lg shadow-black/40"
            >
              <button
                type="button"
                onClick={() => handleZoomBy(1.22)}
                aria-label="Powiększ graf"
                title="Powiększ (+)"
                className="w-8 h-8 inline-flex items-center justify-center text-slate-200 hover:text-white hover:bg-[#1E2758] rounded-lg transition-colors cursor-pointer"
              >
                <Plus className="w-4 h-4" />
              </button>
              <span
                aria-label="Poziom powiększenia"
                className="px-1.5 text-xs font-mono font-medium text-slate-300 tabular-nums select-none min-w-[44px] text-center"
              >
                {zoomPercent}%
              </span>
              <button
                type="button"
                onClick={() => handleZoomBy(1 / 1.22)}
                aria-label="Pomniejsz graf"
                title="Pomniejsz (-)"
                className="w-8 h-8 inline-flex items-center justify-center text-slate-200 hover:text-white hover:bg-[#1E2758] rounded-lg transition-colors cursor-pointer"
              >
                <Minus className="w-4 h-4" />
              </button>

              <div className="w-px h-5 bg-[#2B356A] mx-0.5" aria-hidden="true" />

              <button
                type="button"
                onClick={handleFitAll}
                aria-label="Dopasuj cały graf do okna"
                title="Dopasuj widok"
                className="inline-flex items-center gap-1.5 h-8 px-2.5 text-xs font-medium text-slate-200 hover:text-white hover:bg-[#1E2758] rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                <Maximize2 className="w-3.5 h-3.5" />
                Dopasuj
              </button>
              <button
                type="button"
                onClick={handleResetLayout}
                aria-label="Zresetuj ułożenie węzłów"
                title="Ułóż ponownie i odepnij węzły"
                className="inline-flex items-center gap-1.5 h-8 px-2.5 text-xs font-medium text-slate-200 hover:text-white hover:bg-[#1E2758] rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Resetuj układ
              </button>
            </div>
          </>
        )}

        {companies.length === 0 && (
          <div className="absolute inset-0 flex flex-col items-center justify-center px-6 text-center">
            <RotateCcw className="w-8 h-8 text-slate-400 mb-3" />
            <p className="text-sm font-medium text-white">
              Brak spółek do wyświetlenia na grafie
            </p>
            <p className="text-xs text-slate-400 mt-1 max-w-sm">
              Zmień frazę wyszukiwania lub wyczyść filtr rynku, aby wygenerować interaktywny graf Cytoscape.js.
            </p>
          </div>
        )}
      </div>

      {/* Legend & Interaction Hint Footer */}
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-2.5 border-t border-[#242D5C] bg-[#111735] text-xs text-slate-300">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2.5 h-2.5 rounded-full bg-[#4338ca] border border-[#a5b4fc] inline-block" />
            Fraza
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2.5 h-2.5 rounded-full bg-[#15803d] border border-[#4ade80] inline-block" />
            Pozytywny
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2.5 h-2.5 rounded-full bg-[#b45309] border border-[#fbbf24] inline-block" />
            Neutralny
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2.5 h-2.5 rounded-full bg-[#b91c1c] border border-[#f87171] inline-block" />
            Negatywny
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2.5 h-2.5 rounded-full bg-[#1d4ed8] border border-[#60a5fa] inline-block" />
            Finanse
          </span>
          <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <span className="w-2.5 h-2.5 rounded-full bg-[#6d28d9] border border-[#a78bfa] inline-block" />
            Produkty
          </span>
        </div>
        <span className="text-slate-400">
          Przeciągnij węzeł lub tło · Kółko myszy = zoom · 2× klik = zbliżenie · Shift + zaznaczenie = grupa
        </span>
      </div>
    </section>
  );
}
