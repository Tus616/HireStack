import React, { useMemo, useState } from 'react';
import { Link, NavLink, useLocation, useParams } from 'react-router-dom';
import { motion as Motion } from 'framer-motion';
import { ArrowLeft, ArrowRight, Beaker, Bell, BrainCircuit, BriefcaseBusiness, Code2, FileText, FolderGit2, GraduationCap, Inbox, LayoutDashboard, Mail, Menu, MessagesSquare, Moon, Network, PanelLeftClose, PanelLeftOpen, Search, Settings, Sun, X } from 'lucide-react';
import AuthUserMenu from '../AuthUserMenu';
import BrandLogo from '../BrandLogo';
import NotificationBell from './NotificationBell';
import { useAuth } from '../../context/useAuth';
import { useCandidatePortal } from '../../context/useCandidatePortal';

const navGroups = [
  {
    label: 'Applications',
    items: [
      { key: 'dashboard', label: 'Dashboard', to: '/candidate', icon: LayoutDashboard },
      { key: 'apply', label: 'Apply for Jobs', to: '/candidate/apply', icon: BriefcaseBusiness },
      { key: 'applications', label: 'My Applications', to: '/candidate/applications', icon: BriefcaseBusiness },
      { key: 'messages', label: 'Messages', to: '/candidate/messages', icon: Mail },
      { key: 'offers', label: 'Offers', to: '/candidate/offers', icon: Inbox },
      { key: 'notifications', label: 'Notifications', to: '/candidate/notifications', icon: Bell },
    ],
  },
  {
    label: 'Understand Your Projects',
    items: [
      { key: 'projects', label: 'My Projects', to: '/candidate/projects', icon: FolderGit2 },
      { key: 'understanding', label: 'Project Understanding', to: '/candidate/projects/understanding', icon: Code2 },
      { key: 'learning', label: 'Guided Learning', to: '/candidate/projects/learning', icon: GraduationCap },
      { key: 'architecture', label: 'Architecture Diagrams', to: '/candidate/projects/architecture', icon: Network },
      { key: 'codebaseSearch', label: 'AI Codebase Search', to: '/candidate/projects/codebase-search', icon: Search },
      { key: 'resumeOptimizer', label: 'Resume Project Optimizer', to: '/candidate/projects/resume-optimizer', icon: FileText },
    ],
  },
  {
    label: 'Practice',
    items: [
      { key: 'interviewQuestions', label: 'Interview Questions', to: '/candidate/projects/interview-questions', icon: MessagesSquare },
      { key: 'projectInterview', label: 'Project Interview', to: '/candidate/interviews/project', icon: MessagesSquare },
      { key: 'mockInterview', label: 'General Mock Interview', to: '/candidate/interviews/mock', icon: MessagesSquare },
      { key: 'performance', label: 'Performance', to: '/candidate/interviews/performance', icon: LayoutDashboard },
      { key: 'playground', label: 'Resume Playground', to: '/candidate/playground', icon: Beaker },
    ],
  },
  {
    label: 'Chat With AI',
    items: [
      { key: 'mentor', label: 'AI Mentor', to: '/candidate/mentor', icon: BrainCircuit },
    ],
  },
  {
    label: 'Account',
    bottom: true,
    items: [
      { key: 'settings', label: 'Settings', to: '/candidate/settings', icon: Settings },
    ],
  },
];

const routeMatchers = [
  ['settings', /^\/candidate\/settings\/?$/],
  ['applications', /^\/candidate\/applications(?:\/[^/]+)?\/?$/],
  ['notifications', /^\/candidate\/notifications\/?$/],
  ['messages', /^\/candidate\/messages\/?$/],
  ['offers', /^\/candidate\/offers(?:\/[^/]+)?\/?$/],
  ['architecture', /^\/candidate\/projects\/architecture\/?$/],
  ['architecture', /^\/candidate\/projects\/[^/]+\/architecture\/?$/],
  ['codebaseSearch', /^\/candidate\/projects\/codebase-search\/?$/],
  ['codebaseSearch', /^\/candidate\/projects\/[^/]+\/codebase-search\/?$/],
  ['interviewQuestions', /^\/candidate\/projects\/interview-questions\/?$/],
  ['interviewQuestions', /^\/candidate\/projects\/[^/]+\/interview-questions\/?$/],
  ['resumeOptimizer', /^\/candidate\/projects\/resume-optimizer\/?$/],
  ['resumeOptimizer', /^\/candidate\/projects\/[^/]+\/resume-optimizer\/?$/],
  ['understanding', /^\/candidate\/projects\/understanding\/?$/],
  ['understanding', /^\/candidate\/projects\/[^/]+\/understanding\/?$/],
  ['learning', /^\/candidate\/projects\/learning\/?$/],
  ['learning', /^\/candidate\/projects\/[^/]+\/learn(?:\/[^/]+)?\/?$/],
  ['mentor', /^\/candidate\/mentor\/?$/],
  ['mentor', /^\/candidate\/projects\/mentor\/?$/],
  ['mentor', /^\/candidate\/projects\/[^/]+\/mentor\/?$/],
  ['projectInterview', /^\/candidate\/interviews\/project\/?$/],
  ['projectInterview', /^\/candidate\/projects\/[^/]+\/interview\/?$/],
  ['projectInterview', /^\/candidate\/projects\/[^/]+\/interviews(?:\/[^/]+)?\/?$/],
  ['mockInterview', /^\/candidate\/interviews\/mock(?:\/history|\/[^/]+)?\/?$/],
  ['performance', /^\/candidate\/interviews\/performance\/?$/],
  ['apply', /^\/candidate\/apply\/?$/],
  ['playground', /^\/candidate\/playground\/?$/],
  ['projects', /^\/candidate\/projects\/?$/],
  ['projects', /^\/candidate\/projects\/[^/]+\/?$/],
  ['dashboard', /^\/candidate\/?$/],
];

function getCandidateActiveNavKey(pathname) {
  return routeMatchers.find(([, pattern]) => pattern.test(pathname))?.[0] || '';
}

const statusStyles = {
  Available: 'bg-brand-500/10 text-brand-400 border-brand-500/20',
  'Coming Next': 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  'Coming Soon': 'bg-purple-500/10 text-purple-300 border-purple-500/20',
  Importing: 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  Analyzing: 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  Analyzed: 'bg-brand-500/10 text-brand-400 border-brand-500/20',
  'Analysis Failed': 'bg-red-500/10 text-red-300 border-red-500/20',
  'Ready for Analysis': 'bg-brand-500/10 text-brand-400 border-brand-500/20',
  Failed: 'bg-red-500/10 text-red-300 border-red-500/20',
  HIGH: 'bg-brand-500/10 text-brand-300 border-brand-500/20',
  MEDIUM: 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  LOW: 'bg-zinc-700/40 text-zinc-300 border-zinc-600',
  High: 'bg-brand-500/10 text-brand-300 border-brand-500/20',
  Medium: 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  Low: 'bg-zinc-700/40 text-zinc-300 border-zinc-600',
  'AI Assisted': 'bg-brand-500/10 text-brand-300 border-brand-500/20',
  Deterministic: 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  Completed: 'bg-brand-500/10 text-brand-300 border-brand-500/20',
  'In Progress': 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  Selected: 'bg-brand-500/10 text-brand-300 border-brand-500/20',
  Abandoned: 'bg-zinc-700/40 text-zinc-300 border-zinc-600',
  Beginner: 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  Intermediate: 'bg-brand-500/10 text-brand-300 border-brand-500/20',
  Advanced: 'bg-purple-500/10 text-purple-300 border-purple-500/20',
  Foundation: 'bg-blue-500/10 text-blue-300 border-blue-500/20',
  Developing: 'bg-purple-500/10 text-purple-300 border-purple-500/20',
  'Interview Ready': 'bg-brand-500/10 text-brand-300 border-brand-500/20',
  Strong: 'bg-brand-500/10 text-brand-300 border-brand-500/20',
  'Not Enough Data': 'bg-zinc-700/40 text-zinc-300 border-zinc-600',
};

function formatStatus(status) {
  if (!status || typeof status !== 'string') return status;
  return status.toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

export function StatusBadge({ status }) {
  const displayStatus = formatStatus(status);
  return (
    <span className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-medium ${statusStyles[status] || statusStyles[displayStatus] || statusStyles['Coming Soon']}`}>
      {displayStatus}
    </span>
  );
}

export function CandidateNavigation() {
  const { pendingLegacyMigration, migrationError, migrateLegacyCandidateSession, skipLegacyMigration } = useAuth();
  const { resolvedTheme, toggleHeaderTheme } = useCandidatePortal();
  const location = useLocation();
  const params = useParams();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const activeNavKey = getCandidateActiveNavKey(location.pathname);

  const title = useMemo(() => {
    const path = location.pathname;
    if (path === '/candidate') return 'Candidate Dashboard';
    if (path === '/candidate/applications') return 'My Applications';
    if (path.includes('/candidate/applications/')) return 'Application Details';
    if (path === '/candidate/notifications') return 'Notifications';
    if (path === '/candidate/messages') return 'Messages';
    if (path === '/candidate/offers') return 'Offers';
    if (path.includes('/candidate/offers/')) return 'Offer Details';
    if (path === '/candidate/projects/understanding') return 'Project Understanding';
    if (path === '/candidate/projects/architecture') return 'Architecture Diagrams';
    if (path === '/candidate/projects/codebase-search') return 'AI Codebase Search';
    if (path === '/candidate/projects/interview-questions') return 'Interview Questions';
    if (path === '/candidate/projects/resume-optimizer') return 'Resume Project Optimizer';
    if (path === '/candidate/projects/learning') return 'Guided Learning';
    if (path === '/candidate/mentor' || path === '/candidate/projects/mentor') return 'AI Mentor';
    if (path === '/candidate/interviews/project') return 'Project Interview';
    if (path === '/candidate/settings') return 'Settings';
    if (path.includes('/projects/') && params.projectId) {
      if (path.endsWith('/understanding')) return 'Project Understanding';
      if (path.endsWith('/architecture')) return 'Architecture Diagrams';
      if (path.endsWith('/codebase-search')) return 'AI Codebase Search';
      if (path.endsWith('/interview-questions')) return 'Interview Questions';
      if (path.endsWith('/resume-optimizer')) return 'Resume Project Optimizer';
      if (path.includes('/learn')) return 'Guided Learning';
      if (path.endsWith('/mentor')) return 'AI Mentor';
      if (path.includes('/interviews/')) return 'Project Interview';
      if (path.endsWith('/interview')) return 'Project Interview Setup';
      return 'Project Details';
    }
    if (path.includes('/projects')) return 'My Projects';
    if (path.includes('/interviews/mock')) return 'General Mock Interview';
    if (path.includes('/interviews/performance')) return 'Performance Dashboard';
    if (path.includes('/apply')) return 'Apply for Jobs';
    if (path.includes('/playground')) return 'Resume Playground';
    return 'Candidate Portal';
  }, [location.pathname, params.projectId]);

  const sidebarWidth = collapsed ? 'lg:pl-[5.5rem]' : 'lg:pl-72';

  const sidebar = (
    <aside className={`candidate-sidebar fixed inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-zinc-800 bg-zinc-950/95 backdrop-blur-xl transition-[width,transform] duration-200 lg:translate-x-0 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'} ${collapsed ? 'lg:w-[5.5rem]' : 'lg:w-72'}`}>
      <div className={`flex h-16 items-center border-b border-zinc-800 ${collapsed ? 'justify-center gap-2 px-2' : 'justify-between px-4'}`}>
        <Link to="/candidate" onClick={() => setMobileOpen(false)} className="flex min-w-0 items-center gap-3" aria-label="HireStack Candidate">
          <BrandLogo collapsed={collapsed} iconClassName={collapsed ? 'h-8 w-8' : 'h-9 w-9'} wordmarkClassName="text-sm" />
        </Link>
        <button type="button" onClick={() => setMobileOpen(false)} className="rounded-lg p-2 text-zinc-400 hover:bg-zinc-900 hover:text-white lg:hidden" aria-label="Close navigation">
          <X className="h-5 w-5" />
        </button>
        <button type="button" onClick={() => setCollapsed((value) => !value)} className={`${collapsed ? 'p-1.5' : 'p-2'} hidden rounded-lg text-zinc-400 hover:bg-zinc-900 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60 lg:inline-flex`} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-5 w-5" />}
        </button>
      </div>
      <nav className={`flex flex-1 flex-col overflow-y-auto py-4 ${collapsed ? 'px-2' : 'px-3'}`} aria-label="Candidate portal sidebar">
        {navGroups.map((group) => (
          <div key={group.label} className={`mb-5 ${group.bottom ? 'mt-auto' : ''}`}>
            {!collapsed && <p className="mb-2 px-3 text-xs font-semibold uppercase tracking-wide text-zinc-500">{group.label}</p>}
            <div className="space-y-1">
              {group.items.map(({ key, label, to, icon }) => {
                const isActive = activeNavKey === key;
                return (
                <NavLink
                  key={label}
                  to={to}
                  onClick={() => setMobileOpen(false)}
                  title={collapsed ? label : undefined}
                  aria-current={isActive ? 'page' : undefined}
                  className={
                    `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-brand-500/60 ${
                      isActive
                        ? 'bg-brand-500/15 text-brand-200 ring-1 ring-brand-500/20'
                        : 'text-zinc-400 hover:bg-zinc-900 hover:text-white'
                    } ${collapsed ? 'justify-center px-2' : ''}`
                  }
                >
                  {React.createElement(icon, { className: 'h-5 w-5 shrink-0' })}
                  {!collapsed && <span className="truncate">{label}</span>}
                </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>
    </aside>
  );

  return (
    <>
      <div className={`candidate-shell ${collapsed ? 'candidate-shell-collapsed' : 'candidate-shell-expanded'} ${sidebarWidth}`} />
      <header className={`fixed left-0 right-0 top-0 z-40 border-b border-zinc-800 bg-zinc-950/85 backdrop-blur-xl ${collapsed ? 'lg:left-[5.5rem]' : 'lg:left-72'}`}>
        <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button type="button" onClick={() => setMobileOpen(true)} className="rounded-lg p-2 text-zinc-400 hover:bg-zinc-900 hover:text-white lg:hidden" aria-label="Open navigation">
              <Menu className="h-5 w-5" />
            </button>
            <BrandLogo collapsed iconClassName="h-8 w-8 lg:hidden" />
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold text-white sm:text-lg">{title}</h1>
              <p className="hidden truncate text-xs text-zinc-500 sm:block">{params.projectId ? 'Project workspace' : 'Candidate workspace'}</p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <NotificationBell />
            <button
              type="button"
              onClick={toggleHeaderTheme}
              className="inline-flex h-10 w-10 items-center justify-center rounded-lg bg-zinc-800 text-zinc-200 transition-colors hover:bg-zinc-700 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60"
              aria-label={resolvedTheme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              title={resolvedTheme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            >
              {resolvedTheme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <AuthUserMenu />
          </div>
        </div>
      </header>
      {mobileOpen && <button type="button" className="fixed inset-0 z-40 bg-black/60 lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close navigation overlay" />}
      {sidebar}
      <div className={`${collapsed ? 'lg:ml-[5.5rem]' : 'lg:ml-72'} h-16`} aria-hidden="true" />
      {pendingLegacyMigration && (
        <div className={`${collapsed ? 'lg:ml-[5.5rem]' : 'lg:ml-72'} mb-4 rounded-lg border border-brand-500/20 bg-brand-500/10 p-4`}>
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div>
              <p className="text-sm font-medium text-white">Previous guest project data was found.</p>
              <p className="mt-1 text-xs text-zinc-400">{migrationError || 'You can migrate it into this signed-in account or skip it for this browser.'}</p>
            </div>
            <div className="flex gap-2">
              <button type="button" onClick={migrateLegacyCandidateSession} className="rounded-lg bg-brand-500 px-3 py-2 text-xs font-medium text-white hover:bg-brand-600">Migrate Data</button>
              <button type="button" onClick={skipLegacyMigration} className="rounded-lg bg-zinc-800 px-3 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-700">Skip for Now</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export function CandidatePageHeader({ title, subtitle, showHomeLink = false }) {
  return (
    <header className="mb-6">
      {showHomeLink && (
        <Link to="/" className="mb-5 inline-flex items-center text-sm text-zinc-400 transition-colors hover:text-white">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Home
        </Link>
      )}
      <Motion.div initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }}>
        {subtitle ? (
          <p className="max-w-3xl text-sm leading-6 text-zinc-400 sm:text-base">{subtitle}</p>
        ) : (
          <span className="sr-only">{title}</span>
        )}
      </Motion.div>
    </header>
  );
}

export function CandidateSection({ title, children }) {
  return (
    <section className="mb-10">
      <h2 className="mb-4 text-xl font-semibold text-white">{title}</h2>
      <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">{children}</div>
    </section>
  );
}

export function CandidateFeatureCard({ title, description, route, status, icon: FeatureIcon, accent = 'brand' }) {
  const accentClasses = {
    brand: 'bg-brand-500/10 text-brand-400 group-hover:bg-brand-500/20 group-hover:border-brand-500/30',
    blue: 'bg-blue-500/10 text-blue-400 group-hover:bg-blue-500/20 group-hover:border-blue-500/30',
    purple: 'bg-purple-500/10 text-purple-400 group-hover:bg-purple-500/20 group-hover:border-purple-500/30',
  };

  return (
    <Motion.div whileHover={{ y: -4 }} whileTap={{ scale: 0.99 }}>
      <Link
        to={route}
        className="glass-card group flex h-full min-h-56 flex-col p-6 text-left transition-all hover:border-zinc-600 focus:outline-none focus:ring-2 focus:ring-brand-500/60"
      >
        <div className="mb-5 flex items-start justify-between gap-4">
          <div className={`flex h-12 w-12 flex-shrink-0 items-center justify-center rounded-xl border border-transparent transition-colors ${accentClasses[accent] || accentClasses.brand}`}>
            {React.createElement(FeatureIcon, { className: 'h-6 w-6' })}
          </div>
          <StatusBadge status={status} />
        </div>
        <h3 className="text-lg font-semibold text-white">{title}</h3>
        <p className="mt-3 flex-1 text-sm leading-6 text-zinc-400">{description}</p>
        <div className="mt-6 inline-flex items-center text-sm font-medium text-zinc-300 transition-colors group-hover:text-white">
          Open
          <ArrowRight className="ml-2 h-4 w-4" />
        </div>
      </Link>
    </Motion.div>
  );
}
