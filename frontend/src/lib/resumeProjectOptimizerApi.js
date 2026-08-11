import api from './api';

const inflight = new Map();

function toError(error, fallback) {
  const detail = error.response?.data?.detail;
  const message = detail && typeof detail === 'object' ? detail.message : detail;
  const err = new Error(message || error.message || fallback);
  err.code = detail && typeof detail === 'object' ? detail.code : undefined;
  err.status = error.response?.status;
  return err;
}

async function dedupe(key, request) {
  if (inflight.has(key)) return inflight.get(key);
  const promise = request().finally(() => inflight.delete(key));
  inflight.set(key, promise);
  return promise;
}

export async function generateResumeProjectVersion(projectId, payload) {
  return dedupe(`resume-generate:${projectId}:${JSON.stringify(payload)}`, async () => {
    try {
      const response = await api.post(`/api/v1/candidate/projects/${projectId}/resume-optimizer/generate`, payload);
      return response.data;
    } catch (error) {
      throw toError(error, 'Resume project content could not be generated.');
    }
  });
}

export async function listResumeProjectVersions(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/resume-optimizer`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Resume project versions could not be loaded.');
  }
}

export async function getResumeProjectVersion(projectId, versionId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/resume-optimizer/${versionId}`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Resume project version could not be loaded.');
  }
}

export async function updateResumeProjectVersion(projectId, versionId, payload) {
  try {
    const response = await api.put(`/api/v1/candidate/projects/${projectId}/resume-optimizer/${versionId}`, payload);
    return response.data;
  } catch (error) {
    throw toError(error, 'Resume project version could not be saved.');
  }
}

export async function deleteResumeProjectVersion(projectId, versionId) {
  try {
    const response = await api.delete(`/api/v1/candidate/projects/${projectId}/resume-optimizer/${versionId}`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Resume project version could not be deleted.');
  }
}

export async function addResumeProjectMetric(projectId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/resume-optimizer/metrics`, payload);
    return response.data;
  } catch (error) {
    throw toError(error, 'Metric could not be saved.');
  }
}

export async function deleteResumeProjectMetric(projectId, metricId) {
  try {
    const response = await api.delete(`/api/v1/candidate/projects/${projectId}/resume-optimizer/metrics/${metricId}`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Metric could not be deleted.');
  }
}

export async function exportResumeProjectVersion(projectId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/resume-optimizer/export`, payload);
    return response.data;
  } catch (error) {
    throw toError(error, 'Resume project section could not be exported.');
  }
}
