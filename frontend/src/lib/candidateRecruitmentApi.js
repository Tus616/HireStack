import api from './api';
import { downloadAuthenticatedBlob, openAuthenticatedBlob } from './secureFiles';

const unwrap = (response) => response.data;

export const candidateRecruitmentApi = {
  applications: () => api.get('/api/v1/candidate/applications').then(unwrap),
  dashboard: () => api.get('/api/v1/candidate/recruitment/dashboard').then(unwrap),
  application: (applicationId) => api.get(`/api/v1/candidate/applications/${applicationId}`).then(unwrap),
  withdrawApplication: (applicationId) => api.post(`/api/v1/candidate/applications/${applicationId}/withdraw`).then(unwrap),
  notifications: (params = {}) => api.get('/api/v1/candidate/notifications', { params }).then(unwrap),
  unreadCount: () => api.get('/api/v1/candidate/notifications/unread-count').then(unwrap),
  markRead: (notificationId) => api.put(`/api/v1/candidate/notifications/${notificationId}/read`).then(unwrap),
  markUnread: (notificationId) => api.put(`/api/v1/candidate/notifications/${notificationId}/unread`).then(unwrap),
  markAllRead: () => api.post('/api/v1/candidate/notifications/read-all').then(unwrap),
  archiveNotification: (notificationId) => api.delete(`/api/v1/candidate/notifications/${notificationId}`).then(unwrap),
  messages: () => api.get('/api/v1/candidate/messages').then(unwrap),
  offers: () => api.get('/api/v1/candidate/offers').then(unwrap),
  offer: (offerId) => api.get(`/api/v1/candidate/offers/${offerId}`).then(unwrap),
  acceptOffer: (offerId) => api.post(`/api/v1/candidate/offers/${offerId}/accept`).then(unwrap),
  rejectOffer: (offerId, reason = '') => api.post(`/api/v1/candidate/offers/${offerId}/reject`, { reason }).then(unwrap),
  viewApplicationResume: (applicationId, filename) => openAuthenticatedBlob(`/api/v1/candidate/applications/${applicationId}/resume/view`, filename),
  downloadApplicationResume: (applicationId, filename) => downloadAuthenticatedBlob(`/api/v1/candidate/applications/${applicationId}/resume/download`, filename),
};

export function safeList(payload, key) {
  return Array.isArray(payload?.[key]) ? payload[key] : [];
}

export function formatStage(stage) {
  return (stage || 'APPLIED').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}
