import api from './api';

function toError(error, fallback) {
  const detail = error.response?.data?.detail;
  const message = detail && typeof detail === 'object' ? detail.message : detail;
  const err = new Error(message || error.message || fallback);
  err.code = detail && typeof detail === 'object' ? detail.code : undefined;
  err.status = error.response?.status;
  return err;
}

export async function searchCodebase(projectId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/codebase-search`, payload);
    return response.data;
  } catch (error) {
    throw toError(error, 'Codebase search failed.');
  }
}

export async function getCodebaseSearchSuggestions(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/codebase-search/suggestions`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Search suggestions could not be loaded.');
  }
}

export async function getCodebaseSearchHistory(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/codebase-search/history`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Search history could not be loaded.');
  }
}

export async function getCodebaseSearchConversation(projectId, conversationId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/codebase-search/history/${conversationId}`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Search conversation could not be loaded.');
  }
}

export async function deleteCodebaseSearchConversation(projectId, conversationId) {
  try {
    const response = await api.delete(`/api/v1/candidate/projects/${projectId}/codebase-search/history/${conversationId}`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Search conversation could not be deleted.');
  }
}

export async function submitCodebaseSearchFeedback(projectId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/codebase-search/feedback`, payload);
    return response.data;
  } catch (error) {
    throw toError(error, 'Feedback could not be saved.');
  }
}
