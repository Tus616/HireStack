export function formatJobLabel(job) {
  return [job?.title, job?.public_job_id].filter(Boolean).join(' · ') || 'Untitled job';
}

export function formatCandidateLabel(application) {
  const candidate = application?.candidate || {};
  const score = application?.ranking?.final_score ?? 'No score';
  return `${candidate.name || candidate.email || 'Candidate'} · ${application?.stage || 'APPLIED'} · ${score}`;
}
