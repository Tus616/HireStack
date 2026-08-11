import React, { useCallback, useEffect, useState } from 'react';
import HRShell from '../../components/hr/HRShell';
import { EmptyState, ErrorState, LoadingState, Pill } from '../../components/hr/HRShared';
import HRJobApplicationSelector from '../../components/hr/HRSelectors';
import { DestructiveButton, SplitTopSection, WorkspaceCard } from '../../components/hr/HRWorkspaceLayout';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

const initial = {
  designation: '',
  department: '',
  work_location: '',
  employment_type: 'Full-time',
  salary_components: '',
  joining_date: '',
  offer_expiry_date: '',
  custom_terms: '',
};

export default function HROffers() {
  const [offers, setOffers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [jobId, setJobId] = useState('');
  const [applicationId, setApplicationId] = useState('');
  const [selectedJob, setSelectedJob] = useState(null);
  const [selectedApplication, setSelectedApplication] = useState(null);
  const [form, setForm] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [workingId, setWorkingId] = useState('');

  const load = useCallback(() => {
    setLoading(true);
    hrApi.offers().then((response) => setOffers(response.offers || [])).catch((err) => setError(errorMessage(err, 'Offers could not be loaded.'))).finally(() => setLoading(false));
  }, []);

  useEffect(load, [load]);

  const handleJobSelected = (job) => {
    setSelectedJob(job);
    if (!job) return;
    setForm((current) => ({
      ...current,
      designation: current.designation || job.title || '',
      department: current.department || job.department || '',
      work_location: current.work_location || job.location || '',
      employment_type: current.employment_type || job.employment_type || 'Full-time',
    }));
  };

  const create = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      await hrApi.createOffer({ ...form, job_id: jobId, application_id: applicationId, status: 'DRAFT' });
      setForm(initial);
      setApplicationId('');
      load();
    } catch (err) {
      setError(errorMessage(err, 'Offer could not be created.'));
    } finally {
      setSaving(false);
    }
  };

  const withdraw = async (offer) => {
    if (!window.confirm(`Withdraw offer for ${offer.candidate_summary?.name || 'candidate'}?`)) return;
    setWorkingId(offer.id);
    try {
      await hrApi.withdrawOffer(offer.id);
      load();
    } catch (err) {
      setError(errorMessage(err, 'Offer could not be withdrawn.'));
    } finally {
      setWorkingId('');
    }
  };

  const deleteDraft = async (offer) => {
    const draft = (offer.status || 'DRAFT').toUpperCase() === 'DRAFT';
    const message = draft
      ? `Delete draft offer "${offer.designation}"? This action cannot be undone.`
      : `Delete offer "${offer.designation}" from the active workspace? Offer history remains preserved.`;
    if (!window.confirm(message)) return;
    setWorkingId(offer.id);
    try {
      await hrApi.deleteOffer(offer.id);
      load();
    } catch (err) {
      setError(errorMessage(err, 'Offer could not be deleted.'));
    } finally {
      setWorkingId('');
    }
  };

  const action = async (offer, fn, fallback) => {
    setWorkingId(offer.id);
    try {
      await fn(offer.id);
      load();
    } catch (err) {
      setError(errorMessage(err, fallback));
    } finally {
      setWorkingId('');
    }
  };

  const field = (key, label, props = {}) => (
    <label className="block text-sm text-zinc-300">{label}
      <input {...props} value={form[key] || ''} onChange={(event) => setForm({ ...form, [key]: event.target.value })} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
    </label>
  );

  const selectors = (
    <WorkspaceCard title="Job + Candidate" subtitle="Select the candidate before creating an offer draft." className="h-full">
      <HRJobApplicationSelector
        jobId={jobId}
        applicationId={applicationId}
        onJobChange={setJobId}
        onApplicationChange={setApplicationId}
        onJobSelected={handleJobSelected}
        onApplicationSelected={setSelectedApplication}
        compact
      />
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Offer role</p>
          <p className="mt-1 truncate text-sm text-zinc-100">{form.designation || selectedJob?.title || 'No role selected'}</p>
        </div>
        <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Candidate</p>
          <p className="mt-1 truncate text-sm text-zinc-100">{selectedApplication?.candidate?.name || selectedApplication?.candidate?.email || 'No candidate selected'}</p>
        </div>
      </div>
    </WorkspaceCard>
  );

  const formCard = (
    <WorkspaceCard title="Create Offer Draft" subtitle="Compact offer details with clear required fields." className="h-full">
      <form onSubmit={create} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          {field('designation', 'Designation', { required: true })}
          {field('department', 'Department')}
          {field('work_location', 'Work location')}
          <label className="block text-sm text-zinc-300">Employment type
            <select value={form.employment_type} onChange={(event) => setForm({ ...form, employment_type: event.target.value })} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100">{['Internship','Full-time','Part-time','Contract'].map((item) => <option key={item}>{item}</option>)}</select>
          </label>
          {field('joining_date', 'Joining date', { type: 'date' })}
          {field('offer_expiry_date', 'Offer expiry date', { type: 'date' })}
        </div>
        {field('salary_components', 'Salary components')}
        <label className="block text-sm text-zinc-300">Terms<textarea rows={3} value={form.custom_terms} onChange={(event) => setForm({ ...form, custom_terms: event.target.value })} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" /></label>
        <button disabled={saving || !jobId || !applicationId || !form.designation} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-4 py-2 text-sm text-white disabled:cursor-not-allowed disabled:opacity-50">{saving ? 'Creating...' : 'Create draft'}</button>
      </form>
    </WorkspaceCard>
  );

  const list = (
    <WorkspaceCard title="Saved Offers / Offer History">
      {loading ? <LoadingState /> : error ? <ErrorState message={error} onRetry={load} /> : offers.length === 0 ? <EmptyState title="No offers have been created." description="Offer drafts and sent offers will appear here." /> : (
        <div className="grid gap-3 xl:grid-cols-2">
          {offers.map((offer) => {
            const status = (offer.status || 'DRAFT').toUpperCase();
            return (
              <article key={offer.id} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-900 p-4">
                <div className="flex flex-wrap justify-between gap-3">
                  <div>
                    <h3 className="font-medium text-white">{offer.designation}</h3>
                    <p className="text-sm text-zinc-500">{offer.candidate_summary?.name || 'Candidate'} - {offer.job_summary?.title || 'Job'} {offer.job_summary?.public_job_id ? `- ${offer.job_summary.public_job_id}` : ''}</p>
                  </div>
                  <Pill>{offer.status}</Pill>
                </div>
                <div className="mt-3 grid gap-2 text-sm text-zinc-400 md:grid-cols-2">
                  <p>{offer.department || 'Department not set'}</p>
                  <p>{offer.work_location || 'Location not set'}</p>
                  <p>{offer.employment_type || 'Employment type not set'}</p>
                  <p>{offer.created_at ? new Date(offer.created_at).toLocaleDateString() : 'No created date'}</p>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <button type="button" className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200">View</button>
                  {status === 'DRAFT' && <button type="button" className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200">Edit Draft</button>}
                  <button type="button" className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200">Preview</button>
                  <button type="button" onClick={() => action(offer, hrApi.approveOffer, 'Offer could not be approved.')} disabled={workingId === offer.id} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 disabled:opacity-50">Approve</button>
                  <button type="button" onClick={() => action(offer, hrApi.sendOffer, 'Offer could not be sent.')} disabled={workingId === offer.id} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 disabled:opacity-50">Send</button>
                  {status !== 'DRAFT' && <button type="button" onClick={() => withdraw(offer)} disabled={workingId === offer.id} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 disabled:opacity-50">Withdraw</button>}
                  <DestructiveButton loading={workingId === offer.id} onClick={() => deleteDraft(offer)}>Delete</DestructiveButton>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </WorkspaceCard>
  );

  return (
    <HRShell title="Offers">
      <SplitTopSection left={selectors} right={formCard} below={list} leftLabel="Job and candidate selectors" rightLabel="Create offer draft" />
    </HRShell>
  );
}
