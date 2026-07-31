import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Bot, ChevronDown, Loader2, Send, StopCircle } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { abandonProjectInterview, getProjectInterview, submitProjectInterviewAnswer } from '../../lib/candidateProjectsApi';

function Evidence({ refs = [] }) {
  const [open, setOpen] = useState(false);
  if (!refs.length) return null;
  return (
    <div className="mt-4 rounded-lg border border-zinc-800 bg-zinc-950">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center justify-between px-4 py-3 text-sm text-zinc-200">Supporting evidence <ChevronDown className={`h-4 w-4 ${open ? 'rotate-180' : ''}`} /></button>
      {open && <div className="space-y-2 border-t border-zinc-800 p-4">{refs.map((ref, i) => <div key={`${ref.relative_path}-${i}`} className="rounded bg-zinc-900 p-3 text-xs text-zinc-400"><p className="break-words font-medium text-brand-300">{ref.relative_path}{ref.line_start ? `:${ref.line_start}-${ref.line_end || ref.line_start}` : ''}</p><p className="mt-1">{ref.reason}</p>{ref.snippet && <pre className="mt-2 max-h-32 overflow-auto whitespace-pre-wrap rounded bg-black/30 p-2 text-zinc-300">{ref.snippet}</pre>}</div>)}</div>}
    </div>
  );
}

function Report({ report, projectId }) {
  if (!report) return null;
  return (
    <section className="glass-card p-6">
      <h2 className="text-2xl font-semibold text-white">Final Report</h2>
      <p className="mt-2 text-zinc-400">{report.summary}</p>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Overall Score</p><p className="mt-1 text-2xl font-bold text-brand-300">{Math.round(report.overall_score)}%</p></div>
        <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Next Difficulty</p><p className="mt-1 text-zinc-100">{report.recommended_next_difficulty}</p></div>
      </div>
      <div className="mt-5 grid gap-5 md:grid-cols-2">
        <div><h3 className="font-medium text-white">Strengths</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-400">{report.strongest_areas.map((item) => <li key={item}>{item}</li>)}</ul></div>
        <div><h3 className="font-medium text-white">Weak Areas</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-400">{report.weak_areas.map((item) => <li key={item}>{item}</li>)}</ul></div>
      </div>
      <div className="mt-5">
        <h3 className="font-medium text-white">Recommendations</h3>
        <div className="mt-2 space-y-2">{report.recommendations.map((item) => item.recommendation_type === 'lesson' ? <Link key={item.title} to={`/candidate/projects/${projectId}/learn/${item.lesson_id}`} className="block rounded-lg bg-zinc-900 px-3 py-2 text-sm text-brand-300">{item.title}</Link> : <Link key={item.title} to={`/candidate/mentor?mode=project&projectId=${projectId}`} className="block rounded-lg bg-zinc-900 px-3 py-2 text-sm text-purple-300">{item.title}</Link>)}</div>
      </div>
    </section>
  );
}

export default function ProjectInterviewSession() {
  const { projectId, sessionId } = useParams();
  const navigate = useNavigate();
  const [session, setSession] = useState(null);
  const [answer, setAnswer] = useState('');
  const [lastEvaluation, setLastEvaluation] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try { setSession(await getProjectInterview(projectId, sessionId)); } catch (requestError) { setError(requestError.message); } finally { setLoading(false); }
    };
    load();
  }, [projectId, sessionId]);

  const submit = async () => {
    if (!session?.current_question || submitting) return;
    setSubmitting(true);
    setError('');
    try {
      const response = await submitProjectInterviewAnswer(projectId, sessionId, { question_id: session.current_question.id, answer });
      setSession(response.session);
      setLastEvaluation(response.evaluation);
      setAnswer('');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  const abandon = async () => {
    setSubmitting(true);
    try { setSession(await abandonProjectInterview(projectId, sessionId)); } catch (requestError) { setError(requestError.message); } finally { setSubmitting(false); }
  };

  if (loading) return <div className="mx-auto max-w-7xl p-6"><CandidateNavigation /><div className="glass-card flex h-64 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-brand-400" /></div></div>;

  const progress = session ? Math.round((session.completed_primary_count / session.question_count) * 100) : 0;
  return (
    <div className="mx-auto max-w-7xl p-6">
      <CandidateNavigation />
      <div className="mb-6 flex flex-wrap gap-3">
        <Link to={`/candidate/projects/${projectId}/interviews`} className="inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />Interview History</Link>
        <Link to={`/candidate/projects/${projectId}`} className="inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />Project Details</Link>
      </div>
      {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
      <div className="grid gap-6 lg:grid-cols-[280px_1fr_280px]">
        <aside className="glass-card p-5">
          <Bot className="mb-3 h-6 w-6 text-brand-400" />
          <h1 className="text-xl font-semibold text-white">Project Interview</h1>
          <p className="mt-3 text-sm text-zinc-400">Progress: {session?.completed_primary_count || 0}/{session?.question_count || 0} primary questions</p>
          <div className="mt-3 h-2 rounded-full bg-zinc-800"><div className="h-2 rounded-full bg-brand-500" style={{ width: `${progress}%` }} /></div>
          <div className="mt-4 space-y-2 text-sm text-zinc-400"><p>Status: {session?.status}</p><p>Difficulty: {session?.current_difficulty}</p><p>Focus: {session?.config?.focus_area}</p></div>
          {session?.status === 'IN_PROGRESS' && <button type="button" onClick={abandon} disabled={submitting} className="mt-5 inline-flex w-full items-center justify-center rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-sm text-red-300"><StopCircle className="mr-2 h-4 w-4" />Abandon</button>}
        </aside>
        <main className="space-y-5">
          {session?.status === 'COMPLETED' ? <Report report={session.final_report} projectId={projectId} /> : (
            <section className="glass-card p-6">
              <div className="mb-3 flex flex-wrap gap-2"><StatusBadge status={session?.current_question?.difficulty || 'INTERMEDIATE'} /><StatusBadge status={session?.current_question?.question_type || 'PROJECT'} /></div>
              <h2 className="text-2xl font-semibold text-white">{session?.current_question?.question_text}</h2>
              {session?.current_question?.context && <p className="mt-3 text-sm text-zinc-500">{session.current_question.context}</p>}
              <textarea rows={8} value={answer} onChange={(e) => setAnswer(e.target.value)} className="mt-5 w-full resize-none rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-100 outline-none focus:border-brand-500" placeholder="Type your answer..." />
              <div className="mt-2 flex items-center justify-between text-xs text-zinc-500"><span>{answer.length}/8000</span><span>Primary progress excludes follow-ups</span></div>
              <button type="button" onClick={submit} disabled={submitting || !answer.trim()} className="mt-4 inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">{submitting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}Submit Answer</button>
            </section>
          )}
          {lastEvaluation && (
            <section className="glass-card p-6">
              <h2 className="text-xl font-semibold text-white">Evaluation</h2>
              <p className="mt-2 text-2xl font-bold text-brand-300">{Math.round(lastEvaluation.overall_score)}%</p>
              <p className="mt-3 text-sm leading-6 text-zinc-300">{lastEvaluation.improvement_feedback}</p>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <div><h3 className="font-medium text-white">Strengths</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-400">{lastEvaluation.strengths.map((item) => <li key={item}>{item}</li>)}</ul></div>
                <div><h3 className="font-medium text-white">Missing</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-400">{lastEvaluation.missing_points.map((item) => <li key={item}>{item}</li>)}</ul></div>
              </div>
              <Evidence refs={lastEvaluation.related_evidence} />
            </section>
          )}
          <section className="glass-card p-6">
            <h2 className="mb-4 text-xl font-semibold text-white">Review Answers</h2>
            <div className="space-y-3">{(session?.turns || []).filter((turn) => turn.answer).map((turn) => <details key={turn.question.id} className="rounded-lg bg-zinc-900 p-4"><summary className="cursor-pointer text-sm font-medium text-zinc-100">{turn.question.question_text} - {Math.round(turn.evaluation?.overall_score || 0)}%</summary><p className="mt-3 whitespace-pre-line text-sm text-zinc-400">{turn.answer.answer}</p><p className="mt-3 text-sm text-zinc-300">{turn.evaluation?.improvement_feedback}</p></details>)}</div>
          </section>
        </main>
        <aside className="glass-card p-5">
          <h2 className="font-semibold text-white">Interview Tips</h2>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-zinc-400">
            <li>Name detected files, routes, and technologies.</li>
            <li>Say when evidence is uncertain.</li>
            <li>Discuss trade-offs without inventing metrics.</li>
          </ul>
          <button type="button" onClick={() => navigate(`/candidate/mentor?mode=project&projectId=${projectId}`)} className="mt-5 w-full rounded-lg bg-purple-500/10 px-4 py-2 text-sm text-purple-300">Ask Mentor</button>
        </aside>
      </div>
    </div>
  );
}
