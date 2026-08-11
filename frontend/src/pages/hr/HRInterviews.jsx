import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import HRShell from '../../components/hr/HRShell';
import { EmptyState, ErrorState, LoadingState, Pill } from '../../components/hr/HRShared';
import HRJobApplicationSelector from '../../components/hr/HRSelectors';
import { DestructiveButton, WorkspaceCard } from '../../components/hr/HRWorkspaceLayout';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

const detailsInitial = {
  interview_type: 'Technical Interview',
  scheduled_start: '',
  duration_minutes: 45,
  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  interviewer: '',
  meeting_type: 'Video',
  meeting_link: '',
  location: '',
  agenda: '',
  candidate_instructions: '',
  internal_notes: '',
};

export default function HRInterviews() {
  const [params] = useSearchParams();
  const [items, setItems] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [jobId, setJobId] = useState(params.get('jobId') || '');
  const [applicationId, setApplicationId] = useState(params.get('applicationId') || '');
  const [selectedJob, setSelectedJob] = useState(null);
  const [selectedApplication, setSelectedApplication] = useState(null);
  const [details, setDetails] = useState(detailsInitial);
  const [saving, setSaving] = useState(false);
  const [workingId, setWorkingId] = useState('');

  const load = useCallback(() => {
    setLoading(true);
    hrApi.interviews()
      .then((response) => setItems(response.interviews || []))
      .catch((err) => setError(errorMessage(err, 'Interviews could not be loaded.')))
      .finally(() => setLoading(false));
  }, []);

  useEffect(load, [load]);

  const submit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      await hrApi.createInterview({ ...details, job_id: jobId, application_id: applicationId, duration_minutes: Number(details.duration_minutes) || 45 });
      setDetails(detailsInitial);
      setApplicationId('');
      load();
    } catch (err) {
      setError(errorMessage(err, 'Interview could not be scheduled.'));
    } finally {
      setSaving(false);
    }
  };

  const cancelInterview = async (item) => {
    if (!window.confirm(`Cancel ${item.interview_type || 'this interview'}?`)) return;
    setWorkingId(item.id);
    try {
      await hrApi.cancelInterview(item.id);
      load();
    } catch (err) {
      setError(errorMessage(err, 'Interview could not be cancelled.'));
    } finally {
      setWorkingId('');
    }
  };

  const deleteInterview = async (item) => {
    if (!window.confirm(`Delete ${item.interview_type || 'this interview'} from the active workspace? Audit history and feedback remain preserved.`)) return;
    setWorkingId(item.id);
    try {
      await hrApi.deleteInterview(item.id);
      load();
    } catch (err) {
      setError(errorMessage(err, 'Interview could not be deleted.'));
    } finally {
      setWorkingId('');
    }
  };

  const markCompleted = async (item) => {
    setWorkingId(item.id);
    try {
      await hrApi.updateInterview(item.id, { status: 'COMPLETED' });
      load();
    } catch (err) {
      setError(errorMessage(err, 'Interview could not be completed.'));
    } finally {
      setWorkingId('');
    }
  };

  const field = (key, label, props = {}) => (
    <label className="block text-sm text-zinc-300">{label}
      <input {...props} value={details[key] || ''} onChange={(event) => setDetails({ ...details, [key]: event.target.value })} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
    </label>
  );

  const selectors = (
    <WorkspaceCard title="Job + Candidate" subtitle="Pick the application context before scheduling." className="h-full">
      <HRJobApplicationSelector
        jobId={jobId}
        applicationId={applicationId}
        onJobChange={setJobId}
        onApplicationChange={setApplicationId}
        onJobSelected={setSelectedJob}
        onApplicationSelected={setSelectedApplication}
        compact
      />
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Selected job</p>
          <p className="mt-1 truncate text-sm text-zinc-100">{selectedJob?.title || 'No job selected'}</p>
        </div>
        <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Selected candidate</p>
          <p className="mt-1 truncate text-sm text-zinc-100">{selectedApplication?.candidate?.name || selectedApplication?.candidate?.email || 'No candidate selected'}</p>
        </div>
      </div>
    </WorkspaceCard>
  );

  const detailsForm = (
    <WorkspaceCard title="Interview Details" subtitle="Grouped fields keep the scheduling form compact without hiding required context.">
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <label className="block text-sm text-zinc-300">Interview type
            <select value={details.interview_type} onChange={(event) => setDetails({ ...details, interview_type: event.target.value })} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100">{['Phone Screen','Technical Interview','Project Interview','HR Interview','Managerial Interview','Text AI Interview','Voice AI Interview','Video AI Interview','Custom'].map((item) => <option key={item}>{item}</option>)}</select>
          </label>
          {field('scheduled_start', 'Date and time', { type: 'datetime-local', required: true })}
          {field('duration_minutes', 'Duration minutes', { type: 'number', min: 15 })}
          {field('timezone', 'Timezone')}
          {field('interviewer', 'Interviewer')}
          {field('meeting_type', 'Meeting type')}
          {field('meeting_link', 'Meeting link')}
          {field('location', 'Location')}
        </div>
        <div className="grid gap-3 lg:grid-cols-3">
          <label className="block text-sm text-zinc-300">Agenda<textarea value={details.agenda} onChange={(event) => setDetails({ ...details, agenda: event.target.value })} rows={3} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" /></label>
          <label className="block text-sm text-zinc-300">Candidate instructions<textarea value={details.candidate_instructions} onChange={(event) => setDetails({ ...details, candidate_instructions: event.target.value })} rows={3} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" /></label>
          <label className="block text-sm text-zinc-300">Internal notes<textarea value={details.internal_notes} onChange={(event) => setDetails({ ...details, internal_notes: event.target.value })} rows={3} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" /></label>
        </div>
        <button disabled={saving || !jobId || !applicationId || !details.scheduled_start} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-50">{saving ? 'Scheduling...' : 'Schedule interview'}</button>
      </form>
    </WorkspaceCard>
  );

  const list = (
    <WorkspaceCard title="Existing Interviews" subtitle="Delete removes an interview from active scheduling while retaining audit history." className="h-full">
      {loading ? <LoadingState /> : error ? <ErrorState message={error} onRetry={load} /> : items.length === 0 ? <EmptyState title="No interviews are currently scheduled." description="Choose a job and candidate to schedule the first interview." /> : (
        <div className="max-h-[24rem] space-y-3 overflow-y-auto pr-1">
          {items.map((item) => (
            <article key={item.id} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-900 p-4">
              <div className="flex flex-wrap justify-between gap-3">
                <div>
                  <h3 className="font-medium text-white">{item.candidate_summary?.name || 'Candidate'} - {item.interview_type}</h3>
                  <p className="text-sm text-zinc-500">{item.job_summary?.title || 'Job'} {item.job_summary?.public_job_id ? `- ${item.job_summary.public_job_id}` : ''}</p>
                </div>
                <Pill>{item.status}</Pill>
              </div>
              <div className="mt-3 grid gap-2 text-sm text-zinc-400 md:grid-cols-2">
                <p>{item.scheduled_start || 'No date'}</p>
                <p>{item.duration_minutes || 45} min</p>
                <p>{item.interviewer || 'Interviewer not assigned'}</p>
                <p>{item.meeting_type || 'Meeting type not set'} {item.meeting_link ? `- ${item.meeting_link}` : ''}</p>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200">View</button>
                <button type="button" className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200">Reschedule</button>
                <button type="button" onClick={() => cancelInterview(item)} disabled={workingId === item.id} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 disabled:opacity-50">Cancel</button>
                <button type="button" onClick={() => hrApi.feedback(item.id, { recommendation: 'Mixed' }).then(load)} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200">Add Feedback</button>
                <button type="button" onClick={() => markCompleted(item)} disabled={workingId === item.id} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 disabled:opacity-50">Mark Completed</button>
                <DestructiveButton loading={workingId === item.id} onClick={() => deleteInterview(item)}>Delete</DestructiveButton>
              </div>
            </article>
          ))}
        </div>
      )}
    </WorkspaceCard>
  );

  return (
    <HRShell title="Interviews">
      <div className="space-y-4">
        <div className="grid items-stretch gap-4 xl:grid-cols-[minmax(380px,0.95fr)_minmax(520px,1.05fr)]">
          <section className="min-w-0">{selectors}</section>
          <section className="min-w-0">{list}</section>
        </div>
        {detailsForm}
      </div>
    </HRShell>
  );
}
