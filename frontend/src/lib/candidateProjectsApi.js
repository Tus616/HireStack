import api from './api';

const inflight = new Map();
export const MAX_PROJECT_ZIP_SIZE_MB = 500;
export const MAX_PROJECT_ZIP_SIZE_BYTES = MAX_PROJECT_ZIP_SIZE_MB * 1024 * 1024;

const archiveErrorMessages = {
  ZIP_TOO_LARGE: 'Project ZIP is too large. Upload a compressed ZIP up to 500 MB.',
  EXTRACTED_SIZE_TOO_LARGE: 'The extracted project is too large. Remove generated assets or dependencies and try again.',
  TOO_MANY_FILES: 'This archive contains too many files. Remove generated folders and try again.',
  FILE_TOO_LARGE: 'One extracted file is too large for safe project analysis.',
  UNSAFE_ARCHIVE_PATH: 'The ZIP contains an unsafe path. Recreate the archive from the project folder and retry.',
  UNSUPPORTED_ARCHIVE: 'Upload a standard .zip project archive without nested archives.',
  INSUFFICIENT_DISK_SPACE: 'There is not enough local disk space to extract this project safely.',
  ARCHIVE_EXTRACTION_FAILED: 'The ZIP could not be extracted safely. Check the archive and retry.',
};

async function dedupe(key, request) {
  if (inflight.has(key)) return inflight.get(key);
  const promise = request().finally(() => inflight.delete(key));
  inflight.set(key, promise);
  return promise;
}

export class CandidateApiError extends Error {
  constructor(error, fallback) {
    const detail = error.response?.data?.detail;
    const message = typeof detail === 'object' && detail !== null
      ? detail.message
      : detail || fallback;
    super(message);
    this.name = 'CandidateApiError';
    this.status = error.response?.status;
    this.code = typeof detail === 'object' && detail !== null ? detail.code : undefined;
    if (this.code && archiveErrorMessages[this.code]) {
      this.message = archiveErrorMessages[this.code];
    }
  }
}

function errorMessage(error, fallback) {
  return new CandidateApiError(error, fallback);
}

export async function listCandidateProjects() {
  const response = await api.get('/api/v1/candidate/projects');
  return response.data;
}

export async function getCandidateProject(projectId) {
  const response = await api.get(`/api/v1/candidate/projects/${projectId}`);
  return response.data;
}

export async function importGitHubProject(payload) {
  try {
    const response = await api.post('/api/v1/candidate/projects/github', payload);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Repository import failed.');
  }
}

export async function uploadZipProject(formData) {
  try {
    const response = await api.post('/api/v1/candidate/projects/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project upload failed.');
  }
}

export async function deleteCandidateProject(projectId) {
  try {
    const response = await api.delete(`/api/v1/candidate/projects/${projectId}`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project deletion failed.');
  }
}

export async function startProjectAnalysis(projectId, force = false) {
  return dedupe(`POST:analysis:${projectId}:${force}`, async () => {
    try {
      const response = await api.post(
        `/api/v1/candidate/projects/${projectId}/analyze`,
        null,
        { params: { force } }
      );
      return response.data;
    } catch (error) {
      throw errorMessage(error, 'Project analysis could not be started.');
    }
  });
}

export async function getProjectAnalysis(projectId) {
  return dedupe(`GET:analysis:${projectId}`, async () => {
    try {
      const response = await api.get(`/api/v1/candidate/projects/${projectId}/analysis`);
      return response.data;
    } catch (error) {
      throw errorMessage(error, 'Project analysis is not available yet.');
    }
  });
}

export async function generateLearningPath(projectId, force = false) {
  return dedupe(`POST:learning:${projectId}:${force}`, async () => {
    try {
      const response = await api.post(
        `/api/v1/candidate/projects/${projectId}/learning`,
        null,
        { params: { force } }
      );
      return response.data;
    } catch (error) {
      throw errorMessage(error, 'Guided learning could not be started.');
    }
  });
}

export async function getLearningPath(projectId) {
  return dedupe(`GET:learning:${projectId}`, async () => {
    try {
      const response = await api.get(`/api/v1/candidate/projects/${projectId}/learning`);
      return response.data;
    } catch (error) {
      throw errorMessage(error, 'Guided learning is not available yet.');
    }
  });
}

export async function getLearningProgress(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/learning/progress`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Learning progress is not available yet.');
  }
}

export async function submitLessonKnowledgeCheck(projectId, lessonId, answers) {
  try {
    const response = await api.post(
      `/api/v1/candidate/projects/${projectId}/learning/lessons/${lessonId}/submit`,
      { answers }
    );
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Knowledge check could not be submitted.');
  }
}

export async function completeLesson(projectId, lessonId) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/learning/lessons/${lessonId}/complete`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Lesson could not be marked complete.');
  }
}

export async function sendProjectMentorMessage(projectId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/mentor/chat`, payload);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project mentor could not answer right now.');
  }
}

export async function getProjectMentorConversations(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/mentor/conversations`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Mentor conversations could not be loaded.');
  }
}

export async function getProjectMentorConversation(projectId, conversationId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/mentor/conversations/${conversationId}`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Mentor conversation could not be loaded.');
  }
}

export async function deleteProjectMentorConversation(projectId, conversationId) {
  try {
    const response = await api.delete(`/api/v1/candidate/projects/${projectId}/mentor/conversations/${conversationId}`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Mentor conversation could not be deleted.');
  }
}

export async function getProjectMentorSuggestions(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/mentor/suggestions`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Mentor suggestions could not be loaded.');
  }
}

export async function submitProjectMentorFeedback(projectId, conversationId, messageId, payload) {
  try {
    const response = await api.post(
      `/api/v1/candidate/projects/${projectId}/mentor/conversations/${conversationId}/messages/${messageId}/feedback`,
      payload
    );
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Mentor feedback could not be saved.');
  }
}

export async function createProjectInterview(projectId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/interviews`, payload);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project interview could not be started.');
  }
}

export async function getProjectInterviews(projectId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/interviews`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project interview history could not be loaded.');
  }
}

export async function getProjectInterview(projectId, sessionId) {
  try {
    const response = await api.get(`/api/v1/candidate/projects/${projectId}/interviews/${sessionId}`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project interview session could not be loaded.');
  }
}

export async function submitProjectInterviewAnswer(projectId, sessionId, payload) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/interviews/${sessionId}/answer`, payload);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project interview answer could not be submitted.');
  }
}

export async function abandonProjectInterview(projectId, sessionId) {
  try {
    const response = await api.post(`/api/v1/candidate/projects/${projectId}/interviews/${sessionId}/abandon`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project interview could not be abandoned.');
  }
}

export async function deleteProjectInterview(projectId, sessionId) {
  try {
    const response = await api.delete(`/api/v1/candidate/projects/${projectId}/interviews/${sessionId}`);
    return response.data;
  } catch (error) {
    throw errorMessage(error, 'Project interview could not be deleted.');
  }
}
