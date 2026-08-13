import axios from 'axios';
import { auth } from './firebase';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000',
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use(async (config) => {
  const token = auth?.currentUser ? await auth.currentUser.getIdToken() : null;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    if (error.response?.status === 401 && auth?.currentUser && originalRequest && !originalRequest._tokenRetry) {
      originalRequest._tokenRetry = true;
      const token = await auth.currentUser.getIdToken(true);
      originalRequest.headers.Authorization = `Bearer ${token}`;
      return api(originalRequest);
    }
    const authPage = ['/login', '/hr/login', '/hr/signup', '/verify-email'].includes(window.location.pathname);
    const detail = error.response?.data?.detail;
    const code = typeof detail === 'object' && detail !== null ? detail.code : undefined;
    if (error.response?.status === 403 && code === 'EMAIL_VERIFICATION_REQUIRED' && !authPage) {
      window.location.href = '/verify-email';
      return Promise.reject(error);
    }
    if (error.response && (error.response.status === 401 || error.response.status === 403) && !authPage) {
      window.location.href = window.location.pathname.startsWith('/hr') ? '/hr/login' : '/login';
    }
    if (error.response?.status === 503) {
      const serviceCode = typeof detail === 'object' && detail !== null ? detail.code : undefined;
      const message = typeof detail === 'string' ? detail : detail?.message;
      const databaseBacked = serviceCode === 'DATABASE_UNAVAILABLE'
        || /database|persistence/i.test(message || '');
      if (databaseBacked) {
        error.response.data.detail = {
          code: 'DATABASE_UNAVAILABLE',
          message: 'Database temporarily unavailable',
        };
      }
    }
    return Promise.reject(error);
  }
);

export default api;
