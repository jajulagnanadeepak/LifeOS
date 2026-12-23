import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";
import { Providers } from "@/App";
import { routes } from "@/routes";
import { useAuthStore } from "@/stores/auth";
import type { AIStatus, DashboardSummary, Preferences, Settings, User } from "@/types/api";

export const user: User = {
  id: "u1",
  email: "ada@example.com",
  full_name: "Ada Lovelace",
  avatar_url: null,
  created_at: "2026-01-01T00:00:00Z",
  last_login_at: null,
};

export const prefs: Preferences = {
  theme: "system",
  timezone: "UTC",
  date_format: "MMM d, yyyy",
  time_format: "24h",
  week_starts_on: "monday",
  default_currency: "USD",
  hidden_dashboard_widgets: [],
};

export const settings: Settings = {
  notify_in_app: true,
  notify_email: false,
  notify_reminders: true,
  notify_weekly_summary: false,
  privacy_store_search_history: true,
  privacy_ai_use_personal_data: false,
  notify_tasks: true,
  notify_events: true,
  notify_deadlines: true,
  notify_subscriptions: true,
  notify_budget: true,
  notify_study: true,
  notify_career: true,
  notify_automations: true,
  briefing_daily_enabled: false,
  briefing_time: "08:00",
  weekly_review_enabled: false,
  weekly_review_day: 6,
};

export const emptySummary: DashboardSummary = {
  today: "2026-12-18",
  timezone: "UTC",
  tasks_due_today: [],
  tasks_due_today_count: 0,
  tasks_overdue_count: 0,
  tasks_completed_today_count: 0,
  tasks_open_count: 0,
  upcoming_reminders: [],
  recent_notes: [],
  recently_completed_tasks: [],
  expenses_this_month: { month: "2026-12", totals: [], by_category: [] },
};

export const aiOff: AIStatus = { provider: "groq", model: "openai/gpt-oss-120b", configured: false, personal_data_allowed: false, indexed_chunks: 0, embedded_chunks: 0 };
export const aiOn: AIStatus = { ...aiOff, configured: true };

const page = { items: [], total: 0, limit: 20, offset: 0 };

/** Static responses for the read endpoints every page touches. */
const FIXTURES: Record<string, unknown> = {
  "/users/me/settings": settings,
  "/dashboard/summary": emptySummary,
  "/notifications/unread-count": { count: 0 },
  "/notifications/channels": { in_app: true, email_configured: false, email_enabled: false },
  "/system/capabilities": { ai: false, email: false, ocr: false, max_upload_mb: 25, storage_quota_mb: 2048, version: "2.0.0" },
  "/tasks/overview": { today: "2026-12-18", due_today: 0, completed_today: 0, overdue: 0, important: 0, upcoming_week: [] },
  "/tasks/categories": [],
  "/projects": [],
  "/events": [],
  "/events/upcoming": [],
  "/notes/folders": [],
  "/notes/tags": [],
  "/bookmarks/categories": [],
  "/documents/folders": [],
  "/documents/storage": { used_bytes: 0, quota_bytes: 2147483648, max_upload_bytes: 26214400, count: 0, ocr_available: false },
  "/ai/conversations": [],
  "/automations": [],
  "/learning/plans": [],
  "/learning/overview": { skills: [], active_goals: [], week_sessions: 0, week_minutes: 0, week_practice: 0, streak_days: 0, upcoming_sessions: [], revisions_due: [], recent_history: [] },
  "/career/overview": { by_status: {}, total: 0, follow_ups: [], upcoming_interviews: [], question_topics: [] },
  "/finance/categories": { expense: ["food", "travel", "shopping", "bills", "education", "entertainment", "healthcare", "other"], income: ["salary", "other"], custom: [] },
  "/finance/summary": { month: "2026-12", currency: "USD", income: "0", expense: "0", net: "0", transactions: 0, expense_change_pct: null, income_change_pct: null, previous_expense: "0", top_categories: [], other_currencies: [], subscriptions_monthly: "0.00" },
  "/finance/budgets/status": [],
  "/finance/reports/monthly": [],
  "/finance/reports/categories": [],
  "/focus/stats": { today_minutes: 0, week_minutes: 0, today_sessions: 0, week_sessions: 0, streak_days: 0 },
  "/briefing/daily": { date: "2026-12-18", events: [], important_tasks: [], due_today: [], overdue_tasks: [], upcoming_deadlines: [], reminders: [], study_sessions: [], notifications: [], dismissed: [], counts: { events: 0, due_today: 0, overdue: 0, important: 0, deadlines: 0, reminders: 0, study: 0 } },
  "/briefing/weekly": { week_start: "2026-12-14", week_end: "2026-12-20", tasks_completed: 0, tasks_completed_list: [], tasks_unfinished: [], tasks_created: 0, focus_minutes: 0, study_sessions: 0, study_minutes: 0, practice_count: 0, skills: [], expenses: { currency: "USD", expense: "0", income: "0", top_categories: [] }, upcoming_priorities: [] },
};

type Handler = (url: URL, init?: RequestInit) => { status?: number; body?: unknown } | undefined;

/** Stubs fetch with a tiny router of API responses. `signedIn` controls the refresh endpoint. */
export function mockApi({ signedIn, extra, ai = aiOff }: { signedIn: boolean; extra?: Handler; ai?: AIStatus }) {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input.toString());
    const path = url.pathname.replace("/api/v1", "");
    const method = init?.method ?? "GET";
    let body: unknown;
    if (typeof init?.body === "string") body = JSON.parse(init.body);
    calls.push({ method, path, body });
    const custom = extra?.(url, init);
    const json = (b: unknown, status = 200) => new Response(b === undefined ? null : JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
    if (custom) return json(custom.body, custom.status);
    if (path === "/auth/refresh") return signedIn ? json({ access_token: "t", token_type: "bearer", expires_in: 900, user }) : json({ error: { code: "unauthorized", message: "Missing refresh token" } }, 401);
    if (path === "/users/me/preferences") return json(method === "PATCH" ? { ...prefs, ...(body as object) } : prefs);
    if (path === "/ai/status") return json(ai);
    if (method === "GET" && path in FIXTURES) return json(FIXTURES[path]);
    if (method === "POST") return json({ id: "new-id", ...(body as object) }, 201);
    return json(page);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

export function renderApp(path = "/") {
  useAuthStore.setState({ status: "unknown", accessToken: null, user: null });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const utils = render(
    <Providers>
      <RouterProvider router={router} />
    </Providers>,
  );
  return { ...utils, router };
}
