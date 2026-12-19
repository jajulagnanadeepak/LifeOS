import { useMutation, useQuery } from "@tanstack/react-query";
import { BookOpen, CheckCircle2, Clock, Dumbbell, Flame, GraduationCap, Pencil, Plus, Repeat, Sparkles, Target, Trash2 } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { toast } from "sonner";
import { Progress } from "@/components/common/Progress";
import { RecordDialog, type FieldSpec } from "@/components/common/RecordDialog";
import { Segmented, Stat } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { FormField } from "@/components/ui/form-field";
import { Input, Textarea } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { ListSkeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePreferences } from "@/features/settings/api";
import { useAIStatus } from "@/hooks/use-capabilities";
import { useInvalidate } from "@/lib/resource";
import { api } from "@/services/api";
import type { LearningGoal, LearningOverview, Preferences, PracticeRecord, Skill, StudyPlan, StudySession } from "@/types/api";
import { formatDay, formatInZone, timeAgo } from "@/utils/format";
import { goalsRes, plansRes, practiceRes, sessionsRes, skillsRes } from "../resources";
import { CareerView, InterviewView } from "./CareerView";

const SKILL_SUGGESTIONS = ["Python", "SQL", "Power BI", "Machine Learning", "Generative AI", "Cloud", "Data Engineering", "Software Development"];

function skillFields(): FieldSpec[] {
  return [
    { name: "name", label: "Skill", required: true, list: SKILL_SUGGESTIONS, placeholder: "e.g. SQL" },
    { name: "category", label: "Category", half: true, placeholder: "e.g. Data" },
    { name: "current_level", label: "Current level (0-10)", type: "number", min: 0, max: 10, half: true },
    { name: "target_level", label: "Target level (1-10)", type: "number", min: 1, max: 10, half: true },
    { name: "resources", label: "Learning resources", type: "textarea", placeholder: "One per line: Title | https://link", hint: "Optional link after a | character" },
    { name: "notes", label: "Notes", type: "textarea" },
  ];
}

function parseResources(raw: unknown): { title: string; url: string | null }[] {
  return String(raw ?? "")
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => {
      const [title, url] = l.split("|").map((s) => s.trim());
      return { title: title || url || "Resource", url: url && /^https?:\/\//.test(url) ? url : null };
    });
}

function CompleteSessionDialog({ session, onClose }: { session: StudySession; onClose: () => void }) {
  const invalidate = useInvalidate();
  const [minutes, setMinutes] = useState(String(session.duration_minutes));
  const [notes, setNotes] = useState(session.notes ?? "");
  const [revisions, setRevisions] = useState(!session.is_revision);
  const complete = useMutation({
    mutationFn: () => api.post<StudySession[]>(`/learning/sessions/${session.id}/complete`, { actual_minutes: Number(minutes) || null, notes: notes || null, schedule_revisions: revisions }),
    onSuccess: (rows) => {
      invalidate(["sessions"], ["plans"], ["learning-overview"]);
      toast.success(rows.length > 1 ? `Session done. ${rows.length - 1} revisions scheduled.` : "Session done");
      onClose();
    },
    onError: (e) => toast.error(e.message),
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Complete “{session.title}”</DialogTitle>
          <DialogDescription>Record how it went. Revisions help you remember (spaced at 1, 3 and 7 days).</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          <FormField label="Minutes studied"><Input type="number" min={0} value={minutes} onChange={(e) => setMinutes(e.target.value)} /></FormField>
          <FormField label="Notes"><Textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="What did you learn? What was hard?" /></FormField>
          {!session.is_revision && (
            <label className="flex items-center gap-2 text-sm"><Checkbox checked={revisions} onCheckedChange={(v) => setRevisions(v === true)} /> Schedule revision sessions</label>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={onClose}>Cancel</Button>
            <Button loading={complete.isPending} onClick={() => complete.mutate()}><CheckCircle2 /> Complete</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function SessionItem({ s, prefs, onComplete }: { s: StudySession; prefs: Preferences; onComplete: (s: StudySession) => void }) {
  const remove = sessionsRes.useRemove();
  return (
    <li className="group flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-muted/60">
      {s.completed_at ? <CheckCircle2 className="size-4 shrink-0 text-success" aria-label="Completed" /> : s.is_revision ? <Repeat className="size-4 shrink-0 text-primary" aria-label="Revision" /> : <BookOpen className="size-4 shrink-0 text-muted-foreground" aria-hidden />}
      <div className="grid min-w-0 flex-1">
        <span className="truncate text-sm">{s.title}</span>
        <span className="text-caption text-muted-foreground">
          {s.completed_at ? `Done ${timeAgo(s.completed_at)} · ${s.actual_minutes ?? s.duration_minutes} min` : s.scheduled_at ? `${formatInZone(s.scheduled_at, prefs)} · ${s.duration_minutes} min` : `Unscheduled · ${s.duration_minutes} min`}
        </span>
      </div>
      {!s.completed_at && <Button size="sm" variant="secondary" onClick={() => onComplete(s)}>Complete</Button>}
      <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" className="sm:opacity-0 sm:group-hover:opacity-100" aria-label={`Delete "${s.title}"`}><Trash2 /></Button>} title="Delete this session?" description={s.title} confirmLabel="Delete" destructive onConfirm={() => remove.mutate(s.id)} />
    </li>
  );
}

function Overview({ prefs, onComplete, goTo }: { prefs: Preferences; onComplete: (s: StudySession) => void; goTo: (tab: string) => void }) {
  const ov = useQuery({ queryKey: ["learning-overview"], queryFn: () => api.get<LearningOverview>("/learning/overview") });
  if (ov.isLoading) return <ListSkeleton rows={6} />;
  const d = ov.data;
  if (!d) return null;
  const empty = !d.skills.length && !d.active_goals.length && !d.upcoming_sessions.length && !d.recent_history.length;
  if (empty)
    return (
      <EmptyState
        icon={GraduationCap}
        title="Start your learning journey"
        description="Add a skill you're building, set a goal, and schedule study sessions. Progress here comes only from what you record."
        action={<div className="flex flex-wrap justify-center gap-2"><Button onClick={() => goTo("skills")}><Plus /> Add a skill</Button><Button variant="secondary" onClick={() => goTo("plans")}><Target /> Set a goal</Button></div>}
      />
    );
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon={BookOpen} label="Sessions this week" value={d.week_sessions} />
        <Stat icon={Clock} label="Minutes this week" value={d.week_minutes} />
        <Stat icon={Dumbbell} label="Practice this week" value={d.week_practice} />
        <Stat icon={Flame} label="Day streak" value={d.streak_days} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Due today</CardTitle></CardHeader>
          <CardContent>
            {!d.revisions_due.length && !d.upcoming_sessions.length ? (
              <EmptyState compact icon={BookOpen} title="Nothing scheduled" action={<Button size="sm" variant="subtle" onClick={() => goTo("sessions")}>Schedule a session</Button>} />
            ) : (
              <ul className="-mx-2 grid">
                {[...d.revisions_due, ...d.upcoming_sessions].slice(0, 8).map((s) => <SessionItem key={s.id} s={s} prefs={prefs} onComplete={onComplete} />)}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Active goals</CardTitle></CardHeader>
          <CardContent className="grid gap-3">
            {!d.active_goals.length ? (
              <EmptyState compact icon={Target} title="No active goals" />
            ) : (
              d.active_goals.map((g) => (
                <div key={g.id} className="grid gap-1">
                  <div className="flex justify-between gap-2 text-sm"><span className="truncate">{g.title}</span><span className="text-caption text-muted-foreground tabular-nums">{g.progress}%</span></div>
                  <Progress value={g.progress} label={g.title} />
                  {g.target_date && <span className="text-caption text-muted-foreground">Target {formatDay(g.target_date, prefs.date_format)}</span>}
                </div>
              ))
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Skills</CardTitle></CardHeader>
          <CardContent className="grid gap-3">
            {d.skills.slice(0, 6).map((s) => (
              <div key={s.id} className="grid gap-1">
                <div className="flex justify-between text-sm"><span>{s.name}</span><span className="text-caption text-muted-foreground">Level {s.current_level}/{s.target_level}</span></div>
                <Progress value={(s.current_level / s.target_level) * 100} label={s.name} tone={s.current_level >= s.target_level ? "success" : "primary"} />
              </div>
            ))}
            {!d.skills.length && <p className="text-caption text-muted-foreground">Add skills to track your level.</p>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Recent activity</CardTitle></CardHeader>
          <CardContent>
            {!d.recent_history.length ? (
              <p className="text-caption text-muted-foreground">Completed sessions and practice appear here.</p>
            ) : (
              <ul className="grid gap-2">
                {d.recent_history.map((h) => (
                  <li key={h.type + h.id} className="flex items-center gap-2 text-sm">
                    {h.type === "session" ? <BookOpen className="size-4 text-muted-foreground" /> : <Dumbbell className="size-4 text-muted-foreground" />}
                    <span className="min-w-0 flex-1 truncate">{h.title}</span>
                    <span className="text-caption text-muted-foreground">{h.minutes ? `${h.minutes} min · ` : ""}{h.at ? timeAgo(h.at) : ""}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function SkillsView({ prefs }: { prefs: Preferences }) {
  const list = skillsRes.useList();
  const create = skillsRes.useCreate();
  const update = skillsRes.useUpdate({ silent: false });
  const remove = skillsRes.useRemove();
  const [editing, setEditing] = useState<Skill | null | undefined>(undefined);
  const practice = practiceRes.useList({ limit: 200 });
  return (
    <div className="grid gap-3">
      <div className="flex justify-end"><Button onClick={() => setEditing(null)}><Plus /> Add skill</Button></div>
      {list.isLoading ? <ListSkeleton rows={4} /> : !list.data?.items.length ? (
        <EmptyState icon={GraduationCap} title="No skills yet" description={`Try ${SKILL_SUGGESTIONS.slice(0, 4).join(", ")}…`} action={<Button onClick={() => setEditing(null)}><Plus /> Add a skill</Button>} />
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {list.data.items.map((s) => {
            const count = practice.data?.items.filter((p) => p.skill_id === s.id).length ?? 0;
            return (
              <li key={s.id} className="group grid content-start gap-2 rounded-xl border bg-surface p-4 shadow-card">
                <div className="flex items-start justify-between gap-2">
                  <div className="grid"><span className="font-medium">{s.name}</span>{s.category && <span className="text-caption text-muted-foreground">{s.category}</span>}</div>
                  <div className="flex sm:opacity-0 sm:group-hover:opacity-100">
                    <Button variant="ghost" size="icon-sm" aria-label={`Edit ${s.name}`} onClick={() => setEditing(s)}><Pencil /></Button>
                    <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${s.name}`}><Trash2 /></Button>} title={`Delete ${s.name}?`} description="Goals, sessions and practice records keep their data but lose the link." confirmLabel="Delete" destructive onConfirm={() => remove.mutate(s.id)} />
                  </div>
                </div>
                <Progress value={(s.current_level / s.target_level) * 100} label={`${s.name} level`} tone={s.current_level >= s.target_level ? "success" : "primary"} />
                <div className="flex items-center justify-between text-caption text-muted-foreground">
                  <span>Level {s.current_level} of {s.target_level}</span>
                  <span className="flex gap-1">
                    <Button size="sm" variant="ghost" className="h-6 px-2" disabled={s.current_level <= 0} onClick={() => update.mutate({ id: s.id, current_level: s.current_level - 1 })} aria-label="Lower level">−</Button>
                    <Button size="sm" variant="ghost" className="h-6 px-2" disabled={s.current_level >= 10} onClick={() => update.mutate({ id: s.id, current_level: s.current_level + 1 })} aria-label="Raise level">+</Button>
                  </span>
                </div>
                {s.resources.length > 0 && (
                  <ul className="grid gap-0.5 text-caption">
                    {s.resources.slice(0, 4).map((r) => <li key={r.title}>{r.url ? <a href={r.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">{r.title}</a> : r.title}</li>)}
                  </ul>
                )}
                <span className="text-caption text-muted-foreground">{count} practice record{count === 1 ? "" : "s"}</span>
              </li>
            );
          })}
        </ul>
      )}
      {editing !== undefined && (
        <RecordDialog
          title={editing ? `Edit ${editing.name}` : "Add a skill"}
          fields={skillFields()}
          timezone={prefs.timezone}
          initial={editing ? { ...editing, resources: editing.resources.map((r) => (r.url ? `${r.title} | ${r.url}` : r.title)).join("\n") } : { current_level: 0, target_level: 5 }}
          onClose={() => setEditing(undefined)}
          onSubmit={(v) => {
            const body = { ...v, resources: parseResources(v.resources), current_level: v.current_level ?? 0, target_level: v.target_level ?? 5 };
            return editing ? update.mutateAsync({ id: editing.id, ...body }) : create.mutateAsync(body);
          }}
        />
      )}
    </div>
  );
}

function AIPlanDialog({ prefs, onClose }: { prefs: Preferences; onClose: () => void }) {
  const [goal, setGoal] = useState("");
  const [weeks, setWeeks] = useState("4");
  const [hours, setHours] = useState("5");
  const invalidate = useInvalidate();
  const draft = useMutation({
    mutationFn: () => api.post<{ plan: { title: string; description?: string; sessions: { title: string; scheduled_at: string; duration_minutes: number }[] } }>("/ai/study-plan", { goal, weeks: Number(weeks), hours_per_week: Number(hours) }),
    onError: (e) => toast.error(e.message),
  });
  const save = useMutation({
    mutationFn: () => api.post<StudyPlan>("/learning/plans", { title: draft.data?.plan.title, description: draft.data?.plan.description ?? null, sessions: draft.data?.plan.sessions }),
    onSuccess: () => { invalidate(["plans"], ["sessions"], ["learning-overview"]); toast.success("Study plan created"); onClose(); },
    onError: (e) => toast.error(e.message),
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><Sparkles className="size-4 text-primary" /> Draft a study plan with AI</DialogTitle>
          <DialogDescription>You'll review every session before anything is saved.</DialogDescription>
        </DialogHeader>
        {!draft.data ? (
          <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); if (goal.trim()) draft.mutate(); }}>
            <FormField label="What do you want to learn?"><Textarea rows={2} value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="e.g. Learn SQL window functions for analytics interviews" /></FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Weeks"><Input type="number" min={1} max={26} value={weeks} onChange={(e) => setWeeks(e.target.value)} /></FormField>
              <FormField label="Hours per week"><Input type="number" min={1} max={60} value={hours} onChange={(e) => setHours(e.target.value)} /></FormField>
            </div>
            <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={draft.isPending} disabled={!goal.trim()}>Draft plan</Button></div>
          </form>
        ) : (
          <div className="grid gap-3">
            <p className="font-medium">{draft.data.plan.title}</p>
            {draft.data.plan.description && <p className="text-sm text-muted-foreground">{draft.data.plan.description}</p>}
            <ul className="grid max-h-72 gap-1 overflow-y-auto rounded-lg border p-2">
              {draft.data.plan.sessions.map((s, i) => (
                <li key={i} className="flex justify-between gap-2 text-sm"><span className="truncate">{s.title}</span><span className="shrink-0 text-caption text-muted-foreground">{formatInZone(s.scheduled_at, prefs)} · {s.duration_minutes} min</span></li>
              ))}
            </ul>
            <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => draft.reset()}>Start over</Button><Button loading={save.isPending} onClick={() => save.mutate()}>Create plan with {draft.data.plan.sessions.length} sessions</Button></div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function PlansView({ prefs }: { prefs: Preferences }) {
  const goals = goalsRes.useList();
  const plans = plansRes.useList();
  const skills = skillsRes.useList();
  const createGoal = goalsRes.useCreate();
  const updateGoal = goalsRes.useUpdate({ silent: false });
  const removeGoal = goalsRes.useRemove();
  const createPlan = plansRes.useCreate();
  const removePlan = plansRes.useRemove();
  const ai = useAIStatus();
  const [goalDialog, setGoalDialog] = useState<LearningGoal | null | undefined>(undefined);
  const [planDialog, setPlanDialog] = useState(false);
  const [aiDialog, setAiDialog] = useState(false);
  const skillOptions = (skills.data?.items ?? []).map((s) => ({ value: s.id, label: s.name }));
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <div className="grid gap-0.5"><CardTitle>Goals</CardTitle><CardDescription>What you're working toward</CardDescription></div>
          <Button size="sm" onClick={() => setGoalDialog(null)}><Plus /> Goal</Button>
        </CardHeader>
        <CardContent className="grid gap-3">
          {goals.isLoading ? <ListSkeleton /> : !goals.data?.items.length ? <EmptyState compact icon={Target} title="No goals yet" /> : goals.data.items.map((g) => (
            <div key={g.id} className="group grid gap-1.5 rounded-lg border p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="grid"><span className="text-sm font-medium">{g.title}</span><span className="text-caption text-muted-foreground capitalize">{g.status}{g.target_date ? ` · by ${formatDay(g.target_date, prefs.date_format)}` : ""}</span></div>
                <div className="flex sm:opacity-0 sm:group-hover:opacity-100">
                  <Button variant="ghost" size="icon-sm" aria-label={`Edit ${g.title}`} onClick={() => setGoalDialog(g)}><Pencil /></Button>
                  <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${g.title}`}><Trash2 /></Button>} title="Delete this goal?" description={g.title} confirmLabel="Delete" destructive onConfirm={() => removeGoal.mutate(g.id)} />
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Progress value={g.progress} label={`${g.title} progress`} tone={g.status === "completed" ? "success" : "primary"} />
                <input type="range" min={0} max={100} step={5} value={g.progress} aria-label={`Set progress for ${g.title}`} onChange={(e) => updateGoal.mutate({ id: g.id, progress: Number(e.target.value) })} className="w-24 accent-[var(--primary)]" />
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <div className="grid gap-0.5"><CardTitle>Study plans</CardTitle><CardDescription>Sessions grouped into a plan</CardDescription></div>
          <div className="flex gap-1">
            {ai.data?.configured && <Button size="sm" variant="secondary" onClick={() => setAiDialog(true)}><Sparkles /> AI plan</Button>}
            <Button size="sm" onClick={() => setPlanDialog(true)}><Plus /> Plan</Button>
          </div>
        </CardHeader>
        <CardContent className="grid gap-3">
          {plans.isLoading ? <ListSkeleton /> : !plans.data?.items.length ? <EmptyState compact icon={BookOpen} title="No study plans yet" /> : plans.data.items.map((p) => (
            <div key={p.id} className="group grid gap-1.5 rounded-lg border p-3">
              <div className="flex items-start justify-between gap-2">
                <span className="text-sm font-medium">{p.title}</span>
                <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" className="sm:opacity-0 sm:group-hover:opacity-100" aria-label={`Delete ${p.title}`}><Trash2 /></Button>} title="Delete this plan?" description="Its sessions are deleted too." confirmLabel="Delete" destructive onConfirm={() => removePlan.mutate(p.id)} />
              </div>
              <Progress value={p.session_count ? (p.completed_sessions / p.session_count) * 100 : 0} label={`${p.title} progress`} />
              <span className="text-caption text-muted-foreground">{p.completed_sessions}/{p.session_count} sessions done{p.end_date ? ` · ends ${formatDay(p.end_date, prefs.date_format)}` : ""}</span>
            </div>
          ))}
        </CardContent>
      </Card>
      {goalDialog !== undefined && (
        <RecordDialog
          title={goalDialog ? "Edit goal" : "New learning goal"}
          timezone={prefs.timezone}
          initial={goalDialog ?? { status: "active", progress: 0 }}
          fields={[
            { name: "title", label: "Goal", required: true, placeholder: "e.g. Pass the Azure Data Engineer exam" },
            { name: "description", label: "Description", type: "textarea" },
            { name: "skill_id", label: "Skill", type: "select", options: skillOptions, half: true },
            { name: "target_date", label: "Target date", type: "date", half: true },
            { name: "status", label: "Status", type: "select", required: true, half: true, options: [{ value: "active", label: "Active" }, { value: "paused", label: "Paused" }, { value: "completed", label: "Completed" }] },
            { name: "progress", label: "Progress %", type: "number", min: 0, max: 100, half: true },
          ]}
          onClose={() => setGoalDialog(undefined)}
          onSubmit={(v) => (goalDialog ? updateGoal.mutateAsync({ id: goalDialog.id, ...v, progress: v.progress ?? 0 }) : createGoal.mutateAsync({ ...v, progress: v.progress ?? 0 }))}
        />
      )}
      {planDialog && (
        <RecordDialog
          title="New study plan"
          timezone={prefs.timezone}
          fields={[
            { name: "title", label: "Plan name", required: true },
            { name: "description", label: "Description", type: "textarea" },
            { name: "skill_id", label: "Skill", type: "select", options: skillOptions, half: true },
            { name: "goal_id", label: "Goal", type: "select", options: (goals.data?.items ?? []).map((g) => ({ value: g.id, label: g.title })), half: true },
            { name: "start_date", label: "Start", type: "date", half: true },
            { name: "end_date", label: "End", type: "date", half: true },
          ]}
          onClose={() => setPlanDialog(false)}
          onSubmit={(v) => createPlan.mutateAsync(v)}
        />
      )}
      {aiDialog && <AIPlanDialog prefs={prefs} onClose={() => setAiDialog(false)} />}
    </div>
  );
}

function SessionsView({ prefs, onComplete }: { prefs: Preferences; onComplete: (s: StudySession) => void }) {
  const [show, setShow] = useState<"upcoming" | "done">("upcoming");
  const list = sessionsRes.useList(show === "upcoming" ? { completed: false } : { completed: true, sort: "recent" });
  const create = sessionsRes.useCreate();
  const plans = plansRes.useList();
  const skills = skillsRes.useList();
  const [adding, setAdding] = useState(false);
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Segmented label="Sessions" value={show} onChange={setShow} options={[{ value: "upcoming", label: "To do" }, { value: "done", label: "Completed" }]} />
        <Button onClick={() => setAdding(true)}><Plus /> Session</Button>
      </div>
      {list.isLoading ? <ListSkeleton rows={5} /> : !list.data?.items.length ? (
        <EmptyState icon={BookOpen} title={show === "upcoming" ? "No sessions planned" : "No completed sessions yet"} description="Schedule study time and LifeOS will remind you when it starts." />
      ) : (
        <ul className="-mx-2 grid">{list.data.items.map((s) => <SessionItem key={s.id} s={s} prefs={prefs} onComplete={onComplete} />)}</ul>
      )}
      {adding && (
        <RecordDialog
          title="Schedule a study session"
          timezone={prefs.timezone}
          initial={{ duration_minutes: 45 }}
          fields={[
            { name: "title", label: "Topic", required: true, placeholder: "e.g. SQL joins" },
            { name: "scheduled_at", label: "When", type: "datetime", half: true, hint: "Leave empty for an unscheduled session" },
            { name: "duration_minutes", label: "Minutes", type: "number", min: 5, max: 600, half: true },
            { name: "skill_id", label: "Skill", type: "select", options: (skills.data?.items ?? []).map((s) => ({ value: s.id, label: s.name })), half: true },
            { name: "plan_id", label: "Plan", type: "select", options: (plans.data?.items ?? []).map((p) => ({ value: p.id, label: p.title })), half: true },
            { name: "completed", label: "Already done", type: "checkbox" },
          ]}
          onClose={() => setAdding(false)}
          onSubmit={(v) => create.mutateAsync({ ...v, duration_minutes: v.duration_minutes ?? 30 })}
        />
      )}
    </div>
  );
}

function PracticeView({ prefs }: { prefs: Preferences }) {
  const [difficulty, setDifficulty] = useState("");
  const list = practiceRes.useList({ difficulty: difficulty || undefined });
  const create = practiceRes.useCreate();
  const update = practiceRes.useUpdate({ silent: false });
  const remove = practiceRes.useRemove();
  const skills = skillsRes.useList();
  const [editing, setEditing] = useState<PracticeRecord | null | undefined>(undefined);
  const DIFF = { easy: "success", medium: "warning", hard: "destructive" } as const;
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Segmented label="Difficulty" value={difficulty} onChange={setDifficulty} options={[{ value: "", label: "All" }, { value: "easy", label: "Easy" }, { value: "medium", label: "Medium" }, { value: "hard", label: "Hard" }]} />
        <Button onClick={() => setEditing(null)}><Plus /> Record practice</Button>
      </div>
      {list.isLoading ? <ListSkeleton rows={5} /> : !list.data?.items.length ? (
        <EmptyState icon={Dumbbell} title="No practice recorded" description="Log problems you solve, the time spent and lessons learned." />
      ) : (
        <ul className="grid gap-2">
          {list.data.items.map((p) => (
            <li key={p.id} className="group grid gap-1 rounded-xl border bg-surface p-3 shadow-card">
              <div className="flex items-start gap-2">
                <div className="grid min-w-0 flex-1">
                  <span className="truncate text-sm font-medium">{p.url ? <a href={p.url} target="_blank" rel="noopener noreferrer" className="hover:underline">{p.title}</a> : p.title}</span>
                  <span className="text-caption text-muted-foreground">{formatDay(p.practiced_on, prefs.date_format)}{p.topic ? ` · ${p.topic}` : ""}{p.time_spent_minutes ? ` · ${p.time_spent_minutes} min` : ""}</span>
                </div>
                <Badge variant={DIFF[p.difficulty]} className="capitalize">{p.difficulty}</Badge>
                <Badge variant="outline" className="capitalize">{p.status}</Badge>
                <div className="flex sm:opacity-0 sm:group-hover:opacity-100">
                  <Button variant="ghost" size="icon-sm" aria-label={`Edit ${p.title}`} onClick={() => setEditing(p)}><Pencil /></Button>
                  <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${p.title}`}><Trash2 /></Button>} title="Delete this record?" description={p.title} confirmLabel="Delete" destructive onConfirm={() => remove.mutate(p.id)} />
                </div>
              </div>
              {p.mistakes && <p className="text-caption"><span className="font-medium">Lesson:</span> {p.mistakes}</p>}
            </li>
          ))}
        </ul>
      )}
      {editing !== undefined && (
        <RecordDialog
          title={editing ? "Edit practice" : "Record practice"}
          timezone={prefs.timezone}
          initial={editing ?? { difficulty: "medium", status: "solved" }}
          fields={[
            { name: "title", label: "Problem or exercise", required: true },
            { name: "topic", label: "Topic", half: true },
            { name: "skill_id", label: "Skill", type: "select", half: true, options: (skills.data?.items ?? []).map((s) => ({ value: s.id, label: s.name })) },
            { name: "difficulty", label: "Difficulty", type: "select", required: true, half: true, options: [{ value: "easy", label: "Easy" }, { value: "medium", label: "Medium" }, { value: "hard", label: "Hard" }] },
            { name: "status", label: "Status", type: "select", required: true, half: true, options: [{ value: "todo", label: "To do" }, { value: "attempted", label: "Attempted" }, { value: "solved", label: "Solved" }, { value: "review", label: "Needs review" }] },
            { name: "time_spent_minutes", label: "Minutes spent", type: "number", min: 0, half: true },
            { name: "practiced_on", label: "Date", type: "date", half: true },
            { name: "url", label: "Link", type: "url" },
            { name: "mistakes", label: "Mistakes & lessons learned", type: "textarea" },
            { name: "notes", label: "Notes", type: "textarea" },
          ]}
          onClose={() => setEditing(undefined)}
          onSubmit={(v) => (editing ? update.mutateAsync({ id: editing.id, ...v }) : create.mutateAsync(v))}
        />
      )}
    </div>
  );
}

const TABS = [
  { value: "overview", label: "Overview" },
  { value: "skills", label: "Skills" },
  { value: "plans", label: "Goals & plans" },
  { value: "sessions", label: "Sessions" },
  { value: "practice", label: "Practice" },
  { value: "career", label: "Career" },
  { value: "interview", label: "Interview prep" },
];

export function LearningPage() {
  const prefs = usePreferences();
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.value === params.get("tab")) ? (params.get("tab") as string) : "overview";
  const [completing, setCompleting] = useState<StudySession | null>(null);
  const goTo = (t: string) => setParams({ tab: t }, { replace: true });
  return (
    <>
      <PageHeader title="Learning & Career" description="Build skills, keep a study rhythm and manage your job search, all from your own records." />
      {!prefs.data ? <ListSkeleton rows={6} /> : (
        <Tabs value={tab} onValueChange={goTo}>
          <TabsList className="max-w-full justify-start overflow-x-auto">{TABS.map((t) => <TabsTrigger key={t.value} value={t.value}>{t.label}</TabsTrigger>)}</TabsList>
          <TabsContent value="overview"><Overview prefs={prefs.data} onComplete={setCompleting} goTo={goTo} /></TabsContent>
          <TabsContent value="skills"><SkillsView prefs={prefs.data} /></TabsContent>
          <TabsContent value="plans"><PlansView prefs={prefs.data} /></TabsContent>
          <TabsContent value="sessions"><SessionsView prefs={prefs.data} onComplete={setCompleting} /></TabsContent>
          <TabsContent value="practice"><PracticeView prefs={prefs.data} /></TabsContent>
          <TabsContent value="career"><CareerView prefs={prefs.data} /></TabsContent>
          <TabsContent value="interview"><InterviewView prefs={prefs.data} /></TabsContent>
        </Tabs>
      )}
      {completing && <CompleteSessionDialog session={completing} onClose={() => setCompleting(null)} />}
    </>
  );
}
