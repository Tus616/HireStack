import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Copy } from 'lucide-react';
import HRShell from '../../components/hr/HRShell';
import { ErrorState, LoadingState } from '../../components/hr/HRShared';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

const initial = { title: '', department: '', company: '', job_description: '', required_skills: '', preferred_skills: '', experience_required_years: 0, max_experience_years: '', education_requirements: '', location: '', work_mode: 'Remote', employment_type: 'Full-time', openings_count: 1, status: 'DRAFT' };

export default function HRJobForm() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  const [form, setForm] = useState(initial);
  const [loading, setLoading] = useState(Boolean(jobId));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [createdJob, setCreatedJob] = useState(null);
  useEffect(() => {
    if (!jobId) return;
    hrApi.job(jobId).then((job) => setForm({ ...initial, ...job, required_skills: (job.required_skills || []).join(', '), preferred_skills: (job.preferred_skills || []).join(', ') })).catch((e) => setError(errorMessage(e, 'Job could not be loaded.'))).finally(() => setLoading(false));
  }, [jobId]);
  const submit = async (event) => {
    event.preventDefault(); setSaving(true); setError('');
    const intent = event.nativeEvent?.submitter?.value;
    const payload = { ...form, status: intent === 'publish' ? 'PUBLISHED' : form.status, required_skills: form.required_skills.split(',').map((x) => x.trim()).filter(Boolean), preferred_skills: form.preferred_skills.split(',').map((x) => x.trim()).filter(Boolean), experience_required_years: Number(form.experience_required_years) || 0, openings_count: Number(form.openings_count) || 1 };
    try {
      const job = jobId ? await hrApi.updateJob(jobId, payload) : await hrApi.createJob(payload);
      if (jobId) navigate(`/hr/jobs/${job.id}`);
      else setCreatedJob(job);
    } catch (e) { setError(errorMessage(e, 'Job could not be saved.')); } finally { setSaving(false); }
  };
  const field = (key, label, props = {}) => <label className="block text-sm font-medium text-zinc-300">{label}<input {...props} value={form[key] ?? ''} onChange={(e) => setForm({ ...form, [key]: e.target.value })} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none transition-colors focus:border-brand-500" /></label>;
  const sectionTitle = (title, description) => <div className="md:col-span-2"><h2 className="text-base font-semibold text-white">{title}</h2>{description && <p className="mt-1 text-sm text-zinc-500">{description}</p>}</div>;
  if (createdJob) {
    return (
      <HRShell title="Job Created" context={createdJob.title}>
        <section className="hr-hover-surface mx-auto max-w-3xl rounded-lg border border-zinc-800 bg-zinc-950 p-6">
          <p className="text-sm font-medium text-brand-300">Job created successfully</p>
          <h2 className="mt-2 text-2xl font-semibold text-white">{createdJob.title}</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
              <p className="text-xs uppercase tracking-wide text-zinc-500">Public Job ID</p>
              <p className="mt-1 font-mono text-lg text-white">{createdJob.public_job_id}</p>
            </div>
            <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
              <p className="text-xs uppercase tracking-wide text-zinc-500">Status</p>
              <p className="mt-1 text-lg text-white">{createdJob.status}</p>
            </div>
          </div>
          <div className="mt-6 flex flex-wrap gap-2">
            <Link to={`/hr/jobs/${createdJob.id}`} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-4 py-2 text-sm font-medium text-white">View Job</Link>
            <Link to={`/hr/jobs/${createdJob.id}/pipeline`} className="interactive-surface rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200">Open Hiring Board</Link>
            <button type="button" onClick={() => navigator.clipboard?.writeText(createdJob.public_job_id || '')} className="interactive-surface inline-flex items-center gap-2 rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200"><Copy className="h-4 w-4" />Copy Job ID</button>
          </div>
        </section>
      </HRShell>
    );
  }
  return (
    <HRShell title={jobId ? 'Edit Job' : 'Create Job'} context="Build a clear, recruiter-ready role">
      {loading ? <LoadingState /> : (
        <form onSubmit={submit} className="hr-hover-surface mx-auto max-w-5xl rounded-lg border border-zinc-800 bg-zinc-950 p-5 shadow-lg">
          {error && <div className="mb-5"><ErrorState message={error} /></div>}
          <div className="grid gap-5 md:grid-cols-2">
            {sectionTitle('Basic Information', 'Name the role and where it sits in the organization.')}
            {field('title', 'Job Title', { required: true })}
            {field('department', 'Department')}
            {field('company', 'Company')}
            {field('location', 'Location')}

            {sectionTitle('Role Details', 'Define work style, employment type, and openings.')}
            {field('work_mode', 'Work Mode')}
            {field('employment_type', 'Employment Type')}
            {field('openings_count', 'Openings', { type: 'number' })}

            {sectionTitle('Requirements', 'Separate must-have and preferred evidence.')}
            {field('experience_required_years', 'Minimum Experience', { type: 'number', step: '0.5' })}
            {field('max_experience_years', 'Maximum Experience', { type: 'number', step: '0.5' })}
            {field('education_requirements', 'Education Requirements')}
            {field('required_skills', 'Required Skills, Comma Separated', { required: true })}
            {field('preferred_skills', 'Preferred Skills, Comma Separated')}

            {sectionTitle('Job Description', 'Use concrete responsibilities and selection criteria.')}
            <label className="block text-sm font-medium text-zinc-300 md:col-span-2">Job Description<textarea required rows={8} value={form.job_description} onChange={(e) => setForm({ ...form, job_description: e.target.value })} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none transition-colors focus:border-brand-500" /></label>
          </div>
          <div className="mt-6 flex flex-col gap-3 border-t border-zinc-800 pt-4 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-zinc-500">Save as draft, then publish from the job detail page when ready.</p>
            <div className="flex flex-wrap gap-2">
              <button type="submit" value="draft" disabled={saving} className="interactive-surface rounded-lg border border-zinc-700 px-5 py-2.5 text-sm font-medium text-zinc-200 hover:border-zinc-500 disabled:opacity-60">{saving ? 'Saving...' : 'Save Draft'}</button>
              <button type="submit" value="publish" disabled={saving} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-60">{saving ? 'Publishing...' : 'Publish'}</button>
            </div>
          </div>
        </form>
      )}
    </HRShell>
  );
}
