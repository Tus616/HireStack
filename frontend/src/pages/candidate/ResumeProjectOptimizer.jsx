import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Clipboard, Download, Loader2, RefreshCcw, Save, Trash2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { getCandidateProject } from '../../lib/candidateProjectsApi';
import {
  addResumeProjectMetric,
  deleteResumeProjectMetric,
  deleteResumeProjectVersion,
  exportResumeProjectVersion,
  generateResumeProjectVersion,
  getResumeProjectVersion,
  listResumeProjectVersions,
  updateResumeProjectVersion,
} from '../../lib/resumeProjectOptimizerApi';

const presets = [
  ['TWO_CONCISE', '2 concise bullets'],
  ['THREE_BALANCED', '3 balanced bullets'],
  ['FOUR_DETAILED', '4 detailed bullets'],
  ['TECHNICAL_INTERNSHIP', 'Technical internship style'],
  ['PRODUCT_IMPACT', 'Product-impact style'],
  ['BACKEND_FOCUSED', 'Backend-focused'],
  ['FRONTEND_FOCUSED', 'Frontend-focused'],
  ['FULL_STACK_FOCUSED', 'Full-stack-focused'],
  ['AI_ML_FOCUSED', 'AI/ML-focused'],
];

const tabs = [
  ['bullets', 'Resume Bullets'],
  ['summary', 'Project Summary'],
  ['interview', 'Interview Explanation'],
  ['readme', 'README Summary'],
  ['talking', 'Talking Points'],
  ['versions', 'Saved Versions'],
];

function errorAction(error, projectId) {
  if (error?.code === 'ANALYSIS_REQUIRED' || error?.code === 'ANALYSIS_IN_PROGRESS') {
    return <Link to={`/candidate/projects/${projectId}`} className="mt-3 inline-flex rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">Complete Analysis First</Link>;
  }
  return null;
}

function fullSection(version) {
  if (!version) return '';
  return [
    version.draft.one_line_summary,
    '',
    ...version.draft.bullets.map((bullet) => `- ${bullet.text}`),
    '',
    `Tech Stack: ${version.draft.tech_stack_line}`,
  ].join('\n');
}

export default function ResumeProjectOptimizer() {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [versions, setVersions] = useState([]);
  const [activeVersion, setActiveVersion] = useState(null);
  const [draft, setDraft] = useState(null);
  const [tab, setTab] = useState('bullets');
  const [preset, setPreset] = useState('THREE_BALANCED');
  const [contribution, setContribution] = useState({
    project_type: 'INDIVIDUAL',
    role: '',
    implemented_features: [],
    technologies_used: [],
    responsibilities: [],
    duration: '',
    project_status: 'PERSONAL',
    github_url: '',
    live_demo_url: '',
    portfolio_url: '',
  });
  const [metricForm, setMetricForm] = useState({ name: '', value: '', unit: '', explanation: '', evidence_note: '', candidate_confirmed: false });
  const [selectedMetricIds, setSelectedMetricIds] = useState([]);
  const [localMetrics, setLocalMetrics] = useState([]);
  const [focusArea, setFocusArea] = useState('');
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState(null);
  const generatingRef = useRef(false);
  const mountedRef = useRef(true);

  const quality = draft?.quality;
  const metrics = useMemo(() => {
    const byId = new Map();
    [...localMetrics, ...(activeVersion?.metrics || [])].forEach((metric) => byId.set(metric.id, metric));
    return Array.from(byId.values());
  }, [localMetrics, activeVersion]);

  const loadInitial = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [projectData, versionData] = await Promise.all([
        getCandidateProject(projectId),
        listResumeProjectVersions(projectId),
      ]);
      if (!mountedRef.current) return;
      setProject(projectData);
      setVersions(Array.isArray(versionData) ? versionData : []);
      if (versionData?.[0]?.id) {
        const detail = await getResumeProjectVersion(projectId, versionData[0].id);
        if (mountedRef.current) {
          setActiveVersion(detail);
          setDraft(detail.draft);
          setContribution(detail.contribution);
          setSelectedMetricIds((detail.metrics || []).map((metric) => metric.id));
        }
      }
    } catch (requestError) {
      if (mountedRef.current) setError(requestError);
    } finally {
      if (mountedRef.current) setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    mountedRef.current = true;
    loadInitial();
    return () => {
      mountedRef.current = false;
      generatingRef.current = false;
    };
  }, [loadInitial]);

  const refreshVersions = async (version = null) => {
    const data = await listResumeProjectVersions(projectId);
    if (mountedRef.current) setVersions(Array.isArray(data) ? data : []);
    if (version && mountedRef.current) {
      setActiveVersion(version);
      setDraft(version.draft);
      setContribution(version.contribution);
      setSelectedMetricIds((version.metrics || []).map((metric) => metric.id));
      setDirty(false);
    }
  };

  const updateContributionList = (field, value) => {
    setContribution((current) => ({ ...current, [field]: value.split(',').map((item) => item.trim()).filter(Boolean) }));
  };

  const generate = async (force = false) => {
    if (generatingRef.current) return;
    generatingRef.current = true;
    setGenerating(true);
    setError(null);
    try {
      const response = await generateResumeProjectVersion(projectId, {
        bullet_preset: preset,
        contribution,
        metric_ids: selectedMetricIds,
        focus_area: focusArea || null,
        force,
      });
      await refreshVersions(response);
    } catch (requestError) {
      setError(requestError);
    } finally {
      generatingRef.current = false;
      setGenerating(false);
    }
  };

  const openVersion = async (versionId) => {
    setError(null);
    try {
      const detail = await getResumeProjectVersion(projectId, versionId);
      setActiveVersion(detail);
      setDraft(detail.draft);
      setContribution(detail.contribution);
      setSelectedMetricIds((detail.metrics || []).map((metric) => metric.id));
      setDirty(false);
    } catch (requestError) {
      setError(requestError);
    }
  };

  const saveVersion = async () => {
    if (!activeVersion?.id || !draft) return;
    setSaving(true);
    setError(null);
    try {
      const response = await updateResumeProjectVersion(projectId, activeVersion.id, {
        title: activeVersion.title,
        draft,
      });
      await refreshVersions(response);
    } catch (requestError) {
      setError(requestError);
    } finally {
      setSaving(false);
    }
  };

  const removeVersion = async (versionId) => {
    setError(null);
    try {
      await deleteResumeProjectVersion(projectId, versionId);
      if (activeVersion?.id === versionId) {
        setActiveVersion(null);
        setDraft(null);
      }
      await refreshVersions();
    } catch (requestError) {
      setError(requestError);
    }
  };

  const saveMetric = async () => {
    setError(null);
    try {
      const metric = await addResumeProjectMetric(projectId, metricForm);
      setLocalMetrics((current) => [metric, ...current]);
      setSelectedMetricIds((current) => [...new Set([...current, metric.id])]);
      setMetricForm({ name: '', value: '', unit: '', explanation: '', evidence_note: '', candidate_confirmed: false });
    } catch (requestError) {
      setError(requestError);
    }
  };

  const removeMetric = async (metricId) => {
    try {
      await deleteResumeProjectMetric(projectId, metricId);
      setLocalMetrics((current) => current.filter((metric) => metric.id !== metricId));
      setSelectedMetricIds((current) => current.filter((id) => id !== metricId));
    } catch (requestError) {
      setError(requestError);
    }
  };

  const exportVersion = async (format) => {
    if (!activeVersion?.id) return;
    try {
      const exported = await exportResumeProjectVersion(projectId, { version_id: activeVersion.id, export_format: format, include_metrics: true });
      await navigator.clipboard?.writeText(exported.content);
    } catch (requestError) {
      setError(requestError);
    }
  };

  const setDraftField = (field, value) => {
    setDraft((current) => ({ ...current, [field]: value }));
    setDirty(true);
  };

  const setBulletText = (bulletId, text) => {
    setDraft((current) => ({ ...current, bullets: current.bullets.map((bullet) => bullet.id === bulletId ? { ...bullet, text } : bullet) }));
    setDirty(true);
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
    <div className="mx-auto max-w-7xl p-4 sm:p-6">
      <CandidateNavigation />
      <div className="mb-6 flex flex-col gap-3">
        <Link to={`/candidate/projects/${projectId}`} className="inline-flex w-fit items-center text-sm text-zinc-400 hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Project Details
        </Link>
        {error && (
          <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
            <p>{error.message || 'Resume Project Optimizer is unavailable.'}</p>
            {errorAction(error, projectId)}
          </div>
        )}
      </div>

      <header className="mb-6 grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div>
          <StatusBadge status="Available" />
          <h1 className="mt-4 text-3xl font-bold text-white">Resume Project Optimizer</h1>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-zinc-400">Turn an analysed project into truthful, ATS-friendly resume content grounded only in verified project evidence and candidate-confirmed details.</p>
        </div>
        <div className="glass-card p-5">
          <p className="text-sm text-zinc-500">Project</p>
          <h2 className="mt-1 line-clamp-2 text-lg font-semibold text-white">{project?.name || 'Project'}</h2>
          {quality && <p className="mt-4 text-sm text-zinc-400">Editing quality: <span className="font-semibold text-brand-300">{Math.round(quality.score)}/100</span></p>}
          {dirty && <StatusBadge status="Unsaved Changes" />}
        </div>
      </header>

      <section className="mb-6 grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="glass-card p-5">
          <h2 className="text-lg font-semibold text-white">Candidate Contribution</h2>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            <select value={contribution.project_type} onChange={(event) => setContribution({ ...contribution, project_type: event.target.value })} className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200">
              <option value="INDIVIDUAL">Individual project</option>
              <option value="TEAM">Team project</option>
            </select>
            <input value={contribution.role || ''} onChange={(event) => setContribution({ ...contribution, role: event.target.value })} placeholder="Your role" className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200" />
            <input value={(contribution.implemented_features || []).join(', ')} onChange={(event) => updateContributionList('implemented_features', event.target.value)} placeholder="Features you personally implemented" className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200 md:col-span-2" />
            <input value={(contribution.technologies_used || []).join(', ')} onChange={(event) => updateContributionList('technologies_used', event.target.value)} placeholder="Technologies you personally used" className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200" />
            <input value={contribution.duration || ''} onChange={(event) => setContribution({ ...contribution, duration: event.target.value })} placeholder="Duration" className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200" />
            <select value={contribution.project_status} onChange={(event) => setContribution({ ...contribution, project_status: event.target.value })} className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200">
              {['ACADEMIC', 'PERSONAL', 'HACKATHON', 'INTERNSHIP', 'PRODUCTION'].map((item) => <option key={item} value={item}>{item.replaceAll('_', ' ')}</option>)}
            </select>
            <input value={focusArea} onChange={(event) => setFocusArea(event.target.value)} placeholder="Optional focus area" className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200" />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {presets.map(([key, label]) => (
              <button key={key} type="button" onClick={() => setPreset(key)} className={`rounded-full border px-3 py-1 text-xs ${preset === key ? 'border-brand-500/40 bg-brand-500/10 text-brand-300' : 'border-zinc-800 text-zinc-400 hover:text-white'}`}>
                {label}
              </button>
            ))}
          </div>
          <button type="button" onClick={() => generate(false)} disabled={generating} className="mt-5 inline-flex items-center rounded-lg bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-60">
            {generating ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <RefreshCcw className="mr-2 h-4 w-4" />}
            Generate
          </button>
        </div>

        <aside className="glass-card p-5">
          <h2 className="text-lg font-semibold text-white">Confirmed Metrics</h2>
          <p className="mt-2 text-xs leading-5 text-zinc-500">Only candidate-confirmed metrics can appear, and they are labelled as candidate-provided.</p>
          <div className="mt-4 space-y-2">
            <input value={metricForm.name} onChange={(event) => setMetricForm({ ...metricForm, name: event.target.value })} placeholder="Metric name" className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200" />
            <div className="grid grid-cols-2 gap-2">
              <input value={metricForm.value} onChange={(event) => setMetricForm({ ...metricForm, value: event.target.value })} placeholder="Value" className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200" />
              <input value={metricForm.unit} onChange={(event) => setMetricForm({ ...metricForm, unit: event.target.value })} placeholder="Unit" className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200" />
            </div>
            <input value={metricForm.evidence_note} onChange={(event) => setMetricForm({ ...metricForm, evidence_note: event.target.value })} placeholder="Evidence/source note" className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200" />
            <label className="flex items-start gap-2 text-xs text-zinc-400">
              <input type="checkbox" checked={metricForm.candidate_confirmed} onChange={(event) => setMetricForm({ ...metricForm, candidate_confirmed: event.target.checked })} className="mt-0.5" />
              I confirm this metric is accurate and candidate-provided.
            </label>
            <button type="button" onClick={saveMetric} disabled={!metricForm.name || !metricForm.value || !metricForm.candidate_confirmed} className="w-full rounded-lg bg-zinc-800 px-3 py-2 text-sm text-zinc-200 hover:bg-zinc-700 disabled:opacity-50">Add verified metric</button>
          </div>
          <div className="mt-4 space-y-2">
            {metrics.map((metric) => (
              <div key={metric.id} className="rounded-lg bg-zinc-900 p-3 text-xs text-zinc-400">
                <label className="flex items-start gap-2">
                  <input type="checkbox" checked={selectedMetricIds.includes(metric.id)} onChange={(event) => setSelectedMetricIds((current) => event.target.checked ? [...new Set([...current, metric.id])] : current.filter((id) => id !== metric.id))} />
                  <span><span className="font-medium text-zinc-200">{metric.name}</span>: {metric.value}{metric.unit ? ` ${metric.unit}` : ''}</span>
                </label>
                <button type="button" onClick={() => removeMetric(metric.id)} className="mt-2 text-red-300">Remove</button>
              </div>
            ))}
          </div>
        </aside>
      </section>

      <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)_300px]">
        <aside className="glass-card h-fit p-3">
          <div className="space-y-1">
            {tabs.map(([key, label]) => (
              <button key={key} type="button" onClick={() => setTab(key)} className={`w-full rounded-lg px-3 py-2 text-left text-sm ${tab === key ? 'bg-brand-500/15 text-brand-300' : 'text-zinc-400 hover:bg-zinc-900 hover:text-white'}`}>{label}</button>
            ))}
          </div>
        </aside>

        <main className="glass-card min-w-0 p-5">
          {!draft ? (
            <div className="py-16 text-center text-sm text-zinc-500">Generate a resume project draft to begin editing.</div>
          ) : (
            <div className="space-y-5">
              {tab === 'bullets' && draft.bullets.map((bullet) => (
                <div key={bullet.id} className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
                  <textarea value={bullet.text} onChange={(event) => setBulletText(bullet.id, event.target.value)} rows={3} className="w-full resize-y rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm leading-6 text-zinc-100" />
                  <button type="button" onClick={() => navigator.clipboard?.writeText(bullet.text)} className="mt-3 inline-flex items-center text-xs text-brand-300"><Clipboard className="mr-1 h-3 w-3" /> Copy bullet</button>
                </div>
              ))}
              {tab === 'summary' && (
                <>
                  <label className="block text-sm text-zinc-300">One-line summary<textarea value={draft.one_line_summary} onChange={(event) => setDraftField('one_line_summary', event.target.value)} rows={3} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" /></label>
                  <label className="block text-sm text-zinc-300">Short description<textarea value={draft.short_description} onChange={(event) => setDraftField('short_description', event.target.value)} rows={5} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" /></label>
                  <label className="block text-sm text-zinc-300">Tech-stack line<textarea value={draft.tech_stack_line} onChange={(event) => setDraftField('tech_stack_line', event.target.value)} rows={2} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" /></label>
                </>
              )}
              {tab === 'interview' && (
                <>
                  <label className="block text-sm text-zinc-300">HR-friendly explanation<textarea value={draft.hr_friendly_explanation} onChange={(event) => setDraftField('hr_friendly_explanation', event.target.value)} rows={5} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" /></label>
                  <label className="block text-sm text-zinc-300">Technical interviewer explanation<textarea value={draft.technical_interviewer_explanation} onChange={(event) => setDraftField('technical_interviewer_explanation', event.target.value)} rows={6} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" /></label>
                </>
              )}
              {tab === 'readme' && <label className="block text-sm text-zinc-300">GitHub README summary<textarea value={draft.github_readme_summary} onChange={(event) => setDraftField('github_readme_summary', event.target.value)} rows={8} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" /></label>}
              {tab === 'talking' && (
                <>
                  <label className="block text-sm text-zinc-300">Project talking points<textarea value={(draft.talking_points || []).join('\n')} onChange={(event) => setDraftField('talking_points', event.target.value.split('\n').filter(Boolean))} rows={7} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" /></label>
                  <label className="block text-sm text-zinc-300">Improvement suggestions<textarea value={(draft.improvement_suggestions || []).join('\n')} onChange={(event) => setDraftField('improvement_suggestions', event.target.value.split('\n').filter(Boolean))} rows={5} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" /></label>
                </>
              )}
              {tab === 'versions' && (
                <div className="space-y-3">
                  {versions.length === 0 ? <p className="text-sm text-zinc-500">No saved versions yet.</p> : versions.map((version) => (
                    <div key={version.id} className={`rounded-lg p-4 ${activeVersion?.id === version.id ? 'bg-brand-500/10' : 'bg-zinc-900'}`}>
                      <button type="button" onClick={() => openVersion(version.id)} className="block w-full text-left">
                        <p className="font-medium text-white">{version.title}</p>
                        <p className="mt-1 text-xs text-zinc-500">{version.bullet_count} bullets · quality {Math.round(version.quality_score)}/100</p>
                      </button>
                      <button type="button" onClick={() => removeVersion(version.id)} className="mt-2 inline-flex items-center text-xs text-red-300"><Trash2 className="mr-1 h-3 w-3" /> Delete</button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </main>

        <aside className="space-y-4">
          <section className="glass-card p-5">
            <h2 className="text-lg font-semibold text-white">ATS Quality</h2>
            {quality ? (
              <div className="mt-3 space-y-3 text-sm">
                <p className="text-brand-300">{Math.round(quality.score)}/100 editing-quality indicator</p>
                {quality.strengths.map((item) => <p key={item} className="text-zinc-300">{item}</p>)}
                {quality.warnings.map((item) => <p key={item} className="text-amber-200">{item}</p>)}
              </div>
            ) : <p className="mt-2 text-sm text-zinc-500">Generate content to see quality checks.</p>}
          </section>
          <section className="glass-card p-5">
            <h2 className="text-lg font-semibold text-white">Actions</h2>
            <div className="mt-4 space-y-2">
              <button type="button" onClick={saveVersion} disabled={!activeVersion || !dirty || saving} className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50"><Save className="mr-2 h-4 w-4" />Save Version</button>
              <button type="button" onClick={() => navigator.clipboard?.writeText(fullSection(activeVersion ? { ...activeVersion, draft } : null))} disabled={!draft} className="inline-flex w-full items-center justify-center rounded-lg bg-zinc-800 px-4 py-2 text-sm text-zinc-200 hover:bg-zinc-700 disabled:opacity-50"><Clipboard className="mr-2 h-4 w-4" />Copy Full Section</button>
              <button type="button" onClick={() => navigate('/candidate/playground', { state: { resumeProjectSection: fullSection(activeVersion ? { ...activeVersion, draft } : null), projectName: project?.name } })} disabled={!draft} className="inline-flex w-full items-center justify-center rounded-lg bg-zinc-800 px-4 py-2 text-sm text-zinc-200 hover:bg-zinc-700 disabled:opacity-50">Copy to Resume Playground</button>
              <button type="button" onClick={() => exportVersion('MARKDOWN')} disabled={!activeVersion} className="inline-flex w-full items-center justify-center rounded-lg bg-zinc-800 px-4 py-2 text-sm text-zinc-200 hover:bg-zinc-700 disabled:opacity-50"><Download className="mr-2 h-4 w-4" />Copy Markdown Export</button>
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
