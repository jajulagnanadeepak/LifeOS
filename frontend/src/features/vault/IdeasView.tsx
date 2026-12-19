import { useMutation } from "@tanstack/react-query";
import { ArrowRightCircle, Lightbulb, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { Segmented } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Textarea } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton } from "@/components/ui/skeleton";
import { useInvalidate } from "@/lib/resource";
import { api } from "@/services/api";
import type { Note } from "@/types/api";
import { timeAgo } from "@/utils/format";
import { notesRes } from "../resources";

const STATUSES = ["new", "exploring", "planned", "done", "dropped"] as const;

function IdeaCard({ idea }: { idea: Note }) {
  const update = notesRes.useUpdate();
  const remove = notesRes.useRemove();
  const invalidate = useInvalidate();
  const navigate = useNavigate();
  const convert = useMutation({
    mutationFn: (to: "task" | "project") => api.post<{ type: string; task?: { id: string }; project?: { id: string } }>(`/notes/${idea.id}/convert`, { to }),
    onSuccess: (r) => {
      invalidate(["notes"], ["tasks"], ["projects"]);
      toast.success(r.type === "task" ? "Converted to a task" : "Converted to a project", {
        action: { label: "Open", onClick: () => void navigate(r.type === "task" ? `/my-day?task=${r.task?.id}` : `/my-day?tab=projects&project=${r.project?.id}`) },
      });
    },
    onError: (e) => toast.error(e.message),
  });
  return (
    <li className="grid gap-2 rounded-xl border bg-surface p-4 shadow-card">
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium">{idea.title}</p>
        <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete "${idea.title}"`}><Trash2 /></Button>} title="Delete this idea?" description="It will be permanently removed." confirmLabel="Delete" destructive onConfirm={() => remove.mutate(idea.id)} />
      </div>
      {idea.content && <p className="line-clamp-3 text-sm text-muted-foreground">{idea.content}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <NativeSelect aria-label="Status" className="h-8 w-auto text-caption capitalize" value={idea.status ?? "new"} onChange={(e) => update.mutate({ id: idea.id, status: e.target.value })}>
          {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </NativeSelect>
        <NativeSelect aria-label="Priority" className="h-8 w-auto text-caption" value={idea.priority ?? "medium"} onChange={(e) => update.mutate({ id: idea.id, priority: e.target.value })}>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </NativeSelect>
        {idea.category && <Badge variant="accent">{idea.category}</Badge>}
        {(idea.converted_task_id || idea.converted_project_id) && <Badge variant="success">Converted</Badge>}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button size="sm" variant="ghost" className="ml-auto" loading={convert.isPending}><ArrowRightCircle /> Convert</Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuItem onSelect={() => convert.mutate("task")}>Into a task</DropdownMenuItem>
            <DropdownMenuItem onSelect={() => convert.mutate("project")}>Into a project</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      <p className="text-caption text-muted-foreground">Captured {timeAgo(idea.created_at)}</p>
    </li>
  );
}

export function IdeasView() {
  const [status, setStatus] = useState<string>("open");
  const [title, setTitle] = useState("");
  const [details, setDetails] = useState("");
  const [category, setCategory] = useState("");
  const create = notesRes.useCreate({ silent: true });
  const ideas = notesRes.useList({ kind: "idea", status: status === "open" || status === "all" ? undefined : status });
  const items = (ideas.data?.items ?? []).filter((i) => status !== "open" || !["done", "dropped"].includes(i.status ?? ""));
  return (
    <div className="grid gap-4">
      <form
        className="grid gap-2 rounded-xl border bg-surface p-4 shadow-card"
        onSubmit={(e) => {
          e.preventDefault();
          if (!title.trim()) return;
          create.mutate({ kind: "idea", title: title.trim(), content: details, category: category.trim() || null }, { onSuccess: () => { setTitle(""); setDetails(""); toast.success("Idea captured"); } });
        }}
      >
        <div className="flex gap-2">
          <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Capture an idea…" aria-label="Idea" maxLength={300} />
          <Button type="submit" loading={create.isPending} disabled={!title.trim()}><Plus /> Capture</Button>
        </div>
        {title && (
          <div className="grid gap-2 sm:grid-cols-[1fr_12rem]">
            <Textarea rows={2} value={details} onChange={(e) => setDetails(e.target.value)} placeholder="Details (optional)" aria-label="Details" />
            <Input value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Category" aria-label="Category" maxLength={60} />
          </div>
        )}
      </form>
      <Segmented label="Filter ideas" value={status} onChange={setStatus} options={[{ value: "open", label: "Open" }, { value: "planned", label: "Planned" }, { value: "done", label: "Done" }, { value: "all", label: "All" }]} />
      {ideas.isLoading ? (
        <ListSkeleton rows={4} />
      ) : !items.length ? (
        <EmptyState icon={Lightbulb} title="No ideas here" description="Capture ideas quickly, then turn the good ones into tasks or projects." />
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{items.map((i) => <IdeaCard key={i.id} idea={i} />)}</ul>
      )}
    </div>
  );
}
