function tierFromScore(score) {
  if (score >= 85) return 'High';
  if (score >= 65) return 'Medium';
  return 'Low';
}

function parseMaybeJson(value) {
  if (!value) return value;
  if (typeof value !== 'string') return value;
  let text = value.trim();
  const fence = text.match(/```(?:json)?\s*([\s\S]*?)\s*```/i);
  if (fence) text = fence[1].trim();
  return JSON.parse(text);
}

function unwrapPayload(payload) {
  let current = parseMaybeJson(payload);
  while (current && typeof current === 'object') {
    const nested = current.data?.output ?? current.data?.result ?? current.output ?? current.result;
    if (!nested) return current;
    current = parseMaybeJson(nested);
  }
  return current;
}

export function normalizeResumeEvaluationResult(payload) {
  const data = unwrapPayload(payload);
  const rawScore = data?.score ?? data?.ranking?.final_score ?? data?.ranking?.score;
  const score = Number(rawScore);
  if (!Number.isFinite(score)) {
    throw new Error(data?.detail?.message || data?.detail || data?.reason || 'Resume analysis did not return a usable score.');
  }
  const normalizedScore = Math.max(0, Math.min(100, score));
  const feedback = data?.feedback ?? data?.ranking?.reason ?? data?.reason;
  if (!feedback || feedback === 'Workflow completed without generating score.') {
    throw new Error('Resume analysis did not return usable feedback.');
  }
  return {
    ...data,
    score: normalizedScore,
    matchTier: data?.matchTier ?? data?.match_tier ?? data?.ranking?.rank_tier ?? tierFromScore(normalizedScore),
    feedback,
    strengths: Array.isArray(data?.strengths) ? data.strengths : [],
    missingKeywords: Array.isArray(data?.missingKeywords) ? data.missingKeywords : [],
    recommendations: Array.isArray(data?.recommendations) ? data.recommendations : [],
  };
}
