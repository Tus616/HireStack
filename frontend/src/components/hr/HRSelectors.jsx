import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Search } from 'lucide-react';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';
import { formatCandidateLabel, formatJobLabel } from '../../lib/hrDisplay';
import { EmptyState, LoadingState, Pill } from './HRShared';

export default function HRJobApplicationSelector({
  jobId,
  applicationId,
  onJobChange,
  onApplicationChange,
  onJobSelected,
  onApplicationSelected,
  requireApplication = true,
  eligibleStages,
  compact = false,
}) {
  const [jobs, setJobs] = useState([]);
  const [applications, setApplications] = useState([]);
  const [jobSearch, setJobSearch] = useState('');
  const [candidateSearch, setCandidateSearch] = useState('');
  const [loadingJobs, setLoadingJobs] = useState(true);
  const [loadingApps, setLoadingApps] = useState(false);
  const [error, setError] = useState('');
  const handlersRef = useRef({ onJobChange, onApplicationChange, onJobSelected, onApplicationSelected });

  useEffect(() => {
    handlersRef.current = { onJobChange, onApplicationChange, onJobSelected, onApplicationSelected };
  }, [onApplicationChange, onApplicationSelected, onJobChange, onJobSelected]);

  useEffect(() => {
    let mounted = true;
    setLoadingJobs(true);
    hrApi.jobs()
      .then((response) => {
        if (!mounted) return;
        const nextJobs = response.jobs || [];
        setJobs(nextJobs);
        if (!jobId && nextJobs[0]) {
          handlersRef.current.onJobChange(nextJobs[0].id);
          handlersRef.current.onJobSelected?.(nextJobs[0]);
        }
      })
      .catch((err) => setError(errorMessage(err, 'Jobs could not be loaded.')))
      .finally(() => mounted && setLoadingJobs(false));
    return () => { mounted = false; };
  }, [jobId]);

  useEffect(() => {
    if (!jobId) {
      setApplications([]);
      return;
    }
    let mounted = true;
    setLoadingApps(true);
    setError('');
    hrApi.applications(jobId)
      .then((response) => {
        if (!mounted) return;
        const next = (response.applications || []).filter((app) => !eligibleStages || eligibleStages.includes(app.stage));
        setApplications(next);
        if (!next.some((app) => app.id === applicationId)) {
          handlersRef.current.onApplicationChange('');
          handlersRef.current.onApplicationSelected?.(null);
        }
      })
      .catch((err) => setError(errorMessage(err, 'Candidates could not be loaded.')))
      .finally(() => mounted && setLoadingApps(false));
    return () => { mounted = false; };
  }, [applicationId, eligibleStages, jobId]);

  const filteredJobs = useMemo(() => {
    const needle = jobSearch.trim().toLowerCase();
    if (!needle) return jobs;
    return jobs.filter((job) => formatJobLabel(job).toLowerCase().includes(needle));
  }, [jobSearch, jobs]);

  const filteredApplications = useMemo(() => {
    const needle = candidateSearch.trim().toLowerCase();
    if (!needle) return applications;
    return applications.filter((app) => formatCandidateLabel(app).toLowerCase().includes(needle) || (app.candidate?.email || '').toLowerCase().includes(needle));
  }, [applications, candidateSearch]);

  const selectedJob = jobs.find((job) => job.id === jobId);
  const selectedApplication = applications.find((app) => app.id === applicationId);

  const selectJob = (nextJobId) => {
    const nextJob = jobs.find((job) => job.id === nextJobId) || null;
    onJobChange(nextJobId);
    onApplicationChange('');
    onJobSelected?.(nextJob);
    onApplicationSelected?.(null);
  };

  const selectApplication = (nextApplicationId) => {
    const nextApplication = applications.find((app) => app.id === nextApplicationId) || null;
    onApplicationChange(nextApplicationId);
    onApplicationSelected?.(nextApplication);
  };

  return (
    <div className={compact ? 'space-y-4' : 'space-y-4 rounded-lg border border-zinc-800 bg-zinc-950 p-4'}>
      {error && <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-200">{error}</p>}
      <div>
        <label className="text-sm font-medium text-zinc-200">Job</label>
        <div className="mt-2 flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2">
          <Search className="h-4 w-4 shrink-0 text-zinc-500" />
          <input value={jobSearch} onChange={(event) => setJobSearch(event.target.value)} placeholder="Search jobs by title or Job ID" className="min-w-0 flex-1 bg-transparent text-sm text-zinc-100 outline-none placeholder:text-zinc-500" />
        </div>
        {loadingJobs ? <LoadingState label="Loading jobs..." /> : jobs.length === 0 ? <EmptyState title="No jobs available." description="Create a job before selecting candidates." /> : (
          <select value={jobId || ''} onChange={(event) => selectJob(event.target.value)} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100">
            <option value="">Select job</option>
            {filteredJobs.map((job) => <option key={job.id} value={job.id}>{formatJobLabel(job)}</option>)}
          </select>
        )}
        {selectedJob && <p className="mt-2 text-xs text-zinc-500">Selected: <span className="text-zinc-300">{selectedJob.title}</span> <Pill>{selectedJob.public_job_id || 'Job ID pending'}</Pill></p>}
      </div>

      {requireApplication && (
        <div>
          <label className="text-sm font-medium text-zinc-200">Candidate</label>
          <div className="mt-2 flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2">
            <Search className="h-4 w-4 shrink-0 text-zinc-500" />
            <input disabled={!jobId} value={candidateSearch} onChange={(event) => setCandidateSearch(event.target.value)} placeholder={jobId ? 'Search candidates by name or email' : 'Select a job first'} className="min-w-0 flex-1 bg-transparent text-sm text-zinc-100 outline-none placeholder:text-zinc-500 disabled:cursor-not-allowed" />
          </div>
          {!jobId ? <p className="mt-2 text-xs text-zinc-500">Candidate selector unlocks after choosing a job.</p> : loadingApps ? <LoadingState label="Loading candidates..." /> : applications.length === 0 ? <EmptyState title="No applicants for this job." description="Candidates appear after they apply to the selected job." /> : (
            <select value={applicationId || ''} onChange={(event) => selectApplication(event.target.value)} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100">
              <option value="">Select candidate</option>
              {filteredApplications.map((app) => <option key={app.id} value={app.id}>{formatCandidateLabel(app)}</option>)}
            </select>
          )}
          {selectedApplication && (
            <div className="mt-2 rounded-lg border border-zinc-800 bg-zinc-900 p-3 text-xs text-zinc-400">
              <p className="font-medium text-zinc-100">{selectedApplication.candidate?.name || 'Candidate'}</p>
              <p>{selectedApplication.candidate?.email || 'No email recorded'}</p>
              <p className="mt-1">Stage {selectedApplication.stage} · Score {selectedApplication.ranking?.final_score ?? 'Insufficient evidence'}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
