import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2, PlayCircle, Trash2 } from 'lucide-react';
import { CandidateNavigation, CandidatePageHeader, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { deleteProjectInterview, getProjectInterviews } from '../../lib/candidateProjectsApi';

function formatDate(value) {
  if (!value) return 'Unknown';
  return new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(new Date(value));
}

export default function ProjectInterviewHistory() {
  const { projectId } = useParams();
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try {
        setSessions(await getProjectInterviews(projectId));
      } catch (requestError) {
        setError(requestError.message);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [projectId]);

  const remove = async (sessionId) => {
    setError('');
    try {
      await deleteProjectInterview(projectId, sessionId);
      setSessions((items) => items.filter((item) => item.id !== sessionId));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <CandidateNavigation />
      <div className="mb-5 flex flex-wrap gap-3">
        <Link to={`/candidate/projects/${projectId}`} className="inline-flex items-center text-sm text-zinc-400 transition-colors hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Project Details
        </Link>
        <Link to="/candidate/projects" className="inline-flex items-center text-sm text-zinc-400 transition-colors hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          My Projects
        </Link>
      </div>
      <CandidatePageHeader title="Project Interview History" subtitle="Review previous project-based interview attempts for this project." />

      {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}

      {loading ? (
        <div className="glass-card flex h-56 items-center justify-center">
          <Loader2 className="h-8 w-8 animate-spin text-brand-400" />
        </div>
      ) : sessions.length ? (
        <div className="space-y-3">
          {sessions.map((session) => (
            <section key={session.id} className="glass-card flex flex-col gap-4 p-5 md:flex-row md:items-center md:justify-between">
              <div>
                <div className="flex flex-wrap gap-2">
                  <StatusBadge status={session.status} />
                  <StatusBadge status={session.difficulty} />
                  <StatusBadge status={session.focus_area} />
                </div>
                <p className="mt-3 text-sm text-zinc-400">
                  {session.completed_primary_count}/{session.question_count} primary questions
                  {session.overall_score !== null && session.overall_score !== undefined ? ` - ${Math.round(session.overall_score)}%` : ''}
                </p>
                <p className="mt-1 text-xs text-zinc-500">Updated {formatDate(session.updated_at)}</p>
              </div>
              <div className="flex gap-2">
                <Link to={`/candidate/projects/${projectId}/interviews/${session.id}`} className="inline-flex items-center justify-center rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">
                  <PlayCircle className="mr-2 h-4 w-4" />
                  Open
                </Link>
                <button type="button" onClick={() => remove(session.id)} className="inline-flex items-center justify-center rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300 hover:bg-red-500/20" aria-label="Delete interview">
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </section>
          ))}
        </div>
      ) : (
        <section className="glass-card p-8 text-center">
          <h2 className="text-xl font-semibold text-white">No interviews yet</h2>
          <p className="mt-2 text-sm text-zinc-400">Start a project interview when you are ready to practise.</p>
          <Link to={`/candidate/projects/${projectId}/interview`} className="mt-5 inline-flex items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600">
            Start Project Interview
          </Link>
        </section>
      )}
    </div>
  );
}
