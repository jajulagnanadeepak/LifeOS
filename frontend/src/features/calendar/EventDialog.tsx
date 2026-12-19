import { useQuery } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { RecurrencePicker } from "@/components/common/RecurrencePicker";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { FormField } from "@/components/ui/form-field";
import { Input, Textarea } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useInvalidate } from "@/lib/resource";
import { api } from "@/services/api";
import type { CalendarEvent, Page, Preferences, Recurrence, Task } from "@/types/api";
import { zonedLocalToISO } from "@/utils/format";
import { isoToLocalInput } from "../tasks/TaskEditor";

export interface EventDraftSeed {
  start: string; // yyyy-MM-ddTHH:mm (local) or yyyy-MM-dd
  end?: string;
  allDay?: boolean;
  title?: string;
}

const REMINDERS = [
  { value: "", label: "No reminder" },
  { value: "0", label: "At start time" },
  { value: "5", label: "5 minutes before" },
  { value: "10", label: "10 minutes before" },
  { value: "15", label: "15 minutes before" },
  { value: "30", label: "30 minutes before" },
  { value: "60", label: "1 hour before" },
  { value: "1440", label: "1 day before" },
];

interface Props {
  prefs: Preferences;
  event: CalendarEvent | null;
  occurrence?: string | null;
  seed?: EventDraftSeed | null;
  onClose: () => void;
  onSaved: () => void;
}

export function EventDialog({ prefs, event, occurrence, seed, onClose, onSaved }: Props) {
  const tz = prefs.timezone;
  const allDay0 = event?.all_day ?? seed?.allDay ?? false;
  const [title, setTitle] = useState(event?.title ?? seed?.title ?? "");
  const [allDay, setAllDay] = useState(allDay0);
  const [start, setStart] = useState(() => (event ? (event.all_day ? `${event.start_date}T09:00` : isoToLocalInput(event.start_at, tz)) : seed?.start.length === 10 ? `${seed.start}T09:00` : (seed?.start ?? "")));
  const [end, setEnd] = useState(() => (event ? (event.all_day ? `${event.end_date}T10:00` : isoToLocalInput(event.end_at, tz)) : seed?.end ? (seed.end.length === 10 ? `${seed.end}T10:00` : seed.end) : ""));
  const [location, setLocation] = useState(event?.location ?? "");
  const [description, setDescription] = useState(event?.description ?? "");
  const [recurrence, setRecurrence] = useState<Recurrence | null>(event?.recurrence ?? null);
  const [reminder, setReminder] = useState(event?.reminder_minutes != null ? String(event.reminder_minutes) : "");
  const [taskId, setTaskId] = useState(event?.task_id ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const invalidate = useInvalidate();
  const tasks = useQuery({ queryKey: ["tasks", "list", { view: "open", picker: true }], queryFn: () => api.get<Page<Task>>("/tasks", { view: "open", limit: 100 }) });

  const submit = async () => {
    if (!title.trim()) return setError("Give the event a title");
    if (!start) return setError("Choose when it starts");
    const startDate = start.slice(0, 10);
    const endLocal = end || (allDay ? start : new Date(new Date(zonedLocalToISO(start, tz)).getTime() + 3600_000).toISOString());
    const body: Record<string, unknown> = {
      title: title.trim(),
      all_day: allDay,
      location: location.trim() || null,
      description: description.trim() || null,
      recurrence,
      reminder_minutes: reminder === "" ? null : Number(reminder),
      task_id: taskId || null,
      timezone: tz,
    };
    if (allDay) {
      body.start_date = startDate;
      body.end_date = (end || start).slice(0, 10) < startDate ? startDate : (end || start).slice(0, 10);
    } else {
      body.start_at = zonedLocalToISO(start, tz);
      body.end_at = end ? zonedLocalToISO(end, tz) : endLocal;
      if (new Date(String(body.end_at)) < new Date(String(body.start_at))) return setError("The event must end after it starts");
    }
    setError(null);
    setSaving(true);
    try {
      if (event) await api.patch(`/events/${event.id}`, body);
      else await api.post("/events", body);
      toast.success(event ? "Event updated" : "Event added");
      invalidate(["calendar"], ["events"]);
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const remove = async (onlyThis: boolean) => {
    if (!event) return;
    try {
      await api.delete(`/events/${event.id}`, onlyThis && occurrence ? { occurrence } : undefined);
      toast.success(onlyThis ? "Occurrence removed" : "Event deleted");
      invalidate(["calendar"], ["events"]);
      onSaved();
      onClose();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{event ? "Edit event" : "New event"}</DialogTitle>
          <DialogDescription>Times are in {tz}.</DialogDescription>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <FormField label="Title" error={error ?? undefined}>
            <Input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} placeholder="Meeting, appointment, birthday…" />
          </FormField>
          <label className="flex items-center gap-2 text-sm">
            <Switch checked={allDay} onCheckedChange={setAllDay} aria-label="All-day" /> All-day
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label="Starts">
              <Input type={allDay ? "date" : "datetime-local"} value={allDay ? start.slice(0, 10) : start} onChange={(e) => setStart(allDay ? `${e.target.value}T09:00` : e.target.value)} />
            </FormField>
            <FormField label="Ends">
              <Input type={allDay ? "date" : "datetime-local"} value={allDay ? end.slice(0, 10) : end} onChange={(e) => setEnd(allDay ? `${e.target.value}T10:00` : e.target.value)} />
            </FormField>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label="Reminder">
              <NativeSelect value={reminder} onChange={(e) => setReminder(e.target.value)}>
                {REMINDERS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
              </NativeSelect>
            </FormField>
            <FormField label="Linked task">
              <NativeSelect value={taskId} onChange={(e) => setTaskId(e.target.value)}>
                <option value="">None</option>
                {tasks.data?.items.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
              </NativeSelect>
            </FormField>
          </div>
          <FormField label="Location"><Input value={location} onChange={(e) => setLocation(e.target.value)} maxLength={300} /></FormField>
          <FormField label="Description"><Textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} /></FormField>
          <div className="grid gap-1.5">
            <span className="text-sm font-medium">Repeat</span>
            <RecurrencePicker value={recurrence} onChange={setRecurrence} idPrefix="event-rec" />
          </div>
          <div className="flex items-center justify-between gap-2">
            {event ? (
              event.recurrence && occurrence ? (
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button type="button" variant="ghost" className="text-destructive"><Trash2 /> Delete</Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="start">
                    <DropdownMenuItem onSelect={() => void remove(true)}>Only this occurrence ({occurrence})</DropdownMenuItem>
                    <DropdownMenuItem destructive onSelect={() => void remove(false)}>All occurrences</DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              ) : (
                <Button type="button" variant="ghost" className="text-destructive" onClick={() => void remove(false)}><Trash2 /> Delete</Button>
              )
            ) : (
              <span />
            )}
            <div className="flex gap-2">
              <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
              <Button type="submit" loading={saving}>{event ? "Save" : "Add event"}</Button>
            </div>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
