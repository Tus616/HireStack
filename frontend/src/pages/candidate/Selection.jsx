import React, { useEffect, useState } from 'react';
import { Beaker, BrainCircuit, BriefcaseBusiness, Code2, FileSearch, FolderGit2, Inbox, LineChart, Mail, MessagesSquare, Network } from 'lucide-react';
import {
  CandidateFeatureCard,
  CandidateNavigation,
  CandidatePageHeader,
  CandidateSection,
} from '../../components/candidate/CandidatePortalComponents';
import { candidateRecruitmentApi } from '../../lib/candidateRecruitmentApi';

const applicationFeatures = [
  {
    title: 'Apply for Jobs',
    description: 'Browse available roles, upload your resume, and submit your application.',
    route: '/candidate/apply',
    status: 'Available',
    icon: BriefcaseBusiness,
    accent: 'brand',
  },
  {
    title: 'My Applications',
    description: 'Track submitted roles, resume snapshots, stages, interviews, and offers.',
    route: '/candidate/applications',
    status: 'Available',
    icon: BriefcaseBusiness,
    accent: 'blue',
  },
  {
    title: 'Messages',
    description: 'Read HR messages connected to your applications.',
    route: '/candidate/messages',
    status: 'Available',
    icon: Mail,
    accent: 'brand',
  },
  {
    title: 'Offers',
    description: 'Review candidate-visible offers and respond when action is available.',
    route: '/candidate/offers',
    status: 'Available',
    icon: Inbox,
    accent: 'purple',
  },
  {
    title: 'Resume Evaluation Playground',
    description: 'Evaluate your resume against a custom job description without submitting an application.',
    route: '/candidate/playground',
    status: 'Available',
    icon: Beaker,
    accent: 'purple',
  },
];

const projectLearning = [
  {
    title: 'My Projects',
    description: 'Add a GitHub repository or project ZIP and manage your analysed projects.',
    route: '/candidate/projects',
    status: 'Available',
    icon: FolderGit2,
    accent: 'blue',
  },
  {
    title: 'Guided Project Learning',
    description: 'Learn your uploaded project step by step through architecture, feature flows, important files, and interview-focused lessons.',
    route: '/candidate/projects/learning',
    status: 'Available',
    icon: Code2,
    accent: 'brand',
  },
  {
    title: 'Project Understanding Lab',
    description: 'Review project overview, architecture, tech stack, APIs, files, and feature flows after analysis is complete.',
    route: '/candidate/projects/understanding',
    status: 'Available',
    icon: FileSearch,
    accent: 'blue',
  },
  {
    title: 'Architecture Diagrams',
    description: 'Inspect generated project architecture diagrams and evidence-backed system views.',
    route: '/candidate/projects/architecture',
    status: 'Available',
    icon: Network,
    accent: 'brand',
  },
  {
    title: 'AI Codebase Search',
    description: 'Ask project-aware questions and search your analysed codebase safely.',
    route: '/candidate/projects/codebase-search',
    status: 'Available',
    icon: FileSearch,
    accent: 'purple',
  },
  {
    title: 'Resume Project Optimizer',
    description: 'Improve project evidence and impact points for your resume.',
    route: '/candidate/projects/resume-optimizer',
    status: 'Available',
    icon: Beaker,
    accent: 'blue',
  },
];

const interviewPreparation = [
  {
    title: 'Interview Questions',
    description: 'Generate and practise project-grounded interview questions.',
    route: '/candidate/projects/interview-questions',
    status: 'Available',
    icon: MessagesSquare,
    accent: 'brand',
  },
  {
    title: 'Project-Based Interview',
    description: 'Practise an AI interview grounded in your uploaded project after analysis is complete.',
    route: '/candidate/interviews/project',
    status: 'Available',
    icon: MessagesSquare,
    accent: 'blue',
  },
  {
    title: 'General Mock Interview',
    description: 'Practise technical, HR, behavioural, resume-based, Core CS, role-specific, and mixed interviews with adaptive questions and detailed feedback.',
    route: '/candidate/interviews/mock',
    status: 'Available',
    icon: MessagesSquare,
    accent: 'brand',
  },
  {
    title: 'Interview Performance',
    description: 'Track score trends, strengths, weak areas, recurring mistakes, project readiness, and recommended interview practice.',
    route: '/candidate/interviews/performance',
    status: 'Available',
    icon: LineChart,
    accent: 'purple',
  },
];

const aiChat = [
  {
    title: 'AI Mentor',
    description: 'Chat generally about preparation or switch into project mode for evidence-grounded explanations from your analysed projects.',
    route: '/candidate/mentor',
    status: 'Available',
    icon: BrainCircuit,
    accent: 'purple',
  },
];

export default function Selection() {
  const [widgets, setWidgets] = useState({ applications: 0, awaiting: 0, interviews: 0, unread: 0, messages: 0, offers: 0 });

  useEffect(() => {
    let active = true;
    candidateRecruitmentApi.dashboard().then((payload) => {
      if (!active) return;
      const metrics = payload.metrics || {};
      setWidgets({
        applications: metrics.active_applications || 0,
        awaiting: metrics.awaiting_review || 0,
        interviews: metrics.upcoming_interviews || 0,
        unread: metrics.unread_notifications || 0,
        messages: metrics.unread_messages || 0,
        offers: metrics.offers_received || 0,
      });
    }).catch(() => {});
    return () => { active = false; };
  }, []);

  return (
    <div className="mx-auto max-w-6xl p-6">
      <CandidateNavigation />
      <CandidatePageHeader
        title="Candidate Portal"
        subtitle="Prepare your resume, understand your projects, and practise interviews with AI."
        showHomeLink
      />

      <section className="mb-8 grid gap-4 md:grid-cols-3">
        <CandidateFeatureCard title="Active Applications" description={`${widgets.applications} active applications, with ${widgets.awaiting} awaiting review.`} route="/candidate/applications" status="Available" icon={BriefcaseBusiness} accent="brand" />
        <CandidateFeatureCard title="Unread Messages" description={`${widgets.messages} unread HR messages, with ${widgets.unread} total candidate updates waiting.`} route="/candidate/messages" status="Available" icon={Mail} accent="blue" />
        <CandidateFeatureCard title="Offers Received" description={`${widgets.offers} offers and ${widgets.interviews} upcoming interviews are linked to your applications.`} route="/candidate/offers" status="Available" icon={Inbox} accent="purple" />
      </section>

      <CandidateSection title="Applications">
        {applicationFeatures.map((feature) => (
          <CandidateFeatureCard key={feature.route} {...feature} />
        ))}
      </CandidateSection>

      <CandidateSection title="Understand Your Projects">
        {projectLearning.map((feature) => (
          <CandidateFeatureCard key={feature.title} {...feature} />
        ))}
      </CandidateSection>

      <CandidateSection title="Interview Preparation">
        {interviewPreparation.map((feature) => (
          <CandidateFeatureCard key={feature.title} {...feature} />
        ))}
      </CandidateSection>

      <CandidateSection title="Chat With AI">
        {aiChat.map((feature) => (
          <CandidateFeatureCard key={feature.title} {...feature} />
        ))}
      </CandidateSection>
    </div>
  );
}
