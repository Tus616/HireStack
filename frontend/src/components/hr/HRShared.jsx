import React from 'react';
import { Loader2, RefreshCw } from 'lucide-react';

export function LoadingState({ label = 'Loading...' }) {
  return <div className="flex h-48 items-center justify-center gap-3 text-zinc-400"><Loader2 className="h-5 w-5 animate-spin" />{label}</div>;
}

export function EmptyState({ title, description, action }) {
  return <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-8 text-center"><h3 className="font-semibold text-zinc-100">{title}</h3><p className="mt-2 text-sm text-zinc-500">{description}</p>{action && <div className="mt-4">{action}</div>}</div>;
}

export function ErrorState({ message, onRetry }) {
  return <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200"><div>{message}</div>{onRetry && <button className="interactive-surface mt-3 inline-flex items-center gap-2 rounded-md border border-red-400/30 px-3 py-1.5" onClick={onRetry}><RefreshCw className="h-4 w-4" />Retry</button>}</div>;
}

export function StatCard({ label, value }) {
  return <div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-4"><p className="text-xs uppercase text-zinc-500">{label}</p><p className="mt-2 text-2xl font-semibold text-white">{value ?? 'No data'}</p></div>;
}

export function Pill({ children }) {
  return <span className="inline-flex rounded-full border border-zinc-700 px-2 py-1 text-xs text-zinc-300">{children}</span>;
}
