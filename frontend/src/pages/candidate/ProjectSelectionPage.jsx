import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, BrainCircuit, Code2, FolderGit2, GraduationCap, Loader2, MessagesSquare, Network, Search } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { listCandidateProjects } from '../../lib/candidateProjectsApi';

const selectorConfigs = {
  understanding: {
    title: 'Project Understanding',
    description: 'Choose an analysed project to review overview, architecture, APIs, feature flows, important files, and project tree.',
    icon: Code2,
    emptyMessage: 'Upload or import a project before opening Project Understanding.',
    destination: (projectId) => `/candidate/projects/${projectId}/understanding`,
    requiresAnalysis: true,
    unavailableLabel: 'Complete Analysis First',
  },
  learning: {
    title: 'Guided Learning',
    description: 'Choose a project to generate or continue guided lessons and knowledge checks.',
    icon: GraduationCap,
    emptyMessage: 'Upload or import a project before generating a guided learning path.',
    destination: (projectId) => `/candidate/projects/${projectId}/learn`,
    requiresAnalysis: false,
    unavailableLabel: 'Analysis Required In Learning',
  },
  architecture: {
    title: 'Architecture Diagrams',
    description: 'Choose an analysed project to generate grounded interactive architecture diagrams.',
    icon: Network,
    emptyMessage: 'Upload or import a project before generating architecture diagrams.',
    destination: (projectId) => `/candidate/projects/${projectId}/architecture`,
    requiresAnalysis: true,
    unavailableLabel: 'Complete Analysis First',
  },
  codebaseSearch: {
    title: 'AI Codebase Search',
    description: 'Choose an analysed project to ask evidence-grounded questions about files, APIs, database models, feature flows, and implementation logic.',
    icon: Search,
    emptyMessage: 'Upload or import a project before searching its codebase.',
    destination: (projectId) => `/candidate/projects/${projectId}/codebase-search`,
    requiresAnalysis: true,
    unavailableLabel: 'Complete Analysis First',
  },
  interviewQuestions: {
    title: 'Interview Questions',
    description: 'Choose an analysed project to generate grounded code-to-interview practice questions.',
    icon: MessagesSquare,
    emptyMessage: 'Upload or import a project before generating interview questions.',
    destination: (projectId) => `/candidate/projects/${projectId}/interview-questions`,
    requiresAnalysis: true,
    unavailableLabel: 'Complete Analysis First',
  },
  resumeOptimizer: {
    title: 'Resume Project Optimizer',
    description: 'Choose an analysed project to convert real project evidence into truthful resume-ready content.',
    icon: GraduationCap,
    emptyMessage: 'Upload or import a project before optimizing it for your resume.',
    destination: (projectId) => `/candidate/projects/${projectId}/resume-optimizer`,
    requiresAnalysis: true,
    unavailableLabel: 'Complete Analysis First',
  },
  mentor: {
    title: 'AI Mentor',
    description: 'Choose an analysed project for evidence-grounded architecture, API, file, and interview explanations.',
    icon: BrainCircuit,
    emptyMessage: 'Upload or import a project before opening AI Mentor project mode.',
    destination: (projectId) => `/candidate/mentor?mode=project&projectId=${projectId}`,
    requiresAnalysis: true,
    unavailableLabel: 'Complete Analysis First',
  },
  interview: {
    title: 'Project Interview',
    description: 'Choose an analysed project to start or continue a project-based interview.',
    icon: MessagesSquare,
    emptyMessage: 'Upload or import a project before starting a project-based interview.',
    destination: (projectId) => `/candidate/projects/${projectId}/interview`,
    requiresAnalysis: true,
    unavailableLabel: 'Complete Analysis First',
  },
};

function statusLabel(status) {
  if (status === 'IMPORTING') return 'Importing';
  if (status === 'READY_FOR_ANALYSIS') return 'Ready for Analysis';
  if (status === 'ANALYZING') return 'Analyzing';
  if (status === 'ANALYZED') return 'Analyzed';
  if (status === 'ANALYSIS_FAILED') return 'Analysis Failed';
  if (status === 'FAILED') return 'Failed';
  return status || 'Unknown';
}

function formatDate(value) {
  if (!value) return 'Unknown';
  return new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' }).format(new Date(value));
}

function projectMatches(project, query) {
  if (!query.trim()) return true;
  const normalized = query.toLowerCase();
  return [project.name, project.source_type, project.primary_language, project.description]
    .filter(Boolean)
    .some((value) => String(value).toLowerCase().includes(normalized));
}

export default function ProjectSelectionPage({ type }) {
  const navigate = useNavigate();
  const config = selectorConfigs[type] || selectorConfigs.understanding;
  const Icon = config.icon;
  const [projects, setProjects] = useState([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedProjectId, setSelectedProjectId] = useState(() => localStorage.getItem('candidate_recent_project_id') || '');

  const loadProjects = async () => {
    setError('');
    setLoading(true);
    try {
      const data = await listCandidateProjects();
      setProjects(Array.isArray(data) ? data : []);
    } catch (requestError) {
      setError(requestError.message || 'Projects could not be loaded.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadProjects();
  }, []);

  const filteredProjects = useMemo(
    () => projects.filter((project) => projectMatches(project, query)),
    [projects, query]
  );

  const openProject = (project) => {
    localStorage.setItem('candidate_recent_project_id', project.id);
    setSelectedProjectId(project.id);
    navigate(config.destination(project.id));
  };

  return (
    <div className="mx-auto max-w-7xl p-6">
      <CandidateNavigation />
      <header className="mb-8">
        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-lg border border-brand-500/20 bg-brand-500/10 text-brand-300">
          <Icon className="h-6 w-6" />
        </div>
        <h1 className="text-3xl font-bold text-white">{config.title}</h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-zinc-400">{config.description}</p>
      </header>

      {loading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((item) => (
            <div key={item} className="glass-card p-5">
              <div className="h-5 w-2/3 animate-pulse rounded bg-zinc-800" />
              <div className="mt-4 h-4 w-1/2 animate-pulse rounded bg-zinc-800" />
              <div className="mt-6 grid grid-cols-2 gap-3">
                <div className="h-16 animate-pulse rounded-lg bg-zinc-900" />
                <div className="h-16 animate-pulse rounded-lg bg-zinc-900" />
              </div>
            </div>
          ))}
        </div>
      ) : error ? (
        <div className="glass-card p-8">
          <h2 className="text-xl font-semibold text-white">Projects could not be loaded</h2>
          <p className="mt-3 text-sm text-zinc-400">{error}</p>
          <button type="button" onClick={loadProjects} className="mt-6 inline-flex items-center rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">
            Retry
          </button>
        </div>
      ) : projects.length === 0 ? (
        <div className="glass-card p-10 text-center">
          <FolderGit2 className="mx-auto mb-4 h-12 w-12 text-zinc-600" />
          <h2 className="text-xl font-semibold text-white">No projects available</h2>
          <p className="mx-auto mt-3 max-w-xl text-sm leading-6 text-zinc-400">{config.emptyMessage}</p>
          <Link to="/candidate/projects" className="mt-6 inline-flex items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600">
            Go to My Projects
            <ArrowRight className="ml-2 h-4 w-4" />
          </Link>
        </div>
      ) : (
        <>
          <div className="mb-5 flex items-center rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2">
            <Search className="mr-2 h-4 w-4 shrink-0 text-zinc-500" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search projects"
              className="w-full bg-transparent text-sm text-zinc-200 outline-none"
            />
          </div>

          {filteredProjects.length === 0 ? (
            <div className="glass-card p-8 text-center text-sm text-zinc-400">No projects match your search.</div>
          ) : (
            <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
              {filteredProjects.map((project) => {
                const analysisReady = project.status === 'ANALYZED';
                const disabled = config.requiresAnalysis && !analysisReady;
                return (
                  <article key={project.id} className={`glass-card flex min-w-0 flex-col p-5 ${selectedProjectId === project.id ? 'ring-1 ring-brand-500/40' : ''}`}>
                    <div className="mb-4 flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <h2 className="line-clamp-2 break-words text-lg font-semibold text-white">{project.name}</h2>
                        <p className="mt-1 text-xs uppercase tracking-wide text-zinc-500">{project.source_type || 'Project'}</p>
                      </div>
                      <StatusBadge status={statusLabel(project.status)} />
                    </div>
                    <div className="grid grid-cols-2 gap-3 text-sm">
                      <div className="rounded-lg bg-zinc-900/70 p-3">
                        <p className="text-zinc-500">Language</p>
                        <p className="mt-1 truncate font-medium text-zinc-200">{project.primary_language || 'Unknown'}</p>
                      </div>
                      <div className="rounded-lg bg-zinc-900/70 p-3">
                        <p className="text-zinc-500">Updated</p>
                        <p className="mt-1 truncate font-medium text-zinc-200">{formatDate(project.updated_at || project.created_at)}</p>
                      </div>
                    </div>
                    {disabled && (
                      <p className="mt-4 rounded-lg border border-amber-500/20 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                        Run project analysis from Project Details before opening this module.
                      </p>
                    )}
                    <button
                      type="button"
                      onClick={() => (disabled ? navigate(`/candidate/projects/${project.id}`) : openProject(project))}
                      className={`mt-5 inline-flex w-full items-center justify-center rounded-lg px-4 py-2.5 text-sm font-medium transition-colors ${disabled ? 'bg-zinc-800 text-zinc-200 hover:bg-zinc-700' : 'bg-brand-500 text-white hover:bg-brand-600'}`}
                    >
                      {disabled ? config.unavailableLabel : 'Continue'}
                      <ArrowRight className="ml-2 h-4 w-4" />
                    </button>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
