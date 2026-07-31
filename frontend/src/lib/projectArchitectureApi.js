import api from './api';

function message(error, fallback) {
  const detail = error.response?.data?.detail;
  if (detail && typeof detail === 'object') {
    const err = new Error(detail.message || fallback);
    err.code = detail.code;
    err.status = error.response?.status;
    return err;
  }
  const err = new Error(detail || error.message || fallback);
  err.status = error.response?.status;
  return err;
}

export async function getProjectArchitecture(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/architecture`);
    return response.data;
  } catch (error) {
    throw message(error, 'Architecture diagrams are not available yet.');
  }
}

export async function generateProjectArchitecture(projectId) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/architecture`);
    return response.data;
  } catch (error) {
    throw message(error, 'Architecture diagrams could not be generated.');
  }
}

export async function regenerateProjectArchitecture(projectId) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/architecture/regenerate`);
    return response.data;
  } catch (error) {
    throw message(error, 'Architecture diagrams could not be regenerated.');
  }
}
