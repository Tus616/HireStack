import api from './api';

export function normalizeJobsPayload(payload) {
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.jobs)) return payload.jobs;
  if (Array.isArray(payload?.items)) return payload.items;
  if (Array.isArray(payload?.data)) return payload.data;
  return [];
}

function apiErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (detail?.message) return detail.message;
  return fallback;
}

export async function getCandidateOpenJobs(options = {}) {
  try {
    const response = await api.get('/api/v1/candidate/jobs', { signal: options.signal });
    return normalizeJobsPayload(response.data);
  } catch (error) {
    if (error.name === 'CanceledError' || error.code === 'ERR_CANCELED') {
      throw error;
    }
    const message = apiErrorMessage(error, 'Unable to load open roles right now.');
    const err = new Error(message);
    err.status = error.response?.status;
    throw err;
  }
}

export async function submitCandidateApplication({ jobId, file }) {
  const formData = new FormData();
  formData.append('job_id', jobId);
  formData.append('file', file);

  try {
    const response = await api.post('/api/v1/recruitment/evaluate', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  } catch (error) {
    const message = apiErrorMessage(error, 'Application failed. Please try again.');
    const err = new Error(message);
    err.status = error.response?.status;
    throw err;
  }
}
