import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertCircle,
  BellRing,
  Bot,
  CalendarDays,
  CalendarPlus,
  CheckCircle2,
  CheckSquare,
  CircleDashed,
  FileText,
  Flame,
  GraduationCap,
  LayoutGrid,
  Newspaper,
  NotebookPen,
  Sparkles,
  Upload,
  Wallet,
} from "lucide-react";
import { lazy, Suspense, type ReactNode } from "react";
import { Link } from "react-router";
import { ProgressRing } from "@/components/common/Progress";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { EmptyState } from "@/components/ui/empty-state";
import { ListSkeleton, Skeleton } from "@/components/ui/skeleton";
import { usePreferences, useUpdatePreferences } from "@/features/settings/api";
import { useAIStatus } from "@/hooks/use-capabilities";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";
import { qk } from "@/services/query-client";
import { useAuthStore } from "@/stores/auth";
import { useUiStore } from "@/stores/ui";
import type { CalendarItem, DashboardSummary, DashboardWidget, DocumentItem, LearningOverview, Page, Preferences } from "@/types/api";
import { formatDay, formatInZone, formatMoney, greeting, relativeDay, timeAgo } from "@/utils/format";
import { TaskRow } from "../tasks/TaskRow";

const ExpenseChart = lazy(() => import("./ExpenseChart").then((m) => ({ default: m.ExpenseChart })));

const WIDGETS: { id: DashboardWidget; label: string }[] = [
  { id: "tasks", label: "Today's priorities" },
  { id: "calendar", label: "Upcoming events" },
  { id: "reminders", label: "Reminders" },
  { id: "notes", label: "Recent notes" },
  { id: "documents", label: "Recent documents" },
  { id: "learning", label: "Learning progress" },
  { id: "expenses", label: "Monthly spending" },
  { id: "activity", label: "Recent activity" },
];

function Widget({ title, description, action, children, className }: { title: string; description?: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <Card className={cn("flex flex-col", className)}>
      <CardHeader>
        <div className="grid gap-0.5">
          <CardTitle>{title}</CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
        </div>
        {action}
      </CardHeader>
      <CardContent className="flex-1">{children}</CardContent>
    </Card>
  );
}

function overviewLine(d: DashboardSummary, prefs: Preferences, nextEvent?: CalendarItem): string {
  const parts: string[] = [];
  if (d.tasks_due_today_count) parts.push(`${d.tasks_due_today_count} task${d.tasks_due_today_count > 1 ? "s" : ""} due today`);
  if (d.tasks_overdue_count) parts.push(`${d.tasks_overdue_count} overdue`);
  if (nextEvent) parts.push(`next up: ${nextEvent.title}${nextEvent.all_day ? "" : ` at ${formatInZone(nextEvent.start, prefs, false)}`}`);
  else if (d.upcoming_reminders[0]) parts.push(`next reminder ${formatInZone(d.upcoming_reminders[0].remind_at, prefs)}`);
  if (!parts.length) return d.tasks_open_count ? "Nothing due today. A good moment to plan ahead." : "Your workspace is ready. Start by capturing something with Quick add.";
  return `You have ${parts.join(", ")}.`;
}

function DailyProgress({ d }: { d: DashboardSummary }) {
  const done = d.tasks_completed_today_count;
  const total = done + d.tasks_due_today_count + d.tasks_overdue_count;
  const pct = total ? (done / total) * 100 : 0;
  return (
    <Card className="flex items-center gap-4 p-4">
      <div className="relative">
        <ProgressRing value={pct} label={`${done} of ${total} done today`} />
        <span className="absolute inset-0 grid place-items-center text-sm font-semibold tabular-nums">{Math.round(pct)}%</span>
      </div>
      <div className="grid gap-0.5">
        <p className="text-sm font-medium">Today's progress</p>
        <p className="text-caption text-muted-foreground">
          {total ? `${done} of ${total} done` : "No tasks planned for today"}
          {d.tasks_overdue_count ? <span className="text-destructive"> · {d.tasks_overdue_count} overdue</span> : null}
        </p>
        <Link to="/briefing" className="text-caption text-primary hover:underline">Open daily briefing</Link>
      </div>
    </Card>
  );
}

export function DashboardPage() {
  const user = useAuthStore((s) => s.user);
  const prefs = usePreferences();
  const updatePrefs = useUpdatePreferences({ silent: true });
  const openQuickAdd = useUiStore((s) => s.openQuickAdd);
  const summary = useQuery({ queryKey: qk.dashboard, queryFn: () => api.get<DashboardSummary>("/dashboard/summary") });
  const ai = useAIStatus();

  const d = summary.data;
  const p = prefs.data;
  const hidden = new Set(p?.hidden_dashboard_widgets ?? []);
  const show = (id: DashboardWidget) => !hidden.has(id);
  const events = useQuery({ queryKey: ["calendar", "upcoming", "home"], queryFn: () => api.get<CalendarItem[]>("/events/upcoming", { days: 7, limit: 5 }), enabled: show("calendar") || true });
  const docs = useQuery({ queryKey: ["documents", "list", { home: true }], queryFn: () => api.get<Page<DocumentItem>>("/documents", { limit: 5 }), enabled: show("documents") });
  const learning = useQuery({ queryKey: ["learning-overview"], queryFn: () => api.get<LearningOverview>("/learning/overview"), enabled: show("learning") });

  const toggleWidget = (id: DashboardWidget, visible: boolean) => {
    const next = new Set(hidden);
    if (visible) next.delete(id);
    else next.add(id);
    updatePrefs.mutate({ hidden_dashboard_widgets: [...next] });
  };

  const firstName = user?.full_name.split(" ")[0] ?? "";
  const loading = summary.isLoading || prefs.isLoading;
  const currencyTotals = d?.expenses_this_month.totals ?? [];
  const mainCurrency = currencyTotals[0]?.currency ?? p?.default_currency ?? "USD";
  const chartData = (d?.expenses_this_month.by_category ?? []).filter((c) => c.currency === mainCurrency).slice(0, 5).map((c) => ({ category: c.category, total: Number(c.total) }));
  const activity = d
    ? [
        ...d.recently_completed_tasks.map((t) => ({ id: t.id, text: `Completed “${t.title}”`, at: t.completed_at ?? t.updated_at })),
        ...d.recent_notes.map((n) => ({ id: n.id, text: `${n.kind === "idea" ? "Captured idea" : "Wrote note"} “${n.title}”`, at: n.created_at })),
      ]
        .sort((a, b) => b.at.localeCompare(a.at))
        .slice(0, 6)
    : [];

  if (summary.isError) {
    return (
      <EmptyState
        icon={AlertCircle}
        title="Couldn't load your dashboard"
        description={summary.error.message}
        action={<Button variant="secondary" onClick={() => void summary.refetch()}>Try again</Button>}
      />
    );
  }

  return (
    <div className="grid gap-6">
      <section className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between" aria-labelledby="welcome">
        <div className="grid gap-1">
          {d ? <p className="text-caption font-medium tracking-wide text-muted-foreground uppercase">{formatDay(d.today, "EEEE, MMMM d")}</p> : <Skeleton className="h-4 w-40" />}
          <h1 id="welcome" className="text-display font-semibold">
            {p ? greeting(p.timezone) : "Hello"}
            {firstName && `, ${firstName}`}
          </h1>
          {d && p ? <p className="text-sm text-muted-foreground">{overviewLine(d, p, events.data?.[0])}</p> : <Skeleton className="h-4 w-64" />}
        </div>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="secondary" size="sm" disabled={!p}><LayoutGrid /> Customize</Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent className="w-56">
            <DropdownMenuLabel>Show on Home</DropdownMenuLabel>
            {WIDGETS.map((w) => (
              <DropdownMenuCheckboxItem key={w.id} checked={show(w.id)} onCheckedChange={(v) => toggleWidget(w.id, v === true)} onSelect={(e) => e.preventDefault()}>
                {w.label}
              </DropdownMenuCheckboxItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </section>

      <section aria-label="Today" className="grid gap-3 md:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        {d ? <DailyProgress d={d} /> : <Skeleton className="h-24 rounded-xl" />}
        <Card className="grid gap-3 p-4">
          <button
            type="button"
            onClick={() => openQuickAdd()}
            className="focus-ring flex h-11 items-center gap-2 rounded-lg border bg-surface-2 px-3 text-left text-sm text-muted-foreground hover:border-muted-foreground/40"
          >
            <Sparkles className="size-4 text-primary" aria-hidden />
            {ai.data?.configured ? "Capture anything: “Lunch with Sam Friday 1pm”…" : "Capture a task, note, event, expense or link…"}
          </button>
          <div className="flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none]" aria-label="Quick actions">
            <Button variant="secondary" size="sm" onClick={() => openQuickAdd("task")}><CheckSquare /> Task</Button>
            <Button variant="secondary" size="sm" onClick={() => openQuickAdd("event")}><CalendarPlus /> Event</Button>
            <Button variant="secondary" size="sm" onClick={() => openQuickAdd("note")}><NotebookPen /> Note</Button>
            <Button variant="secondary" size="sm" onClick={() => openQuickAdd("expense")}><Wallet /> Expense</Button>
            <Button asChild variant="secondary" size="sm"><Link to="/vault?tab=documents"><Upload /> Upload</Link></Button>
            <Button asChild variant="secondary" size="sm"><Link to="/assistant"><Bot /> Ask AI</Link></Button>
          </div>
        </Card>
      </section>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {show("tasks") && (
          <Widget
            title="Today's priorities"
            description={d ? `${d.tasks_open_count} open in total` : undefined}
            action={<Button asChild variant="ghost" size="sm"><Link to="/my-day">View all</Link></Button>}
          >
            {loading || !p ? (
              <ListSkeleton rows={4} />
            ) : d?.tasks_due_today.length ? (
              <ul className="-mx-2 grid">
                {d.tasks_due_today.map((t) => <TaskRow key={t.id} task={t} dateFormat={p.date_format} today={d.today} compact />)}
              </ul>
            ) : (
              <EmptyState compact icon={CheckSquare} title="Nothing due today" description={d?.tasks_overdue_count ? `${d.tasks_overdue_count} overdue task(s) are waiting in My Day.` : "Tasks with today's due date show up here."} action={<Button size="sm" variant="subtle" onClick={() => openQuickAdd("task")}>Add a task</Button>} />
            )}
          </Widget>
        )}

        {show("calendar") && (
          <Widget title="Coming up" description="Next 7 days" action={<Button asChild variant="ghost" size="sm"><Link to="/calendar">Calendar</Link></Button>}>
            {events.isLoading || !p ? (
              <ListSkeleton />
            ) : events.data?.length ? (
              <ul className="grid gap-2.5">
                {events.data.map((e) => (
                  <li key={e.id} className="flex items-center gap-3">
                    <CalendarDays className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                    <span className="min-w-0 flex-1 truncate text-sm">{e.title}</span>
                    <span className="shrink-0 text-caption text-muted-foreground tabular-nums">{e.all_day ? relativeDay(e.start, d?.today ?? e.start, p.date_format) : formatInZone(e.start, p)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState compact icon={CalendarDays} title="No upcoming events" action={<Button size="sm" variant="subtle" onClick={() => openQuickAdd("event")}>Add an event</Button>} />
            )}
          </Widget>
        )}

        {show("reminders") && (
          <Widget title="Reminders" action={<Button asChild variant="ghost" size="sm"><Link to="/my-day">Manage</Link></Button>}>
            {loading || !p ? (
              <ListSkeleton />
            ) : d?.upcoming_reminders.length ? (
              <ul className="grid gap-2.5">
                {d.upcoming_reminders.map((r) => (
                  <li key={r.id} className="flex items-center gap-3">
                    <BellRing className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                    <span className="min-w-0 flex-1 truncate text-sm">{r.title}</span>
                    <span className="shrink-0 text-caption text-muted-foreground tabular-nums">{formatInZone(r.remind_at, p)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState compact icon={BellRing} title="No upcoming reminders" action={<Button size="sm" variant="subtle" onClick={() => openQuickAdd("reminder")}>Set a reminder</Button>} />
            )}
          </Widget>
        )}

        {show("notes") && (
          <Widget title="Recent notes" action={<Button asChild variant="ghost" size="sm"><Link to="/vault">Open vault</Link></Button>}>
            {loading ? (
              <ListSkeleton />
            ) : d?.recent_notes.length ? (
              <ul className="grid gap-1">
                {d.recent_notes.map((n) => (
                  <li key={n.id}>
                    <Link to={n.kind === "idea" ? `/vault?tab=ideas` : `/vault?note=${n.id}`} className="focus-ring -mx-2 flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-muted/60">
                      {n.kind === "idea" ? <CircleDashed className="size-4 text-warning" aria-label="Idea" /> : <NotebookPen className="size-4 text-muted-foreground" aria-label="Note" />}
                      <span className="min-w-0 flex-1 truncate text-sm">{n.title}</span>
                      <span className="shrink-0 text-caption text-muted-foreground">{timeAgo(n.updated_at)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState compact icon={NotebookPen} title="No notes yet" action={<Button size="sm" variant="subtle" onClick={() => openQuickAdd("note")}>Write a note</Button>} />
            )}
          </Widget>
        )}

        {show("documents") && (
          <Widget title="Recent documents" action={<Button asChild variant="ghost" size="sm"><Link to="/vault?tab=documents">All</Link></Button>}>
            {docs.isLoading ? (
              <ListSkeleton />
            ) : docs.data?.items.length ? (
              <ul className="grid gap-1">
                {docs.data.items.map((doc) => (
                  <li key={doc.id}>
                    <Link to={`/vault?tab=documents&document=${doc.id}`} className="focus-ring -mx-2 flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-muted/60">
                      <FileText className="size-4 text-muted-foreground" aria-hidden />
                      <span className="min-w-0 flex-1 truncate text-sm">{doc.title}</span>
                      <span className="shrink-0 text-caption text-muted-foreground">{timeAgo(doc.created_at)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState compact icon={FileText} title="No documents yet" action={<Button asChild size="sm" variant="subtle"><Link to="/vault?tab=documents">Upload a file</Link></Button>} />
            )}
          </Widget>
        )}

        {show("learning") && (
          <Widget title="Learning" action={<Button asChild variant="ghost" size="sm"><Link to="/learning">Open</Link></Button>}>
            {learning.isLoading || !p ? (
              <ListSkeleton />
            ) : learning.data && (learning.data.skills.length || learning.data.week_sessions || learning.data.upcoming_sessions.length) ? (
              <div className="grid gap-3">
                <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
                  <span><span className="font-semibold tabular-nums">{learning.data.week_minutes}</span> <span className="text-muted-foreground">min this week</span></span>
                  <span className="flex items-center gap-1"><Flame className="size-4 text-warning" aria-hidden /><span className="font-semibold tabular-nums">{learning.data.streak_days}</span> <span className="text-muted-foreground">day streak</span></span>
                </div>
                {learning.data.upcoming_sessions[0] && (
                  <p className="text-caption text-muted-foreground">
                    Next: <span className="text-foreground">{learning.data.upcoming_sessions[0].title}</span>
                    {learning.data.upcoming_sessions[0].scheduled_at && ` · ${formatInZone(learning.data.upcoming_sessions[0].scheduled_at, p)}`}
                  </p>
                )}
                {learning.data.revisions_due.length > 0 && <p className="text-caption text-primary">{learning.data.revisions_due.length} revision(s) due</p>}
              </div>
            ) : (
              <EmptyState compact icon={GraduationCap} title="No learning activity yet" action={<Button asChild size="sm" variant="subtle"><Link to="/learning?tab=skills">Add a skill</Link></Button>} />
            )}
          </Widget>
        )}

        {show("expenses") && (
          <Widget
            title="Spending this month"
            description={d ? formatDay(`${d.expenses_this_month.month}-01`, "MMMM yyyy") : undefined}
            action={<Button asChild variant="ghost" size="sm"><Link to="/finance">Details</Link></Button>}
          >
            {loading ? (
              <ListSkeleton />
            ) : currencyTotals.length ? (
              <div className="grid gap-3">
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  {currencyTotals.map((t, i) => (
                    <span key={t.currency} className={cn("font-semibold tabular-nums", i === 0 ? "text-2xl" : "text-sm text-muted-foreground")}>{formatMoney(t.total, t.currency)}</span>
                  ))}
                </div>
                {chartData.length > 0 && (
                  <Suspense fallback={<Skeleton className="h-40" />}>
                    <ExpenseChart data={chartData} currency={mainCurrency} />
                  </Suspense>
                )}
              </div>
            ) : (
              <EmptyState compact icon={Wallet} title="No expenses this month" action={<Button size="sm" variant="subtle" onClick={() => openQuickAdd("expense")}>Log an expense</Button>} />
            )}
          </Widget>
        )}

        {show("activity") && (
          <Widget title="Recent activity">
            {loading ? (
              <ListSkeleton />
            ) : activity.length ? (
              <ol className="relative grid gap-3 border-l pl-4">
                {activity.map((a) => (
                  <li key={a.id} className="relative">
                    <span className="absolute top-1 -left-[21px] flex size-2.5 rounded-full bg-border ring-4 ring-surface" aria-hidden />
                    <p className="truncate text-sm">{a.text}</p>
                    <p className="text-caption text-muted-foreground">{timeAgo(a.at)}</p>
                  </li>
                ))}
              </ol>
            ) : (
              <EmptyState compact icon={Activity} title="No activity yet" description="Completed tasks and new notes will appear here." />
            )}
          </Widget>
        )}

        <Card className="flex flex-col justify-between gap-3 p-5">
          <div className="grid gap-1">
            <p className="flex items-center gap-2 text-sm font-semibold"><Bot className="size-4 text-primary" /> Assistant</p>
            <p className="text-caption text-muted-foreground">
              {ai.data?.configured
                ? "Ask questions, draft messages, plan your week or query your own notes and documents."
                : "AI isn't configured on this server. Everything else works without it."}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button asChild size="sm" variant={ai.data?.configured ? "primary" : "secondary"}><Link to="/assistant"><Sparkles /> {ai.data?.configured ? "Ask AI" : "Learn more"}</Link></Button>
            <Button asChild size="sm" variant="ghost"><Link to="/briefing"><Newspaper /> Briefing</Link></Button>
            <Button asChild size="sm" variant="ghost"><Link to="/briefing?tab=weekly"><CheckCircle2 /> Weekly review</Link></Button>
          </div>
        </Card>
      </div>
    </div>
  );
}
