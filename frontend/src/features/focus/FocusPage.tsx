import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, Coffee, Flame, Pause, Play, RotateCcw, Square, Timer } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/select";
import { useHotkeys } from "@/hooks/use-hotkeys";
import { useInvalidate } from "@/lib/resource";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";
import type { FocusSession, FocusStats, Page, Task } from "@/types/api";
import { timeAgo } from "@/utils/format";

type Mode = "focus" | "short_break" | "long_break";
const DEFAULTS: Record<Mode, number> = { focus: 25, short_break: 5, long_break: 15 };
const LABEL: Record<Mode, string> = { focus: "Focus", short_break: "Short break", long_break: "Long break" };

function loadDurations(): Record<Mode, number> {
  try {
    return { ...DEFAULTS, ...(JSON.parse(localStorage.getItem("lifeos-focus") ?? "{}") as Partial<Record<Mode, number>>) };
  } catch {
    return DEFAULTS;
  }
}

function chime() {
  try {
    const ctx = new AudioContext();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.frequency.value = 880;
    g.gain.setValueAtTime(0.15, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 1.2);
    o.connect(g).connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + 1.2);
  } catch {
    /* audio not available */
  }
}

export function FocusPage() {
  const [params] = useSearchParams();
  const [durations, setDurations] = useState(loadDurations);
  const [mode, setMode] = useState<Mode>("focus");
  const [taskId, setTaskId] = useState(params.get("task") ?? "");
  const [completeTask, setCompleteTask] = useState(false);
  const [running, setRunning] = useState(false);
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [endsAt, setEndsAt] = useState<number | null>(null);
  const [remaining, setRemaining] = useState(durations.focus * 60_000);
  const [now, setNow] = useState(() => Date.now());
  const invalidate = useInvalidate();
  const finishing = useRef(false);

  const tasks = useQuery({ queryKey: ["tasks", "list", { view: "open", focus: true }], queryFn: () => api.get<Page<Task>>("/tasks", { view: "open", limit: 100, sort: "priority" }) });
  const stats = useQuery({ queryKey: ["focus", "stats"], queryFn: () => api.get<FocusStats>("/focus/stats") });
  const history = useQuery({ queryKey: ["focus", "sessions"], queryFn: () => api.get<Page<FocusSession>>("/focus/sessions", { limit: 8 }) });
  const record = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<FocusSession>("/focus/sessions", body),
    onSuccess: () => invalidate(["focus"], ["tasks"]),
    onError: (e) => toast.error(`Couldn't save the session: ${e.message}`),
  });

  const total = durations[mode] * 60_000;
  const left = running && endsAt ? Math.max(0, endsAt - now) : remaining;

  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [running]);

  const save = (completed: boolean) => {
    if (!startedAt) return;
    const ended = Date.now();
    if (ended - startedAt < 60_000 && !completed) return; // ignore sub-minute false starts
    record.mutate({
      kind: mode,
      task_id: mode === "focus" && taskId ? taskId : null,
      started_at: new Date(startedAt).toISOString(),
      ended_at: new Date(ended).toISOString(),
      planned_minutes: durations[mode],
      completed,
      complete_task: completed && mode === "focus" && completeTask && Boolean(taskId),
    });
  };

  useEffect(() => {
    if (running && left === 0 && !finishing.current) {
      finishing.current = true;
      setRunning(false);
      save(true);
      chime();
      if ("Notification" in window && Notification.permission === "granted") new Notification(mode === "focus" ? "Focus session complete" : "Break is over");
      toast.success(mode === "focus" ? "Session complete. Take a break." : "Break's over. Ready to focus?");
      const next: Mode = mode === "focus" ? ((stats.data?.today_sessions ?? 0) % 4 === 3 ? "long_break" : "short_break") : "focus";
      setMode(next);
      setRemaining(durations[next] * 60_000);
      setStartedAt(null);
      setEndsAt(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs when the countdown reaches zero
  }, [running, left]);

  const start = () => {
    finishing.current = false;
    const t = Date.now();
    if (!startedAt) setStartedAt(t);
    setNow(t);
    setEndsAt(t + remaining);
    setRunning(true);
  };
  const pause = () => {
    setRemaining(left);
    setRunning(false);
  };
  const stop = () => {
    save(false);
    setRunning(false);
    setStartedAt(null);
    setEndsAt(null);
    setRemaining(total);
  };
  const switchMode = (m: Mode) => {
    if (running) return;
    setMode(m);
    setStartedAt(null);
    setRemaining(durations[m] * 60_000);
  };
  const setDuration = (m: Mode, minutes: number) => {
    const next = { ...durations, [m]: minutes };
    setDurations(next);
    localStorage.setItem("lifeos-focus", JSON.stringify(next));
    if (m === mode && !running && !startedAt) setRemaining(minutes * 60_000);
  };

  useHotkeys([{ key: " ", bare: true, handler: () => (running ? pause() : start()) }]);

  const mm = String(Math.floor(left / 60_000)).padStart(2, "0");
  const ss = String(Math.floor((left % 60_000) / 1000)).padStart(2, "0");
  useEffect(() => {
    document.title = running ? `${mm}:${ss} · ${LABEL[mode]} · LifeOS` : "Focus · LifeOS";
    return () => {
      document.title = "LifeOS";
    };
  }, [mm, ss, running, mode]);

  const pct = 100 - (left / total) * 100;
  const task = tasks.data?.items.find((t) => t.id === taskId);

  return (
    <div className="flex min-h-dvh flex-col bg-background">
      <header className="flex h-14 items-center justify-between px-4">
        <Button asChild variant="ghost" size="sm"><Link to="/my-day"><ArrowLeft /> Back</Link></Button>
        <ThemeToggle />
      </header>
      <main className="mx-auto grid w-full max-w-3xl flex-1 content-start gap-8 px-4 pt-4 pb-10">
        <div className="flex justify-center">
          <div role="tablist" aria-label="Timer mode" className="inline-flex gap-1 rounded-lg bg-muted p-1">
            {(Object.keys(LABEL) as Mode[]).map((m) => (
              <button key={m} role="tab" aria-selected={mode === m} disabled={running} onClick={() => switchMode(m)} className="focus-ring h-8 rounded-md px-3 text-[13px] font-medium text-muted-foreground aria-selected:bg-surface aria-selected:text-foreground aria-selected:shadow-card disabled:opacity-60">
                {LABEL[m]}
              </button>
            ))}
          </div>
        </div>

        <section aria-label="Timer" className="grid justify-items-center gap-6">
          <div className="relative grid size-64 place-items-center sm:size-72">
            <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90" aria-hidden>
              <circle cx="50" cy="50" r="46" fill="none" strokeWidth="3" className="stroke-muted" />
              <circle cx="50" cy="50" r="46" fill="none" strokeWidth="3" strokeLinecap="round" className={cn(mode === "focus" ? "stroke-primary" : "stroke-success")} strokeDasharray={289} strokeDashoffset={289 - (pct / 100) * 289} />
            </svg>
            <div className="grid justify-items-center gap-1">
              <span className="text-6xl font-semibold tracking-tight tabular-nums sm:text-7xl" aria-live="off">{mm}:{ss}</span>
              <span className="text-sm text-muted-foreground">{mode === "focus" ? (task ? task.title : "Focus time") : "Breathe, stretch, hydrate"}</span>
            </div>
          </div>
          <div className="flex gap-2">
            {running ? (
              <Button size="lg" onClick={pause}><Pause /> Pause</Button>
            ) : (
              <Button size="lg" onClick={start}><Play /> {startedAt ? "Resume" : "Start"}</Button>
            )}
            <Button size="lg" variant="secondary" onClick={stop} disabled={!startedAt} aria-label="Stop and save"><Square /> Stop</Button>
            <Button size="lg" variant="ghost" onClick={() => { setRunning(false); setStartedAt(null); setRemaining(total); }} disabled={running} aria-label="Reset"><RotateCcw /></Button>
          </div>
          <p className="text-caption text-muted-foreground">Press Space to start or pause. Sessions over a minute are saved when you stop.</p>
        </section>

        {mode === "focus" && (
          <section className="mx-auto grid w-full max-w-md gap-3 rounded-xl border bg-surface p-4 shadow-card" aria-label="Session settings">
            <div className="grid gap-1.5">
              <Label htmlFor="focus-task">Working on</Label>
              <NativeSelect id="focus-task" value={taskId} onChange={(e) => setTaskId(e.target.value)} disabled={running}>
                <option value="">No specific task</option>
                {tasks.data?.items.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
              </NativeSelect>
            </div>
            {taskId && (
              <label className="flex items-center gap-2 text-sm">
                <Checkbox checked={completeTask} onCheckedChange={(v) => setCompleteTask(v === true)} /> Mark the task complete when the session ends
              </label>
            )}
            <details>
              <summary className="cursor-pointer text-caption text-muted-foreground">Timer lengths</summary>
              <div className="mt-2 grid grid-cols-3 gap-2">
                {(Object.keys(LABEL) as Mode[]).map((m) => (
                  <label key={m} className="grid gap-1 text-caption text-muted-foreground">
                    {LABEL[m]} (min)
                    <input type="number" min={1} max={120} value={durations[m]} onChange={(e) => setDuration(m, Math.max(1, Math.min(120, Number(e.target.value) || 1)))} className="h-9 rounded-md border border-input bg-surface px-2 text-sm text-foreground" />
                  </label>
                ))}
              </div>
            </details>
          </section>
        )}

        <section className="grid gap-3 sm:grid-cols-3" aria-label="Focus statistics">
          {[
            { icon: Timer, label: "Focused today", value: `${stats.data?.today_minutes ?? 0} min` },
            { icon: Coffee, label: "This week", value: `${stats.data?.week_minutes ?? 0} min · ${stats.data?.week_sessions ?? 0} sessions` },
            { icon: Flame, label: "Streak", value: `${stats.data?.streak_days ?? 0} day${stats.data?.streak_days === 1 ? "" : "s"}` },
          ].map((s) => (
            <div key={s.label} className="flex items-center gap-3 rounded-xl border bg-surface p-3 shadow-card">
              <s.icon className="size-5 text-primary" aria-hidden />
              <div className="grid"><span className="text-sm font-semibold">{s.value}</span><span className="text-caption text-muted-foreground">{s.label}</span></div>
            </div>
          ))}
        </section>

        <section aria-label="Recent sessions" className="grid gap-2">
          <h2 className="text-sm font-semibold">Recent sessions</h2>
          {!history.data?.items.length ? (
            <p className="text-caption text-muted-foreground">Your completed sessions will appear here.</p>
          ) : (
            <ul className="grid gap-1">
              {history.data.items.map((s) => (
                <li key={s.id} className="flex items-center justify-between rounded-lg px-2 py-1.5 text-sm hover:bg-muted/60">
                  <span>{LABEL[s.kind]} · {Math.round(s.duration_seconds / 60)} min{s.completed ? "" : " (stopped early)"}</span>
                  <span className="text-caption text-muted-foreground">{timeAgo(s.started_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}
