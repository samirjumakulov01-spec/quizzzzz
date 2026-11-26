import { api } from "./api";
import type {
  Achievement,
  ActivityLog,
  AIItem,
  AIStatus,
  Attempt,
  AuthResponse,
  Bank,
  Category,
  Collection,
  ColumnMapping,
  ImportCommitResult,
  ImportReport,
  ImportRow,
  LiveQuestion,
  NotificationItem,
  Paginated,
  PlatformSetting,
  Preferences,
  Question,
  QuestionDraft,
  Quiz,
  QuizQuestionLink,
  Result,
  ReviewItem,
  RoomState,
  Round,
  Summary,
  User,
} from "../types";

type Params = Record<string, string | number | boolean | undefined | null>;
const clean = (p?: Params) =>
  p ? Object.fromEntries(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== "")) : undefined;

// ------------------------------------------------------------------ auth
export const authApi = {
  login: (email: string, password: string) => api.post<AuthResponse>("/auth/login/", { email, password }).then((r) => r.data),
  register: (data: { email: string; username: string; password: string; full_name?: string; role: "student" | "creator"; language?: string }) =>
    api.post<AuthResponse>("/auth/register/", data).then((r) => r.data),
  logout: (refresh: string) => api.post("/auth/logout/", { refresh }),
  me: () => api.get<User>("/auth/me/").then((r) => r.data),
  updateMe: (data: Partial<{ username: string; full_name: string; bio: string; organization: string }>) =>
    api.patch<User>("/auth/me/", data).then((r) => r.data),
  uploadAvatar: (file: File) => {
    const fd = new FormData();
    fd.append("avatar", file);
    return api.post<User>("/auth/me/avatar/", fd).then((r) => r.data);
  },
  updatePreferences: (data: Partial<Preferences>) => api.patch<Preferences>("/auth/me/preferences/", data).then((r) => r.data),
  changePassword: (old_password: string, new_password: string) =>
    api.post<{ access: string; refresh: string }>("/auth/me/password/", { old_password, new_password }).then((r) => r.data),
  requestReset: (email: string) => api.post("/auth/password-reset/", { email }),
  confirmReset: (uid: string, token: string, new_password: string) =>
    api.post("/auth/password-reset/confirm/", { uid, token, new_password }),
  deactivate: (password: string) => api.post("/auth/me/deactivate/", { password }),
};

// ------------------------------------------------------------------ quizzes
export const quizApi = {
  list: (params?: Params) => api.get<Paginated<Quiz>>("/quizzes/", { params: clean(params) }).then((r) => r.data),
  get: (id: number) => api.get<Quiz>(`/quizzes/${id}/`).then((r) => r.data),
  create: (data: Partial<Quiz>) => api.post<Quiz>("/quizzes/", data).then((r) => r.data),
  update: (id: number, data: Partial<Quiz>) => api.patch<Quiz>(`/quizzes/${id}/`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/quizzes/${id}/`),
  publish: (id: number) => api.post<Quiz>(`/quizzes/${id}/publish/`).then((r) => r.data),
  unpublish: (id: number) => api.post<Quiz>(`/quizzes/${id}/unpublish/`).then((r) => r.data),
  archive: (id: number) => api.post<Quiz>(`/quizzes/${id}/archive/`).then((r) => r.data),
  duplicate: (id: number) => api.post<Quiz>(`/quizzes/${id}/duplicate/`).then((r) => r.data),
  questions: (id: number) => api.get<QuizQuestionLink[]>(`/quizzes/${id}/questions/`).then((r) => r.data),
  addQuestions: (id: number, question_ids: number[], round?: number | null) =>
    api.post<{ added: number; total: number }>(`/quizzes/${id}/add-questions/`, { question_ids, round }).then((r) => r.data),
  updateLink: (id: number, linkId: number, data: { points_override?: number | null; time_limit_override?: number | null }) =>
    api.patch<QuizQuestionLink>(`/quizzes/${id}/questions/${linkId}/`, data).then((r) => r.data),
  removeLink: (id: number, linkId: number) => api.delete(`/quizzes/${id}/questions/${linkId}/`),
  reorder: (id: number, ids: number[]) => api.post(`/quizzes/${id}/reorder/`, { ids }),
  moveQuestion: (id: number, link_id: number, round: number | null, position?: number) =>
    api.post<QuizQuestionLink>(`/quizzes/${id}/move-question/`, { link_id, round, position }).then((r) => r.data),
  importJson: (id: number | null, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    const url = id ? `/quizzes/${id}/import-json/` : "/quizzes/import-json/";
    return api.post<ImportCommitResult & { quiz: Quiz }>(url, fd).then((r) => r.data);
  },
  assignments: (id: number) =>
    api.get<{ id: number; student_email: string; due_at: string | null }[]>(`/quizzes/${id}/assignments/`).then((r) => r.data),
  assign: (id: number, emails: string[], due_at?: string | null, note?: string) =>
    api.post<{ assigned: number; unknown_emails: string[] }>(`/quizzes/${id}/assignments/`, { emails, due_at, note }).then((r) => r.data),
  myAssignments: () =>
    api.get<Paginated<{ id: number; quiz: number; quiz_title: string; due_at: string | null; note: string }>>("/my-assignments/").then((r) => r.data),
};

export const categoryApi = {
  list: () => api.get<Category[]>("/categories/").then((r) => r.data),
  create: (data: Partial<Category>) => api.post<Category>("/categories/", data).then((r) => r.data),
  update: (id: number, data: Partial<Category>) => api.patch<Category>(`/categories/${id}/`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/categories/${id}/`),
};

export const roundApi = {
  list: (quiz: number) => api.get<Round[]>("/rounds/", { params: { quiz } }).then((r) => r.data),
  create: (data: { quiz: number; title: string; description?: string; time_limit?: number | null }) =>
    api.post<Round>("/rounds/", data).then((r) => r.data),
  update: (id: number, data: Partial<Round>) => api.patch<Round>(`/rounds/${id}/`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/rounds/${id}/`),
  reorder: (quiz: number, ids: number[]) => api.post("/rounds/reorder/", { quiz, ids }),
};

// ------------------------------------------------------------------ questions / bank
export const questionApi = {
  list: (params?: Params) => api.get<Paginated<Question>>("/questions/", { params: clean(params) }).then((r) => r.data),
  get: (id: number) => api.get<Question>(`/questions/${id}/`).then((r) => r.data),
  create: (data: QuestionDraft & { bank?: number | null }) => api.post<Question>("/questions/", data).then((r) => r.data),
  update: (id: number, data: Partial<QuestionDraft>) => api.patch<Question>(`/questions/${id}/`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/questions/${id}/`),
  duplicate: (id: number) => api.post<Question>(`/questions/${id}/duplicate/`).then((r) => r.data),
  bulkDelete: (ids: number[]) => api.post("/questions/bulk-delete/", { ids }),
  topics: () => api.get<{ topic: string; count: number }[]>("/questions/topics/").then((r) => r.data),
  uploadImage: (id: number, file: File) => {
    const fd = new FormData();
    fd.append("image", file);
    return api.post<Question>(`/questions/${id}/image/`, fd).then((r) => r.data);
  },
  preview: (data: Partial<QuestionDraft>) =>
    api.post<{ valid: boolean; errors: string[]; question: QuestionDraft }>("/questions/preview/", data).then((r) => r.data),
};

export const bankApi = {
  banks: () => api.get<Bank[]>("/question-bank/banks/").then((r) => r.data),
  createBank: (name: string, description = "") => api.post<Bank>("/question-bank/banks/", { name, description }).then((r) => r.data),
  removeBank: (id: number) => api.delete(`/question-bank/banks/${id}/`),
  collections: () => api.get<Collection[]>("/question-bank/collections/").then((r) => r.data),
  createCollection: (name: string) => api.post<Collection>("/question-bank/collections/", { name }).then((r) => r.data),
  removeCollection: (id: number) => api.delete(`/question-bank/collections/${id}/`),
  addToCollection: (id: number, question_ids: number[]) =>
    api.post(`/question-bank/collections/${id}/add-questions/`, { question_ids }),
  removeFromCollection: (id: number, question_ids: number[]) =>
    api.post(`/question-bank/collections/${id}/remove-questions/`, { question_ids }),
  preview: (file: File, opts: { delimiter?: string; hasHeader?: "auto" | "true" | "false"; mapping?: ColumnMapping | null } = {}) => {
    const fd = new FormData();
    fd.append("file", file);
    if (opts.delimiter) fd.append("delimiter", opts.delimiter);
    if (opts.hasHeader && opts.hasHeader !== "auto") fd.append("has_header", opts.hasHeader);
    if (opts.mapping) fd.append("mapping", JSON.stringify(opts.mapping));
    return api.post<ImportReport>("/question-bank/import/preview/", fd).then((r) => r.data);
  },
  commit: (rows: Pick<ImportRow, "row" | "data">[], opts: { bank?: number | null; quiz?: number | null; round?: number | null; skip_duplicates?: boolean; source?: string }) =>
    api.post<ImportCommitResult>("/question-bank/import/commit/", { rows, ...opts }).then((r) => r.data),
};

// ------------------------------------------------------------------ attempts / results
export const attemptApi = {
  start: (quiz: number, question_count?: number, round?: number | null) =>
    api.post<Attempt>("/attempts/", { quiz, question_count, round }).then((r) => r.data),
  list: (params?: Params) => api.get<Paginated<Attempt>>("/attempts/", { params: clean(params) }).then((r) => r.data),
  get: (id: number) => api.get<Attempt>(`/attempts/${id}/`).then((r) => r.data),
  current: (id: number) =>
    api.get<{ finished: boolean; question?: LiveQuestion; attempt: Attempt }>(`/attempts/${id}/current/`).then((r) => r.data),
  answer: (id: number, attempt_question: number, option_ids: number[], skip = false) =>
    api.post<{ accepted: boolean; is_late: boolean; attempt: Attempt }>(`/attempts/${id}/answer/`, { attempt_question, option_ids, skip }).then((r) => r.data),
  finish: (id: number) => api.post<Attempt>(`/attempts/${id}/finish/`).then((r) => r.data),
  review: (id: number) => api.get<{ attempt: Attempt; items: ReviewItem[] }>(`/attempts/${id}/review/`).then((r) => r.data),
};

export interface QuizStats {
  quiz_id: number;
  title: string;
  results: number;
  participants: number;
  average_percentage: number;
  best_percentage: number;
  average_time_seconds: number;
  passed: number;
  pass_rate: number;
  completion_rate: number;
  score_distribution: { range: string; count: number }[];
  questions: { question_id: number; text: string; served: number; correct: number; incorrect: number; unanswered: number; correct_rate: number; avg_time_seconds: number }[];
  participants_results: Result[];
}

export const resultApi = {
  list: (params?: Params) => api.get<Paginated<Result>>("/results/", { params: clean(params) }).then((r) => r.data),
  summary: () => api.get<Summary>("/results/summary/").then((r) => r.data),
  progress: () =>
    api.get<{
      series: { date: string; average_percentage: number; count: number }[];
      by_difficulty: { difficulty: string; total: number; correct: number }[];
      by_topic: { topic: string; total: number; correct: number }[];
    }>("/results/progress/").then((r) => r.data),
  quizStats: (quizId: number) => api.get<QuizStats>(`/results/quiz/${quizId}/stats/`).then((r) => r.data),
  leaderboard: (quizId: number) =>
    api.get<{ username: string; percentage: number; score: number; time_spent_seconds: number }[]>(`/results/quiz/${quizId}/leaderboard/`).then((r) => r.data),
  achievements: () => api.get<Achievement[]>("/results/achievements/").then((r) => r.data),
};

// ------------------------------------------------------------------ multiplayer
export const roomApi = {
  create: (quiz: number, question_count?: number, max_participants = 50, host_plays = false) =>
    api.post<RoomState>("/multiplayer/rooms/", { quiz, question_count, max_participants, host_plays }).then((r) => r.data),
  join: (code: string, nickname?: string) => api.post<RoomState>("/multiplayer/rooms/join/", { code, nickname }).then((r) => r.data),
  get: (code: string) => api.get<RoomState>(`/multiplayer/rooms/${code}/`).then((r) => r.data),
  mine: () => api.get<{ code: string; status: string; quiz: string; created_at: string; participants: number }[]>("/multiplayer/rooms/").then((r) => r.data),
};

// ------------------------------------------------------------------ AI
export interface AIGenerateResponse {
  provider: string;
  configured: boolean;
  message: string;
  notice: string;
  items: AIItem[];
}

export const aiApi = {
  status: () => api.get<AIStatus>("/ai/status/").then((r) => r.data),
  generate: (data: { topic?: string; text?: string; count: number; language: string; difficulty?: string | null; question_type?: string | null }) =>
    api.post<AIGenerateResponse>("/ai/generate/", data, { timeout: 180_000 }).then((r) => r.data),
  suggest: (question: Partial<QuestionDraft>, language: string) =>
    api.post<AIItem & { provider: string; notice: string; configured: boolean }>("/ai/suggest/", { question, language }, { timeout: 180_000 }).then((r) => r.data),
  review: (questions: Partial<QuestionDraft>[], language: string) =>
    api.post<{ provider: string; items: { index: number; review_notes: string[]; suggestion?: QuestionDraft }[] }>("/ai/review/", { questions, language }, { timeout: 180_000 }).then((r) => r.data),
};

// ------------------------------------------------------------------ notifications / dashboards / admin
export const notificationApi = {
  list: (params?: Params) => api.get<Paginated<NotificationItem>>("/notifications/", { params: clean(params) }).then((r) => r.data),
  unread: () => api.get<{ count: number }>("/notifications/unread-count/").then((r) => r.data.count),
  read: (id: number) => api.post(`/notifications/${id}/read/`),
  readAll: () => api.post("/notifications/read-all/"),
  remove: (id: number) => api.delete(`/notifications/${id}/`),
};

export const dashboardApi = {
  student: () => api.get<Record<string, unknown>>("/dashboard/student/").then((r) => r.data),
  creator: () => api.get<Record<string, unknown>>("/dashboard/creator/").then((r) => r.data),
  admin: () => api.get<Record<string, unknown>>("/dashboard/admin/").then((r) => r.data),
};

export const adminApi = {
  users: (params?: Params) => api.get<Paginated<User>>("/admin/users/", { params: clean(params) }).then((r) => r.data),
  updateUser: (id: number, data: { role?: string; is_active?: boolean }) => api.patch<User>(`/admin/users/${id}/`, data).then((r) => r.data),
  quizzes: (params?: Params) => api.get<Paginated<Quiz>>("/admin/quizzes/", { params: clean(params) }).then((r) => r.data),
  moderate: (id: number, moderation_status: string, note = "") =>
    api.post<Quiz>(`/admin/quizzes/${id}/moderate/`, { moderation_status, note }).then((r) => r.data),
  deleteQuiz: (id: number) => api.delete(`/admin/quizzes/${id}/`),
  logs: (params?: Params) => api.get<Paginated<ActivityLog>>("/admin/activity-logs/", { params: clean(params) }).then((r) => r.data),
  settings: () => api.get<PlatformSetting[]>("/admin/settings/").then((r) => r.data),
  updateSettings: (data: Record<string, unknown>) => api.patch<PlatformSetting[]>("/admin/settings/", data).then((r) => r.data),
  reports: () =>
    api.get<{ quizzes: { quiz_id: number; title: string; owner: string; results: number; average_percentage: number; passed: number }[]; total_results: number; average_percentage: number }>("/admin/reports/").then((r) => r.data),
};
