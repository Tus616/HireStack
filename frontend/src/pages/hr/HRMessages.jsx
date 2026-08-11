import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import HRShell from '../../components/hr/HRShell';
import { EmptyState, ErrorState, LoadingState, Pill } from '../../components/hr/HRShared';
import HRJobApplicationSelector from '../../components/hr/HRSelectors';
import { DestructiveButton, WorkspaceCard } from '../../components/hr/HRWorkspaceLayout';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

function renderTemplate(text, job, application) {
  const candidate = application?.candidate || {};
  return (text || '')
    .replaceAll('{{candidate_name}}', candidate.name || '')
    .replaceAll('{{candidate_email}}', candidate.email || '')
    .replaceAll('{{job_title}}', job?.title || '')
    .replaceAll('{{job_id}}', job?.public_job_id || '')
    .replaceAll('{{company_name}}', job?.company || '');
}

function formatDeliveryStatus(status) {
  return status === 'IN_APP_RECORDED' ? 'Sent' : String(status || 'Recorded').replaceAll('_', ' ');
}

export default function HRMessages() {
  const [params] = useSearchParams();
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [jobId, setJobId] = useState(params.get('jobId') || '');
  const [applicationId, setApplicationId] = useState(params.get('applicationId') || '');
  const [selectedJob, setSelectedJob] = useState(null);
  const [selectedApplication, setSelectedApplication] = useState(null);
  const [form, setForm] = useState({ type: 'custom message', subject: '', body: '' });
  const [saving, setSaving] = useState(false);
  const [workingId, setWorkingId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const messageResponse = await hrApi.messages();
      setMessages(messageResponse.messages || []);
    } catch (err) {
      setError(errorMessage(err, 'Messages could not be loaded.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const preview = useMemo(() => renderTemplate(form.body, selectedJob, selectedApplication), [form.body, selectedApplication, selectedJob]);

  const send = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      await hrApi.sendMessage({ ...form, job_id: jobId, application_id: applicationId });
      setForm({ ...form, subject: '', body: '' });
      load();
    } catch (err) {
      setError(errorMessage(err, 'Message could not be sent.'));
    } finally {
      setSaving(false);
    }
  };

  const deleteMessage = async (message) => {
    if (!window.confirm(`Delete message "${message.subject}" from active history? The communication record is preserved for audit.`)) return;
    setWorkingId(message.id);
    try {
      await hrApi.archiveMessage(message.id);
      load();
    } catch (err) {
      setError(errorMessage(err, 'Message could not be deleted from active history.'));
    } finally {
      setWorkingId('');
    }
  };

  const selectorCard = (
    <div className="hr-hover-surface h-full rounded-lg border border-zinc-800 bg-zinc-950 p-4">
      <div className="mb-4">
        <h2 className="font-semibold text-white">Job</h2>
        <p className="mt-1 text-sm text-zinc-500">Choose the job and candidate before composing the message.</p>
      </div>
      <HRJobApplicationSelector jobId={jobId} applicationId={applicationId} onJobChange={setJobId} onApplicationChange={setApplicationId} onJobSelected={setSelectedJob} onApplicationSelected={setSelectedApplication} compact />
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Message context</p>
          <p className="mt-1 truncate text-sm text-zinc-100">{selectedJob?.title || 'No job selected'}</p>
        </div>
        <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Recipient</p>
          <p className="mt-1 truncate text-sm text-zinc-100">{selectedApplication?.candidate?.name || selectedApplication?.candidate?.email || 'No candidate selected'}</p>
        </div>
      </div>
    </div>
  );

  const composeCard = (
    <WorkspaceCard title="Compose Message" subtitle="Send a focused in-app update to the selected candidate." className="h-full">
      <form onSubmit={send} className="space-y-3">
        <div className="space-y-3">
          <select value={form.type} onChange={(event) => setForm({ ...form, type: event.target.value })} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100">{['shortlist message','interview invitation','interview reminder','reschedule notice','rejection message','document request','offer notification','custom message'].map((item) => <option key={item}>{item}</option>)}</select>
          <input required placeholder="Subject" value={form.subject} onChange={(event) => setForm({ ...form, subject: event.target.value })} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
          <textarea required rows={5} placeholder="Variables: {{candidate_name}}, {{candidate_email}}, {{job_title}}, {{job_id}}, {{company_name}}" value={form.body} onChange={(event) => setForm({ ...form, body: event.target.value })} className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
          <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
            <p className="text-xs uppercase tracking-wide text-zinc-500">Preview</p>
            <p className="mt-2 max-h-36 overflow-y-auto whitespace-pre-wrap text-sm text-zinc-200">{preview || 'Message preview appears here.'}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button disabled={saving || !jobId || !applicationId || !form.subject || !preview} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-4 py-2 text-sm text-white disabled:cursor-not-allowed disabled:opacity-50">{saving ? 'Sending...' : 'Send'}</button>
          </div>
        </div>
      </form>
    </WorkspaceCard>
  );

  const history = (
    <WorkspaceCard title="Sent History" subtitle="Delete removes records from this active view while preserving audit history.">
      {loading ? <LoadingState /> : error ? <ErrorState message={error} onRetry={load} /> : messages.length === 0 ? <EmptyState title="No messages have been sent." description="Candidate communication history appears here." /> : (
        <div className="max-h-[32rem] space-y-3 overflow-y-auto pr-1">
          {messages.map((message) => (
            <article key={message.id} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-900 p-4">
              <div className="flex flex-wrap justify-between gap-2">
                <div>
                  <strong className="text-white">{message.subject}</strong>
                  <p className="text-xs text-zinc-500">{message.candidate_summary?.name || 'Candidate'} - {message.job_summary?.title || 'Job'} {message.job_summary?.public_job_id ? `- ${message.job_summary.public_job_id}` : ''}</p>
                </div>
                <Pill>{formatDeliveryStatus(message.delivery_status)}</Pill>
              </div>
              <p className="mt-2 line-clamp-3 whitespace-pre-wrap text-sm text-zinc-400">{message.body}</p>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs text-zinc-500">{message.created_at ? new Date(message.created_at).toLocaleString() : 'No date'}</span>
                <DestructiveButton loading={workingId === message.id} onClick={() => deleteMessage(message)}>Delete</DestructiveButton>
              </div>
            </article>
          ))}
        </div>
      )}
    </WorkspaceCard>
  );

  return (
    <HRShell title="Messages">
      <div className="space-y-4">
        <div className="grid items-stretch gap-4 xl:grid-cols-[minmax(360px,0.95fr)_minmax(520px,1.05fr)]">
          <section className="min-w-0">{selectorCard}</section>
          <section className="min-w-0">{composeCard}</section>
        </div>
        <section className="min-w-0">{history}</section>
      </div>
    </HRShell>
  );
}
