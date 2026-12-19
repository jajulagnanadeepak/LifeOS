import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, BellOff, CheckCheck, Mail, MailCheck, MailX, Settings, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Segmented } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";
import type { AppNotification, Page } from "@/types/api";
import { timeAgo } from "@/utils/format";

const KINDS = ["reminder", "task", "deadline", "event", "subscription", "budget", "study", "career", "automation", "briefing", "system"];

interface Delivery {
  id: string;
  notification_id: string;
  status: "pending" | "sent" | "failed";
  attempts: number;
  error: string | null;
  sent_at: string | null;
  created_at: string;
}

export function NotificationsPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [show, setShow] = useState<"all" | "unread">("all");
  const [kind, setKind] = useState("");
  const list = useQuery({ queryKey: ["notifications", "page", show, kind], queryFn: () => api.get<Page<AppNotification>>("/notifications", { limit: 100, unread_only: show === "unread", kind: kind || undefined }) });
  const channels = useQuery({ queryKey: ["notifications", "channels"], queryFn: () => api.get<{ email_configured: boolean; email_enabled: boolean }>("/notifications/channels") });
  const deliveries = useQuery({ queryKey: ["notifications", "deliveries"], queryFn: () => api.get<Page<Delivery>>("/notifications/deliveries", { limit: 20 }), enabled: Boolean(channels.data?.email_configured) });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["notifications"] });
  const action = useMutation({ mutationFn: ({ path, method }: { path: string; method: "POST" | "DELETE" }) => (method === "POST" ? api.post(path) : api.delete(path)), onSuccess: refresh });

  return (
    <>
      <PageHeader
        title="Notifications"
        description="Reminders, deadlines and alerts from across LifeOS."
        actions={
          <>
            <Button variant="secondary" onClick={() => action.mutate({ path: "/notifications/read-all", method: "POST" })}><CheckCheck /> Mark all read</Button>
            <ConfirmDialog trigger={<Button variant="ghost"><Trash2 /> Clear read</Button>} title="Delete read notifications?" description="Unread notifications are kept." confirmLabel="Delete" destructive onConfirm={() => action.mutate({ path: "/notifications/read", method: "DELETE" })} />
          </>
        }
      />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <Card>
          <CardContent className="grid gap-3 pt-4">
            <div className="flex flex-wrap items-center gap-2">
              <Segmented label="Show" value={show} onChange={setShow} options={[{ value: "all", label: "All" }, { value: "unread", label: "Unread" }]} />
              <NativeSelect aria-label="Type" className="h-8 w-auto text-caption capitalize" value={kind} onChange={(e) => setKind(e.target.value)}>
                <option value="">All types</option>
                {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
              </NativeSelect>
            </div>
            {list.isLoading ? <ListSkeleton rows={6} /> : !list.data?.items.length ? (
              <EmptyState icon={BellOff} title="You're all caught up" description="Reminders, deadlines and automation messages will appear here." />
            ) : (
              <ul className="grid gap-0.5">
                {list.data.items.map((n) => (
                  <li key={n.id} className="group flex items-start gap-3 rounded-lg px-2 py-2.5 hover:bg-muted/60">
                    <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-primary")} aria-label={n.read_at ? undefined : "Unread"} />
                    <button
                      type="button"
                      className="focus-ring grid min-w-0 flex-1 gap-0.5 rounded text-left"
                      onClick={() => {
                        if (!n.read_at) action.mutate({ path: `/notifications/${n.id}/read`, method: "POST" });
                        if (n.link) void navigate(n.link);
                      }}
                    >
                      <span className={cn("text-sm", !n.read_at && "font-medium")}>{n.title}</span>
                      {n.body && <span className="text-caption text-muted-foreground">{n.body}</span>}
                      <span className="flex items-center gap-2 text-caption text-muted-foreground"><Badge variant="outline" className="capitalize">{n.kind}</Badge> {timeAgo(n.created_at)}</span>
                    </button>
                    <div className="flex sm:opacity-0 sm:group-hover:opacity-100">
                      <Button variant="ghost" size="icon-sm" aria-label={n.read_at ? "Mark unread" : "Mark read"} onClick={() => action.mutate({ path: `/notifications/${n.id}/${n.read_at ? "unread" : "read"}`, method: "POST" })}>{n.read_at ? <Bell /> : <CheckCheck />}</Button>
                      <Button variant="ghost" size="icon-sm" aria-label="Delete notification" onClick={() => action.mutate({ path: `/notifications/${n.id}`, method: "DELETE" })}><Trash2 /></Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <div className="grid content-start gap-4">
          <Card>
            <CardHeader><CardTitle>Delivery</CardTitle></CardHeader>
            <CardContent className="grid gap-2 text-sm">
              <p className="flex items-center gap-2"><Bell className="size-4 text-success" /> In-app: on</p>
              <p className="flex items-center gap-2">
                <Mail className="size-4 text-muted-foreground" />
                Email: {channels.data?.email_configured ? (channels.data.email_enabled ? "on" : "off (turn on in Settings)") : "not configured on this server"}
              </p>
              <Button asChild variant="secondary" size="sm" className="w-fit"><Link to="/settings?tab=notifications"><Settings /> Preferences</Link></Button>
            </CardContent>
          </Card>
          {channels.data?.email_configured && (
            <Card>
              <CardHeader><CardTitle>Email history</CardTitle></CardHeader>
              <CardContent>
                {!deliveries.data?.items.length ? <p className="text-caption text-muted-foreground">No emails yet.</p> : (
                  <ul className="grid gap-1.5">
                    {deliveries.data.items.map((d) => (
                      <li key={d.id} className="flex items-start gap-2 text-caption">
                        {d.status === "sent" ? <MailCheck className="size-4 text-success" /> : d.status === "failed" ? <MailX className="size-4 text-destructive" /> : <Mail className="size-4 text-muted-foreground" />}
                        <span className="grid"><span className="capitalize">{d.status}{d.attempts > 1 ? ` after ${d.attempts} attempts` : ""} · {timeAgo(d.sent_at ?? d.created_at)}</span>{d.error && <span className="text-destructive">{d.error}</span>}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
