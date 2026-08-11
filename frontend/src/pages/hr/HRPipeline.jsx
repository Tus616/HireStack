import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import HRShell from '../../components/hr/HRShell';
import { EmptyState, ErrorState, LoadingState, Pill } from '../../components/hr/HRShared';
import { formatJobLabel } from '../../lib/hrDisplay';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

const terminalStages = ['REJECTED', 'WITHDRAWN'];

export default function HRPipeline() {
  const { jobId } = useParams();
  const [jobs, setJobs] = useState([]);
  const [selectedJobId, setSelectedJobId] = useState(jobId || '');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [dragging, setDragging] = useState(null);
  const [targetStage, setTargetStage] = useState('');
  const [filters, setFilters] = useState({ search: '', minScore: '', maxScore: '', skills: '', hideEmpty: false });

  useEffect(() => { setSelectedJobId(jobId || ''); }, [jobId]);

  const loadJobs = useCallback(() => {
    hrApi.jobs().then((response) => {
      const nextJobs = response.jobs || [];
      setJobs(nextJobs);
      if (!selectedJobId && nextJobs[0]) setSelectedJobId(nextJobs[0].id);
    }).catch((err) => setError(errorMessage(err, 'Jobs could not be loaded.')));
  }, [selectedJobId]);

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    hrApi.pipeline(selectedJobId || undefined)
      .then(setData)
      .catch((err) => setError(errorMessage(err, 'Hiring Board could not be loaded.')))
      .finally(() => setLoading(false));
  }, [selectedJobId]);

  useEffect(loadJobs, [loadJobs]);
  useEffect(load, [load]);

  const selectedJob = jobs.find((job) => job.id === selectedJobId);
  const stages = useMemo(() => data?.stages || [], [data?.stages]);

  const visibleColumns = useMemo(() => {
    const search = filters.search.trim().toLowerCase();
    const skills = filters.skills.split(',').map((item) => item.trim().toLowerCase()).filter(Boolean);
    const minScore = filters.minScore === '' ? null : Number(filters.minScore);
    const maxScore = filters.maxScore === '' ? null : Number(filters.maxScore);
    const columns = {};
    stages.forEach((stage) => {
      const apps = (data?.columns?.[stage] || []).filter((app) => {
        const candidate = app.candidate || {};
        const score = app.ranking?.final_score;
        const haystack = [candidate.name, candidate.email, app.stage, ...(app.top_matched_skills || [])].filter(Boolean).join(' ').toLowerCase();
        if (search && !haystack.includes(search)) return false;
        if (minScore !== null && (score === undefined || score < minScore)) return false;
        if (maxScore !== null && (score === undefined || score > maxScore)) return false;
        if (skills.length && !skills.every((skill) => (candidate.skills || app.top_matched_skills || []).some((candidateSkill) => String(candidateSkill).toLowerCase().includes(skill)))) return false;
        return true;
      });
      if (!filters.hideEmpty || apps.length > 0) columns[stage] = apps;
    });
    return columns;
  }, [data?.columns, filters, stages]);

  const stageSummary = stages.map((stage) => ({ stage, count: data?.columns?.[stage]?.length || 0 }));

  const move = async (app, stage) => {
    if (stage === app.stage) return;
    if (terminalStages.includes(stage) && !window.confirm(`Move ${app.candidate?.name || 'candidate'} to ${stage}?`)) return;
    await hrApi.stage(app.job_id, app.id, { stage, note: 'Updated from HR Hiring Board.' });
    load();
  };

  const onDrop = async (stage) => {
    const app = dragging;
    setDragging(null);
    setTargetStage('');
    if (!app) return;
    try {
      await move(app, stage);
    } catch (err) {
      setError(errorMessage(err, 'Stage could not be updated.'));
    }
  };

  const hasAny = stages.some((stage) => (visibleColumns[stage] || []).length > 0);
  const chips = [
    filters.search && `Search: ${filters.search}`,
    filters.minScore && `Min score: ${filters.minScore}`,
    filters.maxScore && `Max score: ${filters.maxScore}`,
    filters.skills && `Skills: ${filters.skills}`,
    filters.hideEmpty && 'Hide empty stages',
  ].filter(Boolean);

  return (
    <HRShell title="Hiring Board" context={selectedJob ? formatJobLabel(selectedJob) : 'All jobs'}>
      <div className="flex min-h-[calc(100vh-7rem)] flex-col gap-4">
        <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4">
          <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
            <div className="min-w-0">
              <h2 className="text-lg font-semibold text-white">ATS Board</h2>
              <p className="mt-1 text-sm text-zinc-500">{selectedJob ? `${selectedJob.title} - ${selectedJob.public_job_id || 'Job ID pending'}` : 'Select a job to inspect its hiring board.'}</p>
            </div>
            <div className="grid flex-1 gap-3 sm:grid-cols-2 xl:max-w-5xl xl:grid-cols-6">
              <select value={selectedJobId} onChange={(event) => setSelectedJobId(event.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 xl:col-span-2">
                <option value="">All jobs</option>
                {jobs.map((job) => <option key={job.id} value={job.id}>{formatJobLabel(job)}</option>)}
              </select>
              <input value={filters.search} onChange={(event) => setFilters({ ...filters, search: event.target.value })} placeholder="Search candidate" className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
              <input value={filters.minScore} onChange={(event) => setFilters({ ...filters, minScore: event.target.value })} type="number" placeholder="Min score" className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
              <input value={filters.maxScore} onChange={(event) => setFilters({ ...filters, maxScore: event.target.value })} type="number" placeholder="Max score" className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
              <input value={filters.skills} onChange={(event) => setFilters({ ...filters, skills: event.target.value })} placeholder="Skills" className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            {stageSummary.map((item) => <Pill key={item.stage}>{item.stage}: {item.count}</Pill>)}
            <label className="ml-auto inline-flex items-center gap-2 text-sm text-zinc-400"><input type="checkbox" checked={filters.hideEmpty} onChange={(event) => setFilters({ ...filters, hideEmpty: event.target.checked })} /> Hide empty stages</label>
          </div>
          {chips.length > 0 && <div className="mt-3 flex flex-wrap gap-2">{chips.map((chip) => <Pill key={chip}>{chip}</Pill>)}</div>}
        </section>

        {loading ? <LoadingState /> : error ? <ErrorState message={error} onRetry={load} /> : !hasAny ? <EmptyState title="No candidates on the Hiring Board." description="Applications will appear here after candidate submissions." /> : (
          <section className="hr-hover-surface min-h-0 flex-1 overflow-hidden rounded-lg border border-zinc-800 bg-zinc-950 p-3">
            <div className="h-full min-h-[34rem] overflow-x-auto pb-3">
              <div className="flex h-full gap-4">
                {Object.entries(visibleColumns).map(([stage, apps]) => (
                  <section
                    key={stage}
                    onDragOver={(event) => { event.preventDefault(); setTargetStage(stage); }}
                    onDragLeave={() => setTargetStage('')}
                    onDrop={() => onDrop(stage)}
                    className={`flex min-w-[19rem] max-w-[21rem] flex-col rounded-lg border p-3 transition-colors ${targetStage === stage ? 'border-brand-500 bg-brand-500/10' : 'border-zinc-800 bg-zinc-900'}`}
                  >
                    <div className="mb-3 flex items-center justify-between">
                      <h3 className="text-sm font-semibold text-white">{stage}</h3>
                      <Pill>{apps.length}</Pill>
                    </div>
                    <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
                      {apps.length === 0 ? <p className="rounded-lg border border-dashed border-zinc-700 p-3 text-sm text-zinc-500">No candidates in this stage.</p> : apps.map((app) => (
                        <article
                          key={app.id}
                          draggable
                          onDragStart={() => setDragging(app)}
                          onDragEnd={() => { setDragging(null); setTargetStage(''); }}
                          className="interactive-surface cursor-grab rounded-lg border border-zinc-800 bg-zinc-950 p-3 active:cursor-grabbing"
                        >
                          <div className="flex items-start gap-3">
                            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-500/15 text-xs font-semibold text-brand-200">
                              {(app.candidate?.name || app.candidate?.email || 'C').slice(0, 1).toUpperCase()}
                            </div>
                            <div className="min-w-0">
                              <h4 className="truncate font-medium text-white">{app.candidate?.name || app.candidate?.email || 'Candidate from application'}</h4>
                              <p className="truncate text-xs text-zinc-500">{app.candidate?.email || 'No email recorded'}</p>
                            </div>
                          </div>
                          <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-zinc-400">
                            <span>Score {app.ranking?.final_score ?? 'N/A'}</span>
                            <span>{app.candidate?.experience_years || 0} years</span>
                            <span>{app.ranking?.rank_tier || 'No tier'}</span>
                            <span>{app.applied_at ? new Date(app.applied_at).toLocaleDateString() : 'No date'}</span>
                          </div>
                          <div className="mt-2 flex flex-wrap gap-1">{(app.top_matched_skills || []).slice(0, 3).map((skill) => <Pill key={skill}>{skill}</Pill>)}</div>
                          <div className="mt-3 flex flex-wrap gap-2">
                            <Link to={`/hr/jobs/${app.job_id}/candidates/${app.id}`} className="text-xs text-brand-300 transition-colors hover:text-cyan-200">Profile</Link>
                            {app.application_resume && <button type="button" onClick={() => hrApi.viewResume(app.job_id, app.id, app.application_resume.original_filename)} className="text-xs text-brand-300 transition-colors hover:text-cyan-200">View Resume</button>}
                            <Link to={`/hr/messages?jobId=${app.job_id}&applicationId=${app.id}`} className="text-xs text-brand-300 transition-colors hover:text-cyan-200">Message</Link>
                            <Link to={`/hr/interviews?jobId=${app.job_id}&applicationId=${app.id}`} className="text-xs text-brand-300 transition-colors hover:text-cyan-200">Interview</Link>
                            <Link to={`/hr/jobs/${app.job_id}/compare`} className="text-xs text-brand-300 transition-colors hover:text-cyan-200">Compare</Link>
                            <select value={stage} onChange={(event) => move(app, event.target.value)} className="ml-auto rounded border border-zinc-700 bg-zinc-900 text-xs text-zinc-100">
                              {stages.map((item) => <option key={item}>{item}</option>)}
                            </select>
                          </div>
                        </article>
                      ))}
                    </div>
                  </section>
                ))}
              </div>
            </div>
          </section>
        )}
      </div>
    </HRShell>
  );
}
