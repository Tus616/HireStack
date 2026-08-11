import axios from 'axios';
import api from './api';

function errorMessage(error, fallback) {
  return error.response?.data?.detail || fallback;
}

export async function getInterviewPerformance(range = 'ALL_TIME', signal) {
  try {
    const response = await api.get('/api/v1/candidate/interviews/performance', {
      params: { range },
      signal,
    });
    return response.data;
  } catch (error) {
    if (axios.isCancel?.(error) || error.name === 'CanceledError') throw error;
    throw new Error(errorMessage(error, 'Interview performance could not be loaded.'));
  }
}
