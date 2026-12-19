import { Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { RecurrencePicker } from "@/components/common/RecurrencePicker";
import { TagInput } from "@/components/common/TagInput";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { FormField } from "@/components/ui/form-field";
import { Input, Textarea } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useIsDesktop } from "@/hooks/use-media-query";
import type { Preferences, Priority, Recurrence, Task, TaskStatus } from "@/types/api";
import { formatInZone, todayInZone, zonedLocalToISO } from "@/utils/format";
import { projectsRes, tasksRes } from "../resources";
import { useSaveTask, useTaskCategories } from "./api";

/** "yyyy-MM-ddTHH:mm" in the user's zone for an ISO instant (for datetime-local inputs). */
export function isoToLocalInput(iso: string | null, timezone: string): string {
  if (!iso) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "00";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

interface Draft {
  title: string;
  description: string;
  status: TaskStatus;
  priority: Priority;
  due_date: string;
  due_time: string;
  project_id: string;
  category: string;
  tags: string[];
  remind_at: string;
  recurrence: Recurrence | null;
}

function toDraft(task: Partial<Task> | null, prefs: Preferences, defaults?: Partial<Draft>): Draft {
  return {
    title: task?.title ?? "",
    description: task?.description ?? "",
    status: task?.status ?? "not_started",
    priority: task?.priority ?? "medium",
    due_date: task?.due_date ?? "",
    due_time: task?.due_time?.slice(0, 5) ?? "",
    project_id: task?.project_id ?? "",
    category: task?.category ?? "",
    tags: task?.tags ?? [],
    remind_at: isoToLocalInput(task?.remind_at ?? null, prefs.timezone),
    recurrence: task?.recurrence ?? null,
    ...defaults,
  };
}

interface TaskEditorProps {
  task: Task | null;
  open: boolean;
  onClose: () => void;
  prefs: Preferences;
  defaults?: Partial<Draft>;
}

export function TaskEditor({ task, open, onClose, prefs, defaults }: TaskEditorProps) {
  const isDesktop = useIsDesktop();
  return (
    <Sheet open={open} onOpenChange={(o) => !o && onClose()}>
      <SheetContent side={isDesktop ? "right" : "bottom"} className="w-full overflow-y-auto sm:w-[min(30rem,95vw)]">
        <SheetTitle className="px-5 pt-5 text-title font-semibold">{task ? "Edit task" : "New task"}</SheetTitle>
        <SheetDescription className="px-5 text-caption text-muted-foreground">
          {task ? `Created ${formatInZone(task.created_at, prefs)}` : "Only the title is required."}
        </SheetDescription>
        {open && <TaskForm key={task?.id ?? "new"} task={task} prefs={prefs} defaults={defaults} onClose={onClose} />}
      </SheetContent>
    </Sheet>
  );
}

function TaskForm({ task, prefs, defaults, onClose }: Omit<TaskEditorProps, "open">) {
  const [d, setD] = useState<Draft>(() => toDraft(task, prefs, task ? undefined : { due_date: todayInZone(prefs.timezone), ...defaults }));
  const [error, setError] = useState<string | null>(null);
  const save = useSaveTask();
  const remove = tasksRes.useRemove();
  const projects = projectsRes.useList({ status: "open" });
  const categories = useTaskCategories();
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((prev) => ({ ...prev, [k]: v }));

  const submit = async () => {
    if (!d.title.trim()) return setError("Give the task a title");
    if (d.recurrence && !d.due_date) return setError("A repeating task needs a due date");
    setError(null);
    const body: Record<string, unknown> = {
      title: d.title.trim(),
      description: d.description.trim() || null,
      status: d.status,
      priority: d.priority,
      due_date: d.due_date || null,
      due_time: d.due_time || null,
      project_id: d.project_id || null,
      category: d.category.trim() || null,
      tags: d.tags,
      remind_at: d.remind_at ? zonedLocalToISO(d.remind_at, prefs.timezone) : null,
      recurrence: d.recurrence,
    };
    try {
      await save.mutateAsync(task ? { id: task.id, ...body } : body);
      toast.success(task ? "Task updated" : "Task added");
      onClose();
    } catch {
      /* toast shown by the mutation */
    }
  };

  const reminderPreset = (minutesBefore: number | "morning") => {
    if (!d.due_date) return toast.info("Set a due date first");
    const time = minutesBefore === "morning" ? "09:00" : d.due_time || "09:00";
    const base = new Date(zonedLocalToISO(`${d.due_date}T${time}`, prefs.timezone));
    const when = minutesBefore === "morning" ? base : new Date(base.getTime() - minutesBefore * 60_000);
    set("remind_at", isoToLocalInput(when.toISOString(), prefs.timezone));
  };

  return (
    <form
      noValidate
      className="grid gap-4 p-5"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <FormField label="Title" error={error ?? undefined}>
        <Input autoFocus value={d.title} onChange={(e) => set("title", e.target.value)} placeholder="What needs to get done?" maxLength={300} />
      </FormField>
      <FormField label="Notes">
        <Textarea rows={3} value={d.description} onChange={(e) => set("description", e.target.value)} placeholder="Details, links, sub-steps…" />
      </FormField>
      <div className="grid grid-cols-2 gap-3">
        <FormField label="Status">
          <NativeSelect value={d.status} onChange={(e) => set("status", e.target.value as TaskStatus)}>
            <option value="not_started">Not started</option>
            <option value="in_progress">In progress</option>
            <option value="completed">Completed</option>
            <option value="archived">Archived</option>
          </NativeSelect>
        </FormField>
        <FormField label="Priority">
          <NativeSelect value={d.priority} onChange={(e) => set("priority", e.target.value as Priority)}>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </NativeSelect>
        </FormField>
        <FormField label="Due date">
          <Input type="date" value={d.due_date} onChange={(e) => set("due_date", e.target.value)} />
        </FormField>
        <FormField label="Time (optional)">
          <Input type="time" value={d.due_time} onChange={(e) => set("due_time", e.target.value)} />
        </FormField>
        <FormField label="Project">
          <NativeSelect value={d.project_id} onChange={(e) => set("project_id", e.target.value)}>
            <option value="">No project</option>
            {projects.data?.items.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </NativeSelect>
        </FormField>
        <FormField label="Category">
          <Input list="task-categories" value={d.category} onChange={(e) => set("category", e.target.value)} placeholder="e.g. Work" maxLength={60} />
        </FormField>
      </div>
      <datalist id="task-categories">{categories.data?.map((c) => <option key={c} value={c} />)}</datalist>
      <FormField label="Tags">
        <TagInput value={d.tags} onChange={(t) => set("tags", t)} />
      </FormField>
      <FormField label="Reminder" hint={`Time zone: ${prefs.timezone}`}>
        <Input type="datetime-local" value={d.remind_at} onChange={(e) => set("remind_at", e.target.value)} />
      </FormField>
      <div className="-mt-2 flex flex-wrap gap-1.5">
        <Button type="button" size="sm" variant="secondary" onClick={() => reminderPreset("morning")}>Morning of</Button>
        <Button type="button" size="sm" variant="secondary" onClick={() => reminderPreset(60)}>1 hour before</Button>
        <Button type="button" size="sm" variant="secondary" onClick={() => reminderPreset(24 * 60)}>1 day before</Button>
        {d.remind_at && <Button type="button" size="sm" variant="ghost" onClick={() => set("remind_at", "")}>Clear</Button>}
      </div>
      <div className="grid gap-1.5">
        <span className="text-sm font-medium">Repeat</span>
        <RecurrencePicker value={d.recurrence} onChange={(r) => set("recurrence", r)} idPrefix="task-rec" />
        {d.recurrence && <p className="text-caption text-muted-foreground">When you complete it, the next one is created automatically.</p>}
      </div>
      <div className="sticky bottom-0 -mx-5 flex items-center justify-between gap-2 border-t bg-surface px-5 py-3">
        {task ? (
          <ConfirmDialog
            trigger={<Button type="button" variant="ghost" className="text-destructive"><Trash2 /> Delete</Button>}
            title="Delete this task?"
            description="This can't be undone. Archive it instead to keep a record."
            confirmLabel="Delete"
            destructive
            onConfirm={() => remove.mutate(task.id, { onSuccess: onClose })}
          />
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={save.isPending}>{task ? "Save" : "Add task"}</Button>
        </div>
      </div>
    </form>
  );
}
