const STORAGE_KEY = 'candidate_session_id';

function fallbackSessionId() {
  const template = '10000000-1000-4000-8000-100000000000';
  return template.replace(/[018]/g, (char) => {
    const random = Math.floor(Math.random() * 16);
    return (Number(char) ^ (random & (15 >> (Number(char) / 4)))).toString(16);
  });
}

export function getCandidateSessionId() {
  const existing = localStorage.getItem(STORAGE_KEY);
  if (existing) return existing;

  const sessionId = window.crypto?.randomUUID ? window.crypto.randomUUID() : fallbackSessionId();
  localStorage.setItem(STORAGE_KEY, sessionId);
  return sessionId;
}

export function peekCandidateSessionId() {
  return localStorage.getItem(STORAGE_KEY);
}

export function clearCandidateSessionId() {
  localStorage.removeItem(STORAGE_KEY);
}
