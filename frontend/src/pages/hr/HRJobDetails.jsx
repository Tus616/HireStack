import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Copy } from 'lucide-react';
import HRShell from '../../components/hr/HRShell';
import { ErrorState, LoadingState, Pill, StatCard } from '../../components/hr/HRShared';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

const actionMap = {
  DRAFT: ['publish'],
  PUBLISHED: ['pause', 'close'],
  OPEN: ['pause', 'close'],
  ACTIVE: ['pause', 'close'],
  PAUSED: ['reopen', 'close'],
  CLOSED: ['reopen'],
  ARCHIVED: [],
};

export default function HRJobDetails() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  const [job, setJob] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState('');

  const load = () => {
    setLoading(true);
    setError('');
    hrApi.job(jobId).then(setJob).catch((e) => setError(errorMessage(e, 'Job not found.'))).finally(() => setLoading(false));
  };

  useEffect(load, [jobId]);

  const actions = useMemo(() => actionMap[(job?.status || 'DRAFT').toUpperCase()] || [], [job?.status]);

  const runAction = async (name) => {
    if (['close'].includes(name) && !window.confirm(`Confirm ${name} for ${job.public_job_id || job.title}?`)) return;
    setActing(name);
    setError('');
    try {
      if (name === 'publish' || name === 'reopen') await hrApi.publishJob(jobId);
      if (name === 'pause') await hrApi.pauseJob(jobId);
      if (name === 'close') await hrApi.closeJob(jobId);
      load();
    } catch (e) {
      setError(errorMessage(e, 'Job status could not be updated.'));
    } finally {
      setActing('');
    }
  };

  const deleteOrArchive = async () => {
    const draft = (job.status || '').toUpperCase() === 'DRAFT';
    const message = draft
      ? `Delete draft job ${job.public_job_id || job.title}? This action cannot be undone.`
      : `Delete job ${job.public_job_id || job.title} from active workflows? Existing applications, interviews, messages, and offers remain preserved.`;
    if (!window.confirm(message)) return;
    setActing('delete');
    setError('');
    try {
      await hrApi.deleteJob(jobId);
      navigate('/hr/jobs');
    } catch (e) {
      setError(errorMessage(e, 'Job could not be deleted from active workflows.'));
    } finally {
      setActing('');
    }
  };

  const copyJobId = () => navigator.clipboard?.writeText(job?.public_job_id || '');

  if (loading) return <HRShell title="Job Details"><LoadingState /></HRShell>;
  if (error && !job) return <HRShell title="Job Details"><ErrorState message={error} onRetry={load} /></HRShell>;

  return (
    <HRShell title={job.title} context={job.public_job_id || 'Job ID pending'}>
      <div className="space-y-5">
        {error && <ErrorState message={error} onRetry={load} />}
        <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5">
          <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-2xl font-semibold text-white">{job.title}</h2>
                <Pill>{job.status}</Pill>
              </div>
              <div className="mt-2 inline-flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2">
                <span className="font-mono text-sm text-zinc-100">{job.public_job_id || 'Job ID pending'}</span>
                <button type="button" onClick={copyJobId} className="interactive-surface rounded border border-transparent p-1 text-zinc-400 hover:bg-zinc-800 hover:text-white" title="Copy Job ID">
                  <Copy className="h-4 w-4" />
                </button>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <button onClick={() => navigate(`/hr/jobs/${jobId}/edit`)} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200">Edit</button>
              {actions.includes('publish') && <button disabled={acting === 'publish'} onClick={() => runAction('publish')} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-3 py-2 text-sm text-white disabled:opacity-60">Publish</button>}
              {actions.includes('reopen') && <button disabled={acting === 'reopen'} onClick={() => runAction('reopen')} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-3 py-2 text-sm text-white disabled:opacity-60">Reopen</button>}
              {actions.includes('pause') && <button disabled={acting === 'pause'} onClick={() => runAction('pause')} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-60">Pause</button>}
              {actions.includes('close') && <button disabled={acting === 'close'} onClick={() => runAction('close')} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-60">Close</button>}
              <Link to={`/hr/jobs/${jobId}/pipeline`} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200">Open Hiring Board</Link>
              {(job.status || '').toUpperCase() !== 'ARCHIVED' && <button disabled={acting === 'delete'} onClick={deleteOrArchive} className="interactive-surface rounded-lg border border-red-500/30 px-3 py-2 text-sm text-red-200 hover:bg-red-500/10 disabled:opacity-60">Delete</button>}
            </div>
          </div>
          <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ['Department', job.department],
              ['Location', job.location],
              ['Employment', job.employment_type],
              ['Work mode', job.work_mode],
              ['Published', job.published_at ? new Date(job.published_at).toLocaleDateString() : 'Not published'],
              ['Openings', job.openings_count || 'Not set'],
              ['Experience', `${job.experience_required_years || 0}${job.max_experience_years ? `-${job.max_experience_years}` : '+'} years`],
              ['Company', job.company],
            ].map(([label, value]) => (
              <div key={label} className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
                <p className="text-xs uppercase tracking-wide text-zinc-500">{label}</p>
                <p className="mt-1 truncate text-sm text-zinc-100">{value || 'Not set'}</p>
              </div>
            ))}
          </div>
        </section>

        <div className="grid gap-4 md:grid-cols-3">
          <StatCard label="Applicants" value={job.metrics?.total_applicants || 0} />
          <StatCard label="Interviews" value={job.metrics?.interviews || 0} />
          <StatCard label="Avg score" value={job.metrics?.average_match_score ?? 'No data'} />
        </div>

        <section className="grid gap-5 xl:grid-cols-[1.5fr_1fr]">
          <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5">
            <h3 className="font-semibold text-white">Description</h3>
            <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-zinc-300">{job.job_description}</p>
          </div>
          <div className="space-y-4">
            <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5">
              <h3 className="font-semibold text-white">Required Skills</h3>
              <div className="mt-3 flex flex-wrap gap-2">{(job.required_skills || []).map((skill) => <Pill key={skill}>{skill}</Pill>)}</div>
            </div>
            <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5">
              <h3 className="font-semibold text-white">Preferred Skills</h3>
              <div className="mt-3 flex flex-wrap gap-2">{(job.preferred_skills || []).length ? job.preferred_skills.map((skill) => <Pill key={skill}>{skill}</Pill>) : <p className="text-sm text-zinc-500">No preferred skills configured.</p>}</div>
            </div>
            <div className="grid gap-2">
              <Link to={`/hr/applicants?jobId=${jobId}`} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-200 hover:border-zinc-700">View Applicants</Link>
              <Link to={`/hr/interviews?jobId=${jobId}`} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-200 hover:border-zinc-700">Schedule Interview</Link>
              <Link to="/hr/analytics" className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-200 hover:border-zinc-700">View Analytics</Link>
            </div>
          </div>
        </section>
      </div>
    </HRShell>
  );
}
