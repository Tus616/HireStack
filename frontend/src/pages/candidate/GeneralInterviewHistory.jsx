import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Loader2, PlayCircle, Trash2 } from 'lucide-react';
import { CandidateNavigation, CandidatePageHeader, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { deleteGeneralInterview, getGeneralInterviews } from '../../lib/generalInterviewsApi';

function label(value) {
  return (value || '').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function formatDate(value) {
  if (!value) return 'Unknown';
  return new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(new Date(value));
}

export default function GeneralInterviewHistory() {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [modeFilter, setModeFilter] = useState('ALL');

  useEffect(() => {
    const load = async () => {
      try {
        setSessions(await getGeneralInterviews());
      } catch (requestError) {
        setError(requestError.message);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const remove = async (sessionId) => {
    if (!window.confirm('Delete this interview session?')) return;
    setError('');
    try {
      await deleteGeneralInterview(sessionId);
      setSessions((items) => items.filter((item) => item.id !== sessionId));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <CandidateNavigation />
      <div className="mb-5 flex flex-wrap gap-3">
        <Link to="/candidate/interviews/mock" className="inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />New Interview</Link>
        <Link to="/candidate" className="inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />Candidate Dashboard</Link>
      </div>
      <CandidatePageHeader title="Mock Interview History" subtitle="Continue active sessions or review completed reports." />
      {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
      <div className="mb-5 flex flex-wrap gap-2">
        {['ALL', 'TEXT', 'VOICE', 'VIDEO'].map((mode) => (
          <button key={mode} type="button" onClick={() => setModeFilter(mode)} className={`rounded-lg border px-3 py-2 text-sm ${modeFilter === mode ? 'border-brand-500/60 bg-brand-500/10 text-brand-200' : 'border-zinc-800 bg-zinc-950 text-zinc-400 hover:text-white'}`}>{label(mode)}</button>
        ))}
      </div>
      {loading ? (
        <div className="glass-card flex h-56 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-brand-400" /></div>
      ) : sessions.filter((session) => modeFilter === 'ALL' || (session.interview_mode || 'TEXT') === modeFilter).length ? (
        <div className="space-y-3">
          {sessions.filter((session) => modeFilter === 'ALL' || (session.interview_mode || 'TEXT') === modeFilter).map((session) => (
            <section key={session.id} className="glass-card flex flex-col gap-4 p-5 md:flex-row md:items-center md:justify-between">
              <div>
                <div className="flex flex-wrap gap-2">
                  <StatusBadge status={session.status} />
                  <StatusBadge status={label(session.interview_mode || 'TEXT')} />
                  <StatusBadge status={label(session.interview_type)} />
                  <StatusBadge status={label(session.difficulty)} />
                </div>
                <p className="mt-3 text-sm text-zinc-400">{label(session.role)} - {session.answered_primary_questions}/{session.primary_question_count} questions{session.overall_score !== null && session.overall_score !== undefined ? ` - ${Math.round(session.overall_score)}%` : ''}</p>
                <p className="mt-1 text-xs text-zinc-500">Updated {formatDate(session.updated_at)}</p>
              </div>
              <div className="flex gap-2">
                <Link to={`/candidate/interviews/mock/${session.id}`} className="inline-flex items-center justify-center rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600"><PlayCircle className="mr-2 h-4 w-4" />{session.status === 'IN_PROGRESS' ? 'Continue' : 'Review'}</Link>
                <button type="button" onClick={() => remove(session.id)} className="inline-flex items-center justify-center rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300 hover:bg-red-500/20" aria-label="Delete interview"><Trash2 className="h-4 w-4" /></button>
              </div>
            </section>
          ))}
        </div>
      ) : (
        <section className="glass-card p-8 text-center">
          <h2 className="text-xl font-semibold text-white">No mock interviews yet</h2>
          <p className="mt-2 text-sm text-zinc-400">Start a mock interview when you are ready to practise.</p>
          <Link to="/candidate/interviews/mock" className="mt-5 inline-flex items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600">Start Mock Interview</Link>
        </section>
      )}
    </div>
  );
}
