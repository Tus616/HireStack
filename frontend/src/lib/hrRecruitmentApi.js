import api from './api';
import { downloadAuthenticatedBlob, openAuthenticatedBlob } from './secureFiles';

const unwrap = (response) => response.data;
const params = (filters = {}) => Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined && value !== null && value !== ''));

export const hrApi = {
  jobs: (filters) => api.get('/api/v1/hr/jobs', { params: params(filters) }).then(unwrap),
  job: (jobId) => api.get(`/api/v1/hr/jobs/${jobId}`).then(unwrap),
  createJob: (payload) => api.post('/api/v1/hr/jobs', payload).then(unwrap),
  updateJob: (jobId, payload) => api.put(`/api/v1/hr/jobs/${jobId}`, payload).then(unwrap),
  publishJob: (jobId) => api.post(`/api/v1/hr/jobs/${jobId}/publish`).then(unwrap),
  pauseJob: (jobId) => api.post(`/api/v1/hr/jobs/${jobId}/pause`).then(unwrap),
  closeJob: (jobId) => api.post(`/api/v1/hr/jobs/${jobId}/close`).then(unwrap),
  duplicateJob: (jobId) => api.post(`/api/v1/hr/jobs/${jobId}/duplicate`).then(unwrap),
  deleteJob: (jobId) => api.delete(`/api/v1/hr/jobs/${jobId}`).then(unwrap),
  settings: () => api.get('/api/v1/hr/settings').then(unwrap),
  updateSettings: (payload) => api.put('/api/v1/hr/settings', payload).then(unwrap),
  uploadProfilePicture: (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post('/api/v1/hr/settings/profile-picture', formData, { headers: { 'Content-Type': 'multipart/form-data' } }).then(unwrap);
  },
  removeProfilePicture: () => api.delete('/api/v1/hr/settings/profile-picture').then(unwrap),
  profilePictureBlob: () => api.get('/api/v1/hr/settings/profile-picture/view', { responseType: 'blob' }).then((response) => response.data),
  applications: (jobId, filters) => api.get(`/api/v1/hr/jobs/${jobId}/applications`, { params: params(filters) }).then(unwrap),
  application: (jobId, applicationId) => api.get(`/api/v1/hr/jobs/${jobId}/applications/${applicationId}`).then(unwrap),
  pipeline: (jobId) => api.get(jobId ? `/api/v1/hr/jobs/${jobId}/pipeline` : '/api/v1/hr/pipeline').then(unwrap),
  stage: (jobId, applicationId, payload) => api.put(`/api/v1/hr/jobs/${jobId}/applications/${applicationId}/stage`, payload).then(unwrap),
  viewResume: (jobId, applicationId, filename) => openAuthenticatedBlob(`/api/v1/hr/jobs/${jobId}/applications/${applicationId}/resume/view`, filename),
  downloadResume: (jobId, applicationId, filename) => downloadAuthenticatedBlob(`/api/v1/hr/jobs/${jobId}/applications/${applicationId}/resume/download`, filename),
  retryResumeExtraction: (jobId, applicationId) => api.post(`/api/v1/hr/jobs/${jobId}/applications/${applicationId}/resume/retry-extraction`).then(unwrap),
  note: (jobId, applicationId, payload) => api.post(`/api/v1/hr/jobs/${jobId}/applications/${applicationId}/notes`, payload).then(unwrap),
  tags: (jobId, applicationId, payload) => api.put(`/api/v1/hr/jobs/${jobId}/applications/${applicationId}/tags`, payload).then(unwrap),
  star: (jobId, applicationId, payload) => api.post(`/api/v1/hr/jobs/${jobId}/applications/${applicationId}/star`, payload).then(unwrap),
  compare: (jobId, applicationIds, note = '') => api.post(`/api/v1/hr/jobs/${jobId}/candidate-comparison`, { application_ids: applicationIds, note }).then(unwrap),
  interviews: (filters) => api.get('/api/v1/hr/interviews', { params: params(filters) }).then(unwrap),
  createInterview: (payload) => api.post('/api/v1/hr/interviews', payload).then(unwrap),
  updateInterview: (interviewId, payload) => api.put(`/api/v1/hr/interviews/${interviewId}`, payload).then(unwrap),
  feedback: (interviewId, payload) => api.post(`/api/v1/hr/interviews/${interviewId}/feedback`, payload).then(unwrap),
  cancelInterview: (interviewId) => api.post(`/api/v1/hr/interviews/${interviewId}/cancel`).then(unwrap),
  deleteInterview: (interviewId) => api.delete(`/api/v1/hr/interviews/${interviewId}`).then(unwrap),
  messages: (filters) => api.get('/api/v1/hr/messages', { params: params(filters) }).then(unwrap),
  sendMessage: (payload) => api.post('/api/v1/hr/messages', payload).then(unwrap),
  archiveMessage: (messageId) => api.post(`/api/v1/hr/messages/${messageId}/archive`).then(unwrap),
  notifications: (filters) => api.get('/api/v1/hr/notifications', { params: params(filters) }).then(unwrap),
  unreadCount: () => api.get('/api/v1/hr/notifications/unread-count').then(unwrap),
  markNotificationRead: (notificationId) => api.put(`/api/v1/hr/notifications/${notificationId}/read`).then(unwrap),
  markAllNotificationsRead: () => api.post('/api/v1/hr/notifications/read-all').then(unwrap),
  templates: () => api.get('/api/v1/hr/templates').then(unwrap),
  saveTemplate: (payload, templateId) => (templateId ? api.put(`/api/v1/hr/templates/${templateId}`, payload) : api.post('/api/v1/hr/templates', payload)).then(unwrap),
  deleteTemplate: (templateId) => api.delete(`/api/v1/hr/templates/${templateId}`).then(unwrap),
  analytics: () => api.get('/api/v1/hr/analytics/overview').then(unwrap),
  offers: (filters) => api.get('/api/v1/hr/offers', { params: params(filters) }).then(unwrap),
  createOffer: (payload) => api.post('/api/v1/hr/offers', payload).then(unwrap),
  deleteOffer: (offerId) => api.delete(`/api/v1/hr/offers/${offerId}`).then(unwrap),
  approveOffer: (offerId) => api.post(`/api/v1/hr/offers/${offerId}/approve`).then(unwrap),
  sendOffer: (offerId) => api.post(`/api/v1/hr/offers/${offerId}/send`).then(unwrap),
  withdrawOffer: (offerId) => api.post(`/api/v1/hr/offers/${offerId}/withdraw`).then(unwrap),
};

export function errorMessage(error, fallback = 'Request failed.') {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (detail?.message) return detail.message;
  return error?.message || fallback;
}
