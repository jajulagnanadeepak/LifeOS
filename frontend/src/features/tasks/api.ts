import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { useInvalidate } from "@/lib/resource";
import { api } from "@/services/api";
import type { Page, Task, TaskOverview } from "@/types/api";
import { tasksRes } from "../resources";

export type TaskView = "my_day" | "today" | "overdue" | "upcoming" | "important" | "open" | "completed" | "archived" | "all";

export interface TaskQuery {
  view?: TaskView;
  q?: string;
  priority?: string;
  project_id?: string;
  status?: string;
  tag?: string;
  sort?: "due" | "priority" | "created" | "title" | "updated";
  limit?: number;
}

export function useTaskList(query: TaskQuery) {
  return useQuery({
    queryKey: ["tasks", "list", query],
    queryFn: () => api.get<Page<Task>>("/tasks", { limit: 100, ...query } as Record<string, string | number>),
  });
}

export function useTaskOverview() {
  return useQuery({ queryKey: ["task-overview"], queryFn: () => api.get<TaskOverview>("/tasks/overview") });
}

export function useTaskCategories() {
  return useQuery({ queryKey: ["tasks", "categories"], queryFn: () => api.get<string[]>("/tasks/categories"), staleTime: 60_000 });
}

export function useSaveTask() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: ({ id, ...body }: Record<string, unknown> & { id?: string }) => (id ? api.patch<Task>(`/tasks/${id}`, body) : api.post<Task>("/tasks", body)),
    onSuccess: () => invalidate(tasksRes.keys.all, ["projects"], ["calendar"]),
    onError: (e) => toast.error(e.message),
  });
}

export function useDuplicateTask() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (id: string) => api.post<Task>(`/tasks/${id}/duplicate`),
    onSuccess: () => {
      invalidate(tasksRes.keys.all);
      toast.success("Task duplicated");
    },
    onError: (e) => toast.error(e.message),
  });
}
