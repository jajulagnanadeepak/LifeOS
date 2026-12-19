import { useMutation, useQuery } from "@tanstack/react-query";
import { Briefcase, CalendarClock, Eye, FileText, MessageCircleQuestion, Pencil, Plus, Star, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { RecordDialog } from "@/components/common/RecordDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton } from "@/components/ui/skeleton";
import { useInvalidate } from "@/lib/resource";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";
import { APPLICATION_STATUSES, type ApplicationStatus, type InterviewQuestion, type JobApplication, type Preferences, type Resume } from "@/types/api";
import { formatDay, formatInZone } from "@/utils/format";
import { applicationsRes, documentsRes, interviewsRes, questionsRes, resumesRes } from "../resources";

const STATUS_TONE: Record<ApplicationStatus, "default" | "accent" | "success" | "warning" | "destructive" | "outline"> = {
  wishlist: "outline", applied: "accent", screening: "accent", interviewing: "warning", offer: "success", accepted: "success", rejected: "destructive", withdrawn: "default",
};
const label = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

interface CareerOverview {
  by_status: Record<string, number>;
  total: number;
  follow_ups: JobApplication[];
  upcoming_interviews: { id: string; scheduled_at: string; round: string; company: string; role: string }[];
}

export function CareerView({ prefs }: { prefs: Preferences }) {
  const [filter, setFilter] = useState<string>("active");
  const apps = applicationsRes.useList({ status: filter === "active" || filter === "all" ? undefined : filter });
  const create = applicationsRes.useCreate();
  const update = applicationsRes.useUpdate();
  const remove = applicationsRes.useRemove();
  const resumes = resumesRes.useList();
  const createResume = resumesRes.useCreate();
  const updateResume = resumesRes.useUpdate({ silent: false });
  const removeResume = resumesRes.useRemove();
  const docs = documentsRes.useList({ limit: 100 });
  const createInterview = interviewsRes.useCreate();
  const ov = useQuery({ queryKey: ["career-overview"], queryFn: () => api.get<CareerOverview>("/career/overview") });
  const [editing, setEditing] = useState<JobApplication | null | undefined>(undefined);
  const [resumeEditing, setResumeEditing] = useState<Resume | null | undefined>(undefined);
  const [interviewFor, setInterviewFor] = useState<JobApplication | null>(null);
  const items = (apps.data?.items ?? []).filter((a) => filter !== "active" || !["rejected", "withdrawn", "accepted"].includes(a.status));
  const resumeOptions = (resumes.data?.items ?? []).map((r) => ({ value: r.id, label: `${r.title} (${r.version})` }));

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="grid content-start gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <NativeSelect aria-label="Filter applications" className="w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="active">Active applications</option>
            <option value="all">All applications</option>
            {APPLICATION_STATUSES.map((s) => <option key={s} value={s}>{label(s)} ({ov.data?.by_status[s] ?? 0})</option>)}
          </NativeSelect>
          <Button onClick={() => setEditing(null)}><Plus /> Application</Button>
        </div>
        <p className="text-caption text-muted-foreground">LifeOS tracks applications you submit yourself; it doesn't apply to jobs on your behalf.</p>
        {apps.isLoading ? <ListSkeleton rows={5} /> : !items.length ? (
          <EmptyState icon={Briefcase} title="No applications here" description="Track where you applied, the status, interviews and follow-ups." action={<Button onClick={() => setEditing(null)}><Plus /> Add application</Button>} />
        ) : (
          <ul className="grid gap-2">
            {items.map((a) => (
              <li key={a.id} className="group grid gap-2 rounded-xl border bg-surface p-3 shadow-card">
                <div className="flex flex-wrap items-start gap-2">
                  <div className="grid min-w-0 flex-1">
                    <span className="truncate font-medium">{a.role}</span>
                    <span className="text-caption text-muted-foreground">{a.company}{a.location ? ` · ${a.location}` : ""}{a.applied_on ? ` · applied ${formatDay(a.applied_on, prefs.date_format)}` : ""}</span>
                  </div>
                  <NativeSelect aria-label={`Status for ${a.role} at ${a.company}`} className="h-8 w-auto text-caption" value={a.status} onChange={(e) => update.mutate({ id: a.id, status: e.target.value })}>
                    {APPLICATION_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
                  </NativeSelect>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-caption">
                  <Badge variant={STATUS_TONE[a.status]}>{label(a.status)}</Badge>
                  {a.follow_up_on && <span className={cn("text-muted-foreground", a.follow_up_on <= new Date().toISOString().slice(0, 10) && "font-medium text-warning")}>Follow up {formatDay(a.follow_up_on, prefs.date_format)}</span>}
                  {a.job_url && <a href={a.job_url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">Job post</a>}
                  <span className="ml-auto flex gap-1 sm:opacity-0 sm:group-hover:opacity-100">
                    <Button size="sm" variant="ghost" onClick={() => setInterviewFor(a)}><CalendarClock /> Interview</Button>
                    <Button variant="ghost" size="icon-sm" aria-label={`Edit ${a.role}`} onClick={() => setEditing(a)}><Pencil /></Button>
                    <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${a.role}`}><Trash2 /></Button>} title="Delete this application?" description={`${a.role} at ${a.company}. Interviews are deleted too.`} confirmLabel="Delete" destructive onConfirm={() => remove.mutate(a.id)} />
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="grid content-start gap-4">
        <Card>
          <CardHeader><CardTitle>Coming up</CardTitle></CardHeader>
          <CardContent className="grid gap-2">
            {!ov.data?.upcoming_interviews.length && !ov.data?.follow_ups.length && <p className="text-caption text-muted-foreground">Interviews and follow-ups for the next week show here.</p>}
            {ov.data?.upcoming_interviews.map((i) => (
              <div key={i.id} className="grid text-sm"><span className="font-medium">{i.round} · {i.company}</span><span className="text-caption text-muted-foreground">{formatInZone(i.scheduled_at, prefs)}</span></div>
            ))}
            {ov.data?.follow_ups.map((a) => (
              <div key={a.id} className="grid text-sm"><span>Follow up: {a.company}</span><span className="text-caption text-muted-foreground">{a.follow_up_on && formatDay(a.follow_up_on, prefs.date_format)}</span></div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <div className="grid gap-0.5"><CardTitle>Resumes</CardTitle><CardDescription>Versions you send out</CardDescription></div>
            <Button size="sm" variant="secondary" onClick={() => setResumeEditing(null)}><Plus /> Add</Button>
          </CardHeader>
          <CardContent className="grid gap-2">
            {!resumes.data?.items.length ? <EmptyState compact icon={FileText} title="No resumes yet" /> : resumes.data.items.map((r) => (
              <div key={r.id} className="group flex items-center gap-2 text-sm">
                {r.is_primary && <Star className="size-3.5 fill-current text-warning" aria-label="Primary" />}
                <span className="min-w-0 flex-1 truncate">{r.title} <span className="text-caption text-muted-foreground">· {r.version}</span></span>
                <Button variant="ghost" size="icon-sm" className="sm:opacity-0 sm:group-hover:opacity-100" aria-label={`Edit ${r.title}`} onClick={() => setResumeEditing(r)}><Pencil /></Button>
                <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" className="sm:opacity-0 sm:group-hover:opacity-100" aria-label={`Delete ${r.title}`}><Trash2 /></Button>} title="Delete this resume record?" description="The linked document (if any) is kept in your vault." confirmLabel="Delete" destructive onConfirm={() => removeResume.mutate(r.id)} />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
      {editing !== undefined && (
        <RecordDialog
          title={editing ? "Edit application" : "New application"}
          timezone={prefs.timezone}
          initial={editing ?? { status: "applied" }}
          fields={[
            { name: "role", label: "Role", required: true, half: true },
            { name: "company", label: "Company", required: true, half: true },
            { name: "status", label: "Status", type: "select", required: true, half: true, options: APPLICATION_STATUSES.map((s) => ({ value: s, label: label(s) })) },
            { name: "location", label: "Location", half: true },
            { name: "applied_on", label: "Applied on", type: "date", half: true },
            { name: "follow_up_on", label: "Follow up on", type: "date", half: true, hint: "You'll get a reminder that day" },
            { name: "resume_id", label: "Resume used", type: "select", options: resumeOptions, half: true },
            { name: "salary", label: "Salary / range", half: true },
            { name: "job_url", label: "Job post link", type: "url" },
            { name: "source", label: "Source", placeholder: "LinkedIn, referral…" },
            { name: "notes", label: "Notes", type: "textarea" },
          ]}
          onClose={() => setEditing(undefined)}
          onSubmit={(v) => (editing ? update.mutateAsync({ id: editing.id, ...v }) : create.mutateAsync(v))}
        />
      )}
      {resumeEditing !== undefined && (
        <RecordDialog
          title={resumeEditing ? "Edit resume" : "Add resume version"}
          timezone={prefs.timezone}
          initial={resumeEditing ?? { version: "v1" }}
          fields={[
            { name: "title", label: "Name", required: true, placeholder: "Data analyst resume" },
            { name: "version", label: "Version", half: true },
            { name: "target_role", label: "Target role", half: true },
            { name: "document_id", label: "File in your vault", type: "select", options: (docs.data?.items ?? []).map((d) => ({ value: d.id, label: d.title })) },
            { name: "is_primary", label: "Primary resume", type: "checkbox" },
            { name: "notes", label: "Notes", type: "textarea" },
          ]}
          onClose={() => setResumeEditing(undefined)}
          onSubmit={(v) => (resumeEditing ? updateResume.mutateAsync({ id: resumeEditing.id, ...v }) : createResume.mutateAsync(v))}
        />
      )}
      {interviewFor && (
        <RecordDialog
          title={`Interview at ${interviewFor.company}`}
          timezone={prefs.timezone}
          initial={{ round: "Interview" }}
          fields={[
            { name: "scheduled_at", label: "When", type: "datetime", required: true },
            { name: "round", label: "Round", half: true, placeholder: "Technical, HR…" },
            { name: "location", label: "Location or link", half: true },
            { name: "notes", label: "Notes", type: "textarea" },
          ]}
          onClose={() => setInterviewFor(null)}
          onSubmit={(v) => createInterview.mutateAsync({ ...v, application_id: interviewFor.id })}
        />
      )}
    </div>
  );
}

function QuestionCard({ q, onEdit }: { q: InterviewQuestion; onEdit: () => void }) {
  const [reveal, setReveal] = useState(false);
  const invalidate = useInvalidate();
  const remove = questionsRes.useRemove();
  const practice = useMutation({
    mutationFn: (confidence: number) => api.post(`/career/questions/${q.id}/practice`, { confidence }),
    onSuccess: () => { invalidate(["questions"]); toast.success("Practice recorded"); setReveal(false); },
    onError: (e) => toast.error(e.message),
  });
  return (
    <li className="group grid gap-2 rounded-xl border bg-surface p-4 shadow-card">
      <div className="flex items-start gap-2">
        <p className="min-w-0 flex-1 text-sm font-medium">{q.question}</p>
        <div className="flex sm:opacity-0 sm:group-hover:opacity-100">
          <Button variant="ghost" size="icon-sm" aria-label="Edit question" onClick={onEdit}><Pencil /></Button>
          <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label="Delete question"><Trash2 /></Button>} title="Delete this question?" description={q.question} confirmLabel="Delete" destructive onConfirm={() => remove.mutate(q.id)} />
        </div>
      </div>
      <div className="flex flex-wrap gap-2 text-caption text-muted-foreground">
        {q.topic && <Badge variant="accent">{q.topic}</Badge>}
        <span>Confidence {q.confidence}/5</span>
        <span>· practised {q.times_practiced}×</span>
      </div>
      {reveal ? (
        <div className="grid gap-2">
          <p className="rounded-lg bg-muted/50 p-3 text-sm whitespace-pre-wrap">{q.answer || "No answer notes yet. Edit the question to add your talking points."}</p>
          <div className="flex flex-wrap items-center gap-1">
            <span className="mr-1 text-caption text-muted-foreground">How confident were you?</span>
            {[1, 2, 3, 4, 5].map((n) => <Button key={n} size="sm" variant={n === q.confidence ? "subtle" : "secondary"} className="h-7 w-8 px-0" onClick={() => practice.mutate(n)} aria-label={`Confidence ${n} of 5`}>{n}</Button>)}
          </div>
        </div>
      ) : (
        <Button size="sm" variant="secondary" className="w-fit" onClick={() => setReveal(true)}><Eye /> Practise: reveal my answer</Button>
      )}
    </li>
  );
}

export function InterviewView({ prefs }: { prefs: Preferences }) {
  const [topic, setTopic] = useState("");
  const list = questionsRes.useList({ topic: topic || undefined });
  const all = questionsRes.useList({ limit: 200 });
  const create = questionsRes.useCreate();
  const update = questionsRes.useUpdate({ silent: false });
  const [editing, setEditing] = useState<InterviewQuestion | null | undefined>(undefined);
  const topics = useMemo(() => [...new Set((all.data?.items ?? []).map((q) => q.topic).filter(Boolean) as string[])].sort(), [all.data]);
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <NativeSelect aria-label="Topic" className="w-auto" value={topic} onChange={(e) => setTopic(e.target.value)}>
          <option value="">All topics</option>
          {topics.map((t) => <option key={t} value={t}>{t}</option>)}
        </NativeSelect>
        <Button onClick={() => setEditing(null)}><Plus /> Question</Button>
      </div>
      <p className="text-caption text-muted-foreground">Least-confident questions come first so practice goes where it matters.</p>
      {list.isLoading ? <ListSkeleton rows={4} /> : !list.data?.items.length ? (
        <EmptyState icon={MessageCircleQuestion} title="Your question bank is empty" description="Add questions you expect, write your answer notes, then practise and rate yourself." />
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">{list.data.items.map((q) => <QuestionCard key={q.id} q={q} onEdit={() => setEditing(q)} />)}</ul>
      )}
      {editing !== undefined && (
        <RecordDialog
          title={editing ? "Edit question" : "Add a question"}
          timezone={prefs.timezone}
          initial={editing ?? {}}
          fields={[
            { name: "question", label: "Question", type: "textarea", required: true },
            { name: "topic", label: "Topic", half: true, list: topics },
            { name: "difficulty", label: "Difficulty", type: "select", half: true, options: [{ value: "easy", label: "Easy" }, { value: "medium", label: "Medium" }, { value: "hard", label: "Hard" }] },
            { name: "answer", label: "My answer / talking points", type: "textarea" },
          ]}
          onClose={() => setEditing(undefined)}
          onSubmit={(v) => (editing ? update.mutateAsync({ id: editing.id, ...v }) : create.mutateAsync(v))}
        />
      )}
    </div>
  );
}
