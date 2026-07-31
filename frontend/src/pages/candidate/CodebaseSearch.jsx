import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowDown, ArrowLeft, Bot, ChevronDown, Copy, FileSearch, Loader2, MessageSquarePlus, Search, Send, ThumbsDown, ThumbsUp, Trash2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { getCandidateProject } from '../../lib/candidateProjectsApi';
import {
  deleteCodebaseSearchConversation,
  getCodebaseSearchConversation,
  getCodebaseSearchHistory,
  getCodebaseSearchSuggestions,
  searchCodebase,
  submitCodebaseSearchFeedback,
} from '../../lib/codebaseSearchApi';

function EvidencePanel({ evidence = [] }) {
  const [open, setOpen] = useState(true);
  if (!evidence.length) return null;
  return (
    <div className="mt-4 rounded-lg border border-zinc-800 bg-zinc-950/70">
      <button type="button" onClick={() => setOpen((value) => !value)} className="flex w-full items-center justify-between px-4 py-3 text-sm font-medium text-zinc-200">
        Evidence used
        <ChevronDown className={`h-4 w-4 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="space-y-3 border-t border-zinc-800 p-4">
          {evidence.map((item, index) => (
            <article key={`${item.relative_path || item.evidence_type}-${item.symbol || index}`} className="min-w-0 rounded-md bg-zinc-900 p-3">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <StatusBadge status={item.evidence_type?.replaceAll('_', ' ') || 'Evidence'} />
                {item.symbol && <span className="break-words text-sm font-medium text-zinc-100">{item.symbol}</span>}
              </div>
              {item.relative_path && <p className="break-all rounded bg-zinc-950 px-2 py-1 text-xs font-medium text-brand-300">{item.relative_path}</p>}
              <p className="mt-2 text-sm leading-6 text-zinc-400">{item.explanation || item.summary}</p>
              {item.snippet && <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded bg-black/30 p-3 text-xs leading-5 text-zinc-300">{item.snippet}</pre>}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

function SearchMessage({ message, conversationId, onFeedback }) {
  const isUser = message.role === 'user';
  const response = message.response;
  return (
    <article className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-3xl min-w-0 rounded-2xl px-5 py-4 ${isUser ? 'bg-brand-500 text-white' : 'glass-card text-zinc-200'}`}>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold uppercase opacity-80">{isUser ? 'You' : 'Codebase Search'}</span>
          {!isUser && response?.confidence && <StatusBadge status={response.confidence} />}
          {!isUser && response?.provider_used && <StatusBadge status={response.fallback_used ? 'Deterministic' : 'AI Assisted'} />}
        </div>
        <p className="whitespace-pre-line break-words text-sm leading-7">{message.content}</p>
        {!isUser && response?.warnings?.length > 0 && (
          <div className="mt-3 rounded-lg border border-amber-500/20 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            {response.warnings[0]}
          </div>
        )}
        {!isUser && response && <EvidencePanel evidence={response.evidence} />}
        {!isUser && response?.follow_up_suggestions?.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {response.follow_up_suggestions.map((item) => (
              <button key={item.question} type="button" onClick={() => onFeedback('suggestion', item)} className="rounded-full border border-zinc-700 px-3 py-1 text-xs text-zinc-300 hover:border-brand-500/40 hover:text-brand-300">
                {item.question}
              </button>
            ))}
          </div>
        )}
        {!isUser && conversationId && (
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={() => navigator.clipboard?.writeText(message.content)} className="inline-flex items-center rounded-md bg-zinc-900 px-2 py-1 text-xs text-zinc-400 hover:text-white"><Copy className="mr-1 h-3 w-3" /> Copy</button>
            <button type="button" onClick={() => onFeedback('HELPFUL', message)} className="inline-flex items-center rounded-md bg-zinc-900 px-2 py-1 text-xs text-zinc-400 hover:text-brand-300"><ThumbsUp className="mr-1 h-3 w-3" /> Helpful</button>
            <button type="button" onClick={() => onFeedback('NOT_HELPFUL', message)} className="inline-flex items-center rounded-md bg-zinc-900 px-2 py-1 text-xs text-zinc-400 hover:text-red-300"><ThumbsDown className="mr-1 h-3 w-3" /> Not helpful</button>
          </div>
        )}
      </div>
    </article>
  );
}

function errorAction(error, projectId) {
  if (error?.code === 'ANALYSIS_REQUIRED' || error?.code === 'ANALYSIS_IN_PROGRESS') {
    return (
      <Link to={`/candidate/projects/${projectId}`} className="mt-3 inline-flex rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">
        Open Project Analysis
      </Link>
    );
  }
  return null;
}

export default function CodebaseSearch() {
  const { projectId } = useParams();
  const [project, setProject] = useState(null);
  const [history, setHistory] = useState([]);
  const [conversation, setConversation] = useState(null);
  const [suggestions, setSuggestions] = useState([]);
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState('');
  const [showJumpLatest, setShowJumpLatest] = useState(false);
  const messagesRef = useRef(null);
  const bottomRef = useRef(null);
  const sendingRef = useRef(false);
  const mountedRef = useRef(true);

  const messages = useMemo(() => conversation?.messages || [], [conversation]);
  const latestResponse = useMemo(() => [...messages].reverse().find((item) => item.role === 'assistant')?.response, [messages]);

  const loadHistory = useCallback(async () => {
    const items = await getCodebaseSearchHistory(projectId);
    if (mountedRef.current) setHistory(Array.isArray(items) ? items : []);
  }, [projectId]);

  const loadInitial = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [projectData, historyData, suggestionData] = await Promise.all([
        getCandidateProject(projectId),
        getCodebaseSearchHistory(projectId),
        getCodebaseSearchSuggestions(projectId),
      ]);
      if (!mountedRef.current) return;
      setProject(projectData);
      setHistory(Array.isArray(historyData) ? historyData : []);
      setSuggestions(Array.isArray(suggestionData) ? suggestionData : []);
    } catch (requestError) {
      if (mountedRef.current) setError(requestError);
    } finally {
      if (mountedRef.current) setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    mountedRef.current = true;
    loadInitial();
    return () => {
      mountedRef.current = false;
      sendingRef.current = false;
    };
  }, [loadInitial]);

  const scrollToLatest = useCallback((behavior = 'smooth') => {
    bottomRef.current?.scrollIntoView({ behavior, block: 'end' });
    setShowJumpLatest(false);
  }, []);

  useEffect(() => {
    const container = messagesRef.current;
    if (!container) return;
    const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight;
    if (distanceFromBottom < 140) {
      scrollToLatest('smooth');
    } else {
      setShowJumpLatest(true);
    }
  }, [messages.length, sending, scrollToLatest]);

  const handleScroll = () => {
    const container = messagesRef.current;
    if (!container) return;
    setShowJumpLatest(container.scrollHeight - container.scrollTop - container.clientHeight > 180);
  };

  const openConversation = async (conversationId) => {
    setError(null);
    try {
      setConversation(await getCodebaseSearchConversation(projectId, conversationId));
    } catch (requestError) {
      setError(requestError);
    }
  };

  const sendMessage = async (text = message, conversationId = conversation?.id) => {
    const trimmed = text.trim();
    if (!trimmed || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    setError(null);
    try {
      const response = await searchCodebase(projectId, {
        question: trimmed,
        conversation_id: conversationId || null,
      });
      if (!mountedRef.current) return;
      const userMessage = { id: `local-user-${Date.now()}`, role: 'user', content: trimmed };
      const assistantMessage = { id: `local-assistant-${Date.now()}`, role: 'assistant', content: response.answer, response };
      setConversation({
        id: response.conversation_id,
        project_id: projectId,
        title: conversation?.title || trimmed.slice(0, 80),
        messages: [...(conversationId === conversation?.id ? messages : []), userMessage, assistantMessage],
      });
      setMessage('');
      await loadHistory();
    } catch (requestError) {
      if (mountedRef.current) setError(requestError);
    } finally {
      sendingRef.current = false;
      if (mountedRef.current) setSending(false);
    }
  };

  const deleteConversation = async (conversationId) => {
    setError(null);
    try {
      await deleteCodebaseSearchConversation(projectId, conversationId);
      setHistory((current) => current.filter((item) => item.id !== conversationId));
      if (conversation?.id === conversationId) setConversation(null);
      setConfirmDeleteId('');
    } catch (requestError) {
      setError(requestError);
    }
  };

  const handleFeedback = async (type, payload) => {
    if (type === 'suggestion') {
      setMessage(payload.question);
      return;
    }
    try {
      await submitCodebaseSearchFeedback(projectId, {
        conversation_id: conversation.id,
        message_id: payload.id,
        rating: type,
      });
    } catch (requestError) {
      setError(requestError);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl p-6">
        <CandidateNavigation />
        <div className="glass-card flex h-64 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-brand-400" /></div>
      </div>
    );
  }

  return (
    <div className="mx-auto flex h-[calc(100vh-1rem)] max-w-7xl flex-col overflow-hidden p-4 sm:h-[calc(100vh-1.5rem)] sm:p-6">
      <CandidateNavigation />
      <div className="mb-4 flex shrink-0 flex-col gap-3">
        <Link to={`/candidate/projects/${projectId}`} className="inline-flex w-fit items-center text-sm text-zinc-400 hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Project Details
        </Link>
        {error && (
          <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
            <p>{error.message || 'Codebase search is unavailable.'}</p>
            {errorAction(error, projectId)}
          </div>
        )}
      </div>

      <div className="grid min-h-0 flex-1 gap-4 overflow-hidden lg:grid-cols-[260px_minmax(0,1fr)]">
        <aside className="hidden min-h-0 space-y-4 overflow-y-auto pr-1 lg:block">
          <section className="glass-card p-5">
            <FileSearch className="mb-3 h-6 w-6 text-brand-400" />
            <h1 className="text-xl font-semibold text-white">{project?.name || 'Codebase Search'}</h1>
            <p className="mt-2 text-sm leading-6 text-zinc-400">Ask grounded questions about files, routes, database models, architecture nodes, feature flows, and implementation logic.</p>
          </section>
          <button type="button" onClick={() => setConversation(null)} className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-4 py-3 text-sm font-medium text-white hover:bg-brand-600">
            <MessageSquarePlus className="mr-2 h-4 w-4" />
            New Search
          </button>
          <section className="glass-card p-3">
            <h2 className="mb-3 px-2 text-sm font-semibold text-zinc-200">Search History</h2>
            {history.length === 0 ? <p className="px-2 pb-2 text-sm text-zinc-500">No saved searches yet.</p> : (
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
          </section>
          <section className="glass-card p-5">
            <h2 className="mb-3 font-semibold text-white">Current Result</h2>
            {latestResponse ? (
              <div className="space-y-2 text-sm text-zinc-400">
                <p>Intent: {latestResponse.intent?.replaceAll('_', ' ')}</p>
                <p>Confidence: {latestResponse.confidence}</p>
                <p>Evidence items: {latestResponse.evidence?.length || 0}</p>
                <p>Provider: {latestResponse.provider_used || 'deterministic'}</p>
              </div>
            ) : <p className="text-sm text-zinc-500">Ask a question to see result details.</p>}
          </section>
        </aside>

        <main className="glass-card flex min-h-0 min-w-0 flex-col overflow-hidden">
          <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-zinc-800 px-4 py-3">
            <div className="min-w-0">
              <h2 className="truncate text-lg font-semibold text-white">{conversation?.title || 'New codebase search'}</h2>
              <p className="text-xs text-zinc-500">Answers are limited to stored project analysis evidence.</p>
            </div>
            <StatusBadge status="Deterministic" />
          </div>
          <div ref={messagesRef} onScroll={handleScroll} className="relative min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-5">
            {messages.length === 0 ? (
              <div className="flex min-h-full flex-col justify-center">
                <StatusBadge status="Available" />
                <h2 className="mt-4 text-2xl font-bold text-white sm:text-3xl">Search this project by meaning</h2>
                <p className="mt-3 max-w-2xl text-sm leading-7 text-zinc-400">Ask things like where authentication is implemented, how uploads flow through the backend, which files define API routes, or what architecture nodes connect to the database.</p>
                <div className="mt-6 grid gap-3 md:grid-cols-2">
                  {suggestions.slice(0, 6).map((item) => (
                    <button key={item.question} type="button" onClick={() => sendMessage(item.question, null)} disabled={sending} className="rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3 text-left text-sm text-zinc-300 hover:border-brand-500/40 hover:text-brand-300 disabled:cursor-not-allowed disabled:opacity-60">
                      <span className="flex items-start gap-2"><Search className="mt-0.5 h-4 w-4 shrink-0" /> {item.question}</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="space-y-5 pr-1">
                {messages.map((item) => <SearchMessage key={item.id} message={item} conversationId={conversation?.id} onFeedback={handleFeedback} />)}
                {sending && <div className="flex items-center gap-2 text-sm text-zinc-400"><Loader2 className="h-4 w-4 animate-spin" /> Searching stored project evidence...</div>}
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
              placeholder="Ask where a feature lives, how a request flows, or which files explain a concept..."
              className="max-h-36 w-full resize-none overflow-y-auto rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-100 outline-none focus:border-brand-500"
            />
            <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <span className="text-xs text-zinc-500">Enter sends. Shift+Enter adds a line.</span>
              <button type="button" onClick={() => sendMessage()} disabled={sending || !message.trim()} className="inline-flex items-center justify-center rounded-lg bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50">
                {sending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}
                Search
              </button>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}
