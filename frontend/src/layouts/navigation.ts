import {
  Bell,
  Bot,
  CalendarDays,
  GraduationCap,
  Home,
  type LucideIcon,
  Newspaper,
  Settings,
  Sun,
  Vault,
  Wallet,
  Workflow,
  Wrench,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  /** Shown in the compact mobile bottom bar. */
  mobile?: boolean;
  /** Module arrives in a later phase; the page says so honestly. */
  planned?: boolean;
  /** One-line description used by search and the "More" sheet. */
  hint?: string;
}

export interface NavSection {
  label?: string;
  items: NavItem[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    items: [
      { to: "/", label: "Home", icon: Home, mobile: true, hint: "Today at a glance" },
      { to: "/my-day", label: "My Day", icon: Sun, mobile: true, hint: "Tasks, projects and focus" },
      { to: "/calendar", label: "Calendar", icon: CalendarDays, mobile: true, hint: "Events and deadlines" },
      { to: "/briefing", label: "Briefing", icon: Newspaper, hint: "Daily briefing and weekly review" },
    ],
  },
  {
    label: "Knowledge",
    items: [
      { to: "/assistant", label: "Assistant", icon: Bot, hint: "Ask AI about anything or your own data" },
      { to: "/vault", label: "My Vault", icon: Vault, hint: "Notes, ideas, bookmarks and documents" },
    ],
  },
  {
    label: "Growth",
    items: [
      { to: "/learning", label: "Learning & Career", icon: GraduationCap, hint: "Skills, study and job search" },
      { to: "/finance", label: "Finance", icon: Wallet, hint: "Spending, budgets and subscriptions" },
    ],
  },
  {
    label: "Utilities",
    items: [
      { to: "/tools", label: "Tools", icon: Wrench, hint: "Everyday text, file and developer tools" },
      { to: "/automations", label: "Automations", icon: Workflow, hint: "Routines that run for you" },
    ],
  },
];

export const PRIMARY_NAV: NavItem[] = NAV_SECTIONS.flatMap((s) => s.items);

export const SECONDARY_NAV: NavItem[] = [
  { to: "/notifications", label: "Notifications", icon: Bell, hint: "Reminders and alerts" },
  { to: "/settings", label: "Settings", icon: Settings, hint: "Profile, notifications, privacy and data" },
];
