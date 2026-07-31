import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, BookOpen, CheckCircle2, Loader2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { ResizablePanelGroup } from '../../components/candidate/ResizablePanelGroup';
import {
  completeLesson,
  generateLearningPath,
  getCandidateProject,
  getLearningPath,
  getLearningProgress,
  submitLessonKnowledgeCheck,
} from '../../lib/candidateProjectsApi';
import {
  ImportantFileCard,
  KnowledgeCheck,
  LearningModuleCard,
  LearningProgress,
  LessonContentSection,
  LessonSidebar,
} from '../../components/candidate/learning/LearningComponents';

function flattenLessons(path) {
  return path?.modules?.flatMap((module) => module.lessons) || [];
}

function lessonStatus(lessonId, progress) {
  const item = progress?.lesson_progress?.[lessonId];
  if (item?.status === 'COMPLETED' || progress?.completed_lesson_ids?.includes(lessonId)) return 'Completed';
  if (progress?.current_lesson_id === lessonId) return 'In Progress';
  return 'Available';
}

export default function ProjectLearning() {
  const { projectId, lessonId } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [path, setPath] = useState(null);
  const [progress, setProgress] = useState(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const generatingRef = useRef(false);
  const loadInFlightRef = useRef(false);
  const mountedRef = useRef(false);

  const lessons = useMemo(() => flattenLessons(path), [path]);
  const activeLesson = lessons.find((lesson) => lesson.id === lessonId) || null;
  const activeIndex = lessons.findIndex((lesson) => lesson.id === activeLesson?.id);
  const currentLesson = lessons.find((lesson) => lesson.id === progress?.current_lesson_id) || lessons[0];

  const load = useCallback(async () => {
    if (loadInFlightRef.current) return;
    loadInFlightRef.current = true;
    setError('');
    try {
      const projectData = await getCandidateProject(projectId);
      if (!mountedRef.current) return;
      setProject(projectData);
      try {
        const pathData = await getLearningPath(projectId);
        if (!mountedRef.current) return;
        setPath(pathData);
        try {
          const progressData = await getLearningProgress(projectId);
          if (!mountedRef.current) return;
          setProgress(progressData);
        } catch (progressError) {
          if (!mountedRef.current) return;
          if (progressError.code !== 'LEARNING_NOT_GENERATED') {
            setError(progressError.message);
          }
          setProgress(null);
        }
      } catch (pathError) {
        if (!mountedRef.current) return;
        if (pathError.code === 'LEARNING_NOT_GENERATED') {
          setPath(null);
          setProgress(null);
          return;
        }
        if (pathError.code === 'ANALYSIS_REQUIRED' || pathError.code === 'ANALYSIS_IN_PROGRESS') {
          throw pathError;
        }
        throw pathError;
      }
    } catch (requestError) {
      if (mountedRef.current) setError(requestError.message || 'Unable to load guided learning.');
    } finally {
      loadInFlightRef.current = false;
      if (mountedRef.current) setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    mountedRef.current = true;
    load();
    return () => {
      mountedRef.current = false;
      loadInFlightRef.current = false;
    };
  }, [load]);

  useEffect(() => {
    setAnswers({});
    setResult(null);
  }, [lessonId]);

  const handleGenerate = async (force = false) => {
    if (generatingRef.current) return;
    generatingRef.current = true;
    setGenerating(true);
    setError('');
    try {
      const pathData = await generateLearningPath(projectId, force);
      setPath(pathData);
      try {
        const progressData = await getLearningProgress(projectId);
        setProgress(progressData);
      } catch {
        setProgress(null);
      }
    } catch (requestError) {
      if (requestError.code === 'LEARNING_ALREADY_EXISTS' || requestError.code === 'LEARNING_NOT_GENERATED') {
        await load();
        return;
      }
      setError(requestError.message);
    } finally {
      generatingRef.current = false;
      setGenerating(false);
      setLoading(false);
    }
  };

  const handleSubmit = async () => {
    if (!activeLesson) return;
    setSubmitting(true);
    setError('');
    try {
      const payload = activeLesson.knowledge_check.questions.map((question) => ({
        question_id: question.id,
        answer: answers[question.id] ?? (question.question_type === 'multiple-choice' ? [] : ''),
      }));
      const attempt = await submitLessonKnowledgeCheck(projectId, activeLesson.id, payload);
      setResult(attempt);
      const progressData = await getLearningProgress(projectId);
      setProgress(progressData);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleComplete = async () => {
    if (!activeLesson) return;
    setSubmitting(true);
    setError('');
    try {
      const progressData = await completeLesson(projectId, activeLesson.id);
      setProgress(progressData);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl p-6">
        <CandidateNavigation />
        <div className="glass-card flex h-64 items-center justify-center">
          <Loader2 className="h-8 w-8 animate-spin text-brand-400" />
        </div>
      </div>
    );
  }

  if (!path) {
    const readyForLearning = project?.status === 'ANALYZED';
    return (
      <div className="mx-auto max-w-6xl p-6">
        <CandidateNavigation />
        <div className="glass-card p-8">
          <h1 className="text-2xl font-semibold text-white">Guided learning is not ready</h1>
          <p className="mt-3 text-sm text-zinc-400">
            {error || (readyForLearning ? 'Generate a learning path from your completed project analysis.' : 'Complete project analysis before starting guided learning.')}
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to={`/candidate/projects/${projectId}`} className="inline-flex items-center text-brand-400 hover:text-brand-300">
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Project Details
            </Link>
            <Link to="/candidate/projects/learning" className="rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-700">
              Choose Another Project
            </Link>
            {!readyForLearning && (
              <Link to={`/candidate/projects/${projectId}`} className="rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white">
                Start Analysis
              </Link>
            )}
            {readyForLearning && (
              <button type="button" onClick={() => handleGenerate(false)} disabled={generating} className="rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
                {generating ? 'Generating...' : 'Start Guided Learning'}
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  if (!activeLesson) {
    return (
      <div className="mx-auto max-w-7xl p-6">
        <CandidateNavigation />
        <Link to={`/candidate/projects/${projectId}`} className="mb-6 inline-flex items-center text-sm text-zinc-400 hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Project Details
        </Link>

        <header className="mb-8 grid gap-6 lg:grid-cols-[1fr_320px]">
          <div>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <StatusBadge status={path.generated_with_ai ? 'AI Assisted' : 'Deterministic'} />
              <StatusBadge status={progress?.status === 'COMPLETED' ? 'Completed' : progress?.status === 'IN_PROGRESS' ? 'In Progress' : 'Available'} />
            </div>
            <h1 className="text-4xl font-bold text-white">{path.title}</h1>
            <p className="mt-3 max-w-3xl text-zinc-400">{path.description}</p>
          </div>
          <div className="glass-card p-5">
            <LearningProgress value={progress?.overall_progress_percent || 0} />
            <p className="mt-4 text-sm text-zinc-400">{path.total_lessons} lessons</p>
            {currentLesson && (
              <button
                type="button"
                onClick={() => navigate(`/candidate/projects/${projectId}/learn/${currentLesson.id}`)}
                className="mt-5 inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white transition-colors hover:bg-brand-600"
              >
                Continue Learning
                <ArrowRight className="ml-2 h-4 w-4" />
              </button>
            )}
          </div>
        </header>

        {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
        {generating && <div className="mb-5 rounded-lg border border-blue-500/30 bg-blue-500/10 px-4 py-3 text-sm text-blue-200">Generating guided learning...</div>}

        <div className="grid gap-5 lg:grid-cols-2">
          {path.modules.map((module) => (
            <LearningModuleCard key={module.id} module={module} progress={progress} projectId={projectId} />
          ))}
        </div>
      </div>
    );
  }

  const previousLesson = activeIndex > 0 ? lessons[activeIndex - 1] : null;
  const nextLesson = activeIndex >= 0 && activeIndex < lessons.length - 1 ? lessons[activeIndex + 1] : null;

  return (
    <div className="guided-learning-page candidate-fixed-workspace mx-auto flex max-w-7xl flex-col overflow-hidden px-3 pb-3 pt-0 sm:px-4 lg:px-5">
      <CandidateNavigation />
      <div className="mb-4 flex shrink-0 flex-wrap gap-3">
        <Link to={`/candidate/projects/${projectId}/learn`} className="inline-flex items-center text-sm text-zinc-400 hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Learning Path
        </Link>
        <Link to={`/candidate/projects/${projectId}`} className="inline-flex items-center text-sm text-zinc-400 hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Project Details
        </Link>
      </div>

      {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}

      <ResizablePanelGroup
        storageKey="candidate_guided_learning_panel_widths"
        panels={[
          { default: 280, min: 220, max: 380 },
          { default: 720, min: 420, fluid: true },
          { default: 280, min: 260, max: 380 },
        ]}
        className="guided-learning-workspace flex-1 gap-3 overflow-hidden lg:grid-cols-[280px_minmax(0,1fr)_280px]"
      >
        <div className="guided-learning-scroll-panel hidden lg:block">
          <LessonSidebar modules={path.modules} progress={progress} projectId={projectId} activeLessonId={activeLesson.id} />
        </div>

        <main className="guided-learning-scroll-panel min-w-0 space-y-5 pr-1">
          <header className="glass-card p-6">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <StatusBadge status={lessonStatus(activeLesson.id, progress)} />
              <span className="text-sm text-zinc-500">{activeLesson.estimated_minutes} min · {activeLesson.difficulty}</span>
            </div>
            <h1 className="text-3xl font-bold text-white">{activeLesson.order}. {activeLesson.title}</h1>
            <p className="mt-3 text-zinc-400">{activeLesson.objective}</p>
          </header>

          {activeLesson.sections.map((section) => (
            <LessonContentSection key={section.title} section={section} />
          ))}

          {activeLesson.important_files.length > 0 && (
            <section className="glass-card p-6">
              <h2 className="mb-4 text-lg font-semibold text-white">Important Files</h2>
              <div className="grid gap-4 md:grid-cols-2">
                {activeLesson.important_files.map((file) => <ImportantFileCard key={file.relative_path} file={file} />)}
              </div>
            </section>
          )}

          {activeLesson.knowledge_check.questions.length > 0 ? (
            <KnowledgeCheck lesson={activeLesson} answers={answers} setAnswers={setAnswers} onSubmit={handleSubmit} submitting={submitting} result={result} />
          ) : (
            <button
              type="button"
              onClick={handleComplete}
              disabled={submitting}
              className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white transition-colors hover:bg-brand-600 disabled:opacity-50"
            >
              <CheckCircle2 className="mr-2 h-4 w-4" />
              Mark Lesson Complete
            </button>
          )}

          <div className="flex flex-col gap-3 sm:flex-row sm:justify-between">
            {previousLesson ? (
              <Link to={`/candidate/projects/${projectId}/learn/${previousLesson.id}`} className="inline-flex items-center justify-center rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-700">
                <ArrowLeft className="mr-2 h-4 w-4" />
                Previous Lesson
              </Link>
            ) : <span />}
            {nextLesson && (
              <Link to={`/candidate/projects/${projectId}/learn/${nextLesson.id}`} className="inline-flex items-center justify-center rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-700">
                Next Lesson
                <ArrowRight className="ml-2 h-4 w-4" />
              </Link>
            )}
          </div>
        </main>

        <aside className="guided-learning-scroll-panel hidden space-y-4 lg:block">
          <section className="glass-card p-5">
            <BookOpen className="mb-3 h-5 w-5 text-brand-400" />
            <h2 className="font-semibold text-white">Lesson Objective</h2>
            <p className="mt-2 text-sm leading-6 text-zinc-400">{activeLesson.objective}</p>
          </section>
          <section className="glass-card p-5">
            <LearningProgress value={progress?.overall_progress_percent || 0} />
            <p className="mt-3 text-sm text-zinc-500">{progress?.completed_lesson_ids?.length || 0} of {path.total_lessons} lessons complete</p>
          </section>
          <section className="glass-card p-5">
            <h2 className="mb-3 font-semibold text-white">Key Takeaways</h2>
            <ul className="list-disc space-y-2 pl-5 text-sm text-zinc-400">
              {(activeLesson.sections.find((section) => section.title === 'Quick Recap')?.takeaways || []).map((item) => <li key={item}>{item}</li>)}
            </ul>
          </section>
        </aside>
      </ResizablePanelGroup>
    </div>
  );
}
