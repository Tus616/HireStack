import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Plus, Users } from 'lucide-react';
import HRShell from '../../components/hr/HRShell';
import { EmptyState, ErrorState, LoadingState, Pill } from '../../components/hr/HRShared';
import { DestructiveButton } from '../../components/hr/HRWorkspaceLayout';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

export default function HRJobs() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [workingId, setWorkingId] = useState('');
  const navigate = useNavigate();
  const load = async () => {
    setLoading(true); setError('');
    try { setJobs((await hrApi.jobs()).jobs || []); } catch (e) { setError(errorMessage(e, 'Jobs could not be loaded.')); } finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const deleteJob = async (job) => {
    const linkedCount = job.metrics?.total_applicants || 0;
    const message = linkedCount > 0
      ? `Delete ${job.public_job_id || job.title} from active jobs? ${linkedCount} linked applicant record(s) will remain preserved.`
      : `Delete ${job.public_job_id || job.title}? Draft jobs without linked records are permanently removed.`;
    if (!window.confirm(message)) return;
    setWorkingId(job.id);
    setError('');
    try {
      await hrApi.deleteJob(job.id);
      setJobs((current) => current.filter((item) => item.id !== job.id));
      load();
    } catch (e) {
      setError(errorMessage(e, 'Job could not be deleted from the active workspace.'));
    } finally {
      setWorkingId('');
    }
  };

  return (
    <HRShell title="Jobs">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-zinc-500">Manage draft, published, paused, and closed roles.</p>
        <Link to="/hr/jobs/new" className="interactive-surface inline-flex items-center gap-2 rounded-lg border border-transparent bg-brand-500 px-4 py-2 text-sm font-medium text-white"><Plus className="h-4 w-4" />Create Job</Link>
      </div>
      {loading ? <LoadingState label="Loading jobs..." /> : error ? <ErrorState message={error} onRetry={load} /> : jobs.length === 0 ? <EmptyState title="No jobs created yet" description="Create your first role to start receiving applications." /> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {jobs.map((job) => (
            <article key={job.id} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4">
              <div className="flex items-start justify-between gap-3"><h2 className="font-semibold text-white">{job.title}</h2><Pill>{job.status}</Pill></div>
              <p className="mt-2 inline-flex rounded-md border border-zinc-800 bg-zinc-900 px-2 py-1 font-mono text-xs text-zinc-300">{job.public_job_id || 'Job ID pending'}</p>
              <p className="mt-1 text-sm text-zinc-500">{[job.department, job.location, job.employment_type].filter(Boolean).join(' - ') || 'No location details'}</p>
              <p className="mt-3 line-clamp-3 text-sm text-zinc-400">{job.job_description}</p>
              <div className="mt-4 flex flex-wrap gap-2">{(job.required_skills || []).slice(0, 4).map((skill) => <Pill key={skill}>{skill}</Pill>)}</div>
              <div className="mt-4 grid grid-cols-3 gap-2 text-center text-xs text-zinc-500">
                <span>{job.metrics?.total_applicants || 0}<br />Applicants</span><span>{job.metrics?.interviews || 0}<br />Interviews</span><span>{job.metrics?.offers || 0}<br />Offers</span>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <button onClick={() => navigate(`/hr/jobs/${job.id}`)} className="interactive-surface flex-1 rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200">Open</button>
                <button onClick={() => navigate(`/hr/jobs/${job.id}/pipeline`)} className="interactive-surface inline-flex items-center gap-2 rounded-lg border border-transparent bg-zinc-800 px-3 py-2 text-sm text-white"><Users className="h-4 w-4" />Hiring Board</button>
                <DestructiveButton loading={workingId === job.id} className="px-3 py-2 text-sm" onClick={() => deleteJob(job)}>Delete</DestructiveButton>
              </div>
            </article>
          ))}
        </div>
      )}
    </HRShell>
  );
}
