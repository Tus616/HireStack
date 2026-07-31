import api from './api';

function message(error, fallback) {
  const detail = error.response?.data?.detail;
  if (detail && typeof detail === 'object') return detail.message || fallback;
  return detail || error.message || fallback;
}

export async function sendGeneralMentorMessage(payload) {
  try {
    const response = await api.post('/api/v1/candidate/mentor/general/chat', payload);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'AI Mentor could not answer right now.'));
  }
}

export async function getGeneralMentorConversations() {
  try {
    const response = await api.get('/api/v1/candidate/mentor/general/conversations');
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'AI Mentor history could not be loaded.'));
  }
}

export async function getGeneralMentorConversation(conversationId) {
  try {
    const response = await api.get(`/api/v1/candidate/mentor/general/conversations/${conversationId}`);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'AI Mentor conversation could not be loaded.'));
  }
}

export async function deleteGeneralMentorConversation(conversationId) {
  try {
    const response = await api.delete(`/api/v1/candidate/mentor/general/conversations/${conversationId}`);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'AI Mentor conversation could not be deleted.'));
  }
}

export async function sendHrMentorMessage(payload) {
  try {
    const response = await api.post('/api/v1/hr/mentor/general/chat', payload);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'HR AI Mentor could not answer right now.'));
  }
}

export async function getHrMentorConversations() {
  try {
    const response = await api.get('/api/v1/hr/mentor/general/conversations');
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'HR AI Mentor history could not be loaded.'));
  }
}

export async function getHrMentorConversation(conversationId) {
  try {
    const response = await api.get(`/api/v1/hr/mentor/general/conversations/${conversationId}`);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'HR AI Mentor conversation could not be loaded.'));
  }
}

export async function deleteHrMentorConversation(conversationId) {
  try {
    const response = await api.delete(`/api/v1/hr/mentor/general/conversations/${conversationId}`);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'HR AI Mentor conversation could not be deleted.'));
  }
}
