import React, { useId } from 'react';

function HireStackMark({ className = 'h-9 w-9', title = 'HireStack icon' }) {
  const id = useId().replaceAll(':', '');
  const gradientId = `hirestackMarkGradient-${id}`;
  const maskId = `hirestackMarkArrow-${id}`;
  return (
    <svg viewBox="0 0 64 64" role="img" aria-label={title} className={className}>
      <defs>
        <linearGradient id={gradientId} x1="8" y1="56" x2="56" y2="8" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--hirestack-icon-start, #0f766e)" />
          <stop offset="0.48" stopColor="var(--hirestack-icon-mid, #14b8a6)" />
          <stop offset="1" stopColor="var(--hirestack-icon-end, #22d3ee)" />
        </linearGradient>
        <mask id={maskId}>
          <rect width="64" height="64" fill="#fff" />
          <path d="M32 13 44 28.5h-6.6V49H26.6V28.5H20L32 13Z" fill="#000" />
        </mask>
      </defs>
      <g fill={`url(#${gradientId})`} mask={`url(#${maskId})`}>
        <rect x="8" y="7" width="18" height="14" rx="4" />
        <rect x="38" y="7" width="18" height="14" rx="4" />
        <rect x="8" y="25" width="18" height="14" rx="4" />
        <rect x="22" y="25" width="20" height="14" rx="4" />
        <rect x="38" y="25" width="18" height="14" rx="4" />
        <rect x="8" y="43" width="18" height="14" rx="4" />
        <rect x="38" y="43" width="18" height="14" rx="4" />
      </g>
    </svg>
  );
}

export function BrandIcon({ className = 'h-9 w-9' }) {
  return <HireStackMark className={className} />;
}

export default function BrandLogo({ collapsed = false, className = '', iconClassName = 'h-9 w-9', wordmarkClassName = 'text-sm' }) {
  return (
    <span className={`inline-flex min-w-0 items-center gap-3 ${className}`} aria-label="HireStack">
      <span className="flex shrink-0 items-center justify-center">
        <HireStackMark className={iconClassName} />
      </span>
      {!collapsed && (
        <span className={`truncate font-semibold tracking-normal ${wordmarkClassName}`}>
          <span className="hirestack-word-hire">Hire</span>
          <span className="hirestack-word-stack">Stack</span>
        </span>
      )}
    </span>
  );
}
