import React from 'react';
import { useNavigate } from 'react-router-dom';
import { motion as Motion } from 'framer-motion';
import {
  BarChart3,
  Bot,
  Briefcase,
  CheckCircle2,
  ClipboardList,
  FileSearch,
  LineChart,
  MessageSquareText,
  Rocket,
  Route,
  Sparkles,
  UserCircle2,
  Users,
} from 'lucide-react';
import BrandLogo, { BrandIcon } from '../components/BrandLogo';

const features = [
  { title: 'AI Project Mentor', icon: Bot, description: 'Turn project work into clear explanations, interview stories, and deeper technical understanding.' },
  { title: 'Resume Evaluation', icon: FileSearch, description: 'Review resume evidence against roles and find practical improvements.' },
  { title: 'Mock Interviews', icon: MessageSquareText, description: 'Practice project-specific and general interview sessions with structured feedback.' },
  { title: 'Job Applications', icon: ClipboardList, description: 'Apply to roles, track progress, and keep messages and offers organized.' },
  { title: 'Candidate Screening', icon: Users, description: 'Review candidate profiles, resume details, match evidence, and hiring signals.' },
  { title: 'Hiring Analytics', icon: BarChart3, description: 'Monitor applicant flow, interviews, offers, and recruitment performance.' },
];

const steps = [
  { title: 'Choose Your Portal', description: 'Start as a candidate preparing for roles or as a recruiter managing hiring workflows.' },
  { title: 'Prepare or Recruit', description: 'Use AI mentoring, resume tools, interviews, screening, messages, and offers.' },
  { title: 'Track Progress and Results', description: 'Follow applications, candidate evidence, interview status, and analytics in one place.' },
];

const candidateBenefits = [
  'Understand projects deeply',
  'Improve resume quality',
  'Practice project and general interviews',
  'Track applications, messages, and offers',
];

const recruiterBenefits = [
  'Publish and manage jobs',
  'Review resumes and candidate evidence',
  'Schedule interviews',
  'Send messages and offers',
  'Monitor recruitment analytics',
];

function scrollToSection(id) {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function SectionShell({ id, eyebrow, title, description, children, introClassName = 'mb-5 max-w-3xl' }) {
  return (
    <Motion.section
      id={id}
      initial={{ opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.18 }}
      transition={{ duration: 0.45, ease: 'easeOut' }}
      className="scroll-mt-24"
    >
      <div className={introClassName}>
        {eyebrow && <p className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-brand-300">{eyebrow}</p>}
        <h2 className="text-2xl font-semibold text-white md:text-3xl">{title}</h2>
        {description && <p className="mt-3 text-sm leading-7 text-zinc-400 md:text-base">{description}</p>}
      </div>
      {children}
    </Motion.section>
  );
}

function FeatureCard({ title, icon, description }) {
  return (
    <article className="interactive-surface glass-card flex min-h-44 flex-col p-5">
      <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-lg border border-brand-500/20 bg-brand-500/10 text-brand-300">
        {React.createElement(icon, { className: 'h-5 w-5' })}
      </div>
      <h3 className="text-base font-semibold text-white">{title}</h3>
      <p className="mt-2 text-sm leading-6 text-zinc-400">{description}</p>
    </article>
  );
}

function BenefitList({ title, icon, items, accent = 'brand' }) {
  const accentClass = accent === 'blue' ? 'border-blue-500/20 bg-blue-500/10 text-blue-300' : 'border-brand-500/20 bg-brand-500/10 text-brand-300';
  return (
    <article className="hr-hover-surface glass-card h-full p-6">
      <div className="mb-5 flex items-center gap-3">
        <span className={`flex h-11 w-11 items-center justify-center rounded-lg border ${accentClass}`}>
          {React.createElement(icon, { className: 'h-5 w-5' })}
        </span>
        <h3 className="text-lg font-semibold text-white">{title}</h3>
      </div>
      <div className="space-y-3">
        {items.map((item) => (
          <p key={item} className="flex gap-3 text-sm leading-6 text-zinc-300">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-brand-300" />
            <span>{item}</span>
          </p>
        ))}
      </div>
    </article>
  );
}

export default function Landing() {
  const navigate = useNavigate();

  return (
    <div className="relative min-h-screen overflow-hidden bg-[#09090b] pb-8">
      <div className="pointer-events-none absolute left-1/2 top-72 h-[760px] w-[760px] -translate-x-1/2 bg-brand-500/10 blur-[120px]" />
      <div className="pointer-events-none absolute inset-x-0 top-[42rem] h-96 bg-gradient-to-b from-brand-500/5 via-cyan-500/5 to-transparent" />

      <header className="sticky top-0 z-50 border-b border-zinc-800/80 bg-zinc-950/86 backdrop-blur-xl">
        <div className="mx-auto flex min-h-16 w-full max-w-6xl flex-col gap-3 px-4 py-3 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <button type="button" onClick={() => scrollToSection('home')} className="flex min-w-0 items-center gap-3 text-left">
            <span className="inline-flex shrink-0 items-center gap-3">
              <BrandIcon className="h-9 w-9" />
              <span className="whitespace-nowrap text-xl font-semibold tracking-normal">
                <span className="hirestack-word-hire">Hire</span>
                <span className="hirestack-word-stack">Stack</span>
              </span>
            </span>
            <span className="max-w-full text-sm font-semibold leading-5 text-zinc-300 min-[720px]:whitespace-nowrap lg:text-[15px]">
              AI-Powered Career Preparation and Recruitment Operating System
            </span>
          </button>
          <div className="flex shrink-0 flex-wrap gap-2 lg:justify-end">
            <button type="button" onClick={() => navigate('/login')} className="interactive-surface rounded-lg border border-zinc-700 px-3 py-2 text-sm font-medium text-zinc-200 hover:border-brand-500/50 hover:bg-zinc-900 hover:text-white">
              Candidate Login
            </button>
            <button type="button" onClick={() => navigate('/hr/login')} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-3 py-2 text-sm font-medium text-white hover:bg-brand-600">
              Recruiter Login
            </button>
          </div>
        </div>
      </header>

      <section id="home" className="relative mx-auto flex w-full max-w-6xl scroll-mt-24 flex-col items-center px-4 pb-0 pt-8 sm:px-6">
        <Motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="z-10 mb-10 text-center"
        >
          <div className="mb-5 flex justify-center">
            <BrandLogo iconClassName="h-14 w-14 md:h-16 md:w-16" wordmarkClassName="text-5xl md:text-7xl" />
          </div>
          <p className="mx-auto max-w-5xl text-lg font-medium text-zinc-300 lg:whitespace-nowrap lg:text-xl">
            Learn Better. Prove Skills. Hire Smarter. Please select your portal to continue.
          </p>
        </Motion.div>

        <div className="z-10 grid w-full max-w-6xl items-stretch gap-6 md:grid-cols-2">
          <Motion.button
            whileHover={{ scale: 1.02, y: -4 }}
            whileTap={{ scale: 0.98 }}
            onClick={() => navigate('/candidate')}
            className="glass-card group flex min-h-80 cursor-pointer flex-col items-center justify-center border-transparent p-8 text-center shadow-black/20 transition-all hover:-translate-y-0.5 hover:border-brand-500/50 hover:shadow-2xl sm:p-10"
          >
            <div className="mb-6 flex h-20 w-20 items-center justify-center rounded-2xl bg-brand-500/10 transition-all group-hover:-translate-y-1 group-hover:bg-brand-500/20">
              <UserCircle2 className="h-10 w-10 text-brand-400" />
            </div>
            <h2 className="mb-2 text-2xl font-semibold">HireStack Candidate</h2>
            <p className="text-zinc-400">Apply for open roles or test your resume in the playground.</p>
            <span className="mt-6 inline-flex rounded-lg border border-brand-500/25 bg-brand-500/10 px-4 py-2 text-sm font-medium text-brand-200 transition-colors group-hover:bg-brand-500/15">
              Continue as Candidate
            </span>
          </Motion.button>

          <Motion.button
            whileHover={{ scale: 1.02, y: -4 }}
            whileTap={{ scale: 0.98 }}
            onClick={() => navigate('/hr')}
            className="glass-card group flex min-h-80 cursor-pointer flex-col items-center justify-center border-transparent p-8 text-center shadow-black/20 transition-all hover:-translate-y-0.5 hover:border-blue-500/50 hover:shadow-2xl sm:p-10"
          >
            <div className="mb-6 flex h-20 w-20 items-center justify-center rounded-2xl bg-blue-500/10 transition-all group-hover:-translate-y-1 group-hover:bg-blue-500/20">
              <Briefcase className="h-10 w-10 text-blue-400" />
            </div>
            <h2 className="mb-2 text-2xl font-semibold">HireStack Recruiter</h2>
            <p className="text-zinc-400">Manage job postings, view leaderboards, and chat with AI.</p>
            <span className="mt-6 inline-flex rounded-lg border border-blue-500/25 bg-blue-500/10 px-4 py-2 text-sm font-medium text-blue-200 transition-colors group-hover:bg-blue-500/15">
              Continue as Recruiter
            </span>
          </Motion.button>
        </div>
      </section>

      <main className="relative z-10 mx-auto w-full max-w-6xl space-y-16 px-6">
        <SectionShell
          id="platform"
          introClassName="mx-auto my-8 max-w-3xl text-center"
          title={<>HireStack &mdash; AI Mentor and Recruitment Platform</>}
          description="HireStack helps candidates understand their projects, improve resumes, prepare for interviews, and connect with intelligent recruitment workflows."
        >
          <div className="grid gap-5 md:grid-cols-3">
            <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950/70 p-5">
              <Sparkles className="mb-4 h-6 w-6 text-brand-300" />
              <p className="text-sm leading-7 text-zinc-300">AI guidance for learning, evidence, resumes, interviews, applications, and hiring teams.</p>
            </div>
            <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950/70 p-5">
              <Route className="mb-4 h-6 w-6 text-cyan-300" />
              <p className="text-sm leading-7 text-zinc-300">A focused path from preparation to application, screening, interview, and offer decisions.</p>
            </div>
            <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950/70 p-5">
              <LineChart className="mb-4 h-6 w-6 text-blue-300" />
              <p className="text-sm leading-7 text-zinc-300">Clear progress visibility for candidates and practical recruiting analytics for HR teams.</p>
            </div>
          </div>
        </SectionShell>

        <SectionShell id="features" introClassName="mx-auto mb-5 max-w-3xl text-center" title="Key Features">
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {features.map((feature) => <FeatureCard key={feature.title} {...feature} />)}
          </div>
        </SectionShell>

        <SectionShell id="how-it-works" introClassName="mx-auto mb-5 max-w-3xl text-center" title="How It Works">
          <div className="grid gap-6 md:grid-cols-3">
            {steps.map((step, index) => (
              <article key={step.title} className="hr-hover-surface glass-card p-5">
                <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-full border border-brand-500/25 bg-brand-500/10 text-sm font-semibold text-brand-200">
                  {index + 1}
                </div>
                <h3 className="text-base font-semibold text-white">{step.title}</h3>
                <p className="mt-2 text-sm leading-6 text-zinc-400">{step.description}</p>
              </article>
            ))}
          </div>
        </SectionShell>

        <Motion.section
          id="candidates"
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.18 }}
          transition={{ duration: 0.45, ease: 'easeOut' }}
          className="scroll-mt-24"
        >
          <div className="grid items-stretch gap-6 md:grid-cols-2 lg:gap-8">
            <BenefitList title="Candidate Benefits" icon={UserCircle2} items={candidateBenefits} />
            <div id="recruiters" className="scroll-mt-24">
              <BenefitList title="Recruiter Benefits" icon={Briefcase} items={recruiterBenefits} accent="blue" />
            </div>
          </div>
        </Motion.section>

        <Motion.section
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.2 }}
          transition={{ duration: 0.45, ease: 'easeOut' }}
          className="mx-auto w-full max-w-6xl"
        >
          <div className="glass-card overflow-hidden p-7 text-center md:p-9">
            <Rocket className="mx-auto mb-4 h-8 w-8 text-brand-300" />
            <h2 className="text-2xl font-semibold text-white md:text-3xl">Ready to Get Started?</h2>
            <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
              <button type="button" onClick={() => navigate('/candidate')} className="interactive-surface inline-flex items-center justify-center rounded-lg border border-transparent bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600">
                Continue as Candidate
              </button>
              <button type="button" onClick={() => navigate('/hr')} className="interactive-surface inline-flex items-center justify-center rounded-lg border border-zinc-700 px-5 py-3 text-sm font-medium text-zinc-200 hover:border-blue-500/50 hover:bg-zinc-900 hover:text-white">
                Continue as Recruiter
              </button>
            </div>
          </div>
        </Motion.section>

      </main>

      <footer className="relative z-10 mt-16 border-t border-zinc-800 text-sm text-zinc-500">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-6 py-8 md:flex-row md:items-center md:justify-between">
          <div>
            <p className="font-semibold text-zinc-200">HireStack</p>
            <p className="mt-1">AI Mentor and Recruitment Platform</p>
          </div>
          <div className="flex flex-wrap gap-4">
            <a href="mailto:contact@hirestack.ai" className="transition-colors hover:text-white">Privacy</a>
            <a href="mailto:contact@hirestack.ai" className="transition-colors hover:text-white">Terms</a>
            <a href="mailto:contact@hirestack.ai" className="transition-colors hover:text-white">Contact</a>
          </div>
        </div>
      </footer>
    </div>
  );
}
