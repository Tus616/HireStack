import React from 'react';

export function SettingsSectionNav({ sections, active, onChange }) {
  return (
    <div className="flex flex-wrap gap-2">
      {sections.map((section) => (
        <button
          key={section}
          type="button"
          onClick={() => onChange(section)}
          className={`rounded-lg px-3 py-2 text-sm transition-colors ${active === section ? 'bg-brand-500 text-white' : 'border border-zinc-800 text-zinc-300 hover:bg-zinc-900'}`}
        >
          {section}
        </button>
      ))}
    </div>
  );
}

export function SettingsCard({ title, subtitle, children, actions }) {
  return (
    <section className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
      {(title || subtitle || actions) && (
        <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-xl font-semibold text-white">{title}</h2>}
            {subtitle && <p className="mt-2 text-sm text-zinc-400">{subtitle}</p>}
          </div>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}
