import api from './api';

function errorMessage(error, fallback) {
  return error.response?.data?.detail || fallback;
}

export async function createGeneralInterview(payload) {
  try {
    const response = await api.post('/api/v1/candidate/general-interviews', payload);
    return response.data;
  } catch (error) {
    throw new Error(errorMessage(error, 'General interview could not be started.'));
  }
}

export async function createResumeInterview(formData) {
  try {
    const response = await api.post('/api/v1/candidate/general-interviews/resume', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  } catch (error) {
    throw new Error(errorMessage(error, 'Resume interview could not be started.'));
  }
}

export async function getGeneralInterviews() {
  try {
    const response = await api.get('/api/v1/candidate/general-interviews');
    return response.data;
  } catch (error) {
    throw new Error(errorMessage(error, 'Interview history could not be loaded.'));
  }
}

export async function getGeneralInterview(sessionId) {
  try {
    const response = await api.get(`/api/v1/candidate/general-interviews/${sessionId}`);
    return response.data;
  } catch (error) {
    throw new Error(errorMessage(error, 'Interview session could not be loaded.'));
  }
}

export async function submitGeneralInterviewAnswer(sessionId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/general-interviews/${sessionId}/answer`, payload);
    return response.data;
  } catch (error) {
    throw new Error(errorMessage(error, 'Interview answer could not be submitted.'));
  }
}

export async function transcribeGeneralInterviewMedia(sessionId, formData) {
  try {
    const response = await api.post(`/api/v1/candidate/interviews/mock/${sessionId}/transcribe`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  } catch (error) {
    throw new Error(errorMessage(error, 'Recording could not be transcribed. Enter the transcript manually.'));
  }
}

export async function abandonGeneralInterview(sessionId) {
  try {
    const response = await api.post(`/api/v1/candidate/general-interviews/${sessionId}/abandon`);
    return response.data;
  } catch (error) {
    throw new Error(errorMessage(error, 'Interview could not be abandoned.'));
  }
}

export async function deleteGeneralInterview(sessionId) {
  try {
    const response = await api.delete(`/api/v1/candidate/general-interviews/${sessionId}`);
    return response.data;
  } catch (error) {
    throw new Error(errorMessage(error, 'Interview could not be deleted.'));
  }
}
