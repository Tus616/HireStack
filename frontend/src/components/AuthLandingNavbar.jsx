import React from 'react';
import { useNavigate } from 'react-router-dom';
import { BrandIcon } from './BrandLogo';

export default function AuthLandingNavbar() {
  const navigate = useNavigate();

  return (
    <header className="sticky top-0 z-50 border-b border-zinc-800/80 bg-zinc-950/86 backdrop-blur-xl">
      <div className="mx-auto flex min-h-16 w-full max-w-6xl flex-col gap-3 px-4 py-3 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
        <button type="button" onClick={() => navigate('/')} className="flex min-w-0 items-center gap-3 text-left">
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
        <button
          type="button"
          onClick={() => navigate('/')}
          className="interactive-surface w-fit shrink-0 rounded-lg border border-zinc-700 px-3 py-2 text-sm font-medium text-zinc-200 hover:border-brand-500/50 hover:bg-zinc-900 hover:text-white"
        >
          Back to Home
        </button>
      </div>
    </header>
  );
}
