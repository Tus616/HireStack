import React, { useMemo, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { BarChart3, BrainCircuit, BriefcaseBusiness, Columns3, GitCompareArrows, LayoutDashboard, Mail, Menu, MessageSquare, Moon, PanelLeftClose, PanelLeftOpen, Settings, Sun, Tags, UserRoundSearch, X } from 'lucide-react';
import AuthUserMenu from '../AuthUserMenu';
import BrandLogo from '../BrandLogo';
import HRNotificationBell from './HRNotificationBell';
import { applyCandidateTheme, getResolvedCandidateTheme } from '../../lib/candidateTheme';

const navGroups = [
  {
    label: 'Recruitment',
    items: [
      { key: 'dashboard', label: 'Dashboard', to: '/hr', icon: LayoutDashboard },
      { key: 'jobs', label: 'Jobs', to: '/hr/jobs', icon: BriefcaseBusiness },
      { key: 'applicants', label: 'Applicants', to: '/hr/applicants', icon: UserRoundSearch },
      { key: 'pipeline', label: 'Hiring Board', to: '/hr/pipeline', icon: Columns3 },
    ],
  },
  {
    label: 'Workflows',
    items: [
      { key: 'interviews', label: 'Interviews', to: '/hr/interviews', icon: MessageSquare },
      { key: 'compare', label: 'Candidate Compare', to: '/hr/compare', icon: GitCompareArrows },
      { key: 'messages', label: 'Messages', to: '/hr/messages', icon: Mail },
      { key: 'offers', label: 'Offers', to: '/hr/offers', icon: Tags },
    ],
  },
  {
    label: 'Insights',
    items: [
      { key: 'analytics', label: 'Analytics', to: '/hr/analytics', icon: BarChart3 },
      { key: 'ai-mentor', label: 'AI Mentor', to: '/hr/ai-mentor', icon: BrainCircuit },
    ],
  },
];

const bottomItems = [
  { key: 'settings', label: 'Settings', to: '/hr/settings', icon: Settings },
];

const routeMatchers = [
  ['settings', /^\/hr\/settings\/?$/],
  ['jobs', /^\/hr\/jobs(?:\/new|\/[^/]+(?:\/edit)?)?\/?$/],
  ['applicants', /^\/hr\/applicants\/?$/],
  ['pipeline', /^\/hr(?:\/jobs\/[^/]+)?\/pipeline\/?$/],
  ['interviews', /^\/hr\/interviews(?:\/.*)?\/?$/],
  ['compare', /^\/hr(?:\/jobs\/[^/]+)?\/compare\/?$/],
  ['messages', /^\/hr\/(?:messages|templates)\/?$/],
  ['analytics', /^\/hr\/analytics\/?$/],
  ['ai-mentor', /^\/hr\/ai-mentor\/?$/],
  ['offers', /^\/hr\/offers(?:\/.*)?\/?$/],
  ['jobs', /^\/hr\/jobs\/[^/]+\/candidates\/[^/]+\/?$/],
  ['dashboard', /^\/hr\/?$/],
];

function getActiveKey(pathname) {
  return routeMatchers.find(([, pattern]) => pattern.test(pathname))?.[0] || '';
}

function ThemeButton() {
  const [dark, setDark] = useState(() => getResolvedCandidateTheme() !== 'light');
  const toggle = () => {
    const next = !dark;
    setDark(next);
    applyCandidateTheme(next ? 'dark' : 'light');
  };
  return (
    <button
      type="button"
      onClick={toggle}
      className="interactive-surface inline-flex h-10 w-10 items-center justify-center rounded-lg border border-transparent bg-zinc-800 text-zinc-200 hover:bg-zinc-700 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60"
      aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
    >
      {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
    </button>
  );
}

export default function HRShell({ title, context, children }) {
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const activeKey = useMemo(() => getActiveKey(location.pathname), [location.pathname]);

  const renderNavItem = ({ key, label, to, icon }) => {
    const isActive = activeKey === key;
    return (
      <NavLink
        key={key}
        to={to}
        onClick={() => setMobileOpen(false)}
        title={collapsed ? label : undefined}
        aria-current={isActive ? 'page' : undefined}
        className={`interactive-surface group flex items-center gap-3 rounded-lg border border-transparent px-3 py-2.5 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-brand-500/60 ${
          isActive ? 'bg-brand-500/15 text-brand-200 ring-1 ring-brand-500/20' : 'text-zinc-400 hover:bg-zinc-900 hover:text-white'
        } ${collapsed ? 'justify-center px-2' : ''}`}
      >
        {React.createElement(icon, { className: 'h-5 w-5 shrink-0' })}
        {!collapsed && <span className="truncate">{label}</span>}
      </NavLink>
    );
  };

  const sidebar = (
    <aside className={`hr-sidebar fixed inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-zinc-800 bg-zinc-950/95 backdrop-blur-xl transition-[width,transform] duration-200 lg:translate-x-0 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'} ${collapsed ? 'lg:w-[5.5rem]' : 'lg:w-72'}`}>
      <div className={`flex h-16 items-center border-b border-zinc-800 ${collapsed ? 'justify-center gap-2 px-2' : 'justify-between px-4'}`}>
        <Link to="/hr" onClick={() => setMobileOpen(false)} className="flex min-w-0 items-center gap-3" aria-label="HireStack Recruiter">
          <BrandLogo collapsed={collapsed} iconClassName={collapsed ? 'h-8 w-8' : 'h-9 w-9'} wordmarkClassName="text-sm" />
        </Link>
        <button type="button" onClick={() => setMobileOpen(false)} className="interactive-surface rounded-lg border border-transparent p-2 text-zinc-400 hover:bg-zinc-900 hover:text-white lg:hidden" aria-label="Close navigation">
          <X className="h-5 w-5" />
        </button>
        <button type="button" onClick={() => setCollapsed((value) => !value)} className={`interactive-surface ${collapsed ? 'p-1.5' : 'p-2'} hidden rounded-lg border border-transparent text-zinc-400 hover:bg-zinc-900 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60 lg:inline-flex`} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-5 w-5" />}
        </button>
      </div>
      <nav className={`flex flex-1 flex-col overflow-y-auto py-4 ${collapsed ? 'px-2' : 'px-3'}`} aria-label="HR portal sidebar">
        {navGroups.map((group) => (
          <div key={group.label} className="mb-5">
            {!collapsed && <p className="mb-2 px-3 text-xs font-semibold uppercase tracking-wide text-zinc-500">{group.label}</p>}
            <div className="space-y-1">{group.items.map(renderNavItem)}</div>
          </div>
        ))}
        <div className="mt-auto space-y-1">
          {!collapsed && <p className="mb-2 px-3 text-xs font-semibold uppercase tracking-wide text-zinc-500">Account</p>}
          {bottomItems.map(renderNavItem)}
        </div>
      </nav>
    </aside>
  );

  return (
    <div className="hr-shell min-h-screen bg-zinc-950 text-zinc-100">
      {mobileOpen && <button type="button" className="fixed inset-0 z-40 bg-black/60 lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close navigation overlay" />}
      {sidebar}
      <header className={`fixed left-0 right-0 top-0 z-40 border-b border-zinc-800 bg-zinc-950/85 backdrop-blur-xl ${collapsed ? 'lg:left-[5.5rem]' : 'lg:left-72'}`}>
        <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button type="button" onClick={() => setMobileOpen(true)} className="interactive-surface rounded-lg border border-transparent p-2 text-zinc-400 hover:bg-zinc-900 hover:text-white lg:hidden" aria-label="Open navigation">
              <Menu className="h-5 w-5" />
            </button>
            <BrandLogo collapsed iconClassName="h-8 w-8 lg:hidden" />
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold text-white sm:text-lg">{title}</h1>
              {context && <p className="hidden truncate text-xs text-zinc-500 sm:block">{context}</p>}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <ThemeButton />
            <HRNotificationBell />
            <AuthUserMenu />
          </div>
        </div>
      </header>
      <main className={`${collapsed ? 'lg:ml-[5.5rem]' : 'lg:ml-72'} min-h-screen overflow-x-hidden px-4 pb-8 pt-20 sm:px-6`}>
        {children}
      </main>
    </div>
  );
}
