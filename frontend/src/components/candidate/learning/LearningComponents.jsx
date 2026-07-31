import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Circle, FileText, Layers3 } from 'lucide-react';
import { StatusBadge } from '../CandidatePortalComponents';

export function LearningProgress({ value = 0 }) {
  return (
    <div>
      <div className="mb-2 flex items-center justify-between text-sm">
        <span className="text-zinc-400">Progress</span>
        <span className="font-medium text-zinc-100">{Math.round(value)}%</span>
      </div>
      <div className="h-2 rounded-full bg-zinc-800">
        <div className="h-2 rounded-full bg-brand-500 transition-all" style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
      </div>
    </div>
  );
}

export function LearningModuleCard({ module, progress, projectId }) {
  const completed = module.lessons.filter((lesson) => progress?.completed_lesson_ids?.includes(lesson.id)).length;
  const moduleProgress = progress?.module_progress?.[module.id] || 0;
  return (
    <section className="glass-card p-5">
      <div className="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-white">{module.title}</h2>
          <p className="mt-1 text-sm leading-6 text-zinc-400">{module.description}</p>
        </div>
        <StatusBadge status={`${completed}/${module.lessons.length}`} />
      </div>
      <LearningProgress value={moduleProgress} />
      <div className="mt-4 space-y-2">
        {module.lessons.map((lesson) => (
          <Link
            key={lesson.id}
            to={`/candidate/projects/${projectId}/learn/${lesson.id}`}
            className="flex items-center justify-between gap-3 rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-3 transition-colors hover:border-brand-500/30 hover:bg-zinc-900"
          >
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-zinc-100">{lesson.order}. {lesson.title}</p>
              <p className="mt-1 line-clamp-2 text-xs text-zinc-500">{lesson.objective}</p>
              <p className="mt-1 text-xs text-zinc-600">{lesson.estimated_minutes} min · {lesson.difficulty}</p>
            </div>
            <div className="flex flex-shrink-0 items-center gap-2">
              {progress?.lesson_scores?.[lesson.id] !== undefined && <span className="text-xs text-brand-300">{Math.round(progress.lesson_scores[lesson.id])}%</span>}
              {progress?.completed_lesson_ids?.includes(lesson.id) ? <CheckCircle2 className="h-5 w-5 text-brand-400" /> : <ArrowRight className="h-4 w-4 text-zinc-500" />}
            </div>
          </Link>
        ))}
      </div>
    </section>
  );
}

export function LessonSidebar({ modules, progress, projectId, activeLessonId }) {
  return (
    <aside className="glass-card min-h-0 p-4">
      <div className="mb-4 flex items-center gap-2 text-sm font-medium text-zinc-200">
        <Layers3 className="h-4 w-4 text-brand-400" />
        Lessons
      </div>
      <div className="space-y-4">
        {modules.map((module) => (
          <div key={module.id}>
            <p className="mb-2 text-xs font-semibold uppercase text-zinc-500">{module.title}</p>
            <div className="space-y-1">
              {module.lessons.map((lesson) => (
                <Link
                  key={lesson.id}
                  to={`/candidate/projects/${projectId}/learn/${lesson.id}`}
                  className={`flex items-center gap-2 rounded-md px-2 py-2 text-sm transition-colors ${activeLessonId === lesson.id ? 'bg-brand-500/15 text-brand-300' : 'text-zinc-400 hover:bg-zinc-800 hover:text-white'}`}
                >
                  {progress?.completed_lesson_ids?.includes(lesson.id) ? <CheckCircle2 className="h-4 w-4 flex-shrink-0" /> : <Circle className="h-4 w-4 flex-shrink-0" />}
                  <span className="line-clamp-2">{lesson.title}</span>
                </Link>
              ))}
            </div>
          </div>
        ))}
      </div>
    </aside>
  );
}

export function LessonContentSection({ section }) {
  return (
    <section className="glass-card min-w-0 overflow-hidden p-6">
      <h2 className="mb-3 text-lg font-semibold text-white">{section.title}</h2>
      <p className="whitespace-pre-line break-words text-sm leading-7 text-zinc-300">{section.body}</p>
      {section.takeaways?.length > 0 && (
        <ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-zinc-400">
          {section.takeaways.map((item) => <li key={item}>{item}</li>)}
        </ul>
      )}
      {section.flow_steps?.length > 0 && <VisualFlow steps={section.flow_steps} />}
    </section>
  );
}

export function VisualFlow({ steps }) {
  return (
    <div className="mt-4 min-w-0 space-y-2 overflow-x-auto">
      {steps.map((step, index) => (
        <div key={`${step}-${index}`} className="flex min-w-0 items-center gap-3">
          <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full border border-brand-500/30 bg-brand-500/10 text-xs font-semibold text-brand-300">{index + 1}</div>
          <div className="min-w-0 flex-1 break-words rounded-lg bg-zinc-900 px-4 py-3 text-sm text-zinc-300">{step}</div>
        </div>
      ))}
    </div>
  );
}

export function ImportantFileCard({ file }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900/70 p-4">
      <FileText className="mb-3 h-5 w-5 text-brand-400" />
      <p className="break-words text-sm font-medium text-zinc-100">{file.relative_path}</p>
      <p className="mt-2 text-xs text-zinc-500">{file.category || 'Important file'}</p>
      <p className="mt-2 text-sm leading-6 text-zinc-400">{file.reason || 'This file appears relevant to the lesson.'}</p>
    </div>
  );
}

export function KnowledgeCheck({ lesson, answers, setAnswers, onSubmit, submitting, result }) {
  const setAnswer = (question, value) => {
    setAnswers((current) => ({ ...current, [question.id]: value }));
  };

  const toggleChoice = (question, option) => {
    const current = Array.isArray(answers[question.id]) ? answers[question.id] : [];
    setAnswer(question, current.includes(option) ? current.filter((item) => item !== option) : [...current, option]);
  };

  return (
    <section className="glass-card min-w-0 overflow-hidden p-6">
      <h2 className="mb-4 text-lg font-semibold text-white">Knowledge Check</h2>
      <div className="space-y-5">
        {lesson.knowledge_check.questions.map((question) => {
          const questionResult = result?.question_results?.find((item) => item.question_id === question.id);
          return (
            <div key={question.id} className="min-w-0 rounded-lg bg-zinc-900 p-4">
              <p className="mb-3 break-words text-sm font-medium text-zinc-100">{question.prompt}</p>
              {['single-choice', 'true/false'].includes(question.question_type) && (
                <div className="space-y-2">
                  {question.options.map((option) => (
                    <label key={option} className="flex min-w-0 items-center gap-2 break-words text-sm text-zinc-300">
                      <input type="radio" name={question.id} checked={answers[question.id] === option} onChange={() => setAnswer(question, option)} />
                      {option}
                    </label>
                  ))}
                </div>
              )}
              {question.question_type === 'multiple-choice' && (
                <div className="space-y-2">
                  {question.options.map((option) => (
                    <label key={option} className="flex min-w-0 items-center gap-2 break-words text-sm text-zinc-300">
                      <input type="checkbox" checked={(answers[question.id] || []).includes(option)} onChange={() => toggleChoice(question, option)} />
                      {option}
                    </label>
                  ))}
                </div>
              )}
              {question.question_type === 'short-answer' && (
                <textarea
                  rows={3}
                  value={answers[question.id] || ''}
                  onChange={(event) => setAnswer(question, event.target.value)}
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-brand-500"
                />
              )}
              {questionResult && (
                <div className={`mt-3 rounded-md px-3 py-2 text-sm ${questionResult.correct === false ? 'bg-red-500/10 text-red-300' : 'bg-brand-500/10 text-brand-300'}`}>
                  {questionResult.feedback}
                </div>
              )}
            </div>
          );
        })}
      </div>
      {result && (
        <div className="mt-5 rounded-lg border border-brand-500/20 bg-brand-500/10 px-4 py-3 text-sm text-brand-300">
          Score: {Math.round(result.score)}%. {result.feedback}
        </div>
      )}
      <button
        type="button"
        onClick={onSubmit}
        disabled={submitting}
        className="mt-5 inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white transition-colors hover:bg-brand-600 disabled:opacity-50"
      >
        {submitting ? 'Submitting...' : result ? 'Retry Knowledge Check' : 'Submit Knowledge Check'}
      </button>
    </section>
  );
}
