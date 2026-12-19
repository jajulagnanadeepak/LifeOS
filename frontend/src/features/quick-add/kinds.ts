import { BellRing, Bookmark, CalendarPlus, CheckSquare, Lightbulb, type LucideIcon, NotebookPen, Wallet } from "lucide-react";
import type { QuickAddKind } from "@/stores/ui";

export const QUICK_ADD_KINDS: { kind: QuickAddKind; label: string; icon: LucideIcon }[] = [
  { kind: "task", label: "Task", icon: CheckSquare },
  { kind: "reminder", label: "Reminder", icon: BellRing },
  { kind: "event", label: "Event", icon: CalendarPlus },
  { kind: "note", label: "Note", icon: NotebookPen },
  { kind: "idea", label: "Idea", icon: Lightbulb },
  { kind: "expense", label: "Expense", icon: Wallet },
  { kind: "bookmark", label: "Link", icon: Bookmark },
];
