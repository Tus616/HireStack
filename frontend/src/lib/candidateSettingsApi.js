import api from './api';

function message(error, fallback) {
  const detail = error.response?.data?.detail;
  if (detail && typeof detail === 'object') return detail.message || fallback;
  return detail || error.message || fallback;
}

export async function getCandidateSettings() {
  try {
    const response = await api.get('/api/v1/candidate/settings');
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Candidate settings could not be loaded.'));
  }
}

export async function updateCandidateProfile(payload) {
  try {
    const response = await api.put('/api/v1/candidate/settings/profile', payload);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Profile could not be saved.'));
  }
}

export async function completeCandidateOnboarding() {
  try {
    const response = await api.post('/api/v1/candidate/settings/onboarding/complete');
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Profile onboarding could not be completed.'));
  }
}

export async function updateCandidatePreferences(payload) {
  try {
    const response = await api.put('/api/v1/candidate/settings/preferences', payload);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Preferences could not be saved.'));
  }
}

export async function updateCandidateAppearance(payload) {
  try {
    const response = await api.put('/api/v1/candidate/settings/appearance', payload);
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Appearance could not be saved.'));
  }
}

export async function uploadCandidateProfilePicture(file) {
  const formData = new FormData();
  formData.append('file', file);
  try {
    const response = await api.post('/api/v1/candidate/settings/profile-picture', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Profile picture could not be uploaded.'));
  }
}

export async function removeCandidateProfilePicture() {
  try {
    const response = await api.delete('/api/v1/candidate/settings/profile-picture');
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Profile picture could not be removed.'));
  }
}

export async function getCandidateProfilePictureBlob() {
  try {
    const response = await api.get('/api/v1/candidate/settings/profile-picture/view', {
      responseType: 'blob',
    });
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Profile picture could not be loaded.'));
  }
}

export async function uploadCandidateResume(file) {
  const formData = new FormData();
  formData.append('file', file);
  try {
    const response = await api.post('/api/v1/candidate/settings/resume', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Resume could not be uploaded.'));
  }
}

export async function removeCandidateResume() {
  try {
    const response = await api.delete('/api/v1/candidate/settings/resume');
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Resume could not be removed.'));
  }
}

export async function viewCandidateResumeBlob() {
  try {
    const response = await api.get('/api/v1/candidate/settings/resume/view', {
      responseType: 'blob',
    });
    if (response.data?.type && response.data.type !== 'application/pdf') {
      throw new Error('Resume response was not a PDF.');
    }
    return response.data;
  } catch (error) {
    if (error.message === 'Resume response was not a PDF.') throw error;
    throw new Error(message(error, 'Resume could not be opened.'));
  }
}

export async function downloadCandidateResumeBlob() {
  try {
    const response = await api.get('/api/v1/candidate/settings/resume/download', {
      responseType: 'blob',
    });
    return response.data;
  } catch (error) {
    throw new Error(message(error, 'Resume could not be downloaded.'));
  }
}
