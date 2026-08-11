import React from 'react';
import { Trash2 } from 'lucide-react';

export function SplitTopSection({ left, right, below, leftLabel = 'Primary panel', rightLabel = 'Secondary panel' }) {
  return (
    <div className="space-y-4">
      <div className="grid items-stretch gap-4 xl:grid-cols-[minmax(360px,0.95fr)_minmax(500px,1.05fr)]">
        <section aria-label={leftLabel} className="min-w-0">{left}</section>
        <section aria-label={rightLabel} className="min-w-0">{right}</section>
      </div>
      {below && <section className="min-w-0">{below}</section>}
    </div>
  );
}

export function DestructiveButton({ children, loading = false, className = '', ...props }) {
  return (
    <button
      type="button"
      disabled={loading || props.disabled}
      className={`interactive-surface inline-flex items-center gap-2 rounded-lg border border-red-500/30 px-3 py-1.5 text-xs font-medium text-red-200 hover:bg-red-500/10 disabled:cursor-not-allowed disabled:opacity-50 ${className}`}
      {...props}
    >
      <Trash2 className="h-3.5 w-3.5" />
      {loading ? 'Working...' : children}
    </button>
  );
}

export function WorkspaceCard({ title, subtitle, actions, children, className = '' }) {
  return (
    <div className={`hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4 ${className}`}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="font-semibold text-white">{title}</h2>}
            {subtitle && <p className="mt-1 text-sm text-zinc-500">{subtitle}</p>}
          </div>
          {actions}
        </div>
      )}
      {children}
    </div>
  );
}
