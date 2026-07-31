import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Upload, Loader2, CheckCircle2, RefreshCw, AlertCircle, Eye } from 'lucide-react';
import { CandidateNavigation } from '../../components/candidate/CandidatePortalComponents';
import { getCandidateOpenJobs, submitCandidateApplication } from '../../lib/candidateJobsApi';
import { candidateRecruitmentApi } from '../../lib/candidateRecruitmentApi';

const MAX_RESUME_BYTES = 5 * 1024 * 1024;

function getJobId(job) {
  return job?.id || job?._id || job?.job_id || '';
}

function jobLabel(job) {
  const details = [job?.company, job?.location, job?.employment_type].filter(Boolean).join(' - ');
  return details ? `${job.title} - ${details}` : job.title;
}

function validateResume(file) {
  if (!file) return '';
  if (file.type && file.type !== 'application/pdf') {
    return 'Please upload a PDF resume.';
  }
  if (!file.name?.toLowerCase().endsWith('.pdf')) {
    return 'Please upload a PDF resume.';
  }
  if (file.size > MAX_RESUME_BYTES) {
    return 'Please upload a PDF smaller than 5MB.';
  }
  return '';
}

export default function ApplyJob() {
  const [jobs, setJobs] = useState([]);
  const [selectedJobId, setSelectedJobId] = useState('');
  const [file, setFile] = useState(null);
  const [jobsLoading, setJobsLoading] = useState(true);
  const [jobsError, setJobsError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [formError, setFormError] = useState('');

  const selectedJob = useMemo(
    () => jobs.find(job => getJobId(job) === selectedJobId),
    [jobs, selectedJobId]
  );
  const fileError = validateResume(file);
  const canSubmit = Boolean(selectedJob && file && !fileError && !submitting && !jobsLoading);

  const loadJobs = useCallback(async (signal) => {
    setJobsLoading(true);
    setJobsError('');
    try {
      const openJobs = await getCandidateOpenJobs({ signal });
      setJobs(openJobs);
      setSelectedJobId(current => (
        openJobs.some(job => getJobId(job) === current) ? current : ''
      ));
    } catch (error) {
      if (error.name === 'AbortError' || signal?.aborted) return;
      setJobs([]);
      setSelectedJobId('');
      setJobsError(error.message || 'Unable to load open roles right now.');
    } finally {
      if (!signal?.aborted) setJobsLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadJobs(controller.signal);
    return () => controller.abort();
  }, [loadJobs]);

  const handleFileChange = (event) => {
    const nextFile = event.target.files?.[0] || null;
    setFile(nextFile);
    setFormError('');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!canSubmit) {
      setFormError(fileError || 'Select an open role and upload your PDF resume.');
      return;
    }

    setSubmitting(true);
    setResult(null);
    setFormError('');

    try {
      const response = await submitCandidateApplication({ jobId: selectedJobId, file });
      setResult(response);
    } catch (error) {
      setFormError(error.message || 'Application failed. Please try again.');
      if (error.status === 404 || error.status === 409) {
        loadJobs();
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="candidate-page mx-auto">
      <CandidateNavigation />
      <Link to="/candidate" className="mb-6 inline-flex items-center text-zinc-400 transition-colors hover:text-white">
        <ArrowLeft className="mr-2 h-4 w-4" /> Back to Candidate Dashboard
      </Link>

      <div className="glass-card p-6 sm:p-8">
        <h1 className="mb-8 text-3xl font-bold">Official Job Application</h1>

        {!result ? (
          <form onSubmit={handleSubmit} className="space-y-6">
            {(formError || fileError) && (
              <div className="flex items-start gap-3 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{formError || fileError}</span>
              </div>
            )}

            <div>
              <div className="mb-2 flex items-center justify-between gap-3">
                <label htmlFor="candidate-job-select" className="block text-sm font-medium text-zinc-300">
                  Select a Job
                </label>
                {jobsError && (
                  <button
                    type="button"
                    onClick={() => loadJobs()}
                    className="inline-flex items-center gap-2 rounded-md border border-zinc-700 px-3 py-1.5 text-xs font-medium text-zinc-200 transition-colors hover:border-brand-500 hover:text-white"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Retry
                  </button>
                )}
              </div>

              <select
                id="candidate-job-select"
                required
                value={selectedJobId}
                onChange={event => {
                  setSelectedJobId(event.target.value);
                  setFormError('');
                }}
                disabled={jobsLoading || submitting || jobs.length === 0}
                className="candidate-job-select w-full rounded-lg border border-zinc-700 bg-zinc-900 px-4 py-3 text-white transition-colors focus:border-brand-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-70"
              >
                <option value="" disabled>
                  {jobsLoading ? 'Loading open roles...' : jobs.length ? '-- Choose an open role --' : 'No open roles available'}
                </option>
                {jobs.map(job => {
                  const jobId = getJobId(job);
                  if (!jobId) return null;
                  return (
                    <option key={jobId} value={jobId}>
                      {jobLabel(job)}
                    </option>
                  );
                })}
              </select>

              {jobsError && (
                <p className="mt-2 text-sm text-red-300">{jobsError}</p>
              )}
              {!jobsLoading && !jobsError && jobs.length === 0 && (
                <p className="mt-2 text-sm text-zinc-400">
                  No open roles are available right now.
                </p>
              )}
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-zinc-300">Upload Resume (PDF)</label>
              <div className="relative cursor-pointer rounded-xl border-2 border-dashed border-zinc-700 bg-zinc-900/50 p-8 text-center transition-colors hover:border-brand-500">
                <input
                  required
                  type="file"
                  accept="application/pdf,.pdf"
                  onChange={handleFileChange}
                  className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                />
                <Upload className="mx-auto mb-3 h-10 w-10 text-zinc-500" />
                <p className="font-medium text-zinc-300">
                  {file ? file.name : 'Click or drag to upload your PDF resume'}
                </p>
                <p className="mt-1 text-xs text-zinc-500">Maximum file size: 5MB</p>
              </div>
            </div>

            <div className="pt-4">
              <button
                type="submit"
                disabled={!canSubmit}
                className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-6 py-4 font-medium text-white shadow-lg shadow-brand-500/20 transition-colors hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting ? (
                  <><Loader2 className="mr-2 h-5 w-5 animate-spin" /> Processing Application & Evaluation...</>
                ) : (
                  'Submit Application'
                )}
              </button>
            </div>
          </form>
        ) : (
          <div className="py-8 text-center">
            <div className="mx-auto mb-6 flex h-20 w-20 items-center justify-center rounded-full bg-brand-500/20">
              <CheckCircle2 className="h-10 w-10 text-brand-400" />
            </div>
            <h2 className="mb-4 text-3xl font-bold">Application submitted successfully</h2>
            <p className="mx-auto mb-8 max-w-md text-zinc-400">
              Your submitted resume snapshot is now attached to this application.
            </p>

            <div className="mx-auto mb-8 max-w-md rounded-xl border border-zinc-800 bg-zinc-900/80 p-6 text-left">
              <h3 className="mb-4 text-lg font-semibold text-brand-400">Submission Summary</h3>
              <div className="mb-2 flex items-center justify-between gap-4">
                <span className="text-zinc-400">Candidate:</span>
                <span className="truncate font-medium text-white">{result.application?.candidate_name || result.candidate?.name || 'Candidate'}</span>
              </div>
              <div className="mb-2 flex items-center justify-between gap-4">
                <span className="text-zinc-400">Email:</span>
                <span className="truncate font-medium text-white">{result.application?.candidate_email || result.candidate?.email || 'N/A'}</span>
              </div>
              <div className="mb-2 flex items-center justify-between gap-4">
                <span className="text-zinc-400">Job:</span>
                <span className="truncate font-medium text-white">{result.application?.job_title || selectedJob?.title || 'Selected role'}</span>
              </div>
              <div className="mb-4 flex items-center justify-between gap-4">
                <span className="text-zinc-400">Resume:</span>
                <span className="truncate font-medium text-white">{result.application?.resume_filename || file?.name || 'Submitted PDF'}</span>
              </div>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-zinc-400">Rank Tier:</span>
                <span className="font-medium text-white">{result.ranking?.rank_tier || 'N/A'}</span>
              </div>
              <div className="mb-4 flex items-center justify-between">
                <span className="text-zinc-400">Final Score:</span>
                <span className="text-3xl font-bold text-brand-400 drop-shadow-sm">
                  {result.ranking?.final_score ? Math.round(result.ranking.final_score) : 0}
                  <span className="text-lg text-zinc-600">/100</span>
                </span>
              </div>
              <div className="mt-4 rounded-lg bg-zinc-950 p-3 text-sm text-zinc-400">
                <p className="mb-1 font-medium text-zinc-300">Feedback:</p>
                {result.ranking?.reason || result.reason}
              </div>
            </div>

            <div className="flex flex-wrap justify-center gap-3">
              <Link to="/candidate/applications" className="rounded-lg bg-brand-500 px-5 py-3 font-medium text-white transition-colors hover:bg-brand-600">View My Applications</Link>
              {result.application?.id && (
                <button
                  type="button"
                  onClick={() => candidateRecruitmentApi.viewApplicationResume(result.application.id, result.application.resume_filename)}
                  className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 px-5 py-3 font-medium text-zinc-200 transition-colors hover:border-brand-500"
                >
                  <Eye className="h-4 w-4" /> View Submitted Resume
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  setResult(null);
                  setFile(null);
                  setSelectedJobId('');
                  setFormError('');
                }}
                className="rounded-lg bg-zinc-800 px-5 py-3 font-medium text-white transition-colors hover:bg-zinc-700"
              >
                Back to Jobs
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
