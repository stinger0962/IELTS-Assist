import axios from 'axios';
import { IS_BILLING_TEST, sameOriginApiBase } from '../deployment';
import { useAppStore } from '../store';

const API_URL = sameOriginApiBase(import.meta.env.VITE_API_URL);
// Axios otherwise looks for an origin-wide XSRF cookie on same-origin requests.
const SANDBOX_CONFIG = IS_BILLING_TEST ? { withXSRFToken: false } : {};

export const api = axios.create({
  baseURL: API_URL,
  ...SANDBOX_CONFIG,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Add auth token to requests
api.interceptors.request.use((config) => {
  const token = useAppStore.getState().token;
  if (token && !config.headers.has('Authorization')) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Only the session that actually sent a rejected credential can be cleared.
// A late response must not sign out a different, freshly signed-in learner.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const { token, logout } = useAppStore.getState();
    if (error.response?.status === 401 && token && !error.config?.signal?.aborted
        && error.config?.headers?.get?.('Authorization') === `Bearer ${token}`) {
      logout();
    }
    return Promise.reject(error);
  }
);

// Auth API
export const authAPI = {
  // Use bare axios with a pre-serialized string body so Axios skips type
  // detection entirely and our explicit Content-Type is guaranteed to survive.
  login: (email: string, password: string) =>
    axios.post(
      `${API_URL}/auth/login`,
      new URLSearchParams({ username: email, password }).toString(),
      { ...SANDBOX_CONFIG, headers: { 'Content-Type': 'application/x-www-form-urlencoded' } }
    ),
  register: (data: { email: string; username: string; password: string; full_name?: string }) =>
    api.post('/auth/register', data),
  forgotPassword: (email: string) =>
    api.post('/auth/forgot-password', { email }),
  resetPassword: (token: string, new_password: string) =>
    api.post('/auth/reset-password', { token, new_password }),
  // An explicit token is used during boot and after login, even if the store changes.
  me: (token?: string, signal?: AbortSignal) =>
    api.get('/auth/me', { signal, headers: token ? { Authorization: `Bearer ${token}` } : undefined }),
  updateSettings: (data: { target_band?: number; test_date?: string; preferred_language?: string }) =>
    api.put('/auth/settings', data),
};

// Progress API
export const progressAPI = {
  getStats: () => api.get('/progress/stats'),
  getProgress: () => api.get('/progress'),
  updateProgress: (data: {
    skill: string;
    band_score?: number;
    correct_answers?: number;
    total_questions?: number;
    study_time_minutes?: number;
  }) => api.post('/progress', data),
  getSpeakingInsights: () => api.get('/progress/speaking-insights'),
  getWritingInsights: () => api.get('/progress/writing-insights'),
  getAccuracyInsights: (skill: string) => api.get(`/progress/accuracy-insights?skill=${skill}`),
  getSessions: (limit = 10) => api.get(`/sessions?limit=${limit}`),
  createSession: (data: { skill?: string; duration_minutes: number; notes?: string }) =>
    api.post('/sessions', data),
};

// Practice API
export const practiceAPI = {
  getReading: () => api.get('/practice/reading'),
  getDailyReading: () => api.get('/generate/daily-reading'),
  generateMore: () => api.post('/generate/generate-more'),
  triggerReplenish: () => api.post('/generate/trigger-replenish'),
  submitAIReading: (
    practiceId: number,
    userAnswers: string,
    score: number,
    correctCount: number,
    totalQuestions: number,
  ) => api.post('/generate/submit-ai-reading', {
    practice_id: practiceId,
    user_answers: userAnswers,
    score,
    correct_count: correctCount,
    total_questions: totalQuestions,
  }),
  getPoolStatus: () => api.get('/generate/pool-status'),
  extractVocabulary: (passage: string, topic: string) =>
    api.post('/generate/extract-vocabulary', { passage, topic }),
  explainMistakes: (passage: string, wrong_answers: Array<{
    key: string; question_type: string; question: string;
    user_answer: string; correct_answer: string;
  }>) => api.post('/generate/explain-mistakes', { passage, wrong_answers }),
  getDailyListening: () => api.get('/generate/daily-listening'),
  generateMoreListening: () => api.post('/generate/generate-more-listening'),
  submitAIListening: (
    practiceId: number,
    userAnswers: string,
    score: number,
    correctCount: number,
    totalQuestions: number,
  ) => api.post('/generate/submit-ai-listening', {
    practice_id: practiceId,
    user_answers: userAnswers,
    score,
    correct_count: correctCount,
    total_questions: totalQuestions,
  }),
  getDailyGrammar: () => api.get('/generate/daily-grammar'),
  generateMoreGrammar: () => api.post('/generate/generate-more-grammar'),
  submitAIGrammar: (
    practiceId: number,
    userAnswers: string,
    score: number,
    correctCount: number,
    totalQuestions: number,
  ) => api.post('/generate/submit-ai-grammar', {
    practice_id: practiceId,
    user_answers: userAnswers,
    score,
    correct_count: correctCount,
    total_questions: totalQuestions,
  }),
  getDailySpeaking: () => api.get('/generate/daily-speaking'),
  generateMoreSpeaking: () => api.post('/generate/generate-more-speaking'),
  submitAISpeaking: (audio: Blob, practiceId: number) => {
    const formData = new FormData();
    formData.append('audio', audio, 'recording.webm');
    formData.append('practice_id', practiceId.toString());
    return api.post('/generate/submit-ai-speaking', formData, {
      timeout: 60000,  // 1 min — Whisper + GPT-4o (~15s), no Azure PA
      headers: { 'Content-Type': undefined },
    });
  },
  analyzePronunciation: (practiceId: number) => {
    const formData = new FormData();
    formData.append('practice_id', practiceId.toString());
    return api.post('/generate/analyze-pronunciation', formData, {
      timeout: 120000,  // 2 min — Azure PA processes audio in real-time
      headers: { 'Content-Type': undefined },
    });
  },
  submitAISpeakingFull: (audioPart1: Blob, audioPart2: Blob, audioPart3: Blob, practiceId: number) => {
    const formData = new FormData();
    formData.append('audio_part1', audioPart1, 'part1.webm');
    formData.append('audio_part2', audioPart2, 'part2.webm');
    formData.append('audio_part3', audioPart3, 'part3.webm');
    formData.append('practice_id', practiceId.toString());
    return api.post('/generate/submit-ai-speaking-full', formData, {
      timeout: 90000,  // 90s — 3x Whisper + GPT-4o
      headers: { 'Content-Type': undefined },
    });
  },
  submitReadingExam: (practiceId: number, sections: any[], timeTaken: number) =>
    api.post('/generate/submit-ai-reading-exam', {
      practice_id: practiceId,
      sections,
      time_taken_seconds: timeTaken,
    }),
  submitListeningExam: (practiceId: number, sections: any[], timeTaken: number) =>
    api.post('/generate/submit-ai-listening-exam', {
      practice_id: practiceId,
      sections,
      time_taken_seconds: timeTaken,
    }),
  getRecentExams: (skill: string = 'reading') =>
    api.get(`/generate/recent-exams?skill=${skill}`),
  getDailyWriting: () => api.get('/generate/daily-writing'),
  generateMoreWriting: () => api.post('/generate/generate-more-writing'),
  submitAIWriting: (practiceId: number, essay: string, timeSeconds: number, mode: string) =>
    api.post('/generate/submit-ai-writing', {
      practice_id: practiceId, essay, time_seconds: timeSeconds, submission_mode: mode,
    }),
  getListening: () => api.get('/practice/listening'),
  getWriting: () => api.get('/practice/writing'),
  getSpeaking: () => api.get('/practice/speaking'),
  submit: (data: {
    skill: string;
    exercise_id: string;
    score: number;
    total_questions: number;
    correct_answers: number;
    time_taken_seconds?: number;
  }) => api.post('/practice/submit', data),
  getHistory: (skill?: string, limit = 20) =>
    api.get(`/practice/history?skill=${skill || ''}&limit=${limit}`),
};

// Mistakes API
export const mistakesAPI = {
  getAll: (skill?: string, mistakeType?: string, limit = 50) =>
    api.get(`/mistakes?skill=${skill || ''}&mistake_type=${mistakeType || ''}&limit=${limit}`),
  create: (data: {
    skill: string;
    question: string;
    user_answer: string;
    correct_answer: string;
    mistake_type?: string;
    explanation?: string;
  }) => api.post('/mistakes', data),
  update: (id: number, data: { times_repeated?: number }) =>
    api.put(`/mistakes/${id}`, data),
  delete: (id: number) => api.delete(`/mistakes/${id}`),
  getStats: () => api.get('/mistakes/stats'),
};

// Topics API
export const topicsAPI = {
  getAll: (skill?: string, category?: string, limit = 50) =>
    api.get(`/topics?skill=${skill || ''}&category=${category || ''}&limit=${limit}`),
  getFlashcards: (skill?: string, limit = 10) =>
    api.get(`/topics/flashcards?skill=${skill || ''}&limit=${limit}`),
  getDueCount: () => api.get('/topics/due-count'),
  create: (data: { title: string; content: string; content_zh?: string; example?: string; skill?: string; category?: string; phonetic?: string; audio_url?: string }) =>
    api.post('/topics', data),
  addToDeck: (topicId: number) => api.post(`/topics/${topicId}/add-to-deck`),
  removeFromDeck: (topicId: number) => api.delete(`/topics/${topicId}/remove-from-deck`),
  delete: (topicId: number) => api.delete(`/topics/${topicId}`),
  /** General English→Chinese translation (grammar tips and similar UI copy).
   *  Vocabulary does NOT use this — lookupWord() returns Chinese inline. */
  translate: (text: string) => api.post('/generate/translate', { text }),
  review: (topicId: number, quality: number) =>
    api.post('/topics/review', { topic_id: topicId, quality }),
};

// Goals API
export const goalsAPI = {
  getAll: (completed?: boolean, limit = 20) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (completed !== undefined) params.set('completed', String(completed));
    return api.get(`/goals?${params}`);
  },
  create: (data: { title: string; description?: string; target_date?: string; target_minutes?: number; skill?: string; goal_type?: string }) =>
    api.post('/goals', data),
  getTodayProgress: () => api.get('/goals/today-progress'),
  update: (id: number, data: { completed?: boolean }) =>
    api.put(`/goals/${id}`, data),
  delete: (id: number) => api.delete(`/goals/${id}`),
};

export default api;
