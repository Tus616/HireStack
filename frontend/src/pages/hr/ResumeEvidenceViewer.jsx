import React, { useEffect, useRef, useState } from 'react';
import { Pill } from '../../components/hr/HRShared';

const codingProfileDomains = [
  'github.com',
  'gitlab.com',
  'bitbucket.org',
  'leetcode.com',
  'codeforces.com',
  'codechef.com',
  'hackerrank.com',
  'hackerearth.com',
  'geeksforgeeks.org',
  'kaggle.com',
  'stackoverflow.com',
];

function toItems(value) {
  if (Array.isArray(value)) return value.map(String).map((item) => item.trim()).filter(Boolean);
  return value ? [String(value).trim()].filter(Boolean) : [];
}

function formatHeading(value) {
  return String(value || '').replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function isCodingProfileLink(value) {
  const normalized = String(value || '').trim();
  if (!normalized) return false;
  try {
    const url = new URL(normalized.startsWith('http') ? normalized : `https://${normalized}`);
    return codingProfileDomains.some((domain) => url.hostname.toLowerCase().includes(domain));
  } catch {
    return codingProfileDomains.some((domain) => normalized.toLowerCase().includes(domain));
  }
}

function linkHref(value) {
  const normalized = String(value || '').trim();
  return normalized.startsWith('http') ? normalized : `https://${normalized}`;
}

function EmptyDetail({ children }) {
  return <p className="rounded-lg border border-dashed border-zinc-700 px-3 py-2 text-sm text-zinc-500">{children}</p>;
}

function DetailGroup({ title, children }) {
  return (
    <section className="space-y-3">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{title}</h3>
      {children}
    </section>
  );
}

function ProjectList({ projects }) {
  if (projects.length === 0) return <EmptyDetail>No projects were detected in the parsed resume details.</EmptyDetail>;
  return (
    <div className="space-y-2">
      {projects.map((project, index) => (
        <article key={`${project}-${index}`} className="rounded-lg border border-zinc-800 bg-zinc-900/70 p-3">
          <p className="whitespace-pre-wrap text-sm leading-6 text-zinc-300">{project}</p>
        </article>
      ))}
    </div>
  );
}

function LinkList({ links }) {
  if (links.length === 0) return <EmptyDetail>No coding profile links were detected.</EmptyDetail>;
  return (
    <div className="space-y-2">
      {links.map((link) => (
        <a
          key={link}
          href={linkHref(link)}
          target="_blank"
          rel="noreferrer"
          className="interactive-surface block rounded-lg border border-zinc-800 bg-zinc-900/70 px-3 py-2 text-sm text-brand-300 hover:text-cyan-200"
        >
          {link}
        </a>
      ))}
    </div>
  );
}

function ResumeDetailsCard({ sections }) {
  const education = toItems(sections.education);
  const skills = toItems(sections.skills);
  const projects = toItems(sections.projects);
  const codingLinks = toItems(sections.links).filter(isCodingProfileLink);

  return (
    <section className="hr-hover-surface flex h-[min(68vh,42rem)] min-h-[28rem] flex-col rounded-lg border border-zinc-800 bg-zinc-950">
      <div className="border-b border-zinc-800 px-4 py-3">
        <h2 className="text-base font-semibold text-white">Resume Details</h2>
      </div>
      <div className="min-h-0 flex-1 space-y-6 overflow-y-auto px-4 py-4">
        <DetailGroup title="Education">
          {education.length ? (
            <div className="space-y-2">
              {education.map((item) => <p key={item} className="rounded-lg border border-zinc-800 bg-zinc-900/70 px-3 py-2 text-sm leading-6 text-zinc-300">{item}</p>)}
            </div>
          ) : <EmptyDetail>No education details were detected.</EmptyDetail>}
        </DetailGroup>

        <DetailGroup title="Skills">
          {skills.length ? (
            <div className="flex flex-wrap gap-2">
              {skills.slice(0, 60).map((skill) => <Pill key={skill}>{skill}</Pill>)}
            </div>
          ) : <EmptyDetail>No skills were detected.</EmptyDetail>}
        </DetailGroup>

        <DetailGroup title="Projects">
          <ProjectList projects={projects} />
        </DetailGroup>

        <DetailGroup title="Coding Profile Links">
          <LinkList links={codingLinks} />
        </DetailGroup>
      </div>
    </section>
  );
}

function EvidenceCard({ match }) {
  const dimensions = Array.isArray(match.dimensions) ? match.dimensions : [];
  return (
    <section className="hr-hover-surface flex h-[min(68vh,42rem)] min-h-[28rem] flex-col rounded-lg border border-zinc-800 bg-zinc-950">
      <div className="border-b border-zinc-800 px-4 py-3">
        <h2 className="text-base font-semibold text-white">Evidence and Match</h2>
        <p className="mt-1 text-sm text-zinc-400">Overall: {match.overall_score ?? 'Insufficient evidence'} - {match.overall_label || 'No label'}</p>
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4">
        {dimensions.length === 0 ? <EmptyDetail>No match evidence is available yet.</EmptyDetail> : dimensions.map((dimension) => (
          <article key={dimension.key} className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900/70 p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <span className="font-medium text-white">{formatHeading(dimension.key)}</span>
              <Pill>{dimension.label || 'No label'}</Pill>
            </div>
            <p className="mt-2 text-sm leading-6 text-zinc-400">{dimension.explanation || 'No explanation recorded.'}</p>
            {toItems(dimension.evidence).length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1">
                {toItems(dimension.evidence).slice(0, 4).map((evidence, index) => <Pill key={`${dimension.key}-${index}`}>{evidence.slice(0, 60)}</Pill>)}
              </div>
            )}
          </article>
        ))}
      </div>
      <p className="border-t border-zinc-800 px-4 py-3 text-xs text-amber-300">AI-assisted evaluation supports recruiter review and should not be used as the sole hiring decision.</p>
    </section>
  );
}

export default function ResumeEvidenceViewer({ profile }) {
  const containerRef = useRef(null);
  const [leftWidth, setLeftWidth] = useState(46);
  const [dragging, setDragging] = useState(false);
  const resume = profile?.application?.application_resume || {};
  const sections = resume.extracted_structured_sections || {};
  const match = profile?.match_explanation || {};

  useEffect(() => {
    if (!dragging) return undefined;
    const onPointerMove = (event) => {
      const bounds = containerRef.current?.getBoundingClientRect();
      if (!bounds?.width) return;
      const nextWidth = ((event.clientX - bounds.left) / bounds.width) * 100;
      setLeftWidth(Math.min(68, Math.max(32, nextWidth)));
    };
    const onPointerUp = () => setDragging(false);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    return () => {
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
    };
  }, [dragging]);

  const resizeByKeyboard = (event) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    event.preventDefault();
    setLeftWidth((current) => Math.min(68, Math.max(32, current + (event.key === 'ArrowRight' ? 4 : -4))));
  };

  return (
    <div
      ref={containerRef}
      className="flex flex-col gap-4 lg:grid lg:items-stretch"
      style={{ gridTemplateColumns: `minmax(20rem, ${leftWidth}%) 12px minmax(20rem, 1fr)` }}
    >
      <ResumeDetailsCard sections={sections} />
      <button
        type="button"
        aria-label="Resize resume details and evidence panels"
        aria-orientation="vertical"
        aria-valuemin={32}
        aria-valuemax={68}
        aria-valuenow={Math.round(leftWidth)}
        className="hidden cursor-col-resize items-center justify-center rounded-full border border-zinc-800 bg-zinc-900 transition-colors hover:border-brand-500/50 hover:bg-zinc-800 focus:outline-none focus:ring-2 focus:ring-brand-500/60 lg:flex"
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture?.(event.pointerId);
          setDragging(true);
        }}
        onKeyDown={resizeByKeyboard}
      >
        <span className="h-16 w-1 rounded-full bg-zinc-600" />
      </button>
      <EvidenceCard match={match} />
    </div>
  );
}
