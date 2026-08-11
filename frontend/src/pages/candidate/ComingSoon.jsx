import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Clock3 } from 'lucide-react';
import { CandidateNavigation, CandidatePageHeader, StatusBadge } from '../../components/candidate/CandidatePortalComponents';

const moduleCopy = {
  projects: {
    title: 'My Projects',
    description: 'Add a GitHub repository or project ZIP and manage your analysed projects.',
    status: 'Coming Next',
  },
  understanding: {
    title: 'Project Understanding Lab',
    description: 'Understand project architecture, folders, features, APIs, database flow, and code visually.',
    status: 'Coming Soon',
  },
  mentor: {
    title: 'AI Mentor',
    description: 'Ask general preparation questions or switch into project mode for answers based on the actual codebase.',
    status: 'Coming Soon',
  },
  projectInterview: {
    title: 'Project-Based Interview',
    description: 'Practise an AI interview based on the architecture and implementation of your own project.',
    status: 'Coming Soon',
  },
  mockInterview: {
    title: 'General Mock Interview',
    description: 'Practise technical, HR, behavioural, resume-based, and role-specific interviews.',
    status: 'Coming Soon',
  },
  performance: {
    title: 'Interview Performance',
    description: 'Review interview scores, weak areas, strengths, and recommended preparation topics.',
    status: 'Coming Soon',
  },
};

export default function ComingSoon({ moduleKey }) {
  const module = moduleCopy[moduleKey] || moduleCopy.projects;

  return (
    <div className="mx-auto max-w-6xl p-6">
      <CandidateNavigation />
      <CandidatePageHeader
        title={module.title}
        subtitle={module.description}
      />

      <div className="glass-card max-w-3xl p-8">
        <div className="mb-6 flex items-start justify-between gap-4">
          <div className="flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-xl border border-purple-500/20 bg-purple-500/10 text-purple-300">
            <Clock3 className="h-7 w-7" />
          </div>
          <StatusBadge status={module.status} />
        </div>

        <h2 className="text-2xl font-semibold text-white">Coming in the next implementation phase</h2>
        <p className="mt-4 text-sm leading-6 text-zinc-400">
          This module is part of the candidate portal navigation structure and will be connected when the project-learning and interview-preparation features are implemented.
        </p>

        <Link
          to="/candidate"
          className="mt-8 inline-flex items-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white shadow-lg shadow-brand-500/20 transition-colors hover:bg-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-500/60"
        >
          <ArrowLeft className="mr-2 h-4 w-4" />
          Return to Candidate Dashboard
        </Link>
      </div>
    </div>
  );
}
