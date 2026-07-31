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

export async function generateInterviewQuestionSet(projectId, payload) {
  return dedupe(`generate:${projectId}:${JSON.stringify(payload)}`, async () => {
    try {
      const response = await api.post(`/api/v1/candidate/projects/${projectId}/interview-questions`, payload);
      return response.data;
    } catch (error) {
      throw toError(error, 'Interview questions could not be generated.');
    }
  });
}

export async function listInterviewQuestionSets(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/interview-questions`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Interview question sets could not be loaded.');
  }
}

export async function getInterviewQuestionSet(projectId, questionSetId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/interview-questions/${questionSetId}`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Interview question set could not be loaded.');
  }
}

export async function submitInterviewQuestionAnswer(projectId, questionSetId, payload) {
  return dedupe(`answer:${projectId}:${questionSetId}:${payload.question_id}`, async () => {
    try {
      const response = await api.post(`/api/v1/candidate/projects/${projectId}/interview-questions/${questionSetId}/answer`, payload);
      return response.data;
    } catch (error) {
      throw toError(error, 'Answer could not be submitted.');
    }
  });
}

export async function bookmarkInterviewQuestion(projectId, questionSetId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/interview-questions/${questionSetId}/bookmark`, payload);
    return response.data;
  } catch (error) {
    throw toError(error, 'Bookmark could not be saved.');
  }
}

export async function regenerateInterviewQuestionSet(projectId, questionSetId) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/interview-questions/${questionSetId}/regenerate`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Interview questions could not be regenerated.');
  }
}

export async function deleteInterviewQuestionSet(projectId, questionSetId) {
  try {
    const response = await api.delete(`/api/v1/candidate/projects/${projectId}/interview-questions/${questionSetId}`);
    return response.data;
  } catch (error) {
    throw toError(error, 'Interview question set could not be deleted.');
  }
}
