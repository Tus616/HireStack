import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ExternalLink, Loader2, Play, RefreshCw, ShieldCheck } from 'lucide-react';
import { CandidateNavigation, CandidatePageHeader, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { getCandidateProject, getLearningPath, getProjectAnalysis, startProjectAnalysis } from '../../lib/candidateProjectsApi';

function statusLabel(status) {
  if (status === 'IMPORTING') return 'Importing';
  if (status === 'READY_FOR_ANALYSIS') return 'Ready for Analysis';
  if (status === 'ANALYZING') return 'Analyzing';
  if (status === 'ANALYZED') return 'Analyzed';
  if (status === 'ANALYSIS_FAILED') return 'Analysis Failed';
  if (status === 'FAILED') return 'Failed';
  return status || 'Unknown';
}

function formatBytes(bytes = 0) {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(value >= 10 || unitIndex === 0 ? 0 : 1)} ${units[unitIndex]}`;
}

function formatDate(value) {
  if (!value) return 'Unknown';
  return new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' }).format(new Date(value));
}

function minutesSince(value) {
  if (!value) return 0;
  const elapsed = Date.now() - new Date(value).getTime();
  return Math.max(0, Math.floor(elapsed / 60000));
}

export default function ProjectDetails() {
  const { projectId } = useParams();
  const [project, setProject] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [analysis, setAnalysis] = useState(null);
  const [analysisError, setAnalysisError] = useState('');
  const [startingAnalysis, setStartingAnalysis] = useState(false);
  const [learningPath, setLearningPath] = useState(null);
  const analysisStatus = analysis?.status;
  const startingAnalysisRef = useRef(false);
  const pollTimeoutRef = useRef(null);
  const pollInFlightRef = useRef(false);

  const clearAnalysisPoll = useCallback(() => {
    if (pollTimeoutRef.current) {
      window.clearTimeout(pollTimeoutRef.current);
      pollTimeoutRef.current = null;
    }
    pollInFlightRef.current = false;
  }, []);

  const loadProject = useCallback(async () => {
      setError('');
      try {
        const data = await getCandidateProject(projectId);
        setProject(data);
      } catch (requestError) {
        setError(requestError.response?.data?.detail || 'Unable to load this project.');
      } finally {
        setLoading(false);
      }
    }, [projectId]);

  const loadAnalysis = useCallback(async (quiet = false) => {
    if (!quiet) setAnalysisError('');
    try {
      const data = await getProjectAnalysis(projectId);
      setAnalysis(data);
      return data;
    } catch (requestError) {
      if (requestError.code === 'ANALYSIS_NOT_GENERATED') {
        setAnalysis(null);
        return null;
      }
      if (!quiet) setAnalysisError(requestError.message);
      return null;
    }
  }, [projectId]);

  const loadLearningPath = useCallback(async () => {
    try {
      const data = await getLearningPath(projectId);
      setLearningPath(data);
    } catch (requestError) {
      if (requestError.code !== 'LEARNING_NOT_GENERATED') {
        setAnalysisError(requestError.message);
      }
      setLearningPath(null);
    }
  }, [projectId]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const loadInitial = async () => {
      await Promise.allSettled([loadProject(), loadAnalysis(true), loadLearningPath()]);
      if (!cancelled) setLoading(false);
    };
    loadInitial();
    return () => {
      cancelled = true;
      clearAnalysisPoll();
    };
  }, [clearAnalysisPoll, loadAnalysis, loadLearningPath, loadProject]);

  useEffect(() => {
    const pollable = ['QUEUED', 'ANALYZING', 'IN_PROGRESS'].includes(analysisStatus);
    clearAnalysisPoll();
    if (!pollable) return undefined;

    let cancelled = false;
    const poll = async () => {
      if (cancelled || pollInFlightRef.current) return;
      pollInFlightRef.current = true;
      const next = await loadAnalysis(true);
      pollInFlightRef.current = false;

      if (cancelled) return;
      if (!next || ['FAILED', 'COMPLETED', 'COMPLETED_WITHOUT_AI'].includes(next.status)) {
        clearAnalysisPoll();
        if (next) {
          loadProject();
          loadLearningPath();
        }
        return;
      }
      if (['QUEUED', 'ANALYZING', 'IN_PROGRESS'].includes(next.status)) {
        pollTimeoutRef.current = window.setTimeout(poll, 2500);
      } else {
        clearAnalysisPoll();
      }
    };

    pollTimeoutRef.current = window.setTimeout(poll, 2500);
    return () => {
      cancelled = true;
      clearAnalysisPoll();
    };
  }, [analysisStatus, clearAnalysisPoll, loadAnalysis, loadLearningPath, loadProject]);

  const handleStartAnalysis = async (force = false) => {
    if (startingAnalysisRef.current) return;
    startingAnalysisRef.current = true;
    setStartingAnalysis(true);
    setAnalysisError('');
    try {
      await startProjectAnalysis(projectId, force);
      await loadProject();
      await loadAnalysis(true);
    } catch (requestError) {
      setAnalysisError(requestError.message);
    } finally {
      startingAnalysisRef.current = false;
      setStartingAnalysis(false);
    }
  };

  const analysisRunning = project?.status === 'ANALYZING' || ['QUEUED', 'ANALYZING', 'IN_PROGRESS'].includes(analysis?.status);
  const analysisUsable = project?.status === 'ANALYZED' || ['COMPLETED', 'COMPLETED_WITHOUT_AI'].includes(analysis?.status);
  const analysisElapsedMinutes = analysisRunning ? minutesSince(analysis?.updated_at || analysis?.created_at || project?.updated_at) : 0;

  return (
    <div className="mx-auto max-w-6xl p-6">
      <CandidateNavigation />
      <div className="mb-5 flex flex-wrap gap-3">
        <Link to="/candidate/projects" className="inline-flex items-center text-sm text-zinc-400 transition-colors hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to My Projects
        </Link>
        <Link to="/candidate" className="inline-flex items-center text-sm text-zinc-400 transition-colors hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Candidate Dashboard
        </Link>
      </div>

      {loading ? (
        <div className="glass-card flex h-64 items-center justify-center">
          <Loader2 className="h-8 w-8 animate-spin text-brand-400" />
        </div>
      ) : error ? (
        <div className="glass-card p-8">
          <h1 className="text-2xl font-semibold text-white">Project not available</h1>
          <p className="mt-3 text-sm text-zinc-400">{error}</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to="/candidate/projects" className="rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">
              Go to My Projects
            </Link>
            <Link to="/candidate/projects/understanding" className="rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-700">
              Choose Another Project
            </Link>
          </div>
        </div>
      ) : (
        <>
          <CandidatePageHeader title={project.name} subtitle={project.description || 'Project source imported into your candidate workspace.'} />

          <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
            <section className="glass-card p-6">
              <div className="mb-6 flex items-start justify-between gap-4">
                <div>
                  <h2 className="text-xl font-semibold text-white">Project Metadata</h2>
                  <p className="mt-1 text-sm text-zinc-500">Basic intake details only.</p>
                </div>
                <StatusBadge status={statusLabel(project.status)} />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-lg bg-zinc-900/70 p-4">
                  <p className="text-sm text-zinc-500">Source Type</p>
                  <p className="mt-1 font-medium text-zinc-100">{project.source_type}</p>
                </div>
                <div className="rounded-lg bg-zinc-900/70 p-4">
                  <p className="text-sm text-zinc-500">Primary Language</p>
                  <p className="mt-1 font-medium text-zinc-100">{project.primary_language || 'Unknown'}</p>
                </div>
                <div className="rounded-lg bg-zinc-900/70 p-4">
                  <p className="text-sm text-zinc-500">File Count</p>
                  <p className="mt-1 font-medium text-zinc-100">{project.file_count}</p>
                </div>
                <div className="rounded-lg bg-zinc-900/70 p-4">
                  <p className="text-sm text-zinc-500">Total Size</p>
                  <p className="mt-1 font-medium text-zinc-100">{formatBytes(project.total_size_bytes)}</p>
                </div>
                <div className="rounded-lg bg-zinc-900/70 p-4">
                  <p className="text-sm text-zinc-500">Created</p>
                  <p className="mt-1 font-medium text-zinc-100">{formatDate(project.created_at)}</p>
                </div>
                <div className="rounded-lg bg-zinc-900/70 p-4">
                  <p className="text-sm text-zinc-500">Updated</p>
                  <p className="mt-1 font-medium text-zinc-100">{formatDate(project.updated_at)}</p>
                </div>
              </div>

              {project.github_url && (
                <a
                  href={project.github_url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-5 inline-flex items-center text-sm font-medium text-brand-400 transition-colors hover:text-brand-300"
                >
                  {project.github_owner}/{project.github_repo}
                  <ExternalLink className="ml-2 h-4 w-4" />
                </a>
              )}
            </section>

            <aside className="glass-card p-6">
              <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-xl border border-brand-500/20 bg-brand-500/10 text-brand-400">
                <ShieldCheck className="h-6 w-6" />
              </div>
              <h2 className="text-xl font-semibold text-white">{analysisRunning ? 'Analysis in Progress' : analysisUsable ? 'Ready for the Next Phase' : 'Project Ready for Analysis'}</h2>
              <p className="mt-4 text-sm leading-6 text-zinc-400">
                Your project source has been imported successfully.
              </p>
              <p className="mt-4 text-sm leading-6 text-zinc-400">
                Open Project Understanding for the analysis view, or start guided learning to study this project through short lessons and knowledge checks.
              </p>
              {analysisError && (
                <div className="mt-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
                  {analysisError}
                </div>
              )}
              <div className="mt-6 space-y-3">
                {project.status === 'READY_FOR_ANALYSIS' && (
                  <button
                    type="button"
                    onClick={() => handleStartAnalysis(false)}
                    disabled={startingAnalysis}
                    className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white shadow-lg shadow-brand-500/20 transition-colors hover:bg-brand-600 disabled:opacity-50"
                  >
                    {startingAnalysis ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Play className="mr-2 h-4 w-4" />}
                    Start Project Analysis
                  </button>
                )}
                {analysisRunning && (
                  <div className="rounded-lg border border-blue-500/20 bg-blue-500/10 px-4 py-3 text-sm text-blue-200">
                    <Loader2 className="mr-2 inline h-4 w-4 animate-spin" />
                    Analysis is running. This may take a moment.
                    {analysisElapsedMinutes >= 2 && (
                      <p className="mt-2 text-xs text-blue-100">
                        This is taking longer than usual. The backend will mark stale analysis attempts as retryable instead of leaving them running forever.
                      </p>
                    )}
                  </div>
                )}
                {project.status === 'ANALYSIS_FAILED' && (
                  <button
                    type="button"
                    onClick={() => handleStartAnalysis(true)}
                    disabled={startingAnalysis}
                    className="inline-flex w-full items-center justify-center rounded-lg bg-red-600 px-5 py-3 text-sm font-medium text-white transition-colors hover:bg-red-700 disabled:opacity-50"
                  >
                    {startingAnalysis ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <RefreshCw className="mr-2 h-4 w-4" />}
                    Retry Analysis
                  </button>
                )}
                {analysisUsable && (
                  <>
                    <Link
                      to={`/candidate/projects/${project.id}/learn`}
                      className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white shadow-lg shadow-brand-500/20 transition-colors hover:bg-brand-600"
                    >
                      {learningPath ? 'Continue Learning' : 'Start Guided Learning'}
                    </Link>
                    <Link
                      to={`/candidate/projects/${project.id}/understanding`}
                      className="inline-flex w-full items-center justify-center rounded-lg border border-brand-500/20 bg-brand-500/10 px-5 py-3 text-sm font-medium text-brand-300 transition-colors hover:bg-brand-500/20"
                    >
                      Open Project Understanding
                    </Link>
                    <Link
                      to={`/candidate/mentor?mode=project&projectId=${project.id}`}
                      className="inline-flex w-full items-center justify-center rounded-lg border border-purple-500/20 bg-purple-500/10 px-5 py-3 text-sm font-medium text-purple-300 transition-colors hover:bg-purple-500/20"
                    >
                      Open AI Mentor
                    </Link>
                    <Link
                      to={`/candidate/projects/${project.id}/interview`}
                      className="inline-flex w-full items-center justify-center rounded-lg border border-blue-500/20 bg-blue-500/10 px-5 py-3 text-sm font-medium text-blue-300 transition-colors hover:bg-blue-500/20"
                    >
                      Start Project Interview
                    </Link>
                    <Link
                      to={`/candidate/projects/${project.id}/interviews`}
                      className="inline-flex w-full items-center justify-center rounded-lg border border-zinc-700 bg-zinc-900 px-5 py-3 text-sm font-medium text-zinc-200 transition-colors hover:bg-zinc-800"
                    >
                      View Interview History
                    </Link>
                  </>
                )}
              </div>
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
