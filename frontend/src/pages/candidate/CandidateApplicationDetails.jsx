import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Download, Eye, Loader2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { candidateRecruitmentApi, formatStage, safeList } from '../../lib/candidateRecruitmentApi';

export default function CandidateApplicationDetails() {
  const { applicationId } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      setData(await candidateRecruitmentApi.application(applicationId));
    } catch (err) {
      setError(err?.response?.data?.detail?.message || err.message || 'Application could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, [applicationId]);

  useEffect(() => {
    load();
  }, [load]);

  const app = data?.application;
  const resume = app?.application_resume;

  return (
    <div className="candidate-page mx-auto">
      <CandidateNavigation />
      <Link to="/candidate/applications" className="mb-6 inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />My Applications</Link>
      {loading ? (
        <div className="glass-card flex h-48 items-center justify-center"><Loader2 className="h-6 w-6 animate-spin text-brand-400" /></div>
      ) : error ? (
        <div className="glass-card p-5 text-sm text-red-300">{error}</div>
      ) : (
        <div className="space-y-5">
          <section className="glass-card p-6">
            <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
              <div>
                <h1 className="text-2xl font-semibold text-white">{app?.job?.title || 'Archived Job'}</h1>
                <p className="mt-1 text-sm text-zinc-400">{app?.job?.company || 'Company'} {app?.job?.public_job_id ? `- ${app.job.public_job_id}` : ''}</p>
              </div>
              <StatusBadge status={formatStage(app?.stage)} />
            </div>
            <div className="mt-5 grid gap-3 text-sm text-zinc-400 md:grid-cols-3">
              <div>Candidate: <span className="text-zinc-200">{app?.candidate_snapshot?.name || 'Candidate'}</span></div>
              <div>Email: <span className="text-zinc-200">{app?.candidate_snapshot?.email || 'N/A'}</span></div>
              <div>Applied: <span className="text-zinc-200">{app?.submitted_at ? new Date(app.submitted_at).toLocaleString() : 'N/A'}</span></div>
            </div>
            {resume && (
              <div className="mt-5 flex flex-wrap gap-2">
                <button type="button" onClick={() => candidateRecruitmentApi.viewApplicationResume(app.id, resume.original_filename)} className="inline-flex items-center gap-2 rounded-lg bg-brand-500 px-3 py-2 text-sm text-white hover:bg-brand-600"><Eye className="h-4 w-4" />View Submitted Resume</button>
                <button type="button" onClick={() => candidateRecruitmentApi.downloadApplicationResume(app.id, resume.original_filename)} className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500"><Download className="h-4 w-4" />Download Resume</button>
              </div>
            )}
          </section>
          <section className="grid gap-5 lg:grid-cols-2">
            <div className="glass-card p-5">
              <h2 className="mb-4 font-semibold text-white">Timeline</h2>
              <div className="space-y-3">
                {safeList(data, 'timeline').length ? safeList(data, 'timeline').map((item) => (
                  <div key={item.id} className="rounded-lg border border-zinc-800 p-3 text-sm">
                    <p className="text-zinc-200">{formatStage(item.from_stage || 'Applied')} {'->'} {formatStage(item.to_stage)}</p>
                    <p className="mt-1 text-xs text-zinc-500">{item.changed_at ? new Date(item.changed_at).toLocaleString() : ''}</p>
                  </div>
                )) : <p className="text-sm text-zinc-400">No timeline updates yet.</p>}
              </div>
            </div>
            <div className="glass-card p-5">
              <h2 className="mb-4 font-semibold text-white">Related Updates</h2>
              <p className="text-sm text-zinc-400">Interviews: {safeList(data, 'interviews').length}</p>
              <p className="mt-2 text-sm text-zinc-400">Messages: {safeList(data, 'messages').length}</p>
              <p className="mt-2 text-sm text-zinc-400">Offers: {safeList(data, 'offers').length}</p>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
