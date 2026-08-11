import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowDown, Bot, Copy, Loader2, MessageSquarePlus, RotateCcw, Send, Sparkles, Trash2 } from 'lucide-react';
import HRShell from '../../components/hr/HRShell';
import {
  deleteHrMentorConversation,
  getHrMentorConversation,
  getHrMentorConversations,
  sendHrMentorMessage,
} from '../../lib/aiMentorApi';

const promptSuggestions = [
  'Improve this job description for clarity and fairness.',
  'Generate screening questions for a React and FastAPI role.',
  'Prepare a structured interview plan for a senior backend candidate.',
  'Draft a professional rejection message after interview.',
  'Suggest evaluation criteria for shortlisting applicants.',
  'Summarize what recruitment analytics I should review first.',
];

function StatusBadge({ status }) {
  return <span className="inline-flex rounded-full border border-brand-500/30 bg-brand-500/10 px-2 py-1 text-xs font-medium text-brand-300">{status}</span>;
}

function MentorMessage({ message, onCopy, onRetry }) {
  const isUser = message.role === 'user';
  return (
    <article className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-3xl overflow-hidden rounded-2xl px-5 py-4 ${isUser ? 'bg-brand-500 text-white' : 'glass-card text-zinc-200'}`}>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold uppercase opacity-80">{isUser ? 'You' : 'AI Mentor'}</span>
          {!isUser && <StatusBadge status={message.provider === 'deterministic' ? 'Fallback' : 'AI Assisted'} />}
        </div>
        <div className="mentor-message-content whitespace-pre-wrap break-words text-sm leading-7">
          {message.content}
        </div>
        {!isUser && (
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={() => onCopy(message.content)} className="interactive-surface inline-flex items-center rounded-md border border-transparent bg-zinc-900 px-2 py-1 text-xs text-zinc-400 hover:text-white">
              <Copy className="mr-1 h-3 w-3" />
              Copy
            </button>
            <button type="button" onClick={onRetry} className="interactive-surface inline-flex items-center rounded-md border border-transparent bg-zinc-900 px-2 py-1 text-xs text-zinc-400 hover:text-brand-300">
              <RotateCcw className="mr-1 h-3 w-3" />
              Retry
            </button>
          </div>
        )}
      </div>
    </article>
  );
}

export default function HRAIMentor() {
  const [history, setHistory] = useState([]);
  const [conversation, setConversation] = useState(null);
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState('');
  const [showJumpLatest, setShowJumpLatest] = useState(false);
  const messagesRef = useRef(null);
  const bottomRef = useRef(null);
  const sendingRef = useRef(false);

  const messages = conversation?.messages || [];

  const loadHistory = useCallback(async () => {
    setHistory(await getHrMentorConversations());
  }, []);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError('');
      try {
        const items = await getHrMentorConversations();
        if (active) setHistory(items);
      } catch (requestError) {
        if (active) setError(requestError.message || 'HR AI Mentor could not be loaded.');
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => { active = false; };
  }, []);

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
      setConversation(await getHrMentorConversation(conversationId));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const startNewChat = () => {
    setConversation(null);
    setMessage('');
    setConfirmDeleteId('');
  };

  const sendMessage = async (text = message, conversationId = conversation?.id) => {
    const trimmed = text.trim();
    if (!trimmed || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    setError('');
    try {
      const response = await sendHrMentorMessage({ conversation_id: conversationId || null, message: trimmed });
      setConversation({
        id: response.conversation_id,
        title: response.conversation_title,
        messages: [...(conversationId === conversation?.id ? messages : []), response.user_message, response.assistant_message],
      });
      setMessage('');
      await loadHistory();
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
      await deleteHrMentorConversation(conversationId);
      await loadHistory();
      if (conversation?.id === conversationId) setConversation(null);
      setConfirmDeleteId('');
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  return (
    <HRShell title="AI Mentor" context="Recruitment advisory assistant">
      <div className="hr-ai-mentor-page mx-auto flex h-[calc(100vh-6rem)] max-w-7xl flex-col overflow-hidden">
        {loading ? (
          <div className="glass-card flex min-h-0 flex-1 items-center justify-center">
            <Loader2 className="h-8 w-8 animate-spin text-brand-400" />
          </div>
        ) : (
          <div className="grid min-h-0 flex-1 gap-3 overflow-hidden lg:grid-cols-[300px_minmax(0,1fr)]">
            <aside className="glass-card flex max-h-60 min-h-0 flex-col overflow-hidden p-3 lg:max-h-none">
              <div className="mb-3 flex shrink-0 items-center justify-between gap-3 px-2">
                <h2 className="text-sm font-semibold text-zinc-200">Chat History</h2>
                <StatusBadge status="HR Only" />
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto pr-1">
                {history.length === 0 ? <p className="px-2 pb-2 text-sm text-zinc-500">No saved chats yet.</p> : (
                  <div className="space-y-2">
                    {history.map((item) => (
                      <div key={item.id} className={`interactive-surface rounded-lg border p-2 ${conversation?.id === item.id ? 'border-brand-500/30 bg-brand-500/10' : 'border-transparent bg-zinc-900/60'}`}>
                        <button type="button" onClick={() => openConversation(item.id)} className="block w-full text-left">
                          <p className="line-clamp-1 text-sm font-medium text-zinc-100">{item.title}</p>
                          <p className="mt-1 line-clamp-2 text-xs text-zinc-500">{item.last_message_preview}</p>
                        </button>
                        {confirmDeleteId === item.id ? (
                          <div className="mt-2 flex gap-2">
                            <button type="button" onClick={() => deleteConversation(item.id)} className="interactive-surface flex-1 rounded border border-transparent bg-red-600 px-2 py-1 text-xs text-white">Confirm</button>
                            <button type="button" onClick={() => setConfirmDeleteId('')} className="interactive-surface rounded border border-transparent bg-zinc-800 px-2 py-1 text-xs text-zinc-300">Cancel</button>
                          </div>
                        ) : (
                          <button type="button" onClick={() => setConfirmDeleteId(item.id)} className="mt-2 inline-flex items-center text-xs text-red-300 transition-colors hover:text-red-200">
                            <Trash2 className="mr-1 h-3 w-3" />
                            Delete
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div className="mt-3 shrink-0 border-t border-zinc-800 pt-3">
                <button type="button" onClick={startNewChat} className="interactive-surface inline-flex w-full items-center justify-center rounded-lg border border-transparent bg-brand-500 px-4 py-3 text-sm font-medium text-white hover:bg-brand-600">
                  <MessageSquarePlus className="mr-2 h-4 w-4" />
                  New Chat
                </button>
              </div>
            </aside>

            <main className="glass-card flex min-h-0 min-w-0 flex-col overflow-hidden">
              <div className="flex shrink-0 flex-col gap-3 border-b border-zinc-800 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex min-w-0 items-center gap-2">
                  <Bot className="h-5 w-5 shrink-0 text-brand-300" />
                  <p className="truncate text-sm text-zinc-400">Recruitment help only. Candidate private chats and raw resumes are not loaded here.</p>
                </div>
                <button type="button" onClick={startNewChat} className="interactive-surface inline-flex items-center justify-center rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500/40 lg:hidden">
                  <MessageSquarePlus className="mr-2 h-4 w-4" />
                  New Chat
                </button>
              </div>

              {error && <div className="mx-4 mt-3 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}

              <div
                ref={messagesRef}
                onScroll={() => {
                  const container = messagesRef.current;
                  if (container) setShowJumpLatest(container.scrollHeight - container.scrollTop - container.clientHeight > 180);
                }}
                className="relative min-h-0 flex-1 overflow-y-auto px-4 py-5"
              >
                {messages.length === 0 ? (
                  <div className="flex flex-col items-start justify-start px-1 py-3 sm:px-2 sm:py-5">
                    <StatusBadge status="Advisory" />
                    <h2 className="mt-4 text-2xl font-bold text-white sm:text-3xl">Ask about hiring workflows, messages, interviews, or analytics</h2>
                    <p className="mt-3 max-w-2xl text-sm leading-7 text-zinc-400">
                      Use HR AI Mentor for recruitment guidance and drafts. It does not load private candidate mentor chats, raw resume text, private notes, tokens, or hidden scoring prompts.
                    </p>
                    <div className="mt-6 grid gap-3 md:grid-cols-2">
                      {promptSuggestions.map((item) => (
                        <button key={item} type="button" onClick={() => sendMessage(item, null)} disabled={sending} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3 text-left text-sm text-zinc-300 hover:border-brand-500/40 hover:text-brand-300 disabled:opacity-60">
                          <Sparkles className="mb-2 h-4 w-4 text-brand-300" />
                          {item}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="space-y-5 pr-1">
                    {messages.map((item) => <MentorMessage key={item.id} message={item} onCopy={(text) => navigator.clipboard?.writeText(text)} onRetry={retryLast} />)}
                    {sending && <div className="flex items-center gap-2 text-sm text-zinc-400"><Loader2 className="h-4 w-4 animate-spin" /> AI Mentor is responding...</div>}
                    <div ref={bottomRef} />
                  </div>
                )}
                {showJumpLatest && (
                  <button type="button" onClick={() => scrollToLatest()} className="absolute bottom-4 left-1/2 inline-flex -translate-x-1/2 items-center rounded-full border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-300 shadow-lg transition-[border-color,background-color,box-shadow] duration-200 hover:border-brand-500/40 hover:text-brand-300">
                    <ArrowDown className="mr-1 h-3 w-3" />
                    Jump to latest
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
                  placeholder="Ask about job descriptions, screening, interviews, candidate messages, offers, or analytics..."
                  disabled={sending}
                  className="max-h-36 w-full resize-none overflow-y-auto rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-100 outline-none focus:border-brand-500 disabled:cursor-not-allowed disabled:opacity-60"
                />
                <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <span className="text-xs text-zinc-500">Enter sends. Shift+Enter adds a line. Advice is for HR review, not automatic decisions.</span>
                  <button type="button" onClick={() => sendMessage()} disabled={sending || !message.trim()} className="interactive-surface inline-flex items-center justify-center rounded-lg border border-transparent bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">
                    {sending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}
                    Send
                  </button>
                </div>
              </div>
            </main>
          </div>
        )}
      </div>
    </HRShell>
  );
}
