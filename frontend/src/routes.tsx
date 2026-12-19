import type { RouteObject } from "react-router";
import { Spinner } from "@/components/ui/spinner";
import { ProtectedRoute, PublicOnlyRoute } from "@/features/auth/route-guards";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { AppLayout } from "@/layouts/AppLayout";

/** Route table. Every module loads on demand to keep the first load small. */
const children: RouteObject[] = [
  {
    element: <PublicOnlyRoute />,
    children: [
      { path: "/login", lazy: async () => ({ Component: (await import("@/features/auth/LoginPage")).LoginPage }) },
      { path: "/register", lazy: async () => ({ Component: (await import("@/features/auth/RegisterPage")).RegisterPage }) },
    ],
  },
  { path: "/forgot-password", lazy: async () => ({ Component: (await import("@/features/auth/PasswordResetPages")).ForgotPasswordPage }) },
  { path: "/reset-password", lazy: async () => ({ Component: (await import("@/features/auth/PasswordResetPages")).ResetPasswordPage }) },
  {
    element: <ProtectedRoute />,
    children: [
      { path: "focus", lazy: async () => ({ Component: (await import("@/features/focus/FocusPage")).FocusPage }) },
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: "my-day", lazy: async () => ({ Component: (await import("@/features/tasks/TasksPage")).TasksPage }) },
          { path: "calendar", lazy: async () => ({ Component: (await import("@/features/calendar/CalendarPage")).CalendarPage }) },
          { path: "briefing", lazy: async () => ({ Component: (await import("@/features/briefing/BriefingPage")).BriefingPage }) },
          { path: "assistant", lazy: async () => ({ Component: (await import("@/features/assistant/AssistantPage")).AssistantPage }) },
          { path: "vault", lazy: async () => ({ Component: (await import("@/features/vault/VaultPage")).VaultPage }) },
          { path: "learning", lazy: async () => ({ Component: (await import("@/features/learning/LearningPage")).LearningPage }) },
          { path: "finance", lazy: async () => ({ Component: (await import("@/features/finance/FinancePage")).FinancePage }) },
          { path: "tools", lazy: async () => ({ Component: (await import("@/features/tools/ToolsPage")).ToolsPage }) },
          { path: "automations", lazy: async () => ({ Component: (await import("@/features/automations/AutomationsPage")).AutomationsPage }) },
          { path: "notifications", lazy: async () => ({ Component: (await import("@/features/notifications/NotificationsPage")).NotificationsPage }) },
          { path: "settings", lazy: async () => ({ Component: (await import("@/features/settings/SettingsPage")).SettingsPage }) },
          { path: "*", lazy: async () => ({ Component: (await import("@/pages/NotFoundPage")).NotFoundPage }) },
        ],
      },
    ],
  },
];

export const routes: RouteObject[] = [
  {
    hydrateFallbackElement: (
      <div className="grid min-h-dvh place-items-center">
        <Spinner className="size-6 text-muted-foreground" />
      </div>
    ),
    children,
  },
];
