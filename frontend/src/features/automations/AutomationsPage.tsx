import { useMutation, useQuery } from "@tanstack/react-query";
import { History, Pencil, Play, Plus, Sparkles, Trash2, Workflow, Zap } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { FormField } from "@/components/ui/form-field";
import { Input, Textarea } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { usePreferences } from "@/features/settings/api";
import { useAIStatus } from "@/hooks/use-capabilities";
import { useInvalidate } from "@/lib/resource";
import { cn } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import type { ActionType, Automation, AutomationRun, Page, Preferences, TriggerType } from "@/types/api";
import { formatInZone, timeAgo } from "@/utils/format";
import { automationsRes } from "../resources";

type Draft = Pick<Automation, "name" | "trigger_type" | "trigger_config" | "action_type" | "action_config"> & { description?: string | null };

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const TEMPLATES: { title: string; description: string; draft: Draft }[] = [
  { title: "Morning briefing", description: "Every morning, get a summary of your day.", draft: { name: "Morning briefing", trigger_type: "schedule", trigger_config: { freq: "daily", time: "07:30" }, action_type: "generate_summary", action_config: { kind: "daily_briefing" } } },
  { title: "Sunday weekly review", description: "Remind me every Sunday to review my week.", draft: { name: "Weekly review reminder", trigger_type: "schedule", trigger_config: { freq: "weekly", weekdays: [6], time: "18:00" }, action_type: "generate_summary", action_config: { kind: "weekly_review" } } },
  { title: "Deadline heads-up", description: "Notify me one day before a task is due.", draft: { name: "Deadline heads-up", trigger_type: "task_due", trigger_config: { days_before: 1 }, action_type: "create_notification", action_config: { title: "{task_title} is due tomorrow", body: "Due {due_date}" } } },
  { title: "Subscription renewals", description: "Remind me 3 days before a subscription renews.", draft: { name: "Upcoming renewals", trigger_type: "subscription_due", trigger_config: { days_before: 3 }, action_type: "create_notification", action_config: { title: "{subscription_name} renews in 3 days", body: "{amount} on {due_date}" } } },
  { title: "Weekly learning summary", description: "Every Friday evening, summarise your learning.", draft: { name: "Weekly learning summary", trigger_type: "schedule", trigger_config: { freq: "weekly", weekdays: [4], time: "19:00" }, action_type: "generate_summary", action_config: { kind: "learning_summary" } } },
  { title: "Monthly bills task", description: "On the 1st, create a task to pay bills.", draft: { name: "Pay monthly bills", trigger_type: "schedule", trigger_config: { freq: "monthly", day_of_month: 1, time: "09:00" }, action_type: "create_task", action_config: { title: "Pay monthly bills", priority: "high", due_in_days: 3 } } },
];

function describe(a: Draft): string {
  const t = a.trigger_config as Record<string, unknown>;
  let trig = "When you run it";
  if (a.trigger_type === "schedule") {
    const freq = t.freq as string;
    trig = freq === "daily" ? `Every day at ${t.time}` : freq === "weekly" ? `Every ${((t.weekdays as number[]) ?? [0]).map((d) => DAYS[d]).join(", ")} at ${t.time}` : `Monthly on day ${t.day_of_month} at ${t.time}`;
  } else if (a.trigger_type === "task_due") trig = `${t.days_before} day(s) before a task is due`;
  else if (a.trigger_type === "subscription_due") trig = `${t.days_before} day(s) before a subscription renews`;
  const c = a.action_config as Record<string, unknown>;
  const act = { create_notification: `notify “${c.title}”`, create_task: `create task “${c.title}”`, create_reminder: `set reminder “${c.title}”`, generate_summary: `send a ${String(c.kind ?? "").replace("_", " ")}` }[a.action_type];
  return `${trig}, ${act}`;
}

function Editor({ initial, existing, onClose, prefs }: { initial: Draft; existing: Automation | null; onClose: () => void; prefs: Preferences }) {
  const [d, setD] = useState<Draft>(initial);
  const [error, setError] = useState<string | null>(null);
  const invalidate = useInvalidate();
  const save = useMutation({
    mutationFn: () => (existing ? api.patch(`/automations/${existing.id}`, d) : api.post("/automations", d)),
    onSuccess: () => { invalidate(["automations"]); toast.success("Automation saved"); onClose(); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Couldn't save"),
  });
  const t = d.trigger_config as Record<string, unknown>;
  const c = d.action_config as Record<string, unknown>;
  const setT = (patch: Record<string, unknown>) => setD((x) => ({ ...x, trigger_config: { ...x.trigger_config, ...patch } }));
  const setC = (patch: Record<string, unknown>) => setD((x) => ({ ...x, action_config: { ...x.action_config, ...patch } }));
  const dueTrigger = d.trigger_type === "task_due" || d.trigger_type === "subscription_due";
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{existing ? "Edit automation" : "New automation"}</DialogTitle>
          <DialogDescription>When something happens, LifeOS does one simple thing. Times use {prefs.timezone}.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <FormField label="Name"><Input value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} maxLength={200} /></FormField>
          <fieldset className="grid gap-3 rounded-lg border p-3">
            <legend className="px-1 text-sm font-medium">When</legend>
            <NativeSelect aria-label="Trigger" value={d.trigger_type} onChange={(e) => {
              const tt = e.target.value as TriggerType;
              const cfg = tt === "schedule" ? { freq: "daily", time: "08:00" } : tt === "manual" ? {} : { days_before: 1 };
              setD({ ...d, trigger_type: tt, trigger_config: cfg, action_type: tt === "task_due" || tt === "subscription_due" ? (["create_notification", "create_task"].includes(d.action_type) ? d.action_type : "create_notification") : d.action_type });
            }}>
              <option value="schedule">On a schedule</option>
              <option value="task_due">A task's due date is approaching</option>
              <option value="subscription_due">A subscription is about to renew</option>
              <option value="manual">Only when I run it</option>
            </NativeSelect>
            {d.trigger_type === "schedule" && (
              <div className="grid gap-2 sm:grid-cols-3">
                <NativeSelect aria-label="Frequency" value={String(t.freq ?? "daily")} onChange={(e) => setT({ freq: e.target.value })}>
                  <option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option>
                </NativeSelect>
                <Input aria-label="Time" type="time" value={String(t.time ?? "08:00")} onChange={(e) => setT({ time: e.target.value })} />
                {t.freq === "monthly" && <Input aria-label="Day of month" type="number" min={1} max={31} value={Number(t.day_of_month ?? 1)} onChange={(e) => setT({ day_of_month: Number(e.target.value) })} />}
                {t.freq === "weekly" && (
                  <div className="flex flex-wrap gap-1 sm:col-span-3" role="group" aria-label="Days">
                    {DAYS.map((day, i) => {
                      const on = ((t.weekdays as number[]) ?? []).includes(i);
                      return <button key={day} type="button" aria-pressed={on} onClick={() => setT({ weekdays: on ? ((t.weekdays as number[]) ?? []).filter((x) => x !== i) : [...((t.weekdays as number[]) ?? []), i] })} className={cn("focus-ring h-8 min-w-10 rounded-md border px-2 text-caption", on ? "border-primary bg-primary text-primary-foreground" : "bg-surface text-muted-foreground")}>{day}</button>;
                    })}
                  </div>
                )}
              </div>
            )}
            {dueTrigger && (
              <label className="flex items-center gap-2 text-sm">
                <Input type="number" min={0} max={30} className="w-20" value={Number(t.days_before ?? 1)} onChange={(e) => setT({ days_before: Number(e.target.value) })} aria-label="Days before" /> day(s) before
              </label>
            )}
          </fieldset>
          <fieldset className="grid gap-3 rounded-lg border p-3">
            <legend className="px-1 text-sm font-medium">Then</legend>
            <NativeSelect aria-label="Action" value={d.action_type} onChange={(e) => {
              const at = e.target.value as ActionType;
              const cfg = at === "generate_summary" ? { kind: "daily_briefing" } : at === "create_task" ? { title: String(c.title ?? ""), priority: "medium", due_in_days: 0 } : at === "create_reminder" ? { title: String(c.title ?? ""), remind_in_minutes: 60 } : { title: String(c.title ?? ""), body: "" };
              setD({ ...d, action_type: at, action_config: cfg });
            }}>
              <option value="create_notification">Send me a notification</option>
              <option value="create_task">Create a task</option>
              {!dueTrigger && <option value="create_reminder">Set a reminder</option>}
              {!dueTrigger && <option value="generate_summary">Send a summary</option>}
            </NativeSelect>
            {d.action_type === "generate_summary" ? (
              <NativeSelect aria-label="Summary" value={String(c.kind ?? "daily_briefing")} onChange={(e) => setC({ kind: e.target.value })}>
                <option value="daily_briefing">Daily briefing</option><option value="weekly_review">Weekly review</option><option value="learning_summary">Learning summary</option>
              </NativeSelect>
            ) : (
              <>
                <Input aria-label="Title" placeholder="Title" value={String(c.title ?? "")} onChange={(e) => setC({ title: e.target.value })} maxLength={200} />
                {d.action_type === "create_notification" && <Textarea aria-label="Message" rows={2} placeholder="Message (optional)" value={String(c.body ?? "")} onChange={(e) => setC({ body: e.target.value })} />}
                {d.action_type === "create_task" && (
                  <div className="grid grid-cols-2 gap-2">
                    <NativeSelect aria-label="Priority" value={String(c.priority ?? "medium")} onChange={(e) => setC({ priority: e.target.value })}><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></NativeSelect>
                    <label className="flex items-center gap-2 text-sm">Due in <Input type="number" min={0} max={365} className="w-20" value={Number(c.due_in_days ?? 0)} onChange={(e) => setC({ due_in_days: Number(e.target.value) })} aria-label="Due in days" /> days</label>
                  </div>
                )}
                {d.action_type === "create_reminder" && <label className="flex items-center gap-2 text-sm">Remind in <Input type="number" min={0} className="w-24" value={Number(c.remind_in_minutes ?? 60)} onChange={(e) => setC({ remind_in_minutes: Number(e.target.value) })} aria-label="Minutes" /> minutes</label>}
                <p className="text-caption text-muted-foreground">You can use {dueTrigger ? (d.trigger_type === "task_due" ? "{task_title}, {due_date}" : "{subscription_name}, {amount}, {due_date}") : "{date}"} in the text.</p>
              </>
            )}
          </fieldset>
          <p className="rounded-lg bg-muted/50 px-3 py-2 text-sm">{describe(d)}</p>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={save.isPending} disabled={!d.name.trim()}>Save</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Runs({ automation, onClose }: { automation: Automation; onClose: () => void }) {
  const runs = useQuery({ queryKey: ["automations", "runs", automation.id], queryFn: () => api.get<Page<AutomationRun>>(`/automations/${automation.id}/runs`, { limit: 30 }) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>Run history</DialogTitle><DialogDescription>{automation.name}</DialogDescription></DialogHeader>
        {runs.isLoading ? <ListSkeleton /> : !runs.data?.items.length ? <p className="py-6 text-center text-sm text-muted-foreground">It hasn't run yet.</p> : (
          <ul className="grid max-h-96 gap-1 overflow-y-auto">
            {runs.data.items.map((r) => (
              <li key={r.id} className="grid gap-0.5 rounded-lg px-2 py-1.5 hover:bg-muted/60">
                <span className="flex items-center gap-2 text-sm"><Badge variant={r.status === "success" ? "success" : r.status === "failed" ? "destructive" : "outline"} className="capitalize">{r.status}</Badge> {timeAgo(r.created_at)}</span>
                {r.message && <span className="text-caption text-muted-foreground">{r.message}</span>}
              </li>
            ))}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  );
}

function AIDraft({ onDraft }: { onDraft: (d: Draft) => void }) {
  const [text, setText] = useState("");
  const draft = useMutation({
    mutationFn: () => api.post<{ draft: Draft }>("/ai/automation-draft", { text }),
    onSuccess: (r) => { onDraft(r.draft); setText(""); },
    onError: (e) => toast.error(e.message),
  });
  return (
    <Card>
      <CardHeader><div className="grid gap-0.5"><CardTitle className="flex items-center gap-2"><Sparkles className="size-4 text-primary" /> Describe it</CardTitle><CardDescription>AI drafts the automation; you review it before saving.</CardDescription></div></CardHeader>
      <CardContent>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) draft.mutate(); }}>
          <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. Every weekday at 9am remind me to check emails" aria-label="Describe an automation" />
          <Button type="submit" loading={draft.isPending} disabled={!text.trim()}>Draft</Button>
        </form>
      </CardContent>
    </Card>
  );
}

export function AutomationsPage() {
  const prefs = usePreferences();
  const list = automationsRes.useList();
  const update = automationsRes.useUpdate();
  const remove = automationsRes.useRemove();
  const ai = useAIStatus();
  const invalidate = useInvalidate();
  const [editing, setEditing] = useState<{ draft: Draft; existing: Automation | null } | null>(null);
  const [history, setHistory] = useState<Automation | null>(null);
  const run = useMutation({
    mutationFn: (id: string) => api.post<AutomationRun>(`/automations/${id}/run`),
    onSuccess: (r) => {
      invalidate(["automations"], ["notifications"]);
      if (r.status === "success") toast.success(r.message ?? "Ran successfully");
      else toast.error(r.message ?? "Run failed");
    },
    onError: (e) => toast.error(e.message),
  });
  const blank: Draft = { name: "", trigger_type: "schedule", trigger_config: { freq: "daily", time: "08:00" }, action_type: "create_notification", action_config: { title: "" } };
  return (
    <>
      <PageHeader title="Automations" description="Simple routines that run for you, like a morning briefing or a deadline heads-up. Each one runs at most once per scheduled time." actions={<Button onClick={() => setEditing({ draft: blank, existing: null })}><Plus /> New automation</Button>} />
      {!prefs.data ? <ListSkeleton rows={4} /> : (
        <div className="grid gap-6">
          {list.isLoading ? <ListSkeleton rows={3} /> : list.data?.items.length ? (
            <ul className="grid gap-2">
              {list.data.items.map((a) => (
                <li key={a.id} className="grid gap-2 rounded-xl border bg-surface p-4 shadow-card sm:flex sm:items-center">
                  <div className="flex min-w-0 flex-1 items-start gap-3">
                    <div className={cn("flex size-9 shrink-0 items-center justify-center rounded-lg", a.enabled ? "bg-accent text-accent-foreground" : "bg-muted text-muted-foreground")}><Zap className="size-4" /></div>
                    <div className="grid min-w-0">
                      <span className="truncate font-medium">{a.name}</span>
                      <span className="text-caption text-muted-foreground">{describe(a)}</span>
                      <span className="text-caption text-muted-foreground">
                        {a.enabled ? (a.next_run_at ? `Next: ${formatInZone(a.next_run_at, prefs.data)}` : a.trigger_type === "manual" ? "Runs when you click Run" : "Checks every few minutes") : "Paused"}
                        {a.last_run_at ? ` · last ran ${timeAgo(a.last_run_at)} · ${a.run_count} run${a.run_count === 1 ? "" : "s"}` : ""}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    <Switch checked={a.enabled} onCheckedChange={(v) => update.mutate({ id: a.id, enabled: v })} aria-label={a.enabled ? `Pause ${a.name}` : `Enable ${a.name}`} />
                    <Button variant="ghost" size="icon-sm" aria-label={`Run ${a.name} now`} loading={run.isPending && run.variables === a.id} onClick={() => run.mutate(a.id)}>{!(run.isPending && run.variables === a.id) && <Play />}</Button>
                    <Button variant="ghost" size="icon-sm" aria-label={`History of ${a.name}`} onClick={() => setHistory(a)}><History /></Button>
                    <Button variant="ghost" size="icon-sm" aria-label={`Edit ${a.name}`} onClick={() => setEditing({ draft: a, existing: a })}><Pencil /></Button>
                    <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${a.name}`}><Trash2 /></Button>} title="Delete this automation?" description="Its run history is deleted too." confirmLabel="Delete" destructive onConfirm={() => remove.mutate(a.id)} />
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState icon={Workflow} title="No automations yet" description="Start from a template below. You can pause or edit it anytime." />
          )}
          {ai.data?.configured && <AIDraft onDraft={(draft) => setEditing({ draft, existing: null })} />}
          <section aria-labelledby="templates">
            <h2 id="templates" className="mb-2 text-sm font-semibold text-muted-foreground">Templates</h2>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {TEMPLATES.map((t) => (
                <li key={t.title}>
                  <button type="button" onClick={() => setEditing({ draft: t.draft, existing: null })} className="focus-ring grid h-full w-full gap-1 rounded-xl border bg-surface p-4 text-left shadow-card transition-shadow hover:shadow-pop">
                    <span className="text-sm font-medium">{t.title}</span>
                    <span className="text-caption text-muted-foreground">{t.description}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
          {editing && <Editor initial={editing.draft} existing={editing.existing} prefs={prefs.data} onClose={() => setEditing(null)} />}
          {history && <Runs automation={history} onClose={() => setHistory(null)} />}
        </div>
      )}
    </>
  );
}
