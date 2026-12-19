/** Data hooks for the Phase 1 records (tasks, notes, reminders, expenses). */
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "@/services/api";
import { qk } from "@/services/query-client";
import type { Expense, Note, Page, Reminder, Task } from "@/types/api";

function useInvalidate() {
  const qc = useQueryClient();
  return (...keys: QueryKey[]) => {
    for (const k of [...keys, qk.dashboard, ["search"], ["briefing"], ["task-overview"], ["calendar"]]) void qc.invalidateQueries({ queryKey: k });
  };
}

// ---- Tasks ----
export type TaskView = "open" | "today" | "overdue" | "completed" | "all";
export interface TaskInput {
  title: string;
  description?: string | null;
  priority?: Task["priority"];
  due_date?: string | null;
  due_time?: string | null;
}

export function useTasks(view: TaskView, limit = 50) {
  return useQuery({ queryKey: [...qk.tasks(view), limit], queryFn: () => api.get<Page<Task>>("/tasks", { view, limit }) });
}

export function useCreateTask() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (input: TaskInput) => api.post<Task>("/tasks", { ...input }),
    onSuccess: () => invalidate(qk.tasks()),
  });
}

export function useUpdateTask() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ id, ...patch }: Partial<TaskInput> & { id: string; completed?: boolean }) => api.patch<Task>(`/tasks/${id}`, patch),
    onSuccess: () => invalidate(qk.tasks()),
    onError: (e) => toast.error(e.message),
  });
}

export function useDeleteTask() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/tasks/${id}`),
    onSuccess: () => {
      invalidate(qk.tasks());
      toast.success("Task deleted");
    },
    onError: (e) => toast.error(e.message),
  });
}

// ---- Notes & ideas ----
export interface NoteInput {
  kind?: Note["kind"];
  title: string;
  content?: string;
  is_pinned?: boolean;
}

export function useNotes(kind?: Note["kind"]) {
  return useQuery({ queryKey: qk.notes(kind), queryFn: () => api.get<Page<Note>>("/notes", { kind, limit: 100 }) });
}

export function useCreateNote() {
  const invalidate = useInvalidate();
  return useMutation({ mutationFn: (input: NoteInput) => api.post<Note>("/notes", { ...input }), onSuccess: () => invalidate(qk.notes()) });
}

export function useUpdateNote() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ id, ...patch }: Partial<NoteInput> & { id: string }) => api.patch<Note>(`/notes/${id}`, patch),
    onSuccess: () => invalidate(qk.notes()),
    onError: (e) => toast.error(e.message),
  });
}

export function useDeleteNote() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/notes/${id}`),
    onSuccess: () => {
      invalidate(qk.notes());
      toast.success("Note deleted");
    },
    onError: (e) => toast.error(e.message),
  });
}

// ---- Reminders ----
export interface ReminderInput {
  title: string;
  notes?: string | null;
  remind_at: string;
}

export function useReminders(view: "upcoming" | "past" | "all" = "upcoming") {
  return useQuery({ queryKey: qk.reminders(view), queryFn: () => api.get<Page<Reminder>>("/reminders", { view, limit: 50 }) });
}

export function useCreateReminder() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (input: ReminderInput) => api.post<Reminder>("/reminders", { ...input }),
    onSuccess: () => invalidate(qk.reminders()),
  });
}

export function useUpdateReminder() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ id, ...patch }: Partial<ReminderInput> & { id: string; is_done?: boolean }) => api.patch<Reminder>(`/reminders/${id}`, patch),
    onSuccess: () => invalidate(qk.reminders()),
    onError: (e) => toast.error(e.message),
  });
}

export function useDeleteReminder() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/reminders/${id}`),
    onSuccess: () => {
      invalidate(qk.reminders());
      toast.success("Reminder deleted");
    },
    onError: (e) => toast.error(e.message),
  });
}

// ---- Expenses ----
export interface ExpenseInput {
  description: string;
  amount: string;
  currency?: string;
  category?: Expense["category"];
  spent_on?: string;
}

export function useExpenses() {
  return useQuery({ queryKey: qk.expenses, queryFn: () => api.get<Page<Expense>>("/expenses", { limit: 100 }) });
}

export function useCreateExpense() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (input: ExpenseInput) => api.post<Expense>("/expenses", { ...input }),
    onSuccess: () => invalidate(qk.expenses),
  });
}

export function useDeleteExpense() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/expenses/${id}`),
    onSuccess: () => {
      invalidate(qk.expenses);
      toast.success("Expense deleted");
    },
    onError: (e) => toast.error(e.message),
  });
}
