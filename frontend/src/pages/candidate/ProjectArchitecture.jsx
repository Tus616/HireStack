import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2, Maximize2, Network, RefreshCw, Search, ZoomIn, ZoomOut } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { ResizablePanelGroup } from '../../components/candidate/ResizablePanelGroup';
import { generateProjectArchitecture, getProjectArchitecture, regenerateProjectArchitecture } from '../../lib/projectArchitectureApi';

const labels = {
  OVERALL_SYSTEM: 'Overall System',
  FRONTEND_BACKEND_DATABASE: 'Frontend -> Backend -> Database',
  API_REQUEST_FLOW: 'API Request Flow',
  AUTHENTICATION_FLOW: 'Authentication Flow',
  FEATURE_FLOW: 'Feature Flow',
  EXTERNAL_INTEGRATIONS: 'External Integrations',
  DATA_MODEL_RELATIONSHIPS: 'Data Models',
};

const NODE_WIDTH = 190;
const NODE_HEIGHT = 86;
const GRAPH_PADDING = 96;
const MIN_GRAPH_WIDTH = 960;
const MIN_GRAPH_HEIGHT = 620;
const MIN_FIT_ZOOM = 0.55;
const MAX_ZOOM = 1.85;

function layout(nodes) {
  const columns = Math.max(1, Math.ceil(Math.sqrt(nodes.length || 1)));
  return nodes.map((node, index) => ({
    ...node,
    x: GRAPH_PADDING + (index % columns) * 330,
    y: GRAPH_PADDING + Math.floor(index / columns) * 220,
  }));
}

function graphBounds(nodes, edges = []) {
  if (!nodes.length) return { minX: 0, minY: 0, maxX: MIN_GRAPH_WIDTH, maxY: MIN_GRAPH_HEIGHT, width: MIN_GRAPH_WIDTH, height: MIN_GRAPH_HEIGHT };
  const byId = Object.fromEntries(nodes.map((node) => [node.id, node]));
  const xs = [];
  const ys = [];
  for (const node of nodes) {
    xs.push(node.x, node.x + NODE_WIDTH);
    ys.push(node.y, node.y + NODE_HEIGHT);
  }
  for (const edge of edges) {
    const source = byId[edge.source];
    const target = byId[edge.target];
    if (!source || !target) continue;
    xs.push(source.x + NODE_WIDTH, target.x);
    ys.push(source.y + NODE_HEIGHT / 2, target.y + NODE_HEIGHT / 2);
  }
  const minX = Math.max(0, Math.min(...xs) - GRAPH_PADDING);
  const minY = Math.max(0, Math.min(...ys) - GRAPH_PADDING);
  const maxX = Math.max(...xs) + GRAPH_PADDING;
  const maxY = Math.max(...ys) + GRAPH_PADDING;
  const width = Math.max(MIN_GRAPH_WIDTH, maxX - minX);
  const height = Math.max(MIN_GRAPH_HEIGHT, maxY - minY);
  return { minX, minY, maxX: minX + width, maxY: minY + height, width, height };
}

function clampZoom(value) {
  return Math.min(MAX_ZOOM, Math.max(MIN_FIT_ZOOM, value));
}

export default function ProjectArchitecture() {
  const { projectId } = useParams();
  const [diagramSet, setDiagramSet] = useState(null);
  const [activeType, setActiveType] = useState('OVERALL_SYSTEM');
  const [selectedNode, setSelectedNode] = useState(null);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const [zoom, setZoom] = useState(1);
  const [focusSelected, setFocusSelected] = useState(false);
  const [canvasSize, setCanvasSize] = useState({ width: 0, height: 0 });
  const canvasRef = useRef(null);
  const panRef = useRef(null);

  const load = useCallback(async () => {
    setError('');
    try {
      const data = await getProjectArchitecture(projectId);
      setDiagramSet(data);
      setActiveType(data.diagrams?.[0]?.diagram_type || 'OVERALL_SYSTEM');
    } catch (requestError) {
      if (requestError.code === 'ARCHITECTURE_NOT_GENERATED') {
        setDiagramSet(null);
      } else {
        setError(requestError.message);
      }
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    setLoading(true);
    load();
  }, [load]);

  const activeDiagram = useMemo(
    () => diagramSet?.diagrams?.find((diagram) => diagram.diagram_type === activeType) || diagramSet?.diagrams?.[0],
    [diagramSet, activeType]
  );
  const positionedNodes = useMemo(() => layout(activeDiagram?.nodes || []), [activeDiagram]);
  const nodeById = useMemo(() => Object.fromEntries(positionedNodes.map((node) => [node.id, node])), [positionedNodes]);
  const activeEdges = useMemo(() => activeDiagram?.edges || [], [activeDiagram]);
  const outgoingEdges = useMemo(
    () => selectedNode ? activeEdges.filter((edge) => edge.source === selectedNode.id && nodeById[edge.target]) : [],
    [activeEdges, nodeById, selectedNode]
  );
  const parentEdges = useMemo(
    () => selectedNode ? activeEdges.filter((edge) => edge.target === selectedNode.id && nodeById[edge.source]) : [],
    [activeEdges, nodeById, selectedNode]
  );
  const directChildNodes = useMemo(() => outgoingEdges.map((edge) => nodeById[edge.target]).filter(Boolean), [nodeById, outgoingEdges]);
  const parentNodes = useMemo(() => parentEdges.map((edge) => nodeById[edge.source]).filter(Boolean), [nodeById, parentEdges]);
  const selectedRelatedIds = useMemo(() => new Set([
    selectedNode?.id,
    ...directChildNodes.map((node) => node.id),
    ...parentNodes.map((node) => node.id),
  ].filter(Boolean)), [directChildNodes, parentNodes, selectedNode]);
  const visibleNodes = useMemo(() => {
    if (!query.trim()) return positionedNodes;
    const term = query.toLowerCase();
    return positionedNodes.filter((node) => selectedRelatedIds.has(node.id) || `${node.label} ${node.node_type} ${node.description}`.toLowerCase().includes(term));
  }, [positionedNodes, query, selectedRelatedIds]);
  const visibleIds = new Set(visibleNodes.map((node) => node.id));
  const visibleEdges = activeEdges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target));
  const focusedNodes = selectedNode && focusSelected ? [selectedNode, ...directChildNodes, ...parentNodes] : positionedNodes;
  const fullGraphBounds = useMemo(() => graphBounds(positionedNodes, activeEdges), [positionedNodes, activeEdges]);
  const graphViewBox = `${fullGraphBounds.minX} ${fullGraphBounds.minY} ${fullGraphBounds.width} ${fullGraphBounds.height}`;
  const graphSurfaceWidth = Math.ceil(fullGraphBounds.width * zoom);
  const graphSurfaceHeight = Math.ceil(fullGraphBounds.height * zoom);
  const featureNodes = (diagramSet?.diagrams?.find((diagram) => diagram.diagram_type === 'FEATURE_FLOW')?.nodes || []).filter((node) => node.node_type === 'Feature Flow');

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const observer = new ResizeObserver(([entry]) => {
      setCanvasSize({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [activeType]);

  const fitFullGraph = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas || !fullGraphBounds.width || !fullGraphBounds.height) return;
    const nextZoom = clampZoom(Math.min(
      (canvas.clientWidth - 24) / fullGraphBounds.width,
      (canvas.clientHeight - 24) / fullGraphBounds.height
    ));
    setZoom(nextZoom);
    requestAnimationFrame(() => {
      canvas.scrollLeft = Math.max(0, (canvas.scrollWidth - canvas.clientWidth) / 2);
      canvas.scrollTop = Math.max(0, (canvas.scrollHeight - canvas.clientHeight) / 2);
    });
  }, [fullGraphBounds.height, fullGraphBounds.width]);

  const focusGraphNodes = useCallback((nodesToFocus) => {
    const canvas = canvasRef.current;
    if (!canvas || !nodesToFocus.length) return;
    const focusBounds = graphBounds(nodesToFocus, []);
    requestAnimationFrame(() => {
      canvas.scrollLeft = Math.max(0, ((focusBounds.minX + focusBounds.width / 2 - fullGraphBounds.minX) * zoom) - canvas.clientWidth / 2);
      canvas.scrollTop = Math.max(0, ((focusBounds.minY + focusBounds.height / 2 - fullGraphBounds.minY) * zoom) - canvas.clientHeight / 2);
    });
  }, [fullGraphBounds.minX, fullGraphBounds.minY, zoom]);

  useEffect(() => {
    fitFullGraph();
  }, [activeType, canvasSize.width, canvasSize.height, fitFullGraph]);

  const selectNode = (node) => {
    if (selectedNode?.id === node.id) {
      setSelectedNode(null);
      setFocusSelected(false);
      return;
    }
    setSelectedNode(node);
    setFocusSelected(true);
    setZoom(1);
    const nextChildren = activeEdges.map((edge) => edge.source === node.id ? nodeById[edge.target] : null).filter(Boolean);
    focusGraphNodes([node, ...nextChildren]);
  };

  const generate = async (regenerate = false) => {
    setGenerating(true);
    setError('');
    try {
      const data = regenerate ? await regenerateProjectArchitecture(projectId) : await generateProjectArchitecture(projectId);
      setDiagramSet(data);
      setActiveType(data.diagrams?.[0]?.diagram_type || 'OVERALL_SYSTEM');
      setSelectedNode(null);
      setFocusSelected(false);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setGenerating(false);
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl p-6">
        <CandidateNavigation />
        <div className="glass-card flex h-64 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-brand-400" /></div>
      </div>
    );
  }

  return (
    <div className="architecture-diagram-page candidate-scrollable-workspace mx-auto flex max-w-7xl flex-col px-3 pb-3 pt-0 sm:px-4 lg:px-5">
      <CandidateNavigation />
      <div className="mb-3 flex shrink-0 flex-wrap gap-3">
        <Link to={`/candidate/projects/${projectId}`} className="inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />Project Details</Link>
        <Link to="/candidate/projects/architecture" className="inline-flex items-center text-sm text-zinc-400 hover:text-white">Choose Project</Link>
      </div>

      <header className="mb-4 shrink-0">
        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-lg border border-brand-500/20 bg-brand-500/10 text-brand-300"><Network className="h-6 w-6" /></div>
        <h1 className="text-3xl font-bold text-white">Architecture Diagrams</h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-zinc-400">Grounded diagrams generated from stored project analysis evidence only.</p>
      </header>

      {error && (
        <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
          {error.toLowerCase().includes('analysis') && <Link to={`/candidate/projects/${projectId}`} className="ml-3 text-brand-300">Complete Project Analysis First</Link>}
        </div>
      )}

      {!diagramSet ? (
        <section className="glass-card p-8 text-center">
          <Network className="mx-auto mb-4 h-12 w-12 text-zinc-600" />
          <h2 className="text-xl font-semibold text-white">Diagrams not generated</h2>
          <p className="mx-auto mt-3 max-w-xl text-sm leading-6 text-zinc-400">Generate architecture diagrams after project analysis is complete. Unsupported diagram types will show honest empty states.</p>
          <button type="button" onClick={() => generate(false)} disabled={generating} className="mt-6 inline-flex items-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">
            {generating ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Network className="mr-2 h-4 w-4" />}
            Generate Architecture
          </button>
        </section>
      ) : (
        <ResizablePanelGroup
          storageKey="candidate_architecture_panel_widths"
          panels={[
            { default: 860, min: 500, fluid: true },
            { default: 320, min: 280, max: 460 },
          ]}
          className="min-h-[640px] flex-1 gap-3 overflow-hidden xl:grid-cols-[minmax(0,1fr)_320px]"
        >
          <main className="flex min-h-0 min-w-0 flex-col gap-3 overflow-hidden">
            <div className="architecture-diagram-tabs">
              {diagramSet.diagrams.map((diagram) => (
                <button key={diagram.diagram_type} type="button" onClick={() => { setActiveType(diagram.diagram_type); setSelectedNode(null); setFocusSelected(false); }} className={`architecture-diagram-tab ${activeType === diagram.diagram_type ? 'bg-brand-500 text-white' : 'bg-zinc-900 text-zinc-300 hover:text-white'}`}>
                  {labels[diagram.diagram_type] || diagram.title}
                </button>
              ))}
            </div>

            <section className="glass-card flex min-h-0 flex-1 flex-col overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 p-3">
                <div className="min-w-0">
                  <h2 className="truncate text-lg font-semibold text-white">{activeDiagram?.title}</h2>
                  <p className="text-xs text-zinc-500">{activeDiagram?.description}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="flex items-center rounded-lg border border-zinc-800 bg-zinc-950 px-2">
                    <Search className="h-4 w-4 text-zinc-500" />
                    <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search nodes" className="w-36 bg-transparent px-2 py-2 text-sm text-zinc-200 outline-none" />
                  </div>
                  <button type="button" onClick={() => setZoom((value) => Math.min(MAX_ZOOM, value + 0.15))} className="rounded-lg bg-zinc-900 p-2 text-zinc-300" aria-label="Zoom in"><ZoomIn className="h-4 w-4" /></button>
                  <button type="button" onClick={() => setZoom((value) => Math.max(MIN_FIT_ZOOM, value - 0.15))} className="rounded-lg bg-zinc-900 p-2 text-zinc-300" aria-label="Zoom out"><ZoomOut className="h-4 w-4" /></button>
                  <button type="button" onClick={() => setZoom(1)} className="rounded-lg bg-zinc-900 p-2 text-zinc-300" aria-label="Reset layout"><RefreshCw className="h-4 w-4" /></button>
                  <button type="button" onClick={fitFullGraph} className="rounded-lg bg-zinc-900 p-2 text-zinc-300" aria-label="Fit view"><Maximize2 className="h-4 w-4" /></button>
                </div>
              </div>
              {selectedNode && (
                <div className="flex flex-wrap items-center gap-2 border-b border-zinc-800 px-3 py-2 text-xs">
                  <span className="text-zinc-500">Path</span>
                  {parentNodes.slice(0, 2).map((node) => (
                    <button key={node.id} type="button" onClick={() => selectNode(node)} className="rounded bg-zinc-900 px-2 py-1 text-zinc-300 hover:text-brand-300">{node.label}</button>
                  ))}
                  <span className="text-zinc-600">/</span>
                  <span className="rounded bg-brand-500/15 px-2 py-1 text-brand-200">{selectedNode.label}</span>
                  <button type="button" onClick={() => { setFocusSelected(true); focusGraphNodes([selectedNode, ...directChildNodes]); }} className="ml-auto rounded bg-zinc-900 px-2 py-1 text-zinc-300 hover:text-brand-300">Show children</button>
                  <button type="button" onClick={() => { setSelectedNode(null); setFocusSelected(false); }} className="rounded bg-zinc-900 px-2 py-1 text-zinc-300 hover:text-brand-300">Collapse branch</button>
                  <button type="button" onClick={() => { setFocusSelected(false); fitFullGraph(); }} className="rounded bg-zinc-900 px-2 py-1 text-zinc-300 hover:text-brand-300">Show full graph</button>
                  <button type="button" onClick={() => { setFocusSelected(true); focusGraphNodes(focusedNodes); }} className="rounded bg-zinc-900 px-2 py-1 text-zinc-300 hover:text-brand-300">Focus selected node</button>
                </div>
              )}

              {activeDiagram?.nodes?.length === 0 ? (
                <div className="flex min-h-0 flex-1 items-center justify-center p-8 text-center text-sm text-zinc-400">
                  {activeDiagram.warnings?.[0] || 'No evidence was available for this diagram.'}
                </div>
              ) : (
                <div
                  ref={canvasRef}
                  className="architecture-graph-canvas min-h-[560px] flex-1 overflow-auto bg-zinc-950"
                  onPointerDown={(event) => {
                    if (event.button !== 0 || event.target.closest?.('[data-architecture-node="true"]')) return;
                    panRef.current = { x: event.clientX, y: event.clientY, left: event.currentTarget.scrollLeft, top: event.currentTarget.scrollTop };
                    event.currentTarget.setPointerCapture?.(event.pointerId);
                  }}
                  onPointerMove={(event) => {
                    if (!panRef.current) return;
                    event.currentTarget.scrollLeft = panRef.current.left - (event.clientX - panRef.current.x);
                    event.currentTarget.scrollTop = panRef.current.top - (event.clientY - panRef.current.y);
                  }}
                  onPointerUp={(event) => {
                    panRef.current = null;
                    event.currentTarget.releasePointerCapture?.(event.pointerId);
                  }}
                  onPointerCancel={(event) => {
                    panRef.current = null;
                    event.currentTarget.releasePointerCapture?.(event.pointerId);
                  }}
                >
                  <svg viewBox={graphViewBox} className="architecture-graph-svg" style={{ width: `${graphSurfaceWidth}px`, height: `${graphSurfaceHeight}px` }} role="img" aria-label={activeDiagram?.title}>
                    <defs>
                      <marker id="arrow" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto" markerUnits="strokeWidth">
                        <path d="M0,0 L0,6 L9,3 z" fill="#14b8a6" />
                      </marker>
                    </defs>
                    {visibleEdges.map((edge) => {
                      const source = nodeById[edge.source];
                      const target = nodeById[edge.target];
                      if (!source || !target) return null;
                      const isChildEdge = selectedNode?.id === edge.source && selectedRelatedIds.has(edge.target);
                      const isParentEdge = selectedNode?.id === edge.target;
                      const isDimmed = selectedNode && !isChildEdge && !isParentEdge;
                      const x1 = source.x + NODE_WIDTH;
                      const y1 = source.y + NODE_HEIGHT / 2;
                      const x2 = target.x;
                      const y2 = target.y + NODE_HEIGHT / 2;
                      return (
                        <g key={edge.id} opacity={isDimmed ? 0.28 : 1}>
                          <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={isChildEdge ? '#facc15' : isParentEdge ? '#60a5fa' : '#14b8a6'} strokeWidth={isChildEdge ? 4 : 2} markerEnd="url(#arrow)" />
                          <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 10} fill={isChildEdge ? '#fef08a' : '#99f6e4'} fontSize="12" paintOrder="stroke" stroke="#09090b" strokeWidth="4" textAnchor="middle">{edge.label}</text>
                        </g>
                      );
                    })}
                    {visibleNodes.map((node) => {
                      const isSelected = selectedNode?.id === node.id;
                      const isChild = selectedNode && directChildNodes.some((child) => child.id === node.id);
                      const isParent = selectedNode && parentNodes.some((parent) => parent.id === node.id);
                      const isDimmed = selectedNode && !selectedRelatedIds.has(node.id);
                      return (
                      <g key={node.id} data-architecture-node="true" transform={`translate(${node.x}, ${node.y})`} onClick={() => selectNode(node)} className="cursor-pointer" opacity={isDimmed ? 0.32 : 1}>
                        <rect width={NODE_WIDTH} height={NODE_HEIGHT} rx="8" fill={isSelected ? '#0f766e' : isChild ? '#3f3f1f' : '#18181b'} stroke={isSelected ? '#5eead4' : isChild ? '#facc15' : isParent ? '#60a5fa' : '#3f3f46'} strokeWidth={isSelected || isChild ? 3 : 1} />
                        <text x="14" y="25" fill="#f4f4f5" fontSize="14" fontWeight="600">{node.label.slice(0, 24)}</text>
                        <text x="14" y="47" fill="#99f6e4" fontSize="12">{node.node_type.slice(0, 28)}</text>
                        <text x="14" y="68" fill="#a1a1aa" fontSize="11">{node.confidence} evidence</text>
                        {(isSelected || isChild) && <text x="162" y="18" fill="#fef08a" fontSize="12" fontWeight="700">{isSelected ? directChildNodes.length : 'child'}</text>}
                      </g>
                    );})}
                  </svg>
                </div>
              )}
            </section>

            <div className="flex shrink-0 flex-wrap gap-2">
              <button type="button" onClick={() => generate(true)} disabled={generating} className="inline-flex items-center rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-700 disabled:opacity-50">
                {generating ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <RefreshCw className="mr-2 h-4 w-4" />}
                Regenerate
              </button>
              {featureNodes.map((node) => (
                <button key={node.id} type="button" onClick={() => { setActiveType('FEATURE_FLOW'); setQuery(node.label); }} className="rounded-full border border-zinc-700 px-3 py-1 text-xs text-zinc-300 hover:text-brand-300">{node.label}</button>
              ))}
            </div>
          </main>

          <aside className="glass-card h-full min-h-0 min-w-0 overflow-y-auto p-5">
            <h2 className="font-semibold text-white">Node Details</h2>
            {selectedNode ? (
              <div className="mt-4 space-y-4 text-sm">
                <div><p className="text-zinc-500">Name</p><p className="break-words text-zinc-100">{selectedNode.label}</p></div>
                <div><p className="text-zinc-500">Type</p><p className="text-zinc-100">{selectedNode.node_type}</p></div>
                <div><p className="text-zinc-500">Direct children</p><p className="text-zinc-100">{directChildNodes.length} child node(s)</p></div>
                <div>
                  <p className="mb-2 text-zinc-500">Outgoing relationships</p>
                  {outgoingEdges.length === 0 ? <p className="text-zinc-500">No directly connected child nodes were detected.</p> : outgoingEdges.map((edge) => (
                    <button key={edge.id} type="button" onClick={() => selectNode(nodeById[edge.target])} className="mb-2 block w-full rounded bg-zinc-900 px-2 py-2 text-left text-xs text-zinc-300 hover:text-brand-300">
                      {edge.label}: {nodeById[edge.target]?.label}
                    </button>
                  ))}
                </div>
                <div><p className="text-zinc-500">Explanation</p><p className="leading-6 text-zinc-300">{selectedNode.description}</p></div>
                <StatusBadge status={selectedNode.confidence} />
                <div>
                  <p className="mb-2 text-zinc-500">Related files</p>
                  {(selectedNode.related_paths || []).length === 0 ? <p className="text-zinc-500">No file path evidence.</p> : selectedNode.related_paths.map((path) => <p key={path} className="break-all rounded bg-zinc-900 px-2 py-1 text-xs text-brand-200">{path}</p>)}
                </div>
                <div>
                  <p className="mb-2 text-zinc-500">Source evidence</p>
                  {(selectedNode.evidence || []).map((item, index) => <p key={`${item.label}-${index}`} className="text-xs text-zinc-400">{item.source_type}: {item.label}</p>)}
                </div>
              </div>
            ) : (
              <p className="mt-4 text-sm text-zinc-500">Select a node to inspect evidence and related files.</p>
            )}
            <div className="mt-6 border-t border-zinc-800 pt-4">
              <h3 className="mb-2 text-sm font-medium text-white">Legend</h3>
              <p className="text-xs text-zinc-400">Nodes are detected components, APIs, flows, data models, or integrations. Edges are generated only from stored analysis relationships.</p>
            </div>
          </aside>
        </ResizablePanelGroup>
      )}
    </div>
  );
}
