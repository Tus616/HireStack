import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import HRShell from '../../components/hr/HRShell';
import { EmptyState, ErrorState, LoadingState, Pill } from '../../components/hr/HRShared';
import HRJobApplicationSelector from '../../components/hr/HRSelectors';
import { formatCandidateLabel } from '../../lib/hrDisplay';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

export default function HRCandidateComparison() {
  const [params] = useSearchParams();
  const [jobId, setJobId] = useState(params.get('jobId') || '');
  const [apps, setApps] = useState([]);
  const [selected, setSelected] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!jobId) {
      setApps([]);
      return;
    }
    setLoading(true);
    setError('');
    hrApi.applications(jobId)
      .then((response) => setApps(response.applications || []))
      .catch((err) => setError(errorMessage(err, 'Candidates could not be loaded.')))
      .finally(() => setLoading(false));
  }, [jobId]);

  const toggle = (id) => setSelected((current) => current.includes(id) ? current.filter((item) => item !== id) : current.length < 4 ? [...current, id] : current);
  const compare = async () => {
    setError('');
    try { setResult(await hrApi.compare(jobId, selected)); } catch (err) { setError(errorMessage(err, 'Comparison could not be created.')); }
  };

  return (
    <HRShell title="Candidate Compare">
      <div className="grid gap-5 xl:grid-cols-[380px_1fr]">
        <HRJobApplicationSelector
          jobId={jobId}
          applicationId=""
          onJobChange={(value) => { setJobId(value); setSelected([]); setResult(null); }}
          onApplicationChange={() => {}}
          requireApplication={false}
        />
        <section className="space-y-4">
          {error && <ErrorState message={error} />}
          {loading ? <LoadingState /> : !jobId ? <EmptyState title="Select a job to compare candidates." description="Candidate comparison is job-specific." /> : apps.length < 2 ? (
            <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-6">
              <EmptyState title="Add at least two applicants to compare candidates." description="Comparison becomes available after two candidates apply to the selected job." />
              <Link to={`/hr/applicants?jobId=${jobId}`} className="interactive-surface mt-4 inline-flex rounded-lg border border-transparent bg-brand-500 px-4 py-2 text-sm font-medium text-white">Open Applicants</Link>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-zinc-400">Selected {selected.length}/4 candidates. Pick at least two candidates to compare.</p>
                <button disabled={selected.length < 2} onClick={compare} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-50">
                  Compare selected
                </button>
              </div>
              {selected.length < 2 && <p className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-400">Select one more candidate to enable comparison.</p>}
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {apps.map((app) => (
                  <button key={app.id} type="button" onClick={() => toggle(app.id)} className={`interactive-surface rounded-lg border p-4 text-left ${selected.includes(app.id) ? 'border-brand-500 bg-brand-500/10' : 'border-zinc-800 bg-zinc-950 hover:border-zinc-700'}`}>
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-medium text-white">{app.candidate?.name || app.candidate?.email || 'Candidate from application'}</h3>
                      <span className={`h-4 w-4 rounded border ${selected.includes(app.id) ? 'border-brand-500 bg-brand-500' : 'border-zinc-600'}`} />
                    </div>
                    <p className="mt-1 text-xs text-zinc-500">{formatCandidateLabel(app)}</p>
                    <div className="mt-3 flex flex-wrap gap-1">{(app.top_matched_skills || []).slice(0, 4).map((skill) => <Pill key={skill}>{skill}</Pill>)}</div>
                  </button>
                ))}
              </div>
            </>
          )}
          {result && (
            <div className="hr-hover-surface overflow-x-auto rounded-lg border border-zinc-800">
              <table className="min-w-full text-sm">
                <thead><tr>{result.candidates.map((row) => <th className="p-3 text-left" key={row.application.id}>{row.candidate.name}</th>)}</tr></thead>
                <tbody><tr>{result.candidates.map((row) => <td className="p-3 align-top" key={row.application.id}><p>Score: {row.application.ranking?.final_score ?? 'Insufficient evidence'}</p><p>Stage: {row.application.stage}</p><p>Experience: {row.candidate.experience_years || 0}</p><p>Missing: {(row.match_explanation.missing_critical_requirements || []).join(', ') || 'None recorded'}</p></td>)}</tr></tbody>
              </table>
              <p className="p-3 text-xs text-amber-300">{result.disclaimer}</p>
            </div>
          )}
        </section>
      </div>
    </HRShell>
  );
}
