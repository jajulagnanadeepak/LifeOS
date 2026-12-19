import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlarmClock, BellRing, BookOpen, CalendarDays, CheckCircle2, Flag, Sparkles, Star, Wallet, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";
import { Markdown } from "@/components/common/Markdown";
import { Progress } from "@/components/common/Progress";
import { Stat } from "@/components/common/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { ListSkeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePreferences } from "@/features/settings/api";
import { useAIStatus } from "@/hooks/use-capabilities";
import { useInvalidate } from "@/lib/resource";
import { api } from "@/services/api";
import type { DailyBriefing, Preferences, Task, WeeklyReview } from "@/types/api";
import { formatDay, formatInZone, formatMoney, relativeDay } from "@/utils/format";
import { useSaveTask } from "../tasks/api";

function Section({ title, icon: Icon, children, count }: { title: string; icon: typeof Flag; children: ReactNode; count: number }) {
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><Icon className="size-4 text-muted-foreground" /> {title} <span className="text-caption font-normal text-muted-foreground">{count}</span></CardTitle></CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

function TaskLine({ t, today, prefs, onDismiss }: { t: Task; today: string; prefs: Preferences; onDismiss?: () => void }) {
  const save = useSaveTask();
  return (
    <li className="flex items-center gap-3 py-1.5">
      <Checkbox checked={t.status === "completed"} onCheckedChange={(v) => save.mutate({ id: t.id, status: v === true ? "completed" : "not_started" })} aria-label={`Complete "${t.title}"`} />
      <Link to={`/my-day?task=${t.id}`} className="min-w-0 flex-1 truncate text-sm hover:underline">{t.title}</Link>
      {t.due_date && <span className="shrink-0 text-caption text-muted-foreground">{relativeDay(t.due_date, today, prefs.date_format)}</span>}
      {onDismiss && <Button variant="ghost" size="icon-sm" aria-label={`Hide "${t.title}" for today`} onClick={onDismiss}><X /></Button>}
    </li>
  );
}

function AISummary({ kind }: { kind: "daily" | "weekly" }) {
  const status = useAIStatus();
  const [text, setText] = useState<string | null>(null);
  const gen = useMutation({
    mutationFn: () => api.post<{ text: string }>(`/ai/briefing-summary?kind=${kind}`),
    onSuccess: (r) => setText(r.text),
    onError: (e) => toast.error(e.message),
  });
  if (!status.data?.configured || !status.data.personal_data_allowed) return null;
  return (
    <Card className="border-primary/30">
      <CardContent className="grid gap-2 pt-4">
        {text ? (
          <>
            <Markdown>{text}</Markdown>
            <p className="text-caption text-muted-foreground">AI summary of the records shown on this page.</p>
          </>
        ) : (
          <Button variant="subtle" className="w-fit" loading={gen.isPending} onClick={() => gen.mutate()}><Sparkles /> Summarise with AI</Button>
        )}
      </CardContent>
    </Card>
  );
}

function Daily({ prefs }: { prefs: Preferences }) {
  const qc = useQueryClient();
  const invalidate = useInvalidate();
  const b = useQuery({ queryKey: ["briefing", "daily"], queryFn: () => api.get<DailyBriefing>("/briefing/daily") });
  const dismiss = useMutation({ mutationFn: (key: string) => api.post("/briefing/dismiss", { item_key: key }), onSuccess: () => void qc.invalidateQueries({ queryKey: ["briefing"] }) });
  const doneReminder = useMutation({ mutationFn: (id: string) => api.patch(`/reminders/${id}`, { is_done: true }), onSuccess: () => invalidate(["reminders"]) });
  if (b.isLoading) return <ListSkeleton rows={8} />;
  const d = b.data;
  if (!d) return null;
  const nothing = Object.values(d.counts).every((n) => n === 0);
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">{formatDay(d.date, "EEEE, MMMM d")}</p>
      <AISummary kind="daily" />
      {nothing ? (
        <EmptyState icon={CheckCircle2} title="A clear day" description="Nothing is scheduled, due or overdue. Plan something meaningful, or enjoy the space." action={<Button asChild variant="secondary"><Link to="/my-day">Plan tasks</Link></Button>} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Section title="Today's calendar" icon={CalendarDays} count={d.events.length}>
            {!d.events.length ? <p className="text-caption text-muted-foreground">No events today.</p> : (
              <ul className="grid gap-1.5">{d.events.map((e) => <li key={e.id} className="flex justify-between gap-2 text-sm"><span className="truncate">{e.title}</span><span className="shrink-0 text-caption text-muted-foreground">{e.all_day ? "All day" : formatInZone(e.start, prefs, false)}</span></li>)}</ul>
            )}
          </Section>
          <Section title="Due today & overdue" icon={AlarmClock} count={d.due_today.length + d.overdue_tasks.length}>
            {!d.due_today.length && !d.overdue_tasks.length ? <p className="text-caption text-muted-foreground">Nothing due.</p> : (
              <ul>{[...d.overdue_tasks, ...d.due_today].map((t) => <TaskLine key={t.id} t={t} today={d.date} prefs={prefs} />)}</ul>
            )}
          </Section>
          <Section title="Important" icon={Star} count={d.important_tasks.length}>
            {!d.important_tasks.length ? <p className="text-caption text-muted-foreground">No other high-priority tasks.</p> : (
              <ul>{d.important_tasks.map((t) => <TaskLine key={t.id} t={t} today={d.date} prefs={prefs} onDismiss={() => dismiss.mutate(`task:${t.id}`)} />)}</ul>
            )}
          </Section>
          <Section title="Coming up this week" icon={Flag} count={d.upcoming_deadlines.length}>
            {!d.upcoming_deadlines.length ? <p className="text-caption text-muted-foreground">No deadlines in the next 7 days.</p> : (
              <ul className="grid gap-1">
                {d.upcoming_deadlines.map((x) => (
                  <li key={x.key} className="flex items-center gap-2 text-sm">
                    <Link to={x.url} className="min-w-0 flex-1 truncate hover:underline">{x.title}</Link>
                    <span className="shrink-0 text-caption text-muted-foreground">{relativeDay(x.date, d.date, prefs.date_format)}</span>
                    <Button variant="ghost" size="icon-sm" aria-label={`Hide "${x.title}" for today`} onClick={() => dismiss.mutate(x.key)}><X /></Button>
                  </li>
                ))}
              </ul>
            )}
          </Section>
          {d.reminders.length > 0 && (
            <Section title="Reminders" icon={BellRing} count={d.reminders.length}>
              <ul className="grid gap-1">
                {d.reminders.map((r) => (
                  <li key={r.id} className="flex items-center gap-3 text-sm">
                    <Checkbox checked={r.is_done} onCheckedChange={() => doneReminder.mutate(r.id)} aria-label={`Mark "${r.title}" done`} />
                    <span className="min-w-0 flex-1 truncate">{r.title}</span>
                    <span className="text-caption text-muted-foreground">{formatInZone(r.remind_at, prefs)}</span>
                  </li>
                ))}
              </ul>
            </Section>
          )}
          {d.study_sessions.length > 0 && (
            <Section title="Learning" icon={BookOpen} count={d.study_sessions.length}>
              <ul className="grid gap-1">{d.study_sessions.map((s) => <li key={s.id} className="flex justify-between text-sm"><Link to="/learning?tab=sessions" className="truncate hover:underline">{s.title}</Link><span className="text-caption text-muted-foreground">{s.duration_minutes} min</span></li>)}</ul>
            </Section>
          )}
        </div>
      )}
    </div>
  );
}

function Weekly({ prefs }: { prefs: Preferences }) {
  const w = useQuery({ queryKey: ["briefing", "weekly"], queryFn: () => api.get<WeeklyReview>("/briefing/weekly") });
  if (w.isLoading) return <ListSkeleton rows={8} />;
  const d = w.data;
  if (!d) return null;
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">{formatDay(d.week_start, prefs.date_format)} – {formatDay(d.week_end, prefs.date_format)}</p>
      <AISummary kind="weekly" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon={CheckCircle2} label="Tasks completed" value={d.tasks_completed} hint={`${d.tasks_created} created`} />
        <Stat icon={AlarmClock} label="Focus minutes" value={d.focus_minutes} />
        <Stat icon={BookOpen} label="Study" value={`${d.study_minutes} min`} hint={`${d.study_sessions} sessions · ${d.practice_count} practice`} />
        <Stat icon={Wallet} label={`Spent (${d.expenses.currency})`} value={formatMoney(d.expenses.expense, d.expenses.currency)} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Completed" icon={CheckCircle2} count={d.tasks_completed}>
          {!d.tasks_completed_list.length ? <p className="text-caption text-muted-foreground">No tasks completed this week.</p> : <ul className="grid gap-1">{d.tasks_completed_list.map((t) => <li key={t.id} className="truncate text-sm text-muted-foreground line-through">{t.title}</li>)}</ul>}
        </Section>
        <Section title="Still open" icon={AlarmClock} count={d.tasks_unfinished.length}>
          {!d.tasks_unfinished.length ? <p className="text-caption text-muted-foreground">Nothing left over.</p> : <ul>{d.tasks_unfinished.map((t) => <TaskLine key={t.id} t={t} today={d.week_end} prefs={prefs} />)}</ul>}
        </Section>
        <Section title="Next week's priorities" icon={Flag} count={d.upcoming_priorities.length}>
          {!d.upcoming_priorities.length ? <p className="text-caption text-muted-foreground">Nothing due next week yet.</p> : <ul>{d.upcoming_priorities.map((t) => <TaskLine key={t.id} t={t} today={d.week_end} prefs={prefs} />)}</ul>}
        </Section>
        <Section title="Skills" icon={BookOpen} count={d.skills.length}>
          {!d.skills.length ? <p className="text-caption text-muted-foreground">Add skills in Learning to track progress.</p> : <div className="grid gap-2">{d.skills.map((s) => <div key={s.name} className="grid gap-1"><div className="flex justify-between text-sm"><span>{s.name}</span><span className="text-caption text-muted-foreground">{s.current_level}/{s.target_level}</span></div><Progress value={s.progress} label={s.name} /></div>)}</div>}
        </Section>
        {d.expenses.top_categories.length > 0 && (
          <Section title="Top spending" icon={Wallet} count={d.expenses.top_categories.length}>
            <ul className="grid gap-1">{d.expenses.top_categories.map((c) => <li key={c.category} className="flex justify-between text-sm capitalize"><span>{c.category}</span><span className="tabular-nums">{formatMoney(c.total, d.expenses.currency)}</span></li>)}</ul>
          </Section>
        )}
      </div>
    </div>
  );
}

export function BriefingPage() {
  const prefs = usePreferences();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "weekly" ? "weekly" : "daily";
  return (
    <>
      <PageHeader
        title="Briefing"
        description="Your day and week at a glance, built only from your own records."
        actions={<Button asChild variant="secondary"><Link to="/settings?tab=notifications">Automatic briefings</Link></Button>}
      />
      {!prefs.data ? <ListSkeleton rows={6} /> : (
        <Tabs value={tab} onValueChange={(v) => setParams({ tab: v }, { replace: true })}>
          <TabsList><TabsTrigger value="daily">Daily briefing</TabsTrigger><TabsTrigger value="weekly">Weekly review</TabsTrigger></TabsList>
          <TabsContent value="daily"><Daily prefs={prefs.data} /></TabsContent>
          <TabsContent value="weekly"><Weekly prefs={prefs.data} /></TabsContent>
        </Tabs>
      )}
    </>
  );
}
