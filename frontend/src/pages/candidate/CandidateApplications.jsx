import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { BriefcaseBusiness, Download, Eye, Loader2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { candidateRecruitmentApi, formatStage, safeList } from '../../lib/candidateRecruitmentApi';

export default function CandidateApplications() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const payload = await candidateRecruitmentApi.applications();
      setItems(safeList(payload, 'applications'));
    } catch (err) {
      setError(err?.response?.data?.detail?.message || err.message || 'Applications could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="candidate-page mx-auto">
      <CandidateNavigation />
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">My Applications</h1>
          <p className="mt-1 text-sm text-zinc-400">Track submitted applications, resume snapshots, interviews, and offers.</p>
        </div>
        <Link to="/candidate/apply" className="rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">Apply</Link>
      </div>
      {loading ? (
        <div className="glass-card flex h-48 items-center justify-center"><Loader2 className="h-6 w-6 animate-spin text-brand-400" /></div>
      ) : error ? (
        <div className="glass-card p-5 text-sm text-red-300">{error}</div>
      ) : items.length === 0 ? (
        <div className="glass-card p-8 text-center">
          <BriefcaseBusiness className="mx-auto mb-3 h-10 w-10 text-zinc-500" />
          <p className="font-medium text-white">No applications yet</p>
          <p className="mt-1 text-sm text-zinc-400">Submit an application to start tracking it here.</p>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {items.map((app) => (
            <article key={app.id} className="glass-card p-5">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <h2 className="truncate text-lg font-semibold text-white">{app.job?.title || 'Archived Job'}</h2>
                  <p className="mt-1 text-sm text-zinc-400">{app.job?.company || 'Company'} {app.job?.public_job_id ? `- ${app.job.public_job_id}` : ''}</p>
                </div>
                <StatusBadge status={formatStage(app.stage)} />
              </div>
              <div className="mt-4 grid gap-3 text-sm text-zinc-400 sm:grid-cols-2">
                <div>Applied: <span className="text-zinc-200">{app.submitted_at ? new Date(app.submitted_at).toLocaleString() : 'N/A'}</span></div>
                <div>Resume: <span className="text-zinc-200">{app.application_resume?.original_filename || 'N/A'}</span></div>
                <div>Interview: <span className="text-zinc-200">{formatStage(app.interview_status)}</span></div>
                <div>Offer: <span className="text-zinc-200">{formatStage(app.offer_status || 'None')}</span></div>
              </div>
              <div className="mt-5 flex flex-wrap gap-2">
                <Link to={`/candidate/applications/${app.id}`} className="rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500">Details</Link>
                {app.application_resume && (
                  <>
                    <button type="button" onClick={() => candidateRecruitmentApi.viewApplicationResume(app.id, app.application_resume.original_filename)} className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500"><Eye className="h-4 w-4" />View Resume</button>
                    <button type="button" onClick={() => candidateRecruitmentApi.downloadApplicationResume(app.id, app.application_resume.original_filename)} className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500"><Download className="h-4 w-4" />Download</button>
                  </>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
