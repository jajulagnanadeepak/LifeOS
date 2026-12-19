import { Archive, ArchiveRestore, Bell, Copy, MoreHorizontal, Pencil, Repeat, Timer, Trash2 } from "lucide-react";
import { useNavigate } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import type { DateFormat, Project, Task } from "@/types/api";
import { relativeDay } from "@/utils/format";
import { tasksRes } from "../resources";
import { useDuplicateTask, useSaveTask } from "./api";

const PRIORITY = { high: "destructive", medium: "warning", low: "default" } as const;

interface TaskRowProps {
  task: Task;
  today: string;
  dateFormat: DateFormat;
  project?: Project;
  onOpen?: (task: Task) => void;
  compact?: boolean;
}

export function TaskRow({ task, today, dateFormat, project, onOpen, compact }: TaskRowProps) {
  const save = useSaveTask();
  const duplicate = useDuplicateTask();
  const remove = tasksRes.useRemove();
  const navigate = useNavigate();
  const done = task.status === "completed";
  const archived = task.status === "archived";
  const overdue = !done && !archived && task.due_date !== null && task.due_date < today;
  const toggle = (checked: boolean) => save.mutate({ id: task.id, status: checked ? "completed" : "not_started" });

  return (
    <li className="group flex items-start gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-muted/60">
      <Checkbox
        className="mt-0.5"
        checked={done}
        disabled={save.isPending || archived}
        onCheckedChange={(v) => toggle(v === true)}
        aria-label={done ? `Mark "${task.title}" as not done` : `Complete "${task.title}"`}
      />
      <button type="button" className="focus-ring grid min-w-0 flex-1 rounded text-left" onClick={() => onOpen?.(task)} disabled={!onOpen}>
        <span className={cn("truncate text-sm", done && "text-muted-foreground line-through")}>{task.title}</span>
        {!compact && (
          <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-caption text-muted-foreground">
            {task.due_date && (
              <span className={cn(overdue && "font-medium text-destructive")}>
                {overdue ? "Overdue · " : ""}
                {relativeDay(task.due_date, today, dateFormat)}
                {task.due_time ? ` · ${task.due_time.slice(0, 5)}` : ""}
              </span>
            )}
            {task.status === "in_progress" && <span className="text-primary">In progress</span>}
            {project && (
              <span className="inline-flex items-center gap-1">
                <span className="size-1.5 rounded-full bg-primary" aria-hidden />
                {project.name}
              </span>
            )}
            {task.recurrence && <Repeat className="size-3" aria-label="Repeats" />}
            {task.remind_at && !done && <Bell className="size-3" aria-label="Has a reminder" />}
            {task.tags.slice(0, 3).map((t) => (
              <span key={t}>#{t}</span>
            ))}
          </span>
        )}
      </button>
      {!done && task.priority !== "medium" && (
        <Badge variant={PRIORITY[task.priority]} className="mt-0.5 capitalize">
          {task.priority}
        </Badge>
      )}
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" className="-my-1 sm:opacity-0 sm:group-hover:opacity-100 sm:focus-visible:opacity-100 sm:data-[state=open]:opacity-100" aria-label={`Actions for "${task.title}"`}>
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent className="w-48">
          {onOpen && (
            <DropdownMenuItem onSelect={() => onOpen(task)}>
              <Pencil /> Edit
            </DropdownMenuItem>
          )}
          {!done && !archived && (
            <DropdownMenuItem onSelect={() => void navigate(`/focus?task=${task.id}`)}>
              <Timer /> Focus on this
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onSelect={() => duplicate.mutate(task.id)}>
            <Copy /> Duplicate
          </DropdownMenuItem>
          {archived ? (
            <DropdownMenuItem onSelect={() => save.mutate({ id: task.id, status: "not_started" })}>
              <ArchiveRestore /> Restore
            </DropdownMenuItem>
          ) : (
            <DropdownMenuItem onSelect={() => save.mutate({ id: task.id, status: "archived" })}>
              <Archive /> Archive
            </DropdownMenuItem>
          )}
          <DropdownMenuSeparator />
          <DropdownMenuItem destructive onSelect={() => remove.mutate(task.id)}>
            <Trash2 /> Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </li>
  );
}
