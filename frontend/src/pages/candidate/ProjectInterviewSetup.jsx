import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2, Play } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { createProjectInterview, getCandidateProject, getLearningProgress, getProjectAnalysis } from '../../lib/candidateProjectsApi';

const difficulties = ['BEGINNER', 'INTERMEDIATE', 'ADVANCED'];
const counts = [5, 10, 15];
const styles = ['BALANCED', 'TECHNICAL_DEEP_DIVE', 'INTERVIEW_FRIENDLY', 'CHALLENGING'];

function supportedFocus(analysis) {
  const categories = new Set((analysis?.technologies || []).map((tech) => tech.category));
  const areas = ['FULL_PROJECT', 'ARCHITECTURE'];
  if (categories.has('Frontend')) areas.push('FRONTEND');
  if (categories.has('Backend') || analysis?.api_endpoints?.length) areas.push('BACKEND');
  if (analysis?.database_technologies?.length) areas.push('DATABASE');
  if (analysis?.important_files?.some((file) => file.category === 'Authentication/Security')) areas.push('SECURITY');
  if (categories.has('AI/ML')) areas.push('AI_ML');
  if (categories.has('Infrastructure')) areas.push('DEPLOYMENT');
  areas.push('INTERVIEW_WEAK_AREAS');
  return areas;
}

export default function ProjectInterviewSetup() {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [progress, setProgress] = useState(null);
  const [config, setConfig] = useState({ difficulty: 'INTERMEDIATE', focus_area: 'FULL_PROJECT', question_count: 5, style: 'BALANCED' });
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState('');
  const focusAreas = useMemo(() => supportedFocus(analysis), [analysis]);

  useEffect(() => {
    const load = async () => {
      try {
        setProject(await getCandidateProject(projectId));
        setAnalysis(await getProjectAnalysis(projectId));
        try { setProgress(await getLearningProgress(projectId)); } catch { setProgress(null); }
      } catch (requestError) {
        setError(requestError.message);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [projectId]);

  const start = async () => {
    setStarting(true);
    setError('');
    try {
      const session = await createProjectInterview(projectId, config);
      navigate(`/candidate/projects/${projectId}/interviews/${session.id}`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setStarting(false);
    }
  };

  if (loading) return <div className="mx-auto max-w-6xl p-6"><CandidateNavigation /><div className="glass-card flex h-64 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-brand-400" /></div></div>;

  return (
    <div className="mx-auto max-w-6xl p-6">
      <CandidateNavigation />
      <Link to={`/candidate/projects/${projectId}`} className="mb-6 inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />Back to Project Details</Link>
      {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <section className="glass-card p-6">
          <StatusBadge status="Available" />
          <h1 className="mt-4 text-4xl font-bold text-white">Project-Based Interview</h1>
          <p className="mt-3 max-w-3xl text-zinc-400">The interview will use your analysed project architecture, files, APIs, feature flows, and learning progress.</p>
          <div className="mt-6 grid gap-4 sm:grid-cols-2">
            <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Project</p><p className="mt-1 text-zinc-100">{project?.name}</p></div>
            <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Type</p><p className="mt-1 text-zinc-100">{analysis?.project_type}</p></div>
            <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Learning Progress</p><p className="mt-1 text-zinc-100">{progress ? `${Math.round(progress.overall_progress_percent)}%` : 'Not started'}</p></div>
            <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Technologies</p><p className="mt-1 text-zinc-100">{(analysis?.technologies || []).slice(0, 5).map((tech) => tech.name).join(', ') || 'Unknown'}</p></div>
          </div>
        </section>
        <aside className="glass-card p-6">
          <h2 className="text-xl font-semibold text-white">Configure</h2>
          <label className="mt-5 block text-sm text-zinc-400">Difficulty</label>
          <select value={config.difficulty} onChange={(e) => setConfig({ ...config, difficulty: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{difficulties.map((item) => <option key={item}>{item}</option>)}</select>
          <label className="mt-4 block text-sm text-zinc-400">Focus area</label>
          <select value={config.focus_area} onChange={(e) => setConfig({ ...config, focus_area: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{focusAreas.map((item) => <option key={item}>{item}</option>)}</select>
          <label className="mt-4 block text-sm text-zinc-400">Questions</label>
          <select value={config.question_count} onChange={(e) => setConfig({ ...config, question_count: Number(e.target.value) })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{counts.map((item) => <option key={item} value={item}>{item}</option>)}</select>
          <label className="mt-4 block text-sm text-zinc-400">Style</label>
          <select value={config.style} onChange={(e) => setConfig({ ...config, style: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{styles.map((item) => <option key={item}>{item}</option>)}</select>
          <button type="button" onClick={start} disabled={starting} className="mt-6 inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">{starting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Play className="mr-2 h-4 w-4" />}Start Interview</button>
        </aside>
      </div>
    </div>
  );
}
