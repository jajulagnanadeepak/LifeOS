/** Types mirroring the backend Pydantic schemas (see backend/app/schemas). */

export type UUID = string;
export type ISODate = string; // yyyy-MM-dd
export type ISODateTime = string;

export interface User {
  id: UUID;
  email: string;
  full_name: string;
  avatar_url: string | null;
  created_at: ISODateTime;
  last_login_at: ISODateTime | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: User;
}

export type ThemePreference = "light" | "dark" | "system";
export type DateFormat = "MMM d, yyyy" | "dd/MM/yyyy" | "MM/dd/yyyy" | "yyyy-MM-dd";
export type DashboardWidget = "tasks" | "reminders" | "calendar" | "notes" | "documents" | "learning" | "expenses" | "activity";

export interface Preferences {
  theme: ThemePreference;
  timezone: string;
  date_format: DateFormat;
  time_format: "12h" | "24h";
  week_starts_on: "monday" | "sunday";
  default_currency: string;
  hidden_dashboard_widgets: DashboardWidget[];
}

export interface Settings {
  notify_in_app: boolean;
  notify_email: boolean;
  notify_reminders: boolean;
  notify_weekly_summary: boolean;
  privacy_store_search_history: boolean;
  privacy_ai_use_personal_data: boolean;
  notify_tasks: boolean;
  notify_events: boolean;
  notify_deadlines: boolean;
  notify_subscriptions: boolean;
  notify_budget: boolean;
  notify_study: boolean;
  notify_career: boolean;
  notify_automations: boolean;
  briefing_daily_enabled: boolean;
  briefing_time: string;
  weekly_review_enabled: boolean;
  weekly_review_day: number;
}

export interface Session {
  id: UUID;
  created_at: ISODateTime;
  expires_at: ISODateTime;
  user_agent: string | null;
  ip_address: string | null;
  current: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type Priority = "low" | "medium" | "high";
export type TaskStatus = "not_started" | "in_progress" | "completed" | "archived";

export interface Recurrence {
  freq: "daily" | "weekly" | "monthly" | "yearly";
  interval: number;
  weekdays: number[];
  until: ISODate | null;
}

export interface Task {
  id: UUID;
  title: string;
  description: string | null;
  priority: Priority;
  status: TaskStatus;
  category: string | null;
  tags: string[];
  project_id: UUID | null;
  due_date: ISODate | null;
  due_time: string | null;
  remind_at: ISODateTime | null;
  recurrence: Recurrence | null;
  series_id: UUID | null;
  completed_at: ISODateTime | null;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface Project {
  id: UUID;
  name: string;
  description: string | null;
  color: string;
  status: "active" | "on_hold" | "completed" | "archived";
  deadline: ISODate | null;
  task_count: number;
  completed_count: number;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface TaskOverview {
  today: ISODate;
  due_today: number;
  completed_today: number;
  overdue: number;
  important: number;
  upcoming_week: { date: ISODate; count: number }[];
}

export interface FocusSession {
  id: UUID;
  task_id: UUID | null;
  kind: "focus" | "short_break" | "long_break";
  started_at: ISODateTime;
  ended_at: ISODateTime;
  planned_minutes: number;
  duration_seconds: number;
  completed: boolean;
  notes: string | null;
  created_at: ISODateTime;
}

export interface FocusStats {
  today_minutes: number;
  week_minutes: number;
  today_sessions: number;
  week_sessions: number;
  streak_days: number;
}

export interface Note {
  id: UUID;
  kind: "note" | "idea";
  title: string;
  content: string;
  is_pinned: boolean;
  is_favorite: boolean;
  is_archived: boolean;
  folder: string | null;
  tags: string[];
  status: string | null;
  priority: Priority | null;
  category: string | null;
  converted_task_id: UUID | null;
  converted_project_id: UUID | null;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface Bookmark {
  id: UUID;
  url: string;
  title: string;
  description: string | null;
  category: string | null;
  tags: string[];
  is_favorite: boolean;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface DocumentItem {
  id: UUID;
  title: string;
  original_filename: string;
  extension: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  folder: string | null;
  tags: string[];
  is_favorite: boolean;
  page_count: number | null;
  text_status: "pending" | "processing" | "ready" | "failed" | "unsupported";
  text_error: string | null;
  text_chars: number | null;
  indexed_at: ISODateTime | null;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface CalendarItem {
  id: string;
  type: "event" | "task";
  source_id: UUID;
  title: string;
  all_day: boolean;
  start: string;
  end: string;
  occurrence_date: ISODate;
  is_recurring: boolean;
  color: string | null;
  location: string | null;
  description: string | null;
  task_id: UUID | null;
  completed: boolean;
}

export interface CalendarEvent {
  id: UUID;
  title: string;
  description: string | null;
  location: string | null;
  color: string | null;
  all_day: boolean;
  start_at: ISODateTime | null;
  end_at: ISODateTime | null;
  start_date: ISODate | null;
  end_date: ISODate | null;
  timezone: string;
  recurrence: Recurrence | null;
  excluded_dates: string[];
  reminder_minutes: number | null;
  task_id: UUID | null;
}

export interface Reminder {
  id: UUID;
  title: string;
  notes: string | null;
  remind_at: ISODateTime;
  is_done: boolean;
  created_at: ISODateTime;
}

export const EXPENSE_CATEGORIES = [
  "general", "food", "transport", "housing", "utilities", "health",
  "shopping", "entertainment", "education", "travel", "other",
] as const;
export type ExpenseCategory = (typeof EXPENSE_CATEGORIES)[number];

export interface Expense {
  id: UUID;
  description: string;
  amount: string; // decimal string
  currency: string;
  category: ExpenseCategory;
  spent_on: ISODate;
  created_at: ISODateTime;
}

export interface AppNotification {
  id: UUID;
  kind: string;
  title: string;
  body: string | null;
  link: string | null;
  read_at: ISODateTime | null;
  created_at: ISODateTime;
}

export interface DashboardSummary {
  today: ISODate;
  timezone: string;
  tasks_due_today: Task[];
  tasks_due_today_count: number;
  tasks_overdue_count: number;
  tasks_completed_today_count: number;
  tasks_open_count: number;
  upcoming_reminders: Reminder[];
  recent_notes: Note[];
  recently_completed_tasks: Task[];
  expenses_this_month: {
    month: string;
    totals: { currency: string; total: string; count: number }[];
    by_category: { category: string; currency: string; total: string }[];
  };
}

export type SearchType =
  | "task" | "project" | "note" | "idea" | "document" | "event" | "bookmark" | "reminder"
  | "expense" | "skill" | "goal" | "practice" | "application" | "question";

export interface SearchHit {
  id: UUID;
  type: SearchType;
  title: string;
  snippet: string | null;
  url: string;
  updated_at: ISODateTime;
  semantic?: boolean;
}

export interface SearchResponse {
  query: string;
  total: number;
  groups: { type: SearchType; label: string; items: SearchHit[] }[];
  semantic_used?: boolean;
}

// ---- AI
export type AIMode = "general" | "personal" | "documents";
export interface AIStatus {
  provider: string;
  model: string;
  configured: boolean;
  personal_data_allowed: boolean;
  indexed_chunks: number;
  embedded_chunks: number;
  /** The provider can look up the user's data with read-only tools (personal mode). */
  tools?: boolean;
  /** Semantic (embedding) search is available; otherwise keyword search is used. */
  semantic_search?: boolean;
}
export interface Conversation {
  id: UUID;
  title: string;
  mode: AIMode;
  document_ids: string[];
  created_at: ISODateTime;
  updated_at: ISODateTime;
}
export interface AISource {
  ref: string;
  type: "note" | "document";
  id: UUID;
  title: string;
  location: string | null;
  url: string;
  excerpt: string;
}
export interface AIAction {
  id: string;
  type: "create_task" | "create_note" | "create_reminder" | "create_event" | "create_study_plan";
  payload: Record<string, unknown>;
  status: "proposed" | "executed" | "dismissed";
  result: { id: string; url: string; label: string } | null;
}
export interface AIMessage {
  id: UUID;
  conversation_id: UUID;
  role: "user" | "assistant";
  content: string;
  sources: AISource[];
  actions: AIAction[];
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  created_at: ISODateTime;
}
export interface QuickCaptureProposal {
  kind: "task" | "reminder" | "note" | "idea" | "expense" | "event" | "bookmark";
  fields: Record<string, string>;
  explanation: string | null;
}

// ---- Learning & career
export interface Skill {
  id: UUID;
  name: string;
  category: string | null;
  current_level: number;
  target_level: number;
  notes: string | null;
  resources: { title: string; url: string | null }[];
  created_at: ISODateTime;
  updated_at: ISODateTime;
}
export interface LearningGoal {
  id: UUID;
  title: string;
  description: string | null;
  skill_id: UUID | null;
  target_date: ISODate | null;
  status: "active" | "paused" | "completed";
  progress: number;
  completed_at: ISODateTime | null;
  created_at: ISODateTime;
}
export interface StudyPlan {
  id: UUID;
  title: string;
  description: string | null;
  goal_id: UUID | null;
  skill_id: UUID | null;
  start_date: ISODate | null;
  end_date: ISODate | null;
  status: "active" | "completed" | "archived";
  session_count: number;
  completed_sessions: number;
}
export interface StudySession {
  id: UUID;
  title: string;
  plan_id: UUID | null;
  skill_id: UUID | null;
  goal_id: UUID | null;
  scheduled_at: ISODateTime | null;
  duration_minutes: number;
  actual_minutes: number | null;
  completed_at: ISODateTime | null;
  notes: string | null;
  is_revision: boolean;
  revision_of_id: UUID | null;
  created_at: ISODateTime;
}
export interface PracticeRecord {
  id: UUID;
  title: string;
  topic: string | null;
  skill_id: UUID | null;
  difficulty: "easy" | "medium" | "hard";
  status: "todo" | "attempted" | "solved" | "review";
  time_spent_minutes: number | null;
  url: string | null;
  notes: string | null;
  mistakes: string | null;
  practiced_on: ISODate;
  created_at: ISODateTime;
}
export interface LearningOverview {
  skills: Skill[];
  active_goals: LearningGoal[];
  week_sessions: number;
  week_minutes: number;
  week_practice: number;
  streak_days: number;
  upcoming_sessions: StudySession[];
  revisions_due: StudySession[];
  recent_history: { type: "session" | "practice"; id: string; title: string; at: string | null; minutes: number | null; status?: string }[];
}
export const APPLICATION_STATUSES = ["wishlist", "applied", "screening", "interviewing", "offer", "accepted", "rejected", "withdrawn"] as const;
export type ApplicationStatus = (typeof APPLICATION_STATUSES)[number];
export interface JobApplication {
  id: UUID;
  company: string;
  role: string;
  location: string | null;
  job_url: string | null;
  source: string | null;
  status: ApplicationStatus;
  applied_on: ISODate | null;
  follow_up_on: ISODate | null;
  salary: string | null;
  resume_id: UUID | null;
  notes: string | null;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}
export interface Interview {
  id: UUID;
  application_id: UUID;
  scheduled_at: ISODateTime;
  round: string;
  location: string | null;
  notes: string | null;
  outcome: "pending" | "passed" | "failed" | "cancelled";
}
export interface Resume {
  id: UUID;
  title: string;
  version: string;
  target_role: string | null;
  notes: string | null;
  document_id: UUID | null;
  is_primary: boolean;
  updated_at: ISODateTime;
}
export interface InterviewQuestion {
  id: UUID;
  question: string;
  topic: string | null;
  answer: string | null;
  difficulty: "easy" | "medium" | "hard" | null;
  confidence: number;
  times_practiced: number;
  last_practiced_at: ISODateTime | null;
}

// ---- Finance
export interface Transaction {
  id: UUID;
  kind: "expense" | "income";
  description: string;
  amount: string;
  currency: string;
  category: string;
  payment_method: string | null;
  notes: string | null;
  spent_on: ISODate;
  subscription_id: UUID | null;
  created_at: ISODateTime;
}
export interface BudgetStatus {
  budget_id: UUID;
  category: string | null;
  month: string;
  recurring: boolean;
  currency: string;
  amount: string;
  spent: string;
  remaining: string;
  utilization: number;
  status: "ok" | "warning" | "over";
}
export interface Subscription {
  id: UUID;
  name: string;
  amount: string;
  currency: string;
  billing_cycle: "weekly" | "monthly" | "quarterly" | "yearly";
  next_payment_date: ISODate;
  category: string;
  payment_method: string | null;
  remind_days_before: number;
  is_active: boolean;
  url: string | null;
  notes: string | null;
}
export interface FinanceSummary {
  month: string;
  currency: string;
  income: string;
  expense: string;
  net: string;
  transactions: number;
  expense_change_pct: number | null;
  income_change_pct: number | null;
  previous_expense: string;
  top_categories: { category: string; total: string }[];
  other_currencies: string[];
  subscriptions_monthly: string;
}

// ---- Automations
export type TriggerType = "schedule" | "task_due" | "subscription_due" | "manual";
export type ActionType = "create_notification" | "create_task" | "create_reminder" | "generate_summary";
export interface Automation {
  id: UUID;
  name: string;
  description: string | null;
  trigger_type: TriggerType;
  trigger_config: Record<string, unknown>;
  action_type: ActionType;
  action_config: Record<string, unknown>;
  enabled: boolean;
  next_run_at: ISODateTime | null;
  last_run_at: ISODateTime | null;
  run_count: number;
  created_at: ISODateTime;
}
export interface AutomationRun {
  id: UUID;
  automation_id: UUID;
  run_key: string;
  status: "running" | "success" | "failed" | "skipped";
  message: string | null;
  created_at: ISODateTime;
  finished_at: ISODateTime | null;
}

// ---- Briefing
export interface Deadline {
  key: string;
  type: string;
  title: string;
  date: ISODate;
  url: string;
}
export interface DailyBriefing {
  date: ISODate;
  events: CalendarItem[];
  important_tasks: Task[];
  due_today: Task[];
  overdue_tasks: Task[];
  upcoming_deadlines: Deadline[];
  reminders: Reminder[];
  study_sessions: StudySession[];
  notifications: AppNotification[];
  dismissed: string[];
  counts: Record<string, number>;
}
export interface WeeklyReview {
  week_start: ISODate;
  week_end: ISODate;
  tasks_completed: number;
  tasks_completed_list: Task[];
  tasks_unfinished: Task[];
  tasks_created: number;
  focus_minutes: number;
  study_sessions: number;
  study_minutes: number;
  practice_count: number;
  skills: { name: string; current_level: number; target_level: number; progress: number }[];
  expenses: { currency: string; expense: string; income: string; top_categories: { category: string; total: string }[] };
  upcoming_priorities: Task[];
}

export interface Capabilities {
  ai: boolean;
  email: boolean;
  ocr: boolean;
  max_upload_mb: number;
  storage_quota_mb: number;
  version: string;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details?: { loc: (string | number)[]; msg: string }[] };
}
