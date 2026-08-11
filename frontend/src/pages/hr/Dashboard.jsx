import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BarChart3,
  BriefcaseBusiness,
  CalendarDays,
  ClipboardList,
  GitCompareArrows,
  KanbanSquare,
  MessageSquareText,
  Plus,
  Send,
  Users,
} from 'lucide-react';
import HRShell from '../../components/hr/HRShell';
import { ErrorState, LoadingState, StatCard } from '../../components/hr/HRShared';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

const funnelStages = ['APPLIED', 'AI_SCREENING', 'SHORTLISTED', 'INTERVIEW_SCHEDULED', 'INTERVIEWED', 'OFFERED', 'SELECTED', 'REJECTED'];

function stageLabel(stage) {
  return String(stage || '').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function DashboardCard({ title, description, icon: Icon, to, meta, children }) {
  const surfaceClass = to ? 'interactive-surface' : 'hr-hover-surface';
  const content = (
    <div className={`${surfaceClass} flex h-full flex-col rounded-lg border border-zinc-800 bg-zinc-950 p-4`}>
      <div className="flex items-start justify-between gap-3">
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
      {meta && <p className="mt-4 text-sm font-medium text-zinc-300">{meta}</p>}
      {children}
    </div>
  );
  return to ? <Link to={to} className="block h-full">{content}</Link> : content;
}

function ActionLink({ to, icon, children, primary = false }) {
  const Icon = icon;
  const className = primary
    ? 'interactive-surface inline-flex items-center justify-center gap-2 rounded-lg border border-transparent bg-brand-500 px-3 py-2 text-sm font-medium text-white hover:bg-brand-600'
    : 'interactive-surface inline-flex items-center justify-center gap-2 rounded-lg border border-zinc-700 px-3 py-2 text-sm font-medium text-zinc-200 hover:border-zinc-500 hover:bg-zinc-900';
  return (
    <Link to={to} className={className}>
      <Icon className="h-4 w-4" />
      {children}
    </Link>
  );
}

export default function Dashboard() {
  const [analytics, setAnalytics] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const [a, j] = await Promise.all([hrApi.analytics(), hrApi.jobs()]);
      setAnalytics(a);
      setJobs(j.jobs || []);
    } catch (e) {
      setError(errorMessage(e, 'Dashboard could not be loaded.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const m = analytics?.metrics || {};
  const funnel = analytics?.pipeline_stage_distribution || {};
  const activePipelineCount = funnelStages
    .filter((stage) => !['SELECTED', 'REJECTED'].includes(stage))
    .reduce((sum, stage) => sum + (funnel[stage] || 0), 0);

  const moduleCards = useMemo(() => ([
    {
      title: 'Review Applicants',
      description: 'Open submitted applications and resume details.',
      icon: Users,
      to: '/hr/applicants',
      meta: `${m.new_applicants || 0} pending reviews`,
    },
    {
      title: 'Hiring Board',
      description: 'Move candidates through the recruitment stages.',
      icon: KanbanSquare,
      to: '/hr/pipeline',
      meta: `${activePipelineCount} active candidates`,
    },
    {
      title: 'Interviews',
      description: 'Manage scheduled and completed interviews.',
      icon: CalendarDays,
      to: '/hr/interviews',
      meta: `${m.interviews_scheduled || 0} scheduled`,
    },
    {
      title: 'Messages',
      description: 'Send updates and review candidate replies.',
      icon: MessageSquareText,
      to: '/hr/messages',
      meta: `${m.unread_candidate_responses || 0} unread responses`,
    },
    {
      title: 'Offers',
      description: 'Create, send, and track offer decisions.',
      icon: Send,
      to: '/hr/offers',
      meta: `${m.offers_awaiting_action || m.offers_sent || 0} awaiting action`,
    },
    {
      title: 'Analytics',
      description: 'Review hiring funnel and score performance.',
      icon: BarChart3,
      to: '/hr/analytics',
      meta: m.average_match_score == null ? 'No average score yet' : `${m.average_match_score} avg match score`,
    },
  ]), [activePipelineCount, m.average_match_score, m.interviews_scheduled, m.new_applicants, m.offers_awaiting_action, m.offers_sent, m.unread_candidate_responses]);

  return (
    <HRShell title="Dashboard" context="Recruitment command center">
      {loading ? <LoadingState label="Loading dashboard..." /> : error ? <ErrorState message={error} onRetry={load} /> : (
        <div className="space-y-5">
          <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
            <StatCard label="Active jobs" value={m.active_jobs || 0} />
            <StatCard label="Total applicants" value={m.total_applicants || 0} />
            <StatCard label="Pending reviews" value={m.new_applicants || 0} />
            <StatCard label="Shortlisted" value={m.shortlisted_candidates || 0} />
            <StatCard label="Upcoming interviews" value={m.interviews_scheduled || 0} />
            <StatCard label="Offers awaiting action" value={m.offers_awaiting_action || m.offers_sent || 0} />
          </div>

          <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <h2 className="text-base font-semibold text-white">Quick Actions</h2>
                <p className="mt-1 text-sm text-zinc-500">Create work or jump into active recruiting areas.</p>
              </div>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                <ActionLink to="/hr/jobs/new" icon={Plus} primary>Create Job</ActionLink>
                <ActionLink to="/hr/applicants" icon={ClipboardList}>Applicants</ActionLink>
                <ActionLink to="/hr/pipeline" icon={KanbanSquare}>Hiring Board</ActionLink>
                <ActionLink to="/hr/interviews" icon={CalendarDays}>Interviews</ActionLink>
                <ActionLink to="/hr/offers" icon={Send}>Offers</ActionLink>
              </div>
            </div>
          </section>

          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {moduleCards.map((card) => <DashboardCard key={card.title} {...card} />)}
          </div>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.35fr)_minmax(280px,0.65fr)]">
            <DashboardCard title="Hiring Funnel" description="Current candidates by stage." icon={KanbanSquare}>
              <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {funnelStages.map((stage) => (
                  <Link key={stage} to={`/hr/applicants?stage=${stage}`} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3 hover:border-brand-500">
                    <p className="text-xs uppercase text-zinc-500">{stageLabel(stage)}</p>
                    <p className="mt-2 text-xl font-semibold text-white">{funnel[stage] || 0}</p>
                  </Link>
                ))}
              </div>
            </DashboardCard>

            <DashboardCard title="Jobs" description="Active job workspace." icon={BriefcaseBusiness} to="/hr/jobs" meta={`${jobs.length} visible jobs`}>
              <div className="mt-4 flex items-center gap-2 text-sm text-zinc-500">
                <GitCompareArrows className="h-4 w-4" />
                Compare candidates from job detail pages
              </div>
            </DashboardCard>
          </div>
        </div>
      )}
    </HRShell>
  );
}
