import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Controller, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input, Textarea } from "@/components/ui/input";
import { NativeSelect, Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useCreateNote, useCreateReminder, useCreateTask } from "@/features/records/api";
import { useInvalidate } from "@/lib/resource";
import { api, ApiError } from "@/services/api";
import type { Preferences } from "@/types/api";
import { nowLocalInput, todayInZone, zonedLocalToISO } from "@/utils/format";
import {
  bookmarkSchema,
  eventSchema,
  expenseSchema,
  noteSchema,
  reminderSchema,
  taskSchema,
  type BookmarkValues,
  type EventValues,
  type ExpenseValues,
  type NoteValues,
  type ReminderValues,
  type TaskValues,
} from "./schemas";

export type Prefill = Record<string, string>;

interface FormProps {
  prefs: Preferences;
  onDone: () => void;
  initial?: Prefill;
}

function Footer({ loading, label }: { loading: boolean; label: string }) {
  return (
    <div className="flex justify-end pt-1">
      <Button type="submit" loading={loading}>
        {label}
      </Button>
    </div>
  );
}

function reportError(e: unknown) {
  toast.error(e instanceof ApiError ? e.message : "Could not save. Please try again.");
}

/** Accepts "2027-01-05T09:00" or "2027-01-05 09:00"; returns the datetime-local format. */
function localInput(v: string | undefined): string | undefined {
  if (!v) return undefined;
  const m = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/.exec(v);
  return m ? `${m[1]}T${m[2]}` : undefined;
}

export function TaskForm({ prefs, onDone, initial }: FormProps) {
  const create = useCreateTask();
  const form = useForm<TaskValues>({
    resolver: zodResolver(taskSchema),
    defaultValues: {
      title: initial?.title ?? "",
      due_date: initial?.due_date ?? todayInZone(prefs.timezone),
      due_time: initial?.due_time ?? "",
      priority: (["low", "medium", "high"].includes(initial?.priority ?? "") ? initial?.priority : "medium") as TaskValues["priority"],
      description: initial?.details ?? "",
    },
  });
  const { errors } = form.formState;
  return (
    <form
      noValidate
      className="grid gap-4"
      onSubmit={form.handleSubmit(async (v) => {
        try {
          await create.mutateAsync({ title: v.title, priority: v.priority, due_date: v.due_date || null, due_time: v.due_time || null, description: v.description || null });
          toast.success("Task added");
          onDone();
        } catch (e) {
          reportError(e);
        }
      })}
    >
      <FormField label="Task" error={errors.title?.message}>
        <Input placeholder="What needs to get done?" autoFocus {...form.register("title")} />
      </FormField>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <FormField label="Due date" error={errors.due_date?.message}>
          <Input type="date" {...form.register("due_date")} />
        </FormField>
        <FormField label="Time">
          <Input type="time" {...form.register("due_time")} />
        </FormField>
        <FormField label="Priority" className="col-span-2 sm:col-span-1">
          <Controller
            control={form.control}
            name="priority"
            render={({ field }) => (
              <Select value={field.value} onValueChange={field.onChange}>
                <SelectTrigger aria-label="Priority">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="low">Low</SelectItem>
                  <SelectItem value="medium">Medium</SelectItem>
                  <SelectItem value="high">High</SelectItem>
                </SelectContent>
              </Select>
            )}
          />
        </FormField>
      </div>
      {initial?.details && (
        <FormField label="Notes">
          <Textarea rows={2} {...form.register("description")} />
        </FormField>
      )}
      <Footer loading={create.isPending} label="Add task" />
    </form>
  );
}

export function NoteForm({ onDone, kind, initial }: FormProps & { kind: "note" | "idea" }) {
  const create = useCreateNote();
  const form = useForm<NoteValues>({ resolver: zodResolver(noteSchema), defaultValues: { title: initial?.title ?? "", content: initial?.details ?? "" } });
  const { errors } = form.formState;
  return (
    <form
      noValidate
      className="grid gap-4"
      onSubmit={form.handleSubmit(async (v) => {
        try {
          await create.mutateAsync({ kind, title: v.title, content: v.content ?? "" });
          toast.success(kind === "idea" ? "Idea captured" : "Note saved");
          onDone();
        } catch (e) {
          reportError(e);
        }
      })}
    >
      <FormField label={kind === "idea" ? "Idea" : "Title"} error={errors.title?.message}>
        <Input placeholder={kind === "idea" ? "What's the idea?" : "Note title"} autoFocus {...form.register("title")} />
      </FormField>
      <FormField label={kind === "idea" ? "Details (optional)" : "Content"} error={errors.content?.message} hint={kind === "note" ? "Markdown supported" : undefined}>
        <Textarea rows={kind === "idea" ? 3 : 5} placeholder="Write freely…" {...form.register("content")} />
      </FormField>
      <Footer loading={create.isPending} label={kind === "idea" ? "Capture idea" : "Save note"} />
    </form>
  );
}

export function ReminderForm({ prefs, onDone, initial }: FormProps) {
  const create = useCreateReminder();
  const form = useForm<ReminderValues>({
    resolver: zodResolver(reminderSchema),
    defaultValues: { title: initial?.title ?? "", remind_at: localInput(initial?.datetime) ?? (initial?.due_date ? `${initial.due_date}T${initial.due_time ?? "09:00"}` : nowLocalInput(prefs.timezone, 60)) },
  });
  const { errors } = form.formState;
  return (
    <form
      noValidate
      className="grid gap-4"
      onSubmit={form.handleSubmit(async (v) => {
        try {
          await create.mutateAsync({ title: v.title, remind_at: zonedLocalToISO(v.remind_at, prefs.timezone) });
          toast.success("Reminder set");
          onDone();
        } catch (e) {
          reportError(e);
        }
      })}
    >
      <FormField label="Remind me to" error={errors.title?.message}>
        <Input placeholder="Call the dentist" autoFocus {...form.register("title")} />
      </FormField>
      <FormField label="When" error={errors.remind_at?.message} hint={`Time zone: ${prefs.timezone}`}>
        <Input type="datetime-local" {...form.register("remind_at")} />
      </FormField>
      <Footer loading={create.isPending} label="Set reminder" />
    </form>
  );
}

export function ExpenseForm({ prefs, onDone, initial }: FormProps) {
  const invalidate = useInvalidate();
  const cats = useQuery({ queryKey: ["finance", "categories"], queryFn: () => api.get<{ expense: string[]; income: string[] }>("/finance/categories"), staleTime: 60_000 });
  const form = useForm<ExpenseValues>({
    resolver: zodResolver(expenseSchema),
    defaultValues: {
      kind: "expense",
      description: initial?.title ?? "",
      amount: initial?.amount?.replace(/[^\d.]/g, "") ?? "",
      currency: (initial?.currency ?? prefs.default_currency).toUpperCase().slice(0, 3),
      category: (initial?.category ?? "food").toLowerCase(),
      spent_on: initial?.due_date ?? todayInZone(prefs.timezone),
    },
  });
  const { errors, isSubmitting } = form.formState;
  const kind = useWatch({ control: form.control, name: "kind" });
  return (
    <form
      noValidate
      className="grid gap-4"
      onSubmit={form.handleSubmit(async (v) => {
        try {
          await api.post("/finance/transactions", { ...v, category: v.category.toLowerCase() });
          invalidate(["transactions"], ["finance"], ["expenses"]);
          toast.success(v.kind === "income" ? "Income logged" : "Expense logged");
          onDone();
        } catch (e) {
          reportError(e);
        }
      })}
    >
      <label className="flex items-center gap-2 text-sm">
        <Controller control={form.control} name="kind" render={({ field }) => <Switch checked={field.value === "income"} onCheckedChange={(on) => field.onChange(on ? "income" : "expense")} aria-label="Income" />} />
        This is income
      </label>
      <FormField label="Description" error={errors.description?.message}>
        <Input placeholder={kind === "income" ? "Salary" : "Groceries"} autoFocus {...form.register("description")} />
      </FormField>
      <div className="grid grid-cols-[1fr_6rem] gap-3">
        <FormField label="Amount" error={errors.amount?.message}>
          <Input inputMode="decimal" placeholder="0.00" {...form.register("amount")} />
        </FormField>
        <FormField label="Currency" error={errors.currency?.message}>
          <Input maxLength={3} className="uppercase" {...form.register("currency", { setValueAs: (v: string) => v.toUpperCase() })} />
        </FormField>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <FormField label="Category" error={errors.category?.message}>
          <Input list="qa-categories" {...form.register("category")} />
        </FormField>
        <datalist id="qa-categories">{(kind === "income" ? cats.data?.income : cats.data?.expense)?.map((c) => <option key={c} value={c} />)}</datalist>
        <FormField label="Date" error={errors.spent_on?.message}>
          <Input type="date" {...form.register("spent_on")} />
        </FormField>
      </div>
      <Footer loading={isSubmitting} label={kind === "income" ? "Log income" : "Log expense"} />
    </form>
  );
}

export function EventForm({ prefs, onDone, initial }: FormProps) {
  const invalidate = useInvalidate();
  const start0 = localInput(initial?.datetime) ?? nowLocalInput(prefs.timezone, 60).slice(0, 14) + "00";
  const form = useForm<EventValues>({
    resolver: zodResolver(eventSchema),
    defaultValues: { title: initial?.title ?? "", start: start0, end: localInput(initial?.end_datetime) ?? "", location: "", all_day: false },
  });
  const { errors, isSubmitting } = form.formState;
  const allDay = useWatch({ control: form.control, name: "all_day" });
  return (
    <form
      noValidate
      className="grid gap-4"
      onSubmit={form.handleSubmit(async (v) => {
        try {
          const tz = prefs.timezone;
          const body = v.all_day
            ? { title: v.title, all_day: true, start_date: v.start.slice(0, 10), end_date: (v.end || v.start).slice(0, 10), location: v.location || null }
            : { title: v.title, all_day: false, start_at: zonedLocalToISO(v.start, tz), end_at: v.end ? zonedLocalToISO(v.end, tz) : new Date(new Date(zonedLocalToISO(v.start, tz)).getTime() + 3600_000).toISOString(), location: v.location || null };
          await api.post("/events", body);
          invalidate(["calendar"], ["events"]);
          toast.success("Event added");
          onDone();
        } catch (e) {
          reportError(e);
        }
      })}
    >
      <FormField label="Event" error={errors.title?.message}>
        <Input autoFocus placeholder="Dinner with Sam" {...form.register("title")} />
      </FormField>
      <label className="flex items-center gap-2 text-sm">
        <Controller control={form.control} name="all_day" render={({ field }) => <Switch checked={field.value} onCheckedChange={field.onChange} aria-label="All-day" />} /> All-day
      </label>
      <div className="grid grid-cols-2 gap-3">
        <FormField label="Starts" error={errors.start?.message}>
          <Input type={allDay ? "date" : "datetime-local"} {...form.register("start")} />
        </FormField>
        <FormField label="Ends" hint={allDay ? undefined : "Defaults to 1 hour"}>
          <Input type={allDay ? "date" : "datetime-local"} {...form.register("end")} />
        </FormField>
      </div>
      <FormField label="Location">
        <Input {...form.register("location")} />
      </FormField>
      <Footer loading={isSubmitting} label="Add event" />
    </form>
  );
}

export function BookmarkForm({ onDone, initial }: FormProps) {
  const invalidate = useInvalidate();
  const form = useForm<BookmarkValues>({ resolver: zodResolver(bookmarkSchema), defaultValues: { url: initial?.url ?? "", title: initial?.title && initial.url ? initial.title : "" } });
  const { errors, isSubmitting } = form.formState;
  return (
    <form
      noValidate
      className="grid gap-4"
      onSubmit={form.handleSubmit(async (v) => {
        try {
          await api.post("/bookmarks", { url: v.url, title: v.title || null });
          invalidate(["bookmarks"]);
          toast.success("Link saved");
          onDone();
        } catch (e) {
          reportError(e);
        }
      })}
    >
      <FormField label="Web address" error={errors.url?.message}>
        <Input autoFocus type="url" inputMode="url" placeholder="https://…" {...form.register("url")} />
      </FormField>
      <FormField label="Title (optional)">
        <Input {...form.register("title")} />
      </FormField>
      <Footer loading={isSubmitting} label="Save link" />
    </form>
  );
}

export { NativeSelect };
