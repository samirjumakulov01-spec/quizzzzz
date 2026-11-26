export type Role = "student" | "creator" | "admin";
export type LanguageCode = "uz" | "en" | "ru" | "tr" | "ar" | "fr" | "de";
export type QuestionType = "single" | "multiple" | "true_false";
export type Difficulty = "easy" | "medium" | "hard";

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Preferences {
  language: LanguageCode;
  theme: string;
  email_notifications: boolean;
  sound_effects: boolean;
}

export interface User {
  id: number;
  email: string;
  username: string;
  role: Role;
  is_active: boolean;
  date_joined: string;
  last_login: string | null;
  profile: { full_name: string; bio: string; organization: string; avatar: string | null };
  preferences: Preferences;
}

export interface AuthResponse {
  access: string;
  refresh: string;
  user: User;
}

export interface Category {
  id: number;
  name: string;
  slug: string;
  description: string;
  icon: string;
  is_active: boolean;
  quiz_count?: number;
}

export type Visibility = "private" | "unlisted" | "public";
export type QuizStatus = "draft" | "published" | "archived";

export interface Quiz {
  id: number;
  owner: { id: number; username: string };
  title: string;
  description: string;
  category: number | null;
  category_name: string | null;
  cover_image: string | null;
  visibility: Visibility;
  status: QuizStatus;
  moderation_status: "approved" | "pending" | "rejected";
  moderation_note: string;
  language: string;
  default_question_time: number;
  questions_per_attempt: number;
  shuffle_questions: boolean;
  shuffle_options: boolean;
  show_answers_after: boolean;
  pass_percentage: number;
  published_at: string | null;
  tags: string[];
  question_count?: number;
  round_count?: number;
  attempt_count?: number;
  is_owner: boolean;
  created_at: string;
  updated_at: string;
}

export interface AnswerOption {
  id?: number;
  text: string;
  is_correct: boolean;
  order?: number;
}

export interface Question {
  id: number;
  bank: number | null;
  question_type: QuestionType;
  text: string;
  image: string | null;
  image_url: string;
  explanation: string;
  difficulty: Difficulty;
  points: number;
  time_limit: number | null;
  topic: string;
  category?: number | null;
  tags: string[];
  source: string;
  options: AnswerOption[];
  usage_count?: number;
  created_at: string;
}

/** Editable draft (no id yet, or being edited). */
export interface QuestionDraft {
  id?: number;
  question_type: QuestionType;
  text: string;
  explanation: string;
  difficulty: Difficulty;
  points: number;
  time_limit: number | null;
  topic: string;
  tags: string[];
  image_url: string;
  options: AnswerOption[];
}

export interface QuizQuestionLink {
  id: number;
  question_id: number;
  round: number | null;
  order: number;
  points_override: number | null;
  time_limit_override: number | null;
  text: string;
  question_type: QuestionType;
  difficulty: Difficulty;
  points: number;
  time_limit: number | null;
  explanation: string;
  topic: string;
  image: string | null;
  image_url: string;
  tags: string[];
  options: AnswerOption[];
  effective_points: number;
  effective_time_limit: number;
}

export interface Round {
  id: number;
  quiz: number;
  title: string;
  description: string;
  order: number;
  time_limit: number | null;
  question_count?: number;
}

export interface Bank {
  id: number;
  name: string;
  description: string;
  is_default: boolean;
  question_count: number;
}

export interface Collection {
  id: number;
  name: string;
  description: string;
  color: string;
  question_count: number;
}

export interface Attempt {
  id: number;
  quiz: number;
  quiz_title: string;
  mode: "solo" | "multiplayer";
  status: "in_progress" | "completed" | "expired" | "abandoned";
  question_count: number;
  current_index: number;
  started_at: string;
  expires_at: string;
  completed_at: string | null;
  score: number;
  max_score: number;
  answered_count: number;
  result_id: number | null;
}

export interface LiveQuestion {
  attempt_question: number;
  index: number;
  total: number;
  text: string;
  question_type: QuestionType;
  image: string | null;
  points: number;
  time_limit: number;
  remaining_seconds: number;
  deadline: string | null;
  options: { id: number; text: string }[];
}

export interface ReviewItem {
  id: number;
  order: number;
  text: string;
  question_type: QuestionType;
  explanation: string;
  points: number;
  options: { id: number; text: string; is_correct: boolean }[];
  selected: number[];
  is_correct: boolean;
  points_awarded: number;
  status: "correct" | "incorrect" | "unanswered";
}

export interface Result {
  id: number;
  attempt: number;
  quiz: number;
  quiz_title: string;
  user: number;
  username: string;
  email: string | null;
  mode: string;
  score: number;
  max_score: number;
  percentage: string;
  correct_count: number;
  incorrect_count: number;
  unanswered_count: number;
  total_questions: number;
  time_spent_seconds: number;
  passed: boolean;
  created_at: string;
}

export interface Summary {
  total_results: number;
  average_percentage: number;
  best_percentage: number;
  passed: number;
  correct_answers: number;
  incorrect_answers: number;
  unanswered: number;
  time_spent_seconds: number;
  completion_rate: number;
}

export interface ImportRow {
  row: number;
  data: QuestionDraft & { round?: string; correct_raw?: string };
  raw: Record<string, unknown>;
  errors: string[];
  warnings: string[];
  duplicate: boolean;
  status: "valid" | "invalid" | "duplicate";
}

export interface ColumnMapping {
  text: number | null;
  question_type: number | null;
  correct: number | null;
  explanation: number | null;
  difficulty: number | null;
  time_limit: number | null;
  points: number | null;
  topic: number | null;
  tags: number | null;
  image_url: number | null;
  round: number | null;
  options_cell: number | null;
  options: number[];
  wrong: number[];
}

export interface ImportReport {
  format: "csv" | "json";
  encoding: string;
  delimiter: string;
  has_header: boolean;
  headers: string[];
  unknown_headers: string[];
  mapping: ColumnMapping;
  zero_based_indexes: boolean;
  rows: ImportRow[];
  file_errors: string[];
  summary: { total: number; valid: number; invalid: number; duplicate: number };
}

export interface ImportCommitResult {
  created: { row: number; id: number }[];
  failed: { row: number; errors: string[]; data: ImportRow["data"] }[];
  skipped: { row: number; reason: string }[];
  summary: { created: number; failed: number; skipped: number };
}

export interface AIItem {
  question: QuestionDraft;
  errors: string[];
  review_notes: string[];
}

export interface AIStatus {
  configured: boolean;
  provider: string | null;
  model?: string;
  message: string;
}

export interface NotificationItem {
  id: number;
  kind: string;
  title: string;
  message: string;
  data: Record<string, unknown>;
  is_read: boolean;
  created_at: string;
}

export interface LeaderboardEntry {
  participant_id: number;
  user_id: number;
  nickname: string;
  score: number;
  correct: number;
  connected: boolean;
}

export interface RoomQuestion {
  index: number;
  total: number;
  text: string;
  question_type: QuestionType;
  image: string | null;
  points: number;
  time_limit: number;
  deadline: string | null;
  server_time: string;
  options: { id: number; text: string }[];
}

export interface RoomState {
  code: string;
  status: "lobby" | "question" | "reveal" | "finished" | "cancelled";
  quiz: { id: number; title: string };
  host: { id: number; username: string };
  question_count: number;
  current_index: number;
  max_participants: number;
  question_deadline: string | null;
  server_time: string;
  participants: LeaderboardEntry[];
  is_host?: boolean;
  me?: { participant_id: number; nickname: string } | null;
  question?: RoomQuestion | null;
  answered?: boolean;
}

export interface Achievement {
  code: string;
  name: string;
  description: string;
  icon: string;
  earned: boolean;
  earned_at: string | null;
}

export interface ActivityLog {
  id: number;
  actor: number | null;
  actor_email: string | null;
  action: string;
  target_type: string;
  target_id: string;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface PlatformSetting {
  key: string;
  value: { value: unknown };
  description: string;
  updated_at: string;
}
