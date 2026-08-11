import React, { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { CalendarPlus, Download, Eye, GitCompareArrows, Mail, RefreshCw, Send, UserRound } from 'lucide-react';
import HRShell from '../../components/hr/HRShell';
import { ErrorState, LoadingState, Pill, StatCard } from '../../components/hr/HRShared';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';
import ResumeEvidenceViewer from './ResumeEvidenceViewer';

const stages = ['APPLIED', 'AI_SCREENING', 'SHORTLISTED', 'INTERVIEW_SCHEDULED', 'INTERVIEWED', 'OFFERED', 'SELECTED', 'REJECTED', 'WITHDRAWN'];

function label(value) {
  return String(value || '').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function formatDate(value) {
  return value ? new Date(value).toLocaleDateString() : 'No date';
}

function ActionLink({ to, icon, children }) {
  const IconComponent = icon;
  return (
    <Link to={to} className="interactive-surface inline-flex items-center justify-center gap-2 rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500/50 hover:bg-zinc-900">
      <IconComponent className="h-4 w-4" />
      {children}
    </Link>
  );
}

function ActionButton({ icon, children, ...props }) {
  const IconComponent = icon;
  return (
    <button {...props} type="button" className="interactive-surface inline-flex items-center justify-center gap-2 rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500/50 hover:bg-zinc-900 disabled:cursor-not-allowed disabled:opacity-60">
      <IconComponent className="h-4 w-4" />
      {children}
    </button>
  );
}

function ResumePanel({ resume, jobId, applicationId, onRetry }) {
  const hasPdf = Boolean(resume);
  const status = 'PDF file';
  return (
    <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-white">Resume Actions</h2>
          <p className="mt-1 text-sm text-zinc-500">
            {hasPdf ? `${resume.original_filename || 'Submitted resume'} · ${resume.size_bytes || 0} bytes · ${status}` : 'The submitted resume is unavailable. Ask the candidate to submit the application again.'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {hasPdf && <ActionButton icon={Eye} onClick={() => hrApi.viewResume(jobId, applicationId, resume.original_filename)}>View Resume</ActionButton>}
          {hasPdf && <ActionButton icon={Download} onClick={() => hrApi.downloadResume(jobId, applicationId, resume.original_filename)}>Download Resume</ActionButton>}
          {hasPdf && <ActionButton icon={RefreshCw} onClick={onRetry}>Retry Extraction</ActionButton>}
        </div>
      </div>
    </section>
  );
}

export default function HRCandidateProfile() {
  const { jobId, applicationId } = useParams();
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [retrying, setRetrying] = useState(false);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');

  const load = () => {
    setLoading(true);
    hrApi.application(jobId, applicationId).then(setProfile).catch((e) => setError(errorMessage(e, 'Candidate profile could not be loaded.'))).finally(() => setLoading(false));
  };

  useEffect(load, [jobId, applicationId]);

  const saveNote = async () => {
    if (!note.trim()) return;
    await hrApi.note(jobId, applicationId, { note });
    setNote('');
    load();
  };

  const setStage = async (stage) => {
    await hrApi.stage(jobId, applicationId, { stage, note: 'Updated from candidate profile.' });
    load();
  };

  const retryExtraction = async () => {
    setRetrying(true);
    setError('');
    try {
      await hrApi.retryResumeExtraction(jobId, applicationId);
      load();
    } catch (err) {
      setError(errorMessage(err, 'Resume extraction could not be retried.'));
    } finally {
      setRetrying(false);
    }
  };

  const headerMetrics = useMemo(() => {
    const app = profile?.application || {};
    const c = profile?.candidate || {};
    return [
      ['Score', app.ranking?.final_score ?? 'Insufficient Evidence'],
      ['Match Tier', app.ranking?.rank_tier || 'No Tier'],
      ['Experience', `${c.experience_years || 0} yrs`],
      ['Applied', formatDate(app.submitted_at || app.applied_at)],
    ];
  }, [profile]);

  if (loading) return <HRShell title="Candidate Profile"><LoadingState /></HRShell>;
  if (error && !profile) return <HRShell title="Candidate Profile"><ErrorState message={error} onRetry={load} /></HRShell>;
  const c = profile.candidate || {};
  const app = profile.application || {};
  const job = profile.job || {};
  const initials = (c.name || c.email || 'C').slice(0, 1).toUpperCase();

  return (
    <HRShell title={c.name || 'Candidate Profile'} context={job.title}>
      <div className="space-y-4">
        {error && <ErrorState message={error} onRetry={load} />}
        <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4">
          <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
            <div className="flex min-w-0 items-center gap-3">
              <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full border border-zinc-700 bg-brand-500/10 text-lg font-semibold text-brand-200">
                {initials || <UserRound className="h-6 w-6" />}
              </div>
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="truncate text-lg font-semibold text-white">{c.name || 'Candidate'}</h2>
                  <Pill>{label(app.stage)}</Pill>
                </div>
                <p className="mt-1 truncate text-sm text-zinc-500">{[c.email, c.phone].filter(Boolean).join(' · ') || 'No candidate email available'}</p>
                <p className="mt-1 truncate text-xs text-zinc-500">{job.title || 'Unknown Job'} {job.public_job_id ? `· ${job.public_job_id}` : ''}</p>
              </div>
            </div>

            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:min-w-[520px]">
              {headerMetrics.map(([metricLabel, value]) => <StatCard key={metricLabel} label={metricLabel} value={value} />)}
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-zinc-800 pt-4">
            <select value={app.stage} onChange={(e) => setStage(e.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100">
              {stages.map((stage) => <option key={stage} value={stage}>{label(stage)}</option>)}
            </select>
            {app.application_resume && <ActionButton icon={Eye} onClick={() => hrApi.viewResume(jobId, applicationId, app.application_resume.original_filename)}>View Resume</ActionButton>}
            {app.application_resume && <ActionButton icon={Download} onClick={() => hrApi.downloadResume(jobId, applicationId, app.application_resume.original_filename)}>Download Resume</ActionButton>}
            <ActionLink to={`/hr/interviews?jobId=${jobId}&applicationId=${applicationId}`} icon={CalendarPlus}>Schedule Interview</ActionLink>
            <ActionLink to={`/hr/messages?jobId=${jobId}&applicationId=${applicationId}`} icon={Mail}>Message</ActionLink>
            <ActionLink to={`/hr/offers?jobId=${jobId}&applicationId=${applicationId}`} icon={Send}>Create Offer</ActionLink>
            <ActionLink to={`/hr/compare?jobId=${jobId}&applicationIds=${applicationId}`} icon={GitCompareArrows}>Add to Compare</ActionLink>
          </div>
        </section>

        <ResumePanel resume={app.application_resume} jobId={jobId} applicationId={applicationId} onRetry={retryExtraction} />
        {retrying && <p className="rounded-lg border border-brand-500/30 bg-brand-500/10 px-3 py-2 text-sm text-brand-200">Retrying resume extraction...</p>}
        <ResumeEvidenceViewer profile={profile} />

        <section className="grid gap-4 lg:grid-cols-2">
          <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4">
            <h2 className="font-semibold text-white">Activity</h2>
            <div className="mt-3 space-y-2 text-sm text-zinc-400">{[...(profile.activity || []), ...(profile.stage_history || [])].map((a, i) => <p key={a.id || i}>{a.summary || `${a.from_stage || 'Start'} -> ${a.to_stage}`} <span className="text-zinc-600">{a.created_at || a.changed_at}</span></p>)}</div>
          </div>
          <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4">
            <h2 className="font-semibold text-white">Private HR Notes</h2>
            <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={4} className="mt-3 w-full rounded-lg border border-zinc-800 bg-zinc-900 p-3 text-sm text-zinc-100" placeholder="Private note, not visible to candidates" />
            <button type="button" onClick={saveNote} className="interactive-surface mt-2 rounded-lg border border-transparent bg-brand-500 px-3 py-2 text-sm text-white">Save Note</button>
            <div className="mt-3 space-y-2">{(profile.notes || []).map((n) => <p key={n.id} className="rounded border border-zinc-800 p-2 text-sm text-zinc-300">{n.note}</p>)}</div>
          </div>
        </section>
      </div>
    </HRShell>
  );
}
