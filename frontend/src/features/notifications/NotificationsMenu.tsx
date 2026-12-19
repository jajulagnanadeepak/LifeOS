import { Popover } from "radix-ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, BellOff, CheckCheck } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ListSkeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";
import { qk } from "@/services/query-client";
import type { AppNotification, Page } from "@/types/api";
import { timeAgo } from "@/utils/format";

export function NotificationsMenu() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const count = useQuery({
    queryKey: [...qk.notifications, "count"],
    queryFn: () => api.get<{ count: number }>("/notifications/unread-count"),
    refetchInterval: 60_000,
  });
  const list = useQuery({
    queryKey: [...qk.notifications, "list"],
    queryFn: () => api.get<Page<AppNotification>>("/notifications", { limit: 15 }),
    enabled: false,
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: qk.notifications });
  const readAll = useMutation({ mutationFn: () => api.post("/notifications/read-all"), onSuccess: refresh });
  const readOne = useMutation({ mutationFn: (id: string) => api.post(`/notifications/${id}/read`), onSuccess: refresh });
  const unread = count.data?.count ?? 0;

  // Browser notifications: only if the user enabled them in Settings and granted permission.
  const lastUnread = useRef<number | null>(null);
  useEffect(() => {
    const prev = lastUnread.current;
    lastUnread.current = unread;
    if (prev === null || unread <= prev) return;
    if (localStorage.getItem("lifeos-browser-notify") !== "1" || !("Notification" in window) || Notification.permission !== "granted") return;
    void api.get<Page<AppNotification>>("/notifications", { limit: unread - prev, unread_only: true }).then((r) => {
      for (const n of r.items) new Notification(n.title, { body: n.body ?? undefined, tag: n.id });
    });
  }, [unread]);

  return (
    <Popover.Root onOpenChange={(open) => open && void list.refetch()}>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="icon" aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"} className="relative">
          <Bell />
          {unread > 0 && (
            <span className="absolute top-1.5 right-1.5 flex min-w-4 items-center justify-center rounded-full bg-primary px-1 text-[10px] leading-4 font-semibold text-primary-foreground">
              {unread > 9 ? "9+" : unread}
            </span>
          )}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={6} className="z-50 w-[min(22rem,calc(100vw-1.5rem))] rounded-xl border bg-surface shadow-pop outline-none animate-enter">
          <div className="flex items-center justify-between border-b px-4 py-3">
            <p className="text-sm font-semibold">Notifications</p>
            <Button variant="ghost" size="sm" disabled={unread === 0} loading={readAll.isPending} onClick={() => readAll.mutate()}>
              <CheckCheck /> Mark all read
            </Button>
          </div>
          <div className="max-h-96 overflow-y-auto p-2" aria-live="polite">
            {list.isLoading || list.isFetching && !list.data ? (
              <div className="p-3"><ListSkeleton /></div>
            ) : !list.data?.items.length ? (
              <EmptyState compact icon={BellOff} title="You're all caught up" description="Reminders you set will appear here when they're due." />
            ) : (
              <ul className="grid gap-0.5">
                {list.data.items.map((n) => (
                  <li key={n.id}>
                    <Popover.Close asChild>
                      <button
                        type="button"
                        className="focus-ring flex w-full gap-3 rounded-lg px-3 py-2.5 text-left hover:bg-muted"
                        onClick={() => {
                          if (!n.read_at) readOne.mutate(n.id);
                          if (n.link) void navigate(n.link);
                        }}
                      >
                        <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-primary")} aria-hidden />
                        <span className="grid min-w-0 gap-0.5">
                          <span className="truncate text-sm font-medium">{n.title}</span>
                          {n.body && <span className="line-clamp-2 text-caption text-muted-foreground">{n.body}</span>}
                          <span className="text-caption text-muted-foreground">{timeAgo(n.created_at)}</span>
                        </span>
                      </button>
                    </Popover.Close>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="border-t p-2">
            <Popover.Close asChild>
              <Link to="/notifications" className="focus-ring block rounded-md px-3 py-1.5 text-center text-caption font-medium text-primary hover:bg-muted">View all notifications</Link>
            </Popover.Close>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
