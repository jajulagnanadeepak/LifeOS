import { BellRing, CalendarClock, CheckSquare, FolderKanban, Plus, Search, Timer, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";
import { Progress } from "@/components/common/Progress";
import { ErrorState, Segmented } from "@/components/common/States";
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
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useDeleteReminder, useReminders, useUpdateReminder } from "@/features/records/api";
import { usePreferences } from "@/features/settings/api";
import { useDebouncedValue } from "@/hooks/use-debounce";
import { cn } from "@/lib/utils";
import type { Preferences, Project, Task } from "@/types/api";
import { formatDay, formatInZone, relativeDay, todayInZone } from "@/utils/format";
import { projectsRes, tasksRes } from "../resources";
import { useSaveTask, useTaskList, useTaskOverview, type TaskQuery } from "./api";
import { TaskEditor } from "./TaskEditor";
import { TaskRow } from "./TaskRow";

const TABS = [
  { value: "my-day", label: "My Day" },
  { value: "upcoming", label: "Upcoming" },
  { value: "all", label: "All tasks" },
  { value: "projects", label: "Projects" },
  { value: "done", label: "Done" },
] as const;
type Tab = (typeof TABS)[number]["value"];

function TaskList({ query, prefs, projects, onOpen, empty }: { query: TaskQuery; prefs: Preferences; projects: Map<string, Project>; onOpen: (t: Task) => void; empty: React.ReactNode }) {
  const tasks = useTaskList(query);
  const today = todayInZone(prefs.timezone);
  if (tasks.isLoading) return <ListSkeleton rows={5} />;
  if (tasks.isError) return <ErrorState compact error={tasks.error} onRetry={() => void tasks.refetch()} />;
  if (!tasks.data?.items.length) return <>{empty}</>;
  return (
    <ul className="-mx-2 grid">
      {tasks.data.items.map((t) => (
        <TaskRow key={t.id} task={t} today={today} dateFormat={prefs.date_format} project={t.project_id ? projects.get(t.project_id) : undefined} onOpen={onOpen} />
      ))}
    </ul>
  );
}

function QuickTaskInput({ prefs, defaults }: { prefs: Preferences; defaults?: Record<string, unknown> }) {
  const [title, setTitle] = useState("");
  const save = useSaveTask();
  return (
    <form
      className="flex gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (!title.trim()) return;
        save.mutate({ title: title.trim(), due_date: todayInZone(prefs.timezone), ...defaults }, { onSuccess: () => { setTitle(""); toast.success("Task added"); } });
      }}
    >
      <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Add a task for today and press Enter" aria-label="Quick task" maxLength={300} />
      <Button type="submit" variant="secondary" loading={save.isPending} aria-label="Add task">
        {!save.isPending && <Plus />}
      </Button>
    </form>
  );
}

function MyDay({ prefs, projects, onOpen }: { prefs: Preferences; projects: Map<string, Project>; onOpen: (t: Task) => void }) {
  const ov = useTaskOverview();
  const done = ov.data?.completed_today ?? 0;
  const total = (ov.data?.due_today ?? 0) + (ov.data?.overdue ?? 0);
  const pct = total ? (done / Math.max(total, done)) * 100 : 0;
  return (
    <div className="grid gap-4">
      <div className="grid gap-2 rounded-lg bg-muted/50 p-3">
        <div className="flex items-baseline justify-between text-sm">
          <span className="font-medium">Today's progress</span>
          <span className="text-caption text-muted-foreground tabular-nums">
            {done} done{ov.data?.overdue ? ` · ${ov.data.overdue} overdue` : ""}
          </span>
        </div>
        <Progress value={pct} label="Today's progress" tone={pct >= 100 ? "success" : "primary"} />
      </div>
      <QuickTaskInput prefs={prefs} />
      <TaskList
        query={{ view: "my_day", sort: "due" }}
        prefs={prefs}
        projects={projects}
        onOpen={onOpen}
        empty={<EmptyState compact icon={CheckSquare} title="Nothing due today" description="Add a task above, or plan ahead in Upcoming." />}
      />
      <details className="group">
        <summary className="cursor-pointer list-none text-caption font-medium text-muted-foreground hover:text-foreground">Completed today ▸</summary>
        <div className="mt-2">
          <TaskList query={{ view: "completed", limit: 20 }} prefs={prefs} projects={projects} onOpen={onOpen} empty={<p className="text-caption text-muted-foreground">Nothing completed yet.</p>} />
        </div>
      </details>
    </div>
  );
}

function Upcoming({ prefs, projects, onOpen }: { prefs: Preferences; projects: Map<string, Project>; onOpen: (t: Task) => void }) {
  const tasks = useTaskList({ view: "upcoming", sort: "due", limit: 100 });
  const today = todayInZone(prefs.timezone);
  const groups = useMemo(() => {
    const map = new Map<string, Task[]>();
    for (const t of tasks.data?.items ?? []) {
      if (!t.due_date) continue;
      map.set(t.due_date, [...(map.get(t.due_date) ?? []), t]);
    }
    return [...map.entries()];
  }, [tasks.data]);
  if (tasks.isLoading) return <ListSkeleton rows={6} />;
  if (tasks.isError) return <ErrorState compact error={tasks.error} onRetry={() => void tasks.refetch()} />;
  if (!groups.length) return <EmptyState compact icon={CalendarClock} title="No upcoming deadlines" description="Tasks with a future due date appear here, grouped by day." />;
  return (
    <div className="grid gap-4">
      {groups.map(([day, items]) => (
        <section key={day} aria-label={day}>
          <h3 className="mb-1 text-caption font-semibold tracking-wide text-muted-foreground uppercase">
            {relativeDay(day, today, prefs.date_format)} · {formatDay(day, "EEEE")}
          </h3>
          <ul className="-mx-2 grid">
            {items.map((t) => (
              <TaskRow key={t.id} task={t} today={today} dateFormat={prefs.date_format} project={t.project_id ? projects.get(t.project_id) : undefined} onOpen={onOpen} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function AllTasks({ prefs, projects, onOpen }: { prefs: Preferences; projects: Map<string, Project>; onOpen: (t: Task) => void }) {
  const [q, setQ] = useState("");
  const [priority, setPriority] = useState("");
  const [project, setProject] = useState("");
  const [status, setStatus] = useState<"open" | "all">("open");
  const [sort, setSort] = useState<TaskQuery["sort"]>("due");
  const debounced = useDebouncedValue(q, 250);
  const query: TaskQuery = { view: status, q: debounced || undefined, priority: priority || undefined, project_id: project || undefined, sort };
  return (
    <div className="grid gap-3">
      <div className="grid gap-2 sm:grid-cols-[1fr_auto_auto_auto]">
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input className="pl-8" placeholder="Search tasks" aria-label="Search tasks" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <NativeSelect aria-label="Priority filter" value={priority} onChange={(e) => setPriority(e.target.value)}>
          <option value="">Any priority</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </NativeSelect>
        <NativeSelect aria-label="Project filter" value={project} onChange={(e) => setProject(e.target.value)}>
          <option value="">Any project</option>
          {[...projects.values()].map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </NativeSelect>
        <NativeSelect aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as TaskQuery["sort"])}>
          <option value="due">Sort: due date</option>
          <option value="priority">Sort: priority</option>
          <option value="created">Sort: newest</option>
          <option value="title">Sort: title</option>
        </NativeSelect>
      </div>
      <Segmented label="Show" value={status} onChange={setStatus} options={[{ value: "open", label: "Open" }, { value: "all", label: "Everything" }]} />
      <TaskList query={query} prefs={prefs} projects={projects} onOpen={onOpen} empty={<EmptyState compact icon={Search} title="No matching tasks" description="Try a different search or filter." />} />
    </div>
  );
}

function ProjectDialog({ project, onClose }: { project: Project | null; onClose: () => void }) {
  const create = projectsRes.useCreate();
  const update = projectsRes.useUpdate({ silent: false });
  const [name, setName] = useState(project?.name ?? "");
  const [description, setDescription] = useState(project?.description ?? "");
  const [deadline, setDeadline] = useState(project?.deadline ?? "");
  const [status, setStatus] = useState<Project["status"]>(project?.status ?? "active");
  const pending = create.isPending || update.isPending;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{project ? "Edit project" : "New project"}</DialogTitle>
          <DialogDescription>Group related tasks and track progress toward a deadline.</DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!name.trim()) return;
            const body = { name: name.trim(), description: description.trim() || null, deadline: deadline || null, status };
            const done = { onSuccess: onClose };
            if (project) update.mutate({ id: project.id, ...body }, done);
            else create.mutate(body, done);
          }}
        >
          <FormField label="Name"><Input autoFocus value={name} onChange={(e) => setName(e.target.value)} maxLength={200} /></FormField>
          <FormField label="Description"><Textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} /></FormField>
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Deadline"><Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} /></FormField>
            <FormField label="Status">
              <NativeSelect value={status} onChange={(e) => setStatus(e.target.value as Project["status"])}>
                <option value="active">Active</option>
                <option value="on_hold">On hold</option>
                <option value="completed">Completed</option>
                <option value="archived">Archived</option>
              </NativeSelect>
            </FormField>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
            <Button type="submit" loading={pending} disabled={!name.trim()}>{project ? "Save" : "Create project"}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Projects({ prefs, projects, onOpen }: { prefs: Preferences; projects: Map<string, Project>; onOpen: (t: Task) => void }) {
  const [params, setParams] = useSearchParams();
  const [editing, setEditing] = useState<Project | null | undefined>(undefined);
  const list = projectsRes.useList({ status: "all" });
  const remove = projectsRes.useRemove();
  const selected = params.get("project");
  const today = todayInZone(prefs.timezone);
  if (list.isLoading) return <ListSkeleton rows={4} />;
  const items = list.data?.items ?? [];
  const sel = items.find((p) => p.id === selected);
  if (sel) {
    const pct = sel.task_count ? (sel.completed_count / sel.task_count) * 100 : 0;
    return (
      <div className="grid gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="grid gap-1">
            <button type="button" className="focus-ring w-fit rounded text-caption text-muted-foreground hover:text-foreground" onClick={() => setParams({ tab: "projects" })}>← All projects</button>
            <h2 className="text-title font-semibold">{sel.name}</h2>
            {sel.description && <p className="max-w-prose text-sm text-muted-foreground">{sel.description}</p>}
            <p className="text-caption text-muted-foreground">
              {sel.completed_count}/{sel.task_count} done{sel.deadline ? ` · due ${relativeDay(sel.deadline, today, prefs.date_format)}` : ""}
            </p>
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={() => setEditing(sel)}>Edit</Button>
            <ConfirmDialog
              trigger={<Button size="sm" variant="ghost" aria-label="Delete project"><Trash2 /></Button>}
              title="Delete this project?"
              description="Its tasks are kept and simply lose the project link."
              confirmLabel="Delete"
              destructive
              onConfirm={() => remove.mutate(sel.id, { onSuccess: () => setParams({ tab: "projects" }) })}
            />
          </div>
        </div>
        <Progress value={pct} label="Project progress" />
        <QuickTaskInput prefs={prefs} defaults={{ project_id: sel.id, due_date: null }} />
        <TaskList query={{ view: "all", project_id: sel.id, sort: "due" }} prefs={prefs} projects={projects} onOpen={onOpen} empty={<EmptyState compact icon={CheckSquare} title="No tasks in this project yet" />} />
        {editing !== undefined && <ProjectDialog project={editing} onClose={() => setEditing(undefined)} />}
      </div>
    );
  }
  return (
    <div className="grid gap-3">
      <div className="flex justify-end">
        <Button size="sm" onClick={() => setEditing(null)}><Plus /> New project</Button>
      </div>
      {!items.length ? (
        <EmptyState icon={FolderKanban} title="No projects yet" description="Projects group related tasks, like 'Move house' or 'Launch website'." action={<Button onClick={() => setEditing(null)}><Plus /> Create a project</Button>} />
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {items.map((p) => {
            const pct = p.task_count ? (p.completed_count / p.task_count) * 100 : 0;
            return (
              <li key={p.id}>
                <button type="button" onClick={() => setParams({ tab: "projects", project: p.id })} className="focus-ring grid h-full w-full gap-2 rounded-xl border bg-surface p-4 text-left shadow-card transition-shadow hover:shadow-pop">
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium">{p.name}</span>
                    {p.status !== "active" && <Badge variant="outline" className="capitalize">{p.status.replace("_", " ")}</Badge>}
                  </span>
                  <Progress value={pct} label={`${p.name} progress`} tone={pct >= 100 ? "success" : "primary"} />
                  <span className="text-caption text-muted-foreground">
                    {p.completed_count}/{p.task_count} done{p.deadline ? ` · due ${relativeDay(p.deadline, today, prefs.date_format)}` : ""}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {editing !== undefined && <ProjectDialog project={editing} onClose={() => setEditing(undefined)} />}
    </div>
  );
}

function Done({ prefs, projects, onOpen }: { prefs: Preferences; projects: Map<string, Project>; onOpen: (t: Task) => void }) {
  const [which, setWhich] = useState<"completed" | "archived">("completed");
  return (
    <div className="grid gap-3">
      <Segmented label="Show" value={which} onChange={setWhich} options={[{ value: "completed", label: "Completed" }, { value: "archived", label: "Archived" }]} />
      <TaskList query={{ view: which }} prefs={prefs} projects={projects} onOpen={onOpen} empty={<EmptyState compact icon={CheckSquare} title={which === "completed" ? "No completed tasks yet" : "Nothing archived"} />} />
    </div>
  );
}

function RemindersCard({ prefs }: { prefs: Preferences }) {
  const reminders = useReminders("upcoming");
  const update = useUpdateReminder();
  const del = useDeleteReminder();
  return (
    <Card>
      <CardHeader>
        <div className="grid gap-0.5">
          <CardTitle>Reminders</CardTitle>
          <CardDescription>Quick one-off nudges</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {reminders.isLoading ? (
          <ListSkeleton />
        ) : !reminders.data?.items.length ? (
          <EmptyState compact icon={BellRing} title="No upcoming reminders" />
        ) : (
          <ul className="-mx-2 grid">
            {reminders.data.items.map((r) => (
              <li key={r.id} className="group flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-muted/60">
                <Checkbox checked={r.is_done} onCheckedChange={(v) => update.mutate({ id: r.id, is_done: v === true })} aria-label={`Mark "${r.title}" done`} />
                <div className="grid min-w-0 flex-1">
                  <span className={cn("truncate text-sm", r.is_done && "text-muted-foreground line-through")}>{r.title}</span>
                  <span className="text-caption text-muted-foreground">{formatInZone(r.remind_at, prefs)}</span>
                </div>
                <Button variant="ghost" size="icon-sm" className="sm:opacity-0 sm:group-hover:opacity-100 sm:focus-visible:opacity-100" aria-label={`Delete "${r.title}"`} onClick={() => del.mutate(r.id)}>
                  <Trash2 />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

export function TasksPage() {
  const prefs = usePreferences();
  const [params, setParams] = useSearchParams();
  const tab = (TABS.find((t) => t.value === params.get("tab"))?.value ?? "my-day") as Tab;
  const projectsQ = projectsRes.useList({ status: "all" });
  const projects = useMemo(() => new Map((projectsQ.data?.items ?? []).map((p) => [p.id, p])), [projectsQ.data]);
  const openId = params.get("task");
  const [creating, setCreating] = useState(false);
  const opened = tasksRes.useOne(openId && openId !== "new" ? openId : null);

  const openTask = (t: Task) => setParams((p) => { p.set("task", t.id); return p; });
  const closeEditor = () => {
    setCreating(false);
    setParams((p) => { p.delete("task"); return p; }, { replace: true });
  };

  return (
    <>
      <PageHeader
        title="My Day"
        description="Tasks, deadlines and projects, organised by what needs attention now."
        actions={
          <>
            <Button asChild variant="secondary"><Link to="/focus"><Timer /> Focus</Link></Button>
            <Button onClick={() => setCreating(true)}><Plus /> New task</Button>
          </>
        }
      />
      {!prefs.data ? (
        <ListSkeleton rows={6} />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <Card className="min-w-0">
            <CardContent className="pt-4">
              <Tabs value={tab} onValueChange={(v) => setParams({ tab: v }, { replace: true })}>
                <TabsList className="max-w-full justify-start overflow-x-auto">
                  {TABS.map((t) => <TabsTrigger key={t.value} value={t.value}>{t.label}</TabsTrigger>)}
                </TabsList>
                <TabsContent value="my-day"><MyDay prefs={prefs.data} projects={projects} onOpen={openTask} /></TabsContent>
                <TabsContent value="upcoming"><Upcoming prefs={prefs.data} projects={projects} onOpen={openTask} /></TabsContent>
                <TabsContent value="all"><AllTasks prefs={prefs.data} projects={projects} onOpen={openTask} /></TabsContent>
                <TabsContent value="projects"><Projects prefs={prefs.data} projects={projects} onOpen={openTask} /></TabsContent>
                <TabsContent value="done"><Done prefs={prefs.data} projects={projects} onOpen={openTask} /></TabsContent>
              </Tabs>
            </CardContent>
          </Card>
          <div className="grid content-start gap-4">
            <RemindersCard prefs={prefs.data} />
          </div>
          <TaskEditor
            open={creating || Boolean(openId && opened.data)}
            task={creating ? null : (opened.data ?? null)}
            prefs={prefs.data}
            onClose={closeEditor}
            defaults={tab === "projects" && params.get("project") ? { project_id: params.get("project") ?? "" } : undefined}
          />
        </div>
      )}
    </>
  );
}
