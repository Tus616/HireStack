import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Bookmark, BookmarkCheck, CheckCircle2, Loader2, RefreshCcw, Send, Trash2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { getCandidateProject } from '../../lib/candidateProjectsApi';
import {
  bookmarkInterviewQuestion,
  deleteInterviewQuestionSet,
  generateInterviewQuestionSet,
  getInterviewQuestionSet,
  listInterviewQuestionSets,
  regenerateInterviewQuestionSet,
  submitInterviewQuestionAnswer,
} from '../../lib/projectInterviewQuestionsApi';

const presets = [
  ['QUICK_PROJECT_REVISION', 'Quick Project Revision', 5],
  ['ARCHITECTURE_ROUND', 'Architecture Round', 10],
  ['BACKEND_DEEP_DIVE', 'Backend Deep Dive', 10],
  ['SECURITY_AND_AUTHENTICATION', 'Security and Authentication', 5],
  ['FULL_TECHNICAL_ROUND', 'Full Technical Round', 15],
  ['HARD_FOLLOW_UP_ROUND', 'Hard Follow-Up Round', 10],
];

const categories = [
  ['PROJECT_OVERVIEW', 'Project Overview'],
  ['ARCHITECTURE', 'Architecture'],
  ['FRONTEND', 'Frontend'],
  ['BACKEND', 'Backend'],
  ['APIS', 'APIs'],
  ['DATABASE', 'Database'],
  ['AUTHENTICATION_SECURITY', 'Authentication and Security'],
  ['FEATURE_FLOWS', 'Feature Flows'],
  ['ERROR_HANDLING', 'Error Handling'],
  ['SCALABILITY', 'Scalability'],
  ['TESTING', 'Testing'],
  ['DEBUGGING', 'Debugging'],
  ['DESIGN_DECISIONS', 'Design Decisions'],
  ['DEPLOYMENT_READINESS', 'Deployment Readiness'],
  ['PROJECT_IMPROVEMENTS', 'Project Improvements'],
];

const styles = [
  ['CONCEPTUAL', 'Conceptual'],
  ['EXPLAIN_THE_FLOW', 'Explain the Flow'],
  ['WHY_DID_YOU_CHOOSE', 'Why Did You Choose'],
  ['DEBUGGING_SCENARIO', 'Debugging Scenario'],
  ['TRADE_OFF_QUESTION', 'Trade-off Question'],
  ['SCALABILITY_QUESTION', 'Scalability Question'],
  ['SECURITY_QUESTION', 'Security Question'],
  ['FILE_MODULE_SPECIFIC', 'File/Module-Specific'],
  ['API_SPECIFIC', 'API-Specific'],
  ['DATABASE_SPECIFIC', 'Database-Specific'],
];

function labelFor(list, value) {
  return list.find(([key]) => key === value)?.[1] || String(value || '').replaceAll('_', ' ');
}

function errorAction(error, projectId) {
  if (error?.code === 'ANALYSIS_REQUIRED' || error?.code === 'ANALYSIS_IN_PROGRESS') {
    return <Link to={`/candidate/projects/${projectId}`} className="mt-3 inline-flex rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">Complete Analysis First</Link>;
  }
  return null;
}

function EvidenceList({ evidence = [] }) {
  if (!evidence.length) return <p className="text-xs text-zinc-500">Evidence is limited for this question.</p>;
  return (
    <div className="mt-3 space-y-2">
      {evidence.slice(0, 3).map((item, index) => (
        <div key={`${item.relative_path || item.api_route || item.symbol}-${index}`} className="rounded-lg bg-zinc-950 p-3 text-xs text-zinc-400">
          <div className="mb-1 flex flex-wrap gap-2">
            <StatusBadge status={item.confidence} />
            <span>{item.evidence_type?.replaceAll('_', ' ')}</span>
          </div>
          {item.relative_path && <p className="break-all font-medium text-brand-300">{item.relative_path}</p>}
          {item.api_route && <p className="break-all font-medium text-blue-300">{item.api_route}</p>}
          {item.architecture_node && <p className="break-words text-zinc-300">{item.architecture_node}</p>}
          <p className="mt-1 leading-5">{item.summary}</p>
        </div>
      ))}
    </div>
  );
}

export default function ProjectInterviewQuestions() {
  const { projectId } = useParams();
  const [project, setProject] = useState(null);
  const [sets, setSets] = useState([]);
  const [activeSet, setActiveSet] = useState(null);
  const [activeQuestionId, setActiveQuestionId] = useState('');
  const [answer, setAnswer] = useState('');
  const [evaluation, setEvaluation] = useState(null);
  const [filter, setFilter] = useState('ALL');
  const [preset, setPreset] = useState('QUICK_PROJECT_REVISION');
  const [questionCount, setQuestionCount] = useState(5);
  const [difficulty, setDifficulty] = useState('MEDIUM');
  const [interviewStyle, setInterviewStyle] = useState('CONCEPTUAL');
  const [selectedCategories, setSelectedCategories] = useState([]);
  const [focusArea, setFocusArea] = useState('');
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const generatingRef = useRef(false);
  const submittingRef = useRef(false);
  const mountedRef = useRef(true);

  const activeQuestion = useMemo(
    () => activeSet?.questions?.find((item) => item.id === activeQuestionId) || activeSet?.questions?.[0] || null,
    [activeSet, activeQuestionId]
  );

  const filteredQuestions = useMemo(() => {
    const questions = activeSet?.questions || [];
    if (filter === 'ANSWERED') return questions.filter((item) => item.answered);
    if (filter === 'UNANSWERED') return questions.filter((item) => !item.answered);
    if (filter === 'BOOKMARKED') return questions.filter((item) => item.bookmarked);
    return questions;
  }, [activeSet, filter]);

  const progress = useMemo(() => {
    const total = activeSet?.questions?.length || 0;
    const answered = activeSet?.questions?.filter((item) => item.answered).length || 0;
    return { total, answered, percent: total ? Math.round((answered / total) * 100) : 0 };
  }, [activeSet]);

  const loadInitial = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [projectData, setData] = await Promise.all([
        getCandidateProject(projectId),
        listInterviewQuestionSets(projectId),
      ]);
      if (!mountedRef.current) return;
      setProject(projectData);
      setSets(Array.isArray(setData) ? setData : []);
      if (setData?.[0]?.id) {
        const detail = await getInterviewQuestionSet(projectId, setData[0].id);
        if (mountedRef.current) {
          setActiveSet(detail);
          setActiveQuestionId(detail.questions?.[0]?.id || '');
        }
      }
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
      generatingRef.current = false;
      submittingRef.current = false;
    };
  }, [loadInitial]);

  const refreshSets = async (nextSet = null) => {
    const data = await listInterviewQuestionSets(projectId);
    if (mountedRef.current) setSets(Array.isArray(data) ? data : []);
    if (nextSet && mountedRef.current) {
      setActiveSet(nextSet);
      setActiveQuestionId(nextSet.questions?.[0]?.id || '');
      setEvaluation(null);
      setAnswer('');
    }
  };

  const generateSet = async (presetOverride = preset) => {
    if (generatingRef.current) return;
    generatingRef.current = true;
    setGenerating(true);
    setError(null);
    try {
      const presetDefault = presets.find(([key]) => key === presetOverride);
      const response = await generateInterviewQuestionSet(projectId, {
        preset: presetOverride,
        question_count: presetDefault?.[2] || questionCount,
        difficulty,
        interview_style: interviewStyle,
        categories: selectedCategories,
        focus_area: focusArea || null,
        include_followups: presetOverride === 'HARD_FOLLOW_UP_ROUND',
        force: false,
      });
      await refreshSets(response);
    } catch (requestError) {
      setError(requestError);
    } finally {
      generatingRef.current = false;
      setGenerating(false);
    }
  };

  const openSet = async (setId) => {
    setError(null);
    try {
      const detail = await getInterviewQuestionSet(projectId, setId);
      setActiveSet(detail);
      setActiveQuestionId(detail.questions?.[0]?.id || '');
      setEvaluation(null);
      setAnswer('');
    } catch (requestError) {
      setError(requestError);
    }
  };

  const submitAnswer = async () => {
    if (!activeSet?.id || !activeQuestion || submittingRef.current || !answer.trim()) return;
    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    try {
      const response = await submitInterviewQuestionAnswer(projectId, activeSet.id, {
        question_id: activeQuestion.id,
        answer: answer.trim(),
      });
      setActiveSet(response.question_set);
      setEvaluation(response.evaluation);
      await refreshSets();
    } catch (requestError) {
      setError(requestError);
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  };

  const toggleBookmark = async (question) => {
    if (!activeSet?.id || !question) return;
    try {
      const response = await bookmarkInterviewQuestion(projectId, activeSet.id, {
        question_id: question.id,
        bookmarked: !question.bookmarked,
      });
      setActiveSet(response);
      await refreshSets();
    } catch (requestError) {
      setError(requestError);
    }
  };

  const regenerateSet = async () => {
    if (!activeSet?.id || generating) return;
    setGenerating(true);
    setError(null);
    try {
      const response = await regenerateInterviewQuestionSet(projectId, activeSet.id);
      await refreshSets(response);
    } catch (requestError) {
      setError(requestError);
    } finally {
      setGenerating(false);
    }
  };

  const removeSet = async (setId) => {
    setError(null);
    try {
      await deleteInterviewQuestionSet(projectId, setId);
      setActiveSet(null);
      setActiveQuestionId('');
      setEvaluation(null);
      await refreshSets();
    } catch (requestError) {
      setError(requestError);
    }
  };

  const moveQuestion = (direction) => {
    const questions = activeSet?.questions || [];
    const index = questions.findIndex((item) => item.id === activeQuestion?.id);
    const next = questions[index + direction];
    if (next) {
      setActiveQuestionId(next.id);
      setAnswer('');
      setEvaluation(null);
    }
  };

  const toggleCategory = (category) => {
    setSelectedCategories((current) => current.includes(category) ? current.filter((item) => item !== category) : [...current, category]);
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
    <div className="mx-auto max-w-7xl p-4 sm:p-6">
      <CandidateNavigation />
      <div className="mb-6 flex flex-col gap-3">
        <Link to={`/candidate/projects/${projectId}`} className="inline-flex w-fit items-center text-sm text-zinc-400 hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Project Details
        </Link>
        {error && (
          <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
            <p>{error.message || 'Interview questions are unavailable.'}</p>
            {errorAction(error, projectId)}
          </div>
        )}
      </div>

      <header className="mb-6 grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div>
          <StatusBadge status="Available" />
          <h1 className="mt-4 text-3xl font-bold text-white">Interview Questions</h1>
          <p className="mt-3 max-w-3xl text-sm leading-6 text-zinc-400">
            Generate project-specific practice questions grounded in the analysed codebase, APIs, feature flows, architecture, and important files.
          </p>
        </div>
        <div className="glass-card p-5">
          <p className="text-sm text-zinc-500">Project</p>
          <h2 className="mt-1 line-clamp-2 text-lg font-semibold text-white">{project?.name || 'Project'}</h2>
          <div className="mt-4 h-2 rounded-full bg-zinc-800">
            <div className="h-2 rounded-full bg-brand-500" style={{ width: `${progress.percent}%` }} />
          </div>
          <p className="mt-2 text-xs text-zinc-400">{progress.answered}/{progress.total} answered</p>
        </div>
      </header>

      <section className="mb-6 glass-card p-5">
        <div className="grid gap-4 lg:grid-cols-[1fr_auto]">
          <div className="min-w-0">
            <h2 className="text-lg font-semibold text-white">Generate Question Set</h2>
            <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {presets.map(([key, label, count]) => (
                <button key={key} type="button" onClick={() => { setPreset(key); setQuestionCount(count); }} className={`rounded-lg border px-4 py-3 text-left text-sm ${preset === key ? 'border-brand-500/50 bg-brand-500/10 text-brand-200' : 'border-zinc-800 bg-zinc-900 text-zinc-300 hover:border-zinc-700'}`}>
                  <span className="font-medium">{label}</span>
                  <span className="mt-1 block text-xs text-zinc-500">{count} questions</span>
                </button>
              ))}
            </div>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              <select value={questionCount} onChange={(event) => setQuestionCount(Number(event.target.value))} className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200">
                {[5, 10, 15, 20].map((item) => <option key={item} value={item}>{item} questions</option>)}
              </select>
              <select value={difficulty} onChange={(event) => setDifficulty(event.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200">
                {['EASY', 'MEDIUM', 'HARD', 'FOLLOW_UP'].map((item) => <option key={item} value={item}>{item.replaceAll('_', ' ')}</option>)}
              </select>
              <select value={interviewStyle} onChange={(event) => setInterviewStyle(event.target.value)} className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200">
                {styles.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </div>
            <input value={focusArea} onChange={(event) => setFocusArea(event.target.value)} placeholder="Optional focus area" className="mt-3 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200 outline-none focus:border-brand-500" />
            <div className="mt-4 flex flex-wrap gap-2">
              {categories.map(([key, label]) => (
                <button key={key} type="button" onClick={() => toggleCategory(key)} className={`rounded-full border px-3 py-1 text-xs ${selectedCategories.includes(key) ? 'border-brand-500/40 bg-brand-500/10 text-brand-300' : 'border-zinc-800 text-zinc-400 hover:text-white'}`}>
                  {label}
                </button>
              ))}
            </div>
          </div>
          <button type="button" onClick={() => generateSet()} disabled={generating} className="inline-flex h-11 items-center justify-center self-end rounded-lg bg-brand-500 px-5 text-sm font-medium text-white hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60">
            {generating ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
            Generate
          </button>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-[290px_minmax(0,1fr)]">
        <aside className="space-y-4">
          <section className="glass-card p-4">
            <h2 className="mb-3 text-sm font-semibold text-zinc-200">Saved Sets</h2>
            {sets.length === 0 ? <p className="text-sm text-zinc-500">No question sets yet.</p> : (
              <div className="space-y-2">
                {sets.map((item) => (
                  <div key={item.id} className={`rounded-lg p-3 ${activeSet?.id === item.id ? 'bg-brand-500/10' : 'bg-zinc-900/70'}`}>
                    <button type="button" onClick={() => openSet(item.id)} className="block w-full text-left">
                      <p className="line-clamp-1 text-sm font-medium text-white">{item.title}</p>
                      <p className="mt-1 text-xs text-zinc-500">{item.answered_count}/{item.question_count} answered</p>
                    </button>
                    <button type="button" onClick={() => removeSet(item.id)} className="mt-2 inline-flex items-center text-xs text-red-300"><Trash2 className="mr-1 h-3 w-3" /> Delete</button>
                  </div>
                ))}
              </div>
            )}
          </section>
          <section className="glass-card p-4">
            <h2 className="mb-3 text-sm font-semibold text-zinc-200">Filters</h2>
            <div className="grid grid-cols-2 gap-2">
              {['ALL', 'UNANSWERED', 'ANSWERED', 'BOOKMARKED'].map((item) => (
                <button key={item} type="button" onClick={() => setFilter(item)} className={`rounded-lg px-3 py-2 text-xs ${filter === item ? 'bg-brand-500/15 text-brand-300' : 'bg-zinc-900 text-zinc-400 hover:text-white'}`}>
                  {item.replaceAll('_', ' ')}
                </button>
              ))}
            </div>
          </section>
        </aside>

        <main className="grid min-w-0 gap-5 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <section className="glass-card min-w-0 p-4">
            <div className="mb-4 flex items-center justify-between gap-3">
              <h2 className="text-lg font-semibold text-white">Questions</h2>
              {activeSet && (
                <button type="button" onClick={regenerateSet} disabled={generating} className="inline-flex items-center rounded-lg bg-zinc-800 px-3 py-2 text-xs text-zinc-200 hover:bg-zinc-700 disabled:opacity-60">
                  <RefreshCcw className="mr-1 h-3 w-3" /> Regenerate
                </button>
              )}
            </div>
            {!activeSet ? <p className="text-sm text-zinc-500">Generate or open a saved set to begin practice.</p> : (
              <div className="max-h-[68vh] space-y-3 overflow-y-auto pr-1">
                {filteredQuestions.map((question, index) => (
                  <button key={question.id} type="button" onClick={() => { setActiveQuestionId(question.id); setAnswer(''); setEvaluation(null); }} className={`block w-full rounded-lg border p-4 text-left ${activeQuestion?.id === question.id ? 'border-brand-500/40 bg-brand-500/10' : 'border-zinc-800 bg-zinc-900/70 hover:border-zinc-700'}`}>
                    <div className="mb-2 flex flex-wrap items-center gap-2">
                      <StatusBadge status={labelFor(categories, question.category)} />
                      <StatusBadge status={question.difficulty} />
                      {question.answered && <CheckCircle2 className="h-4 w-4 text-brand-300" />}
                      {question.bookmarked && <BookmarkCheck className="h-4 w-4 text-blue-300" />}
                    </div>
                    <p className="text-xs text-zinc-500">Question {index + 1}</p>
                    <p className="mt-2 line-clamp-3 text-sm leading-6 text-zinc-200">{question.question_text}</p>
                  </button>
                ))}
              </div>
            )}
          </section>

          <section className="glass-card flex min-h-[680px] min-w-0 flex-col overflow-hidden">
            {activeQuestion ? (
              <>
                <div className="shrink-0 border-b border-zinc-800 p-5">
                  <div className="mb-3 flex flex-wrap items-center gap-2">
                    <StatusBadge status={labelFor(categories, activeQuestion.category)} />
                    <StatusBadge status={activeQuestion.difficulty} />
                    <StatusBadge status={labelFor(styles, activeQuestion.style)} />
                  </div>
                  <h2 className="break-words text-xl font-semibold leading-8 text-white">{activeQuestion.question_text}</h2>
                  <button type="button" onClick={() => toggleBookmark(activeQuestion)} className="mt-4 inline-flex items-center rounded-lg bg-zinc-900 px-3 py-2 text-xs text-zinc-300 hover:text-brand-300">
                    {activeQuestion.bookmarked ? <BookmarkCheck className="mr-2 h-4 w-4" /> : <Bookmark className="mr-2 h-4 w-4" />}
                    {activeQuestion.bookmarked ? 'Bookmarked' : 'Bookmark'}
                  </button>
                  <EvidenceList evidence={activeQuestion.evidence} />
                </div>
                <div className="min-h-0 flex-1 overflow-y-auto p-5">
                  <label className="text-sm font-medium text-zinc-200" htmlFor="practice-answer">Your answer</label>
                  <textarea id="practice-answer" value={answer} onChange={(event) => setAnswer(event.target.value)} rows={8} className="mt-2 max-h-72 w-full resize-y rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm leading-6 text-zinc-100 outline-none focus:border-brand-500" placeholder="Answer with project-specific files, flows, routes, trade-offs, and limitations..." />
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex gap-2">
                      <button type="button" onClick={() => moveQuestion(-1)} className="rounded-lg bg-zinc-800 px-3 py-2 text-xs text-zinc-200 hover:bg-zinc-700">Previous</button>
                      <button type="button" onClick={() => moveQuestion(1)} className="rounded-lg bg-zinc-800 px-3 py-2 text-xs text-zinc-200 hover:bg-zinc-700">Next</button>
                    </div>
                    <button type="button" onClick={submitAnswer} disabled={submitting || !answer.trim()} className="inline-flex items-center rounded-lg bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60">
                      {submitting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}
                      Submit
                    </button>
                  </div>

                  {evaluation && (
                    <div className="mt-6 rounded-lg border border-brand-500/20 bg-brand-500/10 p-5">
                      <div className="mb-4 flex items-center justify-between">
                        <h3 className="text-lg font-semibold text-white">Feedback</h3>
                        <StatusBadge status={`${Math.round(evaluation.score)} / 100`} />
                      </div>
                      <div className="grid gap-4 md:grid-cols-2">
                        <div>
                          <h4 className="text-sm font-semibold text-brand-200">Strengths</h4>
                          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-300">{evaluation.strengths.map((item) => <li key={item}>{item}</li>)}</ul>
                        </div>
                        <div>
                          <h4 className="text-sm font-semibold text-amber-200">Missing points</h4>
                          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-300">{evaluation.missing_points.map((item) => <li key={item}>{item}</li>)}</ul>
                        </div>
                      </div>
                      <p className="mt-4 text-sm leading-6 text-zinc-300">{evaluation.clarity_feedback}</p>
                      <p className="mt-2 text-sm leading-6 text-zinc-400">{evaluation.technical_grounding}</p>
                      <div className="mt-4 rounded-lg bg-zinc-950 p-4">
                        <h4 className="text-sm font-semibold text-white">Better answer structure</h4>
                        <p className="mt-2 text-sm leading-6 text-zinc-400">{evaluation.better_answer_structure}</p>
                      </div>
                      {evaluation.model_answer && (
                        <div className="mt-4 rounded-lg bg-zinc-950 p-4">
                          <h4 className="text-sm font-semibold text-white">Model answer after submission</h4>
                          <p className="mt-2 text-sm leading-6 text-zinc-400">{evaluation.model_answer}</p>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div className="flex flex-1 items-center justify-center p-8 text-center text-sm text-zinc-500">Select a question to practice.</div>
            )}
          </section>
        </main>
      </div>
    </div>
  );
}
