import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { BarChart3, BriefcaseBusiness, KanbanSquare, TrendingUp, Users } from 'lucide-react';
import HRShell from '../../components/hr/HRShell';
import { EmptyState, ErrorState, LoadingState, StatCard } from '../../components/hr/HRShared';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

const stageOrder = ['APPLIED', 'AI_SCREENING', 'SHORTLISTED', 'INTERVIEW_SCHEDULED', 'INTERVIEWED', 'OFFERED', 'SELECTED', 'REJECTED'];
const metricOrder = [
  'active_jobs',
  'total_applicants',
  'new_applicants',
  'shortlisted_candidates',
  'interviews_scheduled',
  'offers_awaiting_action',
  'selected_candidates',
  'average_match_score',
];

function formatLabel(value) {
  return String(value || '').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function Panel({ title, description, icon: Icon, children }) {
  return (
    <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white">{title}</h2>
          {description && <p className="mt-1 text-sm leading-5 text-zinc-500">{description}</p>}
        </div>
        {Icon && (
          <span className="rounded-lg border border-zinc-800 bg-zinc-900 p-2 text-zinc-400">
            <Icon className="h-4 w-4" />
          </span>
        )}
      </div>
      {children}
    </section>
  );
}

function StageRow({ stage, count, total }) {
  const percent = total > 0 ? Math.round((count / total) * 100) : 0;
  return (
    <Link to={`/hr/applicants?stage=${stage}`} className="interactive-surface block rounded-lg border border-zinc-800 bg-zinc-900 p-3 hover:border-brand-500">
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-medium text-zinc-200">{formatLabel(stage)}</span>
        <span className="text-sm font-semibold text-white">{count}</span>
      </div>
      <div className="mt-3 h-2 overflow-hidden rounded-full bg-zinc-800">
        <div className="h-full rounded-full bg-brand-500" style={{ width: `${percent}%` }} />
      </div>
      <p className="mt-2 text-xs text-zinc-500">{percent}% of applicants</p>
    </Link>
  );
}

export default function HRAnalytics() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = () => {
    setLoading(true);
    setError('');
    hrApi.analytics()
      .then(setData)
      .catch((e) => setError(errorMessage(e, 'Analytics could not be loaded.')))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const metrics = data?.metrics || {};
  const stages = data?.pipeline_stage_distribution || {};
  const applicantsByJob = data?.applicants_by_job || [];
  const totalApplicants = metrics.total_applicants || 0;

  const orderedMetrics = metricOrder
    .filter((key) => Object.prototype.hasOwnProperty.call(metrics, key))
    .map((key) => ({ key, label: formatLabel(key), value: metrics[key] ?? 'No data' }));
  const topJobs = [...applicantsByJob]
    .sort((a, b) => (b.count || 0) - (a.count || 0))
    .slice(0, 6);

  return (
    <HRShell title="Analytics" context="Recruitment performance overview">
      {loading ? <LoadingState label="Loading analytics..." /> : error ? <ErrorState message={error} onRetry={load} /> : !totalApplicants ? (
        <EmptyState title="Analytics will appear after recruitment activity begins." description="Metrics are calculated only from persisted applications, interviews, and offers." />
      ) : (
        <div className="space-y-5">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {orderedMetrics.map((metric) => <StatCard key={metric.key} label={metric.label} value={metric.value} />)}
          </div>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.25fr)_minmax(320px,0.75fr)]">
            <Panel title="Stage Distribution" description="Candidate volume across the Hiring Board." icon={KanbanSquare}>
              <div className="grid gap-3 md:grid-cols-2">
                {stageOrder.map((stage) => (
                  <StageRow key={stage} stage={stage} count={stages[stage] || 0} total={totalApplicants} />
                ))}
              </div>
            </Panel>

            <div className="grid gap-4">
              <Panel title="Score Health" description="Overall match quality from scored applications." icon={TrendingUp}>
                <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-4">
                  <p className="text-sm text-zinc-500">Average match score</p>
                  <p className="mt-2 text-3xl font-semibold text-white">{metrics.average_match_score ?? 'No data'}</p>
                </div>
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
                    <p className="text-xs uppercase text-zinc-500">Selected</p>
                    <p className="mt-2 text-xl font-semibold text-white">{metrics.selected_candidates || 0}</p>
                  </div>
                  <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
                    <p className="text-xs uppercase text-zinc-500">Shortlisted</p>
                    <p className="mt-2 text-xl font-semibold text-white">{metrics.shortlisted_candidates || 0}</p>
                  </div>
                </div>
              </Panel>

              <Panel title="Recruiting Activity" description="Current operational workload." icon={BarChart3}>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
                    <CalendarMetric label="Scheduled interviews" value={metrics.interviews_scheduled || 0} />
                  </div>
                  <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3">
                    <CalendarMetric label="Offers awaiting action" value={metrics.offers_awaiting_action || metrics.offers_sent || 0} />
                  </div>
                </div>
              </Panel>
            </div>
          </div>

          <Panel title="Applicants By Job" description="Applicant distribution across active jobs." icon={BriefcaseBusiness}>
            {topJobs.length === 0 ? (
              <p className="text-sm text-zinc-500">No active jobs have applicants yet.</p>
            ) : (
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {topJobs.map((job) => {
                  const percent = totalApplicants > 0 ? Math.round(((job.count || 0) / totalApplicants) * 100) : 0;
                  return (
                    <Link key={job.job_id} to={`/hr/jobs/${job.job_id}`} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-900 p-4 hover:border-zinc-600">
                      <div className="flex items-start justify-between gap-3">
                        <h3 className="line-clamp-2 text-sm font-semibold text-white">{job.title || 'Untitled job'}</h3>
                        <Users className="h-4 w-4 shrink-0 text-zinc-500" />
                      </div>
                      <p className="mt-3 text-2xl font-semibold text-white">{job.count || 0}</p>
                      <p className="mt-1 text-xs text-zinc-500">{percent}% of applicant pool</p>
                    </Link>
                  );
                })}
              </div>
            )}
          </Panel>
        </div>
      )}
    </HRShell>
  );
}

function CalendarMetric({ label, value }) {
  return (
    <>
      <p className="text-xs uppercase text-zinc-500">{label}</p>
      <p className="mt-2 text-xl font-semibold text-white">{value}</p>
    </>
  );
}
