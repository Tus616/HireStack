import React, { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ChevronDown, ChevronRight, Code2, FileText, Folder, Loader2, Network, Search } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { ResizablePanelGroup } from '../../components/candidate/ResizablePanelGroup';
import { getProjectAnalysis } from '../../lib/candidateProjectsApi';

const sections = ['Overview', 'Architecture', 'Project Tree', 'Tech Stack', 'APIs', 'Data and Services', 'Feature Flows', 'Interview View'];

function statusLabel(status) {
  if (status === 'COMPLETED') return 'AI Assisted';
  if (status === 'COMPLETED_WITHOUT_AI') return 'Deterministic Analysis';
  if (status === 'FAILED') return 'Failed';
  return status || 'Analyzing';
}

function highlightLabel(text, query) {
  if (!query) return text;
  const index = text.toLowerCase().indexOf(query.toLowerCase());
  if (index === -1) return text;
  return (
    <>
      {text.slice(0, index)}
      <mark className="rounded bg-brand-500/20 px-0.5 text-brand-200">{text.slice(index, index + query.length)}</mark>
      {text.slice(index + query.length)}
    </>
  );
}

function collectFolderPaths(nodes = [], paths = new Set()) {
  for (const node of nodes) {
    if (node.node_type === 'folder') {
      paths.add(node.relative_path);
      collectFolderPaths(node.children || [], paths);
    }
  }
  return paths;
}

function TreeNode({ node, query, onSelect, expanded, onToggle }) {
  const matches = !query || node.name.toLowerCase().includes(query.toLowerCase()) || node.relative_path.toLowerCase().includes(query.toLowerCase());
  const childMatches = node.children?.some((child) => child.relative_path.toLowerCase().includes(query.toLowerCase()));
  if (query && !matches && !childMatches) return null;

  const isFolder = node.node_type === 'folder';
  const open = query ? true : expanded.has(node.relative_path);
  return (
    <div className="min-w-0 pl-2">
      <button
        type="button"
        onClick={() => (isFolder ? onToggle(node.relative_path) : onSelect(node))}
        className="flex w-full min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm text-zinc-300 hover:bg-zinc-800 focus:outline-none focus:ring-2 focus:ring-brand-500/50"
        aria-expanded={isFolder ? open : undefined}
        title={node.relative_path}
      >
        {isFolder ? (open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />) : <FileText className="h-4 w-4 text-zinc-500" />}
        {isFolder && <Folder className="h-4 w-4 text-brand-400" />}
        <span className={`min-w-0 truncate ${node.important ? 'font-medium text-brand-300' : ''}`}>{highlightLabel(node.name, query)}</span>
        {node.important && <span className="ml-auto rounded-full bg-brand-500/10 px-1.5 py-0.5 text-[10px] text-brand-300">Key</span>}
      </button>
      {isFolder && open && (
        <div className="ml-4 border-l border-zinc-800">
          {node.children?.map((child) => (
            <TreeNode key={child.relative_path} node={child} query={query} onSelect={onSelect} expanded={expanded} onToggle={onToggle} />
          ))}
        </div>
      )}
    </div>
  );
}

function Card({ title, children }) {
  return (
    <section className="glass-card p-6">
      <h2 className="mb-4 text-lg font-semibold text-white">{title}</h2>
      {children}
    </section>
  );
}

export default function ProjectUnderstanding() {
  const { projectId } = useParams();
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activeSection, setActiveSection] = useState('Overview');
  const [query, setQuery] = useState('');
  const [selectedNode, setSelectedNode] = useState(null);
  const [expandedPaths, setExpandedPaths] = useState(() => new Set());

  useEffect(() => {
    const load = async () => {
      try {
        const data = await getProjectAnalysis(projectId);
        setAnalysis(data);
      } catch (requestError) {
        setError(requestError.message);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [projectId]);

  const groupedTech = useMemo(() => {
    const groups = {};
    for (const tech of analysis?.technologies || []) {
      groups[tech.category] = [...(groups[tech.category] || []), tech];
    }
    return groups;
  }, [analysis]);

  useEffect(() => {
    if (analysis?.file_tree?.length) {
      setExpandedPaths(collectFolderPaths(analysis.file_tree));
    }
  }, [analysis?.id, analysis?.file_tree]);

  const togglePath = (path) => {
    setExpandedPaths((current) => {
      const next = new Set(current);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  };

  const allFolderPaths = useMemo(() => collectFolderPaths(analysis?.file_tree || []), [analysis?.file_tree]);

  if (loading) {
    return (
      <div className="mx-auto max-w-6xl p-6">
        <CandidateNavigation />
        <div className="glass-card flex h-64 items-center justify-center">
          <Loader2 className="h-8 w-8 animate-spin text-brand-400" />
        </div>
      </div>
    );
  }

  if (error || !analysis || !['COMPLETED', 'COMPLETED_WITHOUT_AI'].includes(analysis.status)) {
    return (
      <div className="mx-auto max-w-6xl p-6">
        <CandidateNavigation />
        <div className="glass-card p-8">
          <h1 className="text-2xl font-semibold text-white">Project understanding is not ready</h1>
          <p className="mt-3 text-sm text-zinc-400">{error || 'Start or finish project analysis before opening this page.'}</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to={`/candidate/projects/${projectId}`} className="inline-flex items-center text-brand-400 hover:text-brand-300">
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Project Details
            </Link>
            <Link to="/candidate/projects/understanding" className="rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-700">
              Choose Another Project
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const narrative = analysis.ai_narrative;

  return (
    <div className="project-understanding-page candidate-fixed-workspace mx-auto flex max-w-7xl flex-col overflow-hidden px-3 pb-3 pt-0 sm:px-4 lg:px-5">
      <CandidateNavigation />
      <div className="mb-3 flex shrink-0 flex-wrap gap-3">
        <Link to={`/candidate/projects/${projectId}`} className="inline-flex items-center text-sm text-zinc-400 hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Project Details
        </Link>
        <Link to="/candidate/projects" className="inline-flex items-center text-sm text-zinc-400 hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          My Projects
        </Link>
      </div>

      <header className="mb-3 shrink-0">
        <h1 className="truncate text-3xl font-bold text-white">{analysis.project_name}</h1>
        <p className="mt-2 line-clamp-2 max-w-4xl text-sm text-zinc-400">{narrative?.overview || analysis.project_summary}</p>
      </header>

      <ResizablePanelGroup
        storageKey="candidate_project_understanding_panel_widths"
        panels={[
          { default: 320, min: 260, max: 430 },
          { default: 680, min: 480, fluid: true },
          { default: 300, min: 280, max: 440 },
        ]}
        className="min-h-0 flex-1 gap-3 overflow-hidden xl:grid-cols-[320px_minmax(0,1fr)_300px]"
      >
        <aside className="min-h-0 min-w-0 space-y-3 overflow-y-auto pr-1">
          <nav className="glass-card p-2">
            {sections.map((section) => (
              <button
                key={section}
                type="button"
                onClick={() => setActiveSection(section)}
                className={`block w-full rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${activeSection === section ? 'bg-brand-500/15 text-brand-300' : 'text-zinc-400 hover:bg-zinc-800 hover:text-white'}`}
              >
                {section}
              </button>
            ))}
          </nav>
          <Card title="Project Tree">
            <div className="mb-3 flex items-center rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2">
              <Search className="mr-2 h-4 w-4 text-zinc-500" />
              <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search files" className="w-full bg-transparent text-sm text-zinc-200 outline-none" />
            </div>
            <div className="mb-3 flex gap-2">
              <button type="button" onClick={() => setExpandedPaths(new Set(allFolderPaths))} className="rounded-md bg-zinc-900 px-2 py-1 text-xs text-zinc-300 hover:text-white">Expand all</button>
              <button type="button" onClick={() => setExpandedPaths(new Set())} className="rounded-md bg-zinc-900 px-2 py-1 text-xs text-zinc-300 hover:text-white">Collapse all</button>
            </div>
            <div className="max-h-[60vh] min-w-0 overflow-auto rounded-lg border border-zinc-800 bg-zinc-950/40 p-2">
              {analysis.file_tree.map((node) => (
                <TreeNode key={node.relative_path} node={node} query={query} onSelect={setSelectedNode} expanded={expandedPaths} onToggle={togglePath} />
              ))}
            </div>
            {analysis.warnings?.some((warning) => warning.toLowerCase().includes('tree node limit')) && (
              <p className="mt-3 rounded-lg border border-amber-500/20 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">The tree was truncated by backend safety limits.</p>
            )}
            {selectedNode && (
              <div className="mt-4 rounded-lg bg-zinc-900 p-3 text-sm text-zinc-400">
                <p className="font-medium text-zinc-200">{selectedNode.relative_path}</p>
                <p>{selectedNode.file_category || 'File'}</p>
                {selectedNode.reason && <p className="mt-1">{selectedNode.reason}</p>}
              </div>
            )}
          </Card>
        </aside>

        <main className="min-h-0 min-w-0 space-y-5 overflow-y-auto pr-1">
          {activeSection === 'Overview' && (
            <Card title="Overview">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Project Type</p><p className="mt-1 text-zinc-100">{analysis.project_type}</p></div>
                <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Primary Language</p><p className="mt-1 text-zinc-100">{analysis.primary_language || 'Unknown'}</p></div>
                <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Analysed Files</p><p className="mt-1 text-zinc-100">{analysis.statistics?.analysed_files || 0}</p></div>
                <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Analysis Mode</p><p className="mt-1 text-zinc-100">{statusLabel(analysis.status)}</p></div>
              </div>
              <p className="mt-5 text-sm leading-6 text-zinc-300">{narrative?.problem_solved || analysis.project_summary}</p>
              {narrative?.target_users && <p className="mt-3 text-sm leading-6 text-zinc-400">Target users: {narrative.target_users}</p>}
            </Card>
          )}

          {activeSection === 'Architecture' && (
            <Card title="Architecture">
              <div className="grid gap-4 md:grid-cols-2">
                {analysis.architecture_components.map((component) => (
                  <div key={component.id} className="rounded-lg border border-zinc-800 bg-zinc-900/70 p-4">
                    <Network className="mb-3 h-5 w-5 text-brand-400" />
                    <h3 className="font-semibold text-white">{component.name}</h3>
                    <p className="mt-2 text-sm text-zinc-400">{component.description}</p>
                    <p className="mt-3 text-xs text-zinc-500">Connects to: {component.connects_to.join(', ') || 'None detected'}</p>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {activeSection === 'Project Tree' && (
            <Card title="Project Tree">
              <p className="text-sm text-zinc-400">Use the tree on the left to inspect important folders and files. Source code is intentionally not displayed in this phase.</p>
            </Card>
          )}

          {activeSection === 'Tech Stack' && (
            <Card title="Tech Stack">
              <div className="space-y-5">
                {Object.entries(groupedTech).map(([category, techs]) => (
                  <div key={category}>
                    <h3 className="mb-2 font-medium text-zinc-200">{category}</h3>
                    <div className="grid gap-3 md:grid-cols-2">
                      {techs.map((tech) => (
                        <div key={`${category}-${tech.name}`} className="rounded-lg bg-zinc-900 p-4">
                          <div className="flex items-center justify-between gap-3"><span className="font-medium text-white">{tech.name}</span><StatusBadge status={tech.confidence} /></div>
                          <p className="mt-2 text-sm text-zinc-400">{tech.reason}</p>
                          <p className="mt-2 text-xs text-zinc-500">{tech.evidence_paths.join(', ')}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {activeSection === 'APIs' && (
            <Card title="Detected APIs">
              {analysis.api_endpoints.length === 0 ? <p className="text-sm text-zinc-400">No API endpoints were detected.</p> : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="text-zinc-500"><tr><th className="p-2">Method</th><th className="p-2">Route</th><th className="p-2">Handler</th><th className="p-2">File</th><th className="p-2">Confidence</th></tr></thead>
                    <tbody>{analysis.api_endpoints.map((endpoint, index) => <tr key={`${endpoint.route}-${index}`} className="border-t border-zinc-800"><td className="p-2 text-brand-300">{endpoint.method}</td><td className="p-2 text-zinc-100">{endpoint.route}</td><td className="p-2 text-zinc-400">{endpoint.handler || 'Unknown'}</td><td className="p-2 text-zinc-400">{endpoint.source_file}</td><td className="p-2 text-zinc-400">{endpoint.confidence}</td></tr>)}</tbody>
                  </table>
                </div>
              )}
            </Card>
          )}

          {activeSection === 'Data and Services' && (
            <Card title="Data and Services">
              <p className="text-sm text-zinc-400">Database technologies: {analysis.database_technologies.join(', ') || 'None detected'}</p>
              <p className="mt-3 text-sm text-zinc-400">AI/external services: {analysis.external_services.join(', ') || 'None detected'}</p>
            </Card>
          )}

          {activeSection === 'Feature Flows' && (
            <Card title="Feature Flows">
              <div className="space-y-4">
                {analysis.feature_flows.map((flow) => (
                  <div key={flow.name} className="rounded-lg bg-zinc-900 p-4">
                    <h3 className="font-medium text-white">{flow.name}</h3>
                    <div className="mt-3 flex flex-col gap-2">
                      {flow.steps.map((step, index) => <div key={step} className="rounded-md bg-zinc-950 px-3 py-2 text-sm text-zinc-300">{index + 1}. {step}</div>)}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {activeSection === 'Interview View' && (
            <Card title="Interview View">
              <div className="space-y-4 text-sm leading-6 text-zinc-300">
                <p>{narrative?.architecture_explanation || analysis.project_summary}</p>
                <div><h3 className="font-medium text-white">Talking Points</h3><ul className="mt-2 list-disc space-y-1 pl-5">{(narrative?.likely_interview_talking_points || ['Explain the detected architecture, technology choices, API routes, and limitations shown in this analysis.']).map((item) => <li key={item}>{item}</li>)}</ul></div>
                <div><h3 className="font-medium text-white">Limitations</h3><ul className="mt-2 list-disc space-y-1 pl-5">{(narrative?.project_limitations || analysis.warnings || []).map((item) => <li key={item}>{item}</li>)}</ul></div>
                <div><h3 className="font-medium text-white">Learning Order</h3><ul className="mt-2 list-disc space-y-1 pl-5">{(narrative?.recommended_learning_order || ['Start with entry points, then routes, services, database usage, and deployment/configuration files.']).map((item) => <li key={item}>{item}</li>)}</ul></div>
              </div>
            </Card>
          )}
        </main>

        <aside className="min-h-0 min-w-0 space-y-4 overflow-y-auto pr-1">
          <Card title="Key Technologies">
            <div className="flex flex-wrap gap-2">
              {analysis.technologies.slice(0, 12).map((tech) => <span key={tech.name} className="rounded-full bg-zinc-900 px-3 py-1 text-xs text-zinc-300">{tech.name}</span>)}
            </div>
          </Card>
          <Card title="Warnings">
            {analysis.warnings.length === 0 ? <p className="text-sm text-zinc-500">No scanner warnings.</p> : <ul className="max-h-[44vh] list-disc space-y-2 overflow-y-auto pl-5 pr-2 text-sm text-zinc-400">{analysis.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
          </Card>
          <Card title="Important Files">
            <div className="space-y-2">
              {analysis.important_files.slice(0, 8).map((file) => <div key={file.relative_path} className="rounded-md bg-zinc-900 px-3 py-2 text-xs text-zinc-400"><Code2 className="mr-2 inline h-3 w-3" />{file.relative_path}</div>)}
            </div>
          </Card>
        </aside>
      </ResizablePanelGroup>
    </div>
  );
}
