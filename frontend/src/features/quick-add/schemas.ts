import { z } from "zod";

const title = z.string().trim().min(1, "Give it a title").max(300, "Keep it under 300 characters");

export const taskSchema = z.object({
  title,
  due_date: z.string().optional(),
  due_time: z.string().optional(),
  priority: z.enum(["low", "medium", "high"]),
  description: z.string().max(10_000).optional(),
});

export const noteSchema = z.object({ title, content: z.string().max(200_000).optional() });

export const reminderSchema = z.object({
  title,
  remind_at: z.string().min(1, "Pick a date and time"),
});

export const expenseSchema = z.object({
  kind: z.enum(["expense", "income"]),
  description: z.string().trim().min(1, "Describe it").max(300),
  amount: z
    .string()
    .trim()
    .regex(/^\d{1,10}(\.\d{1,2})?$/, "Enter an amount like 12.50")
    .refine((v) => Number(v) > 0, "Amount must be more than zero"),
  currency: z.string().regex(/^[A-Z]{3}$/, "Use a 3-letter currency code"),
  category: z
    .string()
    .trim()
    .toLowerCase()
    .regex(/^[a-z0-9][a-z0-9 _&-]{0,39}$/, "Use letters, numbers and spaces"),
  spent_on: z.string().min(1, "Pick a date"),
});

export const eventSchema = z.object({
  title,
  start: z.string().min(1, "Pick when it starts"),
  end: z.string().optional(),
  location: z.string().max(300).optional(),
  all_day: z.boolean(),
});

export const bookmarkSchema = z.object({
  url: z.string().trim().regex(/^https?:\/\/\S+$/i, "Enter a full address starting with https://"),
  title: z.string().max(300).optional(),
});

export type TaskValues = z.infer<typeof taskSchema>;
export type NoteValues = z.infer<typeof noteSchema>;
export type ReminderValues = z.infer<typeof reminderSchema>;
export type ExpenseValues = z.infer<typeof expenseSchema>;
export type EventValues = z.infer<typeof eventSchema>;
export type BookmarkValues = z.infer<typeof bookmarkSchema>;
