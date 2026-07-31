import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowDown, Bot, Copy, Loader2, MessageSquarePlus, RotateCcw, Send, Trash2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { ResizablePanelGroup } from '../../components/candidate/ResizablePanelGroup';
import {
  deleteGeneralMentorConversation,
  getGeneralMentorConversation,
  getGeneralMentorConversations,
  sendGeneralMentorMessage,
} from '../../lib/aiMentorApi';
import {
  deleteProjectMentorConversation,
  getLearningProgress,
  getProjectMentorConversation,
  getProjectMentorConversations,
  getProjectMentorSuggestions,
  listCandidateProjects,
  sendProjectMentorMessage,
} from '../../lib/candidateProjectsApi';

const mentorModes = [
  { id: 'general', label: 'General Chat' },
  { id: 'project', label: 'Project Mentor' },
];

const projectAnswerModes = [
  ['DEFAULT', 'Normal'],
  ['EXPLAIN_SIMPLY', 'Explain Simply'],
  ['VISUAL_FLOW', 'Visual Flow'],
  ['REAL_WORLD_ANALOGY', 'Analogy'],
  ['INTERVIEW_VIEW', 'Interview View'],
  ['DEEP_DIVE', 'Deep Dive'],
];

function isProjectUsable(project) {
  return ['ANALYZED', 'COMPLETED', 'COMPLETED_WITHOUT_AI'].includes(project?.status);
}

function MentorMessage({ message, mode, onCopy, onRetry }) {
  const isUser = message.role === 'user';
  return (
    <article className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-3xl overflow-hidden rounded-2xl px-5 py-4 ${isUser ? 'bg-brand-500 text-white' : 'glass-card text-zinc-200'}`}>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold uppercase opacity-80">{isUser ? 'You' : 'AI Mentor'}</span>
          {!isUser && <StatusBadge status={mode === 'project' ? 'AI Assisted' : (message.provider === 'unavailable' ? 'Unavailable' : 'AI Assisted')} />}
        </div>
        <div className="mentor-message-content whitespace-pre-wrap break-words text-sm leading-7">
          {message.content}
        </div>
        {!isUser && (
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={() => onCopy(message.content)} className="inline-flex items-center rounded-md bg-zinc-900 px-2 py-1 text-xs text-zinc-400 hover:text-white"><Copy className="mr-1 h-3 w-3" /> Copy</button>
            <button type="button" onClick={onRetry} className="inline-flex items-center rounded-md bg-zinc-900 px-2 py-1 text-xs text-zinc-400 hover:text-brand-300"><RotateCcw className="mr-1 h-3 w-3" /> Retry</button>
          </div>
        )}
      </div>
    </article>
  );
}

export default function ProjectMentor() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialMode = searchParams.get('mode') === 'project' ? 'project' : 'general';
  const [mode, setMode] = useState(initialMode);
  const [projects, setProjects] = useState([]);
  const [selectedProjectId, setSelectedProjectId] = useState(searchParams.get('projectId') || localStorage.getItem('candidate_ai_mentor_project_id') || '');
  const [generalConversations, setGeneralConversations] = useState([]);
  const [projectConversations, setProjectConversations] = useState([]);
  const [conversation, setConversation] = useState(null);
  const [suggestions, setSuggestions] = useState([]);
  const [learningProgress, setLearningProgress] = useState(null);
  const [projectAnswerMode, setProjectAnswerMode] = useState(localStorage.getItem('candidate_ai_mentor_project_answer_mode') || 'DEFAULT');
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState('');
  const [showJumpLatest, setShowJumpLatest] = useState(false);
  const messagesRef = useRef(null);
  const bottomRef = useRef(null);
  const sendingRef = useRef(false);

  const selectedProject = useMemo(() => projects.find((project) => project.id === selectedProjectId), [projects, selectedProjectId]);
  const usableProject = isProjectUsable(selectedProject);
  const messages = conversation?.messages || [];

  const updateRouteState = useCallback((nextMode, nextProjectId = selectedProjectId) => {
    const params = new URLSearchParams();
    if (nextMode === 'project') params.set('mode', 'project');
    if (nextMode === 'project' && nextProjectId) params.set('projectId', nextProjectId);
    setSearchParams(params, { replace: true });
    localStorage.setItem('candidate_ai_mentor_mode', nextMode);
    if (nextProjectId) localStorage.setItem('candidate_ai_mentor_project_id', nextProjectId);
  }, [selectedProjectId, setSearchParams]);

  const loadGeneralHistory = useCallback(async () => {
    setGeneralConversations(await getGeneralMentorConversations());
  }, []);

  const loadProjectHistory = useCallback(async (projectId) => {
    if (!projectId) {
      setProjectConversations([]);
      setSuggestions([]);
      return;
    }
    const [conversationData, suggestionData] = await Promise.all([
      getProjectMentorConversations(projectId),
      getProjectMentorSuggestions(projectId).catch(() => []),
    ]);
    setProjectConversations(conversationData);
    setSuggestions(suggestionData);
    setLearningProgress(await getLearningProgress(projectId).catch(() => null));
  }, []);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError('');
      try {
        const projectData = await listCandidateProjects();
        if (!active) return;
        setProjects(projectData);
        await loadGeneralHistory();
        if (selectedProjectId) await loadProjectHistory(selectedProjectId);
      } catch (requestError) {
        if (active) setError(requestError.message || 'AI Mentor could not be loaded.');
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => { active = false; };
  }, [loadGeneralHistory, loadProjectHistory, selectedProjectId]);

  useEffect(() => {
    updateRouteState(mode, selectedProjectId);
    setConversation(null);
    setMessage('');
  }, [mode, selectedProjectId, updateRouteState]);

  useEffect(() => {
    if (mode === 'project' && selectedProjectId) loadProjectHistory(selectedProjectId).catch((requestError) => setError(requestError.message));
  }, [mode, selectedProjectId, loadProjectHistory]);

  const scrollToLatest = useCallback((behavior = 'smooth') => {
    bottomRef.current?.scrollIntoView({ behavior, block: 'end' });
    setShowJumpLatest(false);
  }, []);

  useEffect(() => {
    const container = messagesRef.current;
    if (!container) return;
    const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight;
    if (distanceFromBottom < 140) scrollToLatest('smooth');
    else setShowJumpLatest(true);
  }, [messages.length, sending, scrollToLatest]);

  const openConversation = async (conversationId) => {
    setError('');
    try {
      const data = mode === 'general'
        ? await getGeneralMentorConversation(conversationId)
        : await getProjectMentorConversation(selectedProjectId, conversationId);
      setConversation(data);
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const sendMessage = async (text = message, conversationId = conversation?.id) => {
    const trimmed = text.trim();
    if (!trimmed || sendingRef.current || (mode === 'project' && !usableProject)) return;
    sendingRef.current = true;
    setSending(true);
    setError('');
    try {
      const response = mode === 'general'
        ? await sendGeneralMentorMessage({ conversation_id: conversationId || null, message: trimmed })
        : await sendProjectMentorMessage(selectedProjectId, { conversation_id: conversationId || null, message: trimmed, mode: projectAnswerMode });
      setConversation({
        id: response.conversation_id,
        title: response.conversation_title,
        messages: [...(conversationId === conversation?.id ? messages : []), response.user_message, response.assistant_message],
      });
      setMessage('');
      if (mode === 'general') await loadGeneralHistory();
      else await loadProjectHistory(selectedProjectId);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };

  const retryLast = () => {
    const lastUser = [...messages].reverse().find((item) => item.role === 'user');
    if (lastUser) sendMessage(lastUser.content, conversation?.id);
  };

  const deleteConversation = async (conversationId) => {
    setError('');
    try {
      if (mode === 'general') {
        await deleteGeneralMentorConversation(conversationId);
        await loadGeneralHistory();
      } else {
        await deleteProjectMentorConversation(selectedProjectId, conversationId);
        await loadProjectHistory(selectedProjectId);
      }
      if (conversation?.id === conversationId) setConversation(null);
      setConfirmDeleteId('');
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const history = mode === 'general' ? generalConversations : projectConversations;
  const composerDisabled = sending || (mode === 'project' && !usableProject);

  if (loading) {
    return (
      <div className="candidate-ai-mentor-page candidate-scrollable-workspace mx-auto flex max-w-7xl flex-col px-3 pb-4 pt-0 sm:px-4 lg:px-5">
        <CandidateNavigation />
        <div className="glass-card flex min-h-0 flex-1 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-brand-400" /></div>
      </div>
    );
  }

  return (
    <div className="candidate-ai-mentor-page candidate-scrollable-workspace mx-auto flex max-w-7xl flex-col px-3 pb-4 pt-0 sm:px-4 lg:px-5">
      <CandidateNavigation />
      <header className="mb-3 flex shrink-0 flex-col gap-3">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <h1 className="truncate text-2xl font-bold text-white">AI Mentor</h1>
            <p className="mt-1 truncate text-sm text-zinc-400">
              {mode === 'general' ? 'General AI Chat for programming, DSA, interview prep, resumes, and career preparation.' : selectedProject ? `Project Mentor: ${selectedProject.name}` : 'Select a candidate-owned project for project mentoring.'}
            </p>
          </div>
          <div className="flex shrink-0 rounded-lg border border-zinc-800 bg-zinc-950 p-1" role="tablist" aria-label="AI Mentor mode">
            {mentorModes.map((item) => (
              <button key={item.id} type="button" onClick={() => setMode(item.id)} className={`rounded-md px-3 py-2 text-sm font-medium ${mode === item.id ? 'bg-brand-500 text-white' : 'text-zinc-400 hover:text-white'}`} aria-pressed={mode === item.id}>
                {item.label}
              </button>
            ))}
          </div>
        </div>
        {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
      </header>

      <ResizablePanelGroup
        storageKey="candidate_ai_mentor_panel_widths"
        panels={[
          { default: 280, min: 240, max: 420 },
          { default: 900, min: 420, fluid: true },
        ]}
        className="min-h-0 flex-1 gap-3 overflow-hidden lg:grid-cols-[280px_minmax(0,1fr)]"
      >
        <aside className="glass-card hidden h-full min-h-0 flex-col overflow-hidden p-3 lg:flex">
          <h2 className="mb-3 shrink-0 px-2 text-sm font-semibold text-zinc-200">Chat History</h2>
          <div className="min-h-0 flex-1 overflow-y-auto pr-1">
            {history.length === 0 ? <p className="px-2 pb-2 text-sm text-zinc-500">No saved chats yet.</p> : (
              <div className="space-y-2">
                {history.map((item) => (
                  <div key={item.id} className={`rounded-lg p-2 ${conversation?.id === item.id ? 'bg-brand-500/10' : 'bg-zinc-900/60'}`}>
                    <button type="button" onClick={() => openConversation(item.id)} className="block w-full text-left">
                      <p className="line-clamp-1 text-sm font-medium text-zinc-100">{item.title}</p>
                      <p className="mt-1 line-clamp-2 text-xs text-zinc-500">{item.last_message_preview}</p>
                    </button>
                    {confirmDeleteId === item.id ? (
                      <div className="mt-2 flex gap-2">
                        <button type="button" onClick={() => deleteConversation(item.id)} className="flex-1 rounded bg-red-600 px-2 py-1 text-xs text-white">Confirm</button>
                        <button type="button" onClick={() => setConfirmDeleteId('')} className="rounded bg-zinc-800 px-2 py-1 text-xs text-zinc-300">Cancel</button>
                      </div>
                    ) : (
                      <button type="button" onClick={() => setConfirmDeleteId(item.id)} className="mt-2 inline-flex items-center text-xs text-red-300"><Trash2 className="mr-1 h-3 w-3" /> Delete</button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="mt-3 shrink-0 border-t border-zinc-800 pt-3">
            <button type="button" onClick={() => setConversation(null)} className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-4 py-3 text-sm font-medium text-white hover:bg-brand-600">
              <MessageSquarePlus className="mr-2 h-4 w-4" />
              New Chat
            </button>
          </div>
        </aside>

        <main className="glass-card flex h-full min-h-0 min-w-0 flex-col overflow-hidden">
          <div className="flex shrink-0 flex-col gap-3 border-b border-zinc-800 px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
            {mode === 'project' ? (
              <div className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
                <select value={selectedProjectId} onChange={(event) => setSelectedProjectId(event.target.value)} className="min-w-0 rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200 outline-none focus:border-brand-500" aria-label="Select project for Project Mentor">
                  <option value="">Select project</option>
                  {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
                </select>
                {selectedProject && <StatusBadge status={usableProject ? 'Analyzed' : 'Complete Analysis First'} />}
                {learningProgress && <span className="text-xs text-zinc-500">Learning {Math.round(learningProgress.overall_progress_percent)}%</span>}
                {projects.length === 0 && <Link to="/candidate/projects" className="text-sm text-brand-300 hover:text-brand-200">Go to My Projects</Link>}
                <select value={projectAnswerMode} onChange={(event) => { setProjectAnswerMode(event.target.value); localStorage.setItem('candidate_ai_mentor_project_answer_mode', event.target.value); }} className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200 outline-none focus:border-brand-500" aria-label="Project mentor explanation mode">
                  {projectAnswerModes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </div>
            ) : (
              <div className="flex min-w-0 items-center gap-2">
                <Bot className="h-5 w-5 text-brand-300" />
                <p className="truncate text-sm text-zinc-400">No project required. Project code/context is not sent in General Chat.</p>
              </div>
            )}
            <button type="button" onClick={() => setConversation(null)} className="inline-flex items-center justify-center rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500/40 lg:hidden">
              <MessageSquarePlus className="mr-2 h-4 w-4" />
              New Chat
            </button>
          </div>

          <div ref={messagesRef} onScroll={() => {
            const container = messagesRef.current;
            if (container) setShowJumpLatest(container.scrollHeight - container.scrollTop - container.clientHeight > 180);
          }} className="relative min-h-0 flex-1 overflow-y-auto px-4 py-5">
            {messages.length === 0 ? (
              <div className="flex flex-col items-start justify-start px-1 py-3 sm:px-2 sm:py-5">
                <StatusBadge status="Available" />
                <h2 className="mt-4 text-2xl font-bold text-white sm:text-3xl">{mode === 'general' ? 'Ask anything career or engineering related' : 'Ask project-specific questions'}</h2>
                <p className="mt-3 max-w-2xl text-sm leading-7 text-zinc-400">
                  {mode === 'general'
                    ? 'Use this for programming, DSA, interview prep, resume questions, learning plans, and technical concepts.'
                    : usableProject ? 'Answers use your analyzed project evidence, architecture, APIs, files, learning content, and interview-question context.' : 'Select an analyzed project to enable full mentoring.'}
                </p>
                {mode === 'project' && usableProject && suggestions.length > 0 && (
                  <div className="mt-6 grid gap-3 md:grid-cols-2">
                    {suggestions.slice(0, 6).map((item) => (
                      <button key={item.question} type="button" onClick={() => sendMessage(item.question, null)} disabled={sending} className="rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3 text-left text-sm text-zinc-300 hover:border-brand-500/40 hover:text-brand-300 disabled:opacity-60">
                        {item.question}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-5 pr-1">
                {messages.map((item) => <MentorMessage key={item.id} message={item} mode={mode} onCopy={(text) => navigator.clipboard?.writeText(text)} onRetry={retryLast} />)}
                {sending && <div className="flex items-center gap-2 text-sm text-zinc-400"><Loader2 className="h-4 w-4 animate-spin" /> AI Mentor is responding...</div>}
                <div ref={bottomRef} />
              </div>
            )}
            {showJumpLatest && (
              <button type="button" onClick={() => scrollToLatest()} className="absolute bottom-4 left-1/2 inline-flex -translate-x-1/2 items-center rounded-full border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-300 shadow-lg hover:border-brand-500/40 hover:text-brand-300">
                <ArrowDown className="mr-1 h-3 w-3" /> Jump to latest
              </button>
            )}
          </div>

          <div className="shrink-0 border-t border-zinc-800 bg-zinc-950/80 p-4">
            <textarea
              rows={2}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault();
                  sendMessage();
                }
              }}
              placeholder={mode === 'general' ? 'Ask about DSA, resumes, interviews, learning plans, or engineering concepts...' : usableProject ? 'Ask about architecture, APIs, files, limitations, or interview explanations...' : 'Select an analyzed project first.'}
              disabled={composerDisabled}
              className="max-h-36 w-full resize-none overflow-y-auto rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-100 outline-none focus:border-brand-500 disabled:cursor-not-allowed disabled:opacity-60"
            />
            <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <span className="text-xs text-zinc-500">Enter sends. Shift+Enter adds a line.</span>
              <div className="flex gap-2">
                <button type="button" onClick={() => { sendingRef.current = false; setSending(false); }} disabled={!sending} className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-300 disabled:opacity-50">Stop</button>
                <button type="button" onClick={() => sendMessage()} disabled={composerDisabled || !message.trim()} className="inline-flex items-center justify-center rounded-lg bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">
                  {sending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}
                  Send
                </button>
              </div>
            </div>
          </div>
        </main>
      </ResizablePanelGroup>
    </div>
  );
}
