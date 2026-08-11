import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, BarChart3, BookOpen, BrainCircuit, Loader2, RefreshCw, Target, TrendingUp } from 'lucide-react';
import { CandidateNavigation, CandidatePageHeader, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { getInterviewPerformance } from '../../lib/interviewPerformanceApi';

const ranges = ['ALL_TIME', 'LAST_7_DAYS', 'LAST_30_DAYS', 'LAST_90_DAYS'];

function label(value) {
  return (value || '').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function score(value) {
  return value === null || value === undefined ? 'Not enough data' : `${Math.round(value)}%`;
}

function dateLabel(value) {
  if (!value) return 'Unknown';
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(value));
}

function OverviewCard({ title, value, hint }) {
  return <div className="glass-card p-5"><p className="text-sm text-zinc-500">{title}</p><p className="mt-2 text-2xl font-semibold text-white">{value}</p>{hint && <p className="mt-2 text-xs text-zinc-500">{hint}</p>}</div>;
}

function ScoreTrendChart({ points }) {
  if (!points.length) return <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 text-sm text-zinc-400">Complete interviews to see a score trend.</div>;
  if (points.length === 1) return <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 text-sm text-zinc-400">One completed interview: {score(points[0].score)}. Complete another interview to compare progress.</div>;
  const width = 640;
  const height = 180;
  const coords = points.map((point, index) => {
    const x = 28 + (index * (width - 56)) / Math.max(1, points.length - 1);
    const y = height - 24 - (Math.max(0, Math.min(100, point.score)) * (height - 48)) / 100;
    return { x, y, point };
  });
  const path = coords.map((item, index) => `${index === 0 ? 'M' : 'L'} ${item.x} ${item.y}`).join(' ');
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Completed interview score trend" className="h-56 w-full">
        <line x1="28" y1="24" x2="28" y2={height - 24} stroke="#3f3f46" />
        <line x1="28" y1={height - 24} x2={width - 28} y2={height - 24} stroke="#3f3f46" />
        <path d={path} fill="none" stroke="#22c55e" strokeWidth="3" />
        {coords.map(({ x, y, point }) => <circle key={point.session_id} cx={x} cy={y} r="5" fill={point.session_type === 'PROJECT' ? '#60a5fa' : '#22c55e'} />)}
      </svg>
      <div className="mt-3 grid gap-2 text-xs text-zinc-400 sm:grid-cols-2">
        {points.map((point) => <div key={point.session_id} className="flex justify-between gap-3"><span>{dateLabel(point.date)} - {label(point.interview_type)}</span><span>{score(point.score)}</span></div>)}
      </div>
    </div>
  );
}

function BarList({ items, emptyText }) {
  if (!items?.length) return <p className="rounded-lg border border-zinc-800 bg-zinc-950 p-4 text-sm text-zinc-400">{emptyText}</p>;
  return <div className="space-y-3">{items.map((item) => <div key={item.name} className="rounded-lg bg-zinc-900 p-3"><div className="flex items-center justify-between gap-4 text-sm"><span className="text-zinc-200">{label(item.name)}</span><span className="font-medium text-brand-300">{score(item.average_score)}</span></div><div className="mt-2 h-2 rounded-full bg-zinc-800" role="progressbar" aria-valuenow={Math.round(item.average_score)} aria-valuemin="0" aria-valuemax="100"><div className="h-2 rounded-full bg-brand-500" style={{ width: `${Math.max(0, Math.min(100, item.average_score))}%` }} /></div><p className="mt-2 text-xs text-zinc-500">{item.contributing_sessions} contributing session(s) - {label(item.confidence)} confidence</p></div>)}</div>;
}

function ActionLink({ route, children }) {
  if (!route) return null;
  const normalizedRoute = route.replace(/^\/candidate\/projects\/([^/]+)\/mentor\/?$/, '/candidate/mentor?mode=project&projectId=$1');
  return <Link to={normalizedRoute} className="inline-flex items-center rounded-lg bg-brand-500/10 px-3 py-2 text-sm text-brand-300 hover:bg-brand-500/20">{children}<ArrowRight className="ml-2 h-4 w-4" /></Link>;
}

export default function InterviewPerformance() {
  const [range, setRange] = useState('ALL_TIME');
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async (selectedRange = range, quiet = false, signal) => {
    if (quiet) setRefreshing(true); else setLoading(true);
    setError('');
    try {
      setDashboard(await getInterviewPerformance(selectedRange, signal));
    } catch (requestError) {
      if (requestError.name !== 'CanceledError') setError(requestError.message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [range]);

  useEffect(() => {
    const controller = new AbortController();
    load(range, false, controller.signal);
    return () => controller.abort();
  }, [load, range]);

  const overview = dashboard?.overview;
  const completed = overview?.completed_sessions || 0;
  const sortedCategories = useMemo(() => [...(dashboard?.category_breakdown || [])].sort((a, b) => a.average_score - b.average_score), [dashboard]);

  return (
    <div className="mx-auto max-w-7xl p-6">
      <CandidateNavigation />
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-3">
          <Link to="/candidate/interviews/mock" className="inline-flex items-center text-sm text-zinc-400 hover:text-white">General Mock Interview</Link>
          <Link to="/candidate/projects" className="inline-flex items-center text-sm text-zinc-400 hover:text-white">My Projects</Link>
        </div>
        <div className="flex flex-wrap gap-2">
          <select value={range} onChange={(event) => setRange(event.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:outline-none focus:ring-2 focus:ring-brand-500/60" aria-label="Performance time range">{ranges.map((item) => <option key={item} value={item}>{label(item)}</option>)}</select>
          <button type="button" onClick={() => load(range, true)} disabled={refreshing} className="inline-flex items-center rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200 hover:bg-zinc-900 disabled:opacity-60" aria-label="Refresh interview performance">{refreshing ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <RefreshCw className="mr-2 h-4 w-4" />}Refresh</button>
        </div>
      </div>
      <CandidatePageHeader title="Interview Performance" subtitle="Understand your interview readiness, improvement trends, strengths, weak areas, and the best next steps for practice." />

      {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
      {loading ? <div className="glass-card flex h-72 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-brand-400" /></div> : dashboard && (
        <>
          {completed === 0 ? (
            <section className="glass-card p-8 text-center">
              <Target className="mx-auto mb-4 h-10 w-10 text-brand-300" />
              <h2 className="text-2xl font-semibold text-white">Complete an interview to unlock performance insights.</h2>
              <p className="mx-auto mt-3 max-w-2xl text-sm leading-6 text-zinc-400">This dashboard uses completed practice interviews only. Active and abandoned sessions appear in activity, but they do not affect scores.</p>
              <div className="mt-6 flex flex-wrap justify-center gap-3"><ActionLink route="/candidate/interviews/mock">Start General Mock Interview</ActionLink><ActionLink route="/candidate/projects">Open My Projects</ActionLink></div>
            </section>
          ) : (
            <div className="space-y-6">
              <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
                <OverviewCard title="Completed Interviews" value={overview.completed_sessions} />
                <OverviewCard title="Average Score" value={score(overview.average_score)} />
                <OverviewCard title="Latest Score" value={score(overview.latest_score)} hint={overview.score_change !== null && overview.score_change !== undefined ? `Change: ${overview.score_change > 0 ? '+' : ''}${Math.round(overview.score_change)} points` : 'Need 2 sessions for change'} />
                <OverviewCard title="Best Score" value={score(overview.best_score)} />
                <OverviewCard title="Readiness" value={dashboard.readiness.score === null || dashboard.readiness.score === undefined ? 'Not enough data' : score(dashboard.readiness.score)} hint={label(dashboard.readiness.level)} />
                <OverviewCard title="Active Interviews" value={overview.active_sessions} />
              </section>

              <section className="grid gap-6 lg:grid-cols-[1.4fr_0.8fr]">
                <div className="glass-card p-6"><div className="mb-4 flex items-center gap-2"><TrendingUp className="h-5 w-5 text-brand-300" /><h2 className="text-xl font-semibold text-white">Score Trend</h2></div><ScoreTrendChart points={dashboard.score_trend} /></div>
                <div className="glass-card p-6"><div className="mb-3 flex items-center justify-between"><h2 className="text-xl font-semibold text-white">Readiness</h2><StatusBadge status={label(dashboard.readiness.confidence)} /></div><p className="text-3xl font-bold text-brand-300">{dashboard.readiness.score === null || dashboard.readiness.score === undefined ? 'Not enough data' : score(dashboard.readiness.score)}</p><p className="mt-3 text-sm leading-6 text-zinc-400">{dashboard.readiness.explanation}</p><p className="mt-4 rounded-lg bg-zinc-900 p-3 text-xs leading-5 text-zinc-500">{dashboard.readiness.disclaimer}</p></div>
              </section>

              <section className="grid gap-6 lg:grid-cols-2">
                <div className="glass-card p-6"><div className="mb-4 flex items-center gap-2"><BarChart3 className="h-5 w-5 text-brand-300" /><h2 className="text-xl font-semibold text-white">Lowest Categories</h2></div><BarList items={sortedCategories.slice(0, 6)} emptyText="No category scores available." /></div>
                <div className="glass-card p-6"><h2 className="mb-4 text-xl font-semibold text-white">Interview Types</h2><BarList items={dashboard.interview_type_breakdown} emptyText="No completed interview types yet." /></div>
              </section>

              <section className="grid gap-6 lg:grid-cols-2">
                <div className="glass-card p-6"><h2 className="mb-4 text-xl font-semibold text-white">Strengths</h2><div className="space-y-3">{dashboard.strengths.map((item) => <div key={item.name} className="rounded-lg bg-zinc-900 p-4"><div className="flex justify-between gap-3"><h3 className="font-medium text-white">{label(item.name)}</h3><span className="text-brand-300">{score(item.score)}</span></div><p className="mt-2 text-sm text-zinc-400">{item.reason}</p><p className="mt-2 text-xs text-zinc-500">{item.evidence_summary}</p></div>)}</div></div>
                <div className="glass-card p-6"><h2 className="mb-4 text-xl font-semibold text-white">Weak Areas</h2><div className="space-y-3">{dashboard.weak_areas.map((item) => <div key={item.topic} className="rounded-lg bg-zinc-900 p-4"><div className="flex justify-between gap-3"><h3 className="font-medium text-white">{label(item.topic)}</h3><span className="text-blue-300">{score(item.average_score)}</span></div><p className="mt-2 text-sm text-zinc-400">{item.recommended_action}</p><div className="mt-3 flex flex-wrap gap-2">{item.related_lessons?.[0] && <ActionLink route={item.related_lessons[0].route}>Review Lesson</ActionLink>}{item.mentor_project_id && <ActionLink route={`/candidate/mentor?mode=project&projectId=${item.mentor_project_id}`}>Ask Mentor</ActionLink>}<ActionLink route="/candidate/interviews/mock">Practice</ActionLink></div></div>)}</div></div>
              </section>

              <section className="grid gap-6 lg:grid-cols-2">
                <div className="glass-card p-6"><h2 className="mb-4 text-xl font-semibold text-white">Recurring Mistakes</h2><div className="space-y-3">{dashboard.recurring_mistakes.length ? dashboard.recurring_mistakes.map((item) => <div key={item.label} className="rounded-lg bg-zinc-900 p-4"><div className="flex justify-between gap-3"><h3 className="font-medium text-white">{item.label}</h3><span className="text-zinc-400">{item.occurrence_count}x</span></div><p className="mt-2 text-sm text-zinc-400">{item.recommended_practice_action}</p></div>) : <p className="text-sm text-zinc-400">No recurring mistakes detected yet.</p>}</div></div>
                <div className="glass-card p-6"><h2 className="mb-4 text-xl font-semibold text-white">Recommended Next Steps</h2><div className="space-y-3">{dashboard.recommended_actions.map((item) => <div key={`${item.title}-${item.route}`} className="rounded-lg bg-zinc-900 p-4"><div className="flex flex-wrap items-center gap-2"><h3 className="font-medium text-white">{item.title}</h3><StatusBadge status={item.priority} /></div><p className="mt-2 text-sm text-zinc-400">{item.reason}</p>{item.route && <div className="mt-3"><ActionLink route={item.route}>Open</ActionLink></div>}</div>)}</div></div>
              </section>

              {!!dashboard.project_performance.length && <section className="glass-card p-6"><h2 className="mb-4 text-xl font-semibold text-white">Project Performance</h2><div className="grid gap-4 lg:grid-cols-2">{dashboard.project_performance.map((item) => <div key={item.project_id} className="rounded-lg bg-zinc-900 p-4"><div className="flex justify-between gap-3"><h3 className="font-medium text-white">{item.project_name}</h3><span className="text-brand-300">{score(item.average_score)}</span></div><p className="mt-2 text-sm text-zinc-400">{item.completed_interview_count} completed project interview(s). Learning: {score(item.learning_progress_percent)}</p><div className="mt-3 flex flex-wrap gap-2"><ActionLink route={item.actions.open_project}>Open Project</ActionLink><ActionLink route={item.actions.continue_learning}>Continue Learning</ActionLink><ActionLink route={item.actions.ask_mentor}>Ask Mentor</ActionLink><ActionLink route={item.actions.start_project_interview}>Start Interview</ActionLink></div></div>)}</div></section>}

              <section className="glass-card p-6"><h2 className="mb-4 text-xl font-semibold text-white">Recent Activity</h2><div className="space-y-3">{dashboard.recent_sessions.map((item) => <div key={`${item.session_type}-${item.session_id}`} className="flex flex-col gap-3 rounded-lg bg-zinc-900 p-4 md:flex-row md:items-center md:justify-between"><div><div className="flex flex-wrap gap-2"><StatusBadge status={item.status} /><StatusBadge status={label(item.interview_type)} /></div><p className="mt-2 text-sm text-zinc-300">{item.title} - {label(item.difficulty)} - {score(item.score)}</p><p className="mt-1 text-xs text-zinc-500">{dateLabel(item.date)}</p></div><ActionLink route={item.route}>{item.action_label}</ActionLink></div>)}</div></section>

              <section className="glass-card p-6"><div className="flex items-center gap-2"><BrainCircuit className="h-5 w-5 text-purple-300" /><h2 className="text-xl font-semibold text-white">Preparation Summary</h2></div><p className="mt-3 text-sm leading-6 text-zinc-400">{dashboard.ai_summary.summary}</p></section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
