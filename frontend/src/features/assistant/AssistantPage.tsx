import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  Check,
  FileText,
  History,
  Lock,
  MessageSquarePlus,
  NotebookPen,
  Pencil,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";
import { Markdown } from "@/components/common/Markdown";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Textarea } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { ListSkeleton, Skeleton } from "@/components/ui/skeleton";
import { useUpdateAccountSettings } from "@/features/settings/api";
import { useAIStatus } from "@/hooks/use-capabilities";
import { cn } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import type { AIAction, AIMessage, AIMode, Conversation, DocumentItem, Page } from "@/types/api";
import { timeAgo } from "@/utils/format";
import { conversationsRes } from "../resources";

const MODES: { value: AIMode; label: string; hint: string }[] = [
  { value: "general", label: "General", hint: "Questions, writing and explanations. No personal data is shared." },
  { value: "personal", label: "My data", hint: "Uses your schedule, tasks, notes and documents to answer." },
  { value: "documents", label: "Documents", hint: "Answers only from the documents you choose." },
];

const SUGGESTIONS: Record<AIMode, string[]> = {
  general: ["Draft a polite email asking to reschedule a meeting", "Explain recursion with a simple example", "Rewrite this to sound more confident: ", "Make a 3-day study plan for SQL joins"],
  personal: ["Summarise my day", "What's overdue and what should I do first?", "Find my notes about travel", "Plan my week and create tasks for it"],
  documents: ["Summarise these documents", "List the key dates and deadlines", "What action items are mentioned?", "Explain the most technical part simply"],
};

const ACTION_LABEL: Record<AIAction["type"], string> = {
  create_task: "Create task",
  create_note: "Create note",
  create_reminder: "Set reminder",
  create_event: "Add event",
  create_study_plan: "Create study plan",
};

function useMessages(id: string | null) {
  return useQuery({ queryKey: ["conversations", "messages", id], queryFn: () => api.get<AIMessage[]>(`/ai/conversations/${id}/messages`), enabled: Boolean(id) });
}

function ActionCard({ message, action }: { message: AIMessage; action: AIAction }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [payload, setPayload] = useState<Record<string, unknown>>(action.payload);
  const decide = useMutation({
    mutationFn: (decision: "confirm" | "dismiss") =>
      api.post<AIMessage>(`/ai/messages/${message.id}/actions/${action.id}`, { decision, payload: decision === "confirm" && editing ? payload : undefined }),
    onSuccess: (_, decision) => {
      void qc.invalidateQueries({ queryKey: ["conversations", "messages", message.conversation_id] });
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(decision === "confirm" ? "Done" : "Dismissed");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Couldn't complete the action"),
  });
  const editable = Object.entries(payload).filter(([, v]) => typeof v === "string" || v === null);
  return (
    <div className={cn("grid gap-2 rounded-lg border bg-surface p-3", action.status === "proposed" && "border-primary/40")}>
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-sm font-medium">
          <Sparkles className="size-4 text-primary" aria-hidden /> {ACTION_LABEL[action.type]}
        </span>
        {action.status !== "proposed" && <Badge variant={action.status === "executed" ? "success" : "outline"} className="capitalize">{action.status}</Badge>}
      </div>
      {editing ? (
        <div className="grid gap-2">
          {editable.map(([k, v]) => (
            <label key={k} className="grid gap-1 text-caption text-muted-foreground">
              {k.replace(/_/g, " ")}
              <Input value={String(v ?? "")} onChange={(e) => setPayload((p) => ({ ...p, [k]: e.target.value || null }))} />
            </label>
          ))}
        </div>
      ) : (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-caption">
          {Object.entries(action.payload)
            .filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length))
            .slice(0, 6)
            .map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted-foreground capitalize">{k.replace(/_/g, " ")}</dt>
                <dd className="truncate">{Array.isArray(v) ? `${v.length} item(s)` : String(v)}</dd>
              </div>
            ))}
        </dl>
      )}
      {action.status === "proposed" ? (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" loading={decide.isPending && decide.variables === "confirm"} onClick={() => decide.mutate("confirm")}><Check /> Confirm</Button>
          {action.type !== "create_study_plan" && <Button size="sm" variant="secondary" onClick={() => setEditing((e) => !e)}><Pencil /> {editing ? "Done editing" : "Edit"}</Button>}
          <Button size="sm" variant="ghost" onClick={() => decide.mutate("dismiss")}><X /> Dismiss</Button>
        </div>
      ) : (
        action.result && <Link to={action.result.url} className="text-caption text-primary hover:underline">Open “{action.result.label}”</Link>
      )}
    </div>
  );
}

function MessageBubble({ m }: { m: AIMessage }) {
  const isUser = m.role === "user";
  return (
    <li className={cn("flex gap-3", isUser && "justify-end")}>
      {!isUser && <div className="mt-1 flex size-7 shrink-0 items-center justify-center rounded-full bg-accent text-accent-foreground"><Bot className="size-4" aria-hidden /></div>}
      <div className={cn("grid max-w-[85%] gap-2", isUser && "justify-items-end")}>
        <div className={cn("rounded-2xl px-4 py-2.5 text-sm", isUser ? "rounded-br-md bg-primary text-primary-foreground" : "rounded-bl-md border bg-surface")}>
          {isUser ? <p className="whitespace-pre-wrap">{m.content}</p> : <Markdown>{m.content}</Markdown>}
        </div>
        {!isUser && m.sources.length > 0 && (
          <div className="flex flex-wrap gap-1.5" aria-label="Sources">
            {m.sources.map((s) => (
              <Link key={s.ref + s.id} to={s.url} title={s.excerpt} className="focus-ring inline-flex max-w-56 items-center gap-1 rounded-full border bg-surface px-2 py-0.5 text-caption text-muted-foreground hover:text-foreground">
                {s.type === "document" ? <FileText className="size-3" aria-hidden /> : <NotebookPen className="size-3" aria-hidden />}
                <span className="font-medium">{s.ref}</span>
                <span className="truncate">{s.title}{s.location ? ` · ${s.location}` : ""}</span>
              </Link>
            ))}
          </div>
        )}
        {!isUser && m.actions.map((a) => <ActionCard key={a.id} message={m} action={a} />)}
      </div>
    </li>
  );
}

function DocumentPicker({ selected, onChange, onClose }: { selected: string[]; onChange: (ids: string[]) => void; onClose: () => void }) {
  const [q, setQ] = useState("");
  const docs = useQuery({ queryKey: ["documents", "list", { picker: true, q }], queryFn: () => api.get<Page<DocumentItem>>("/documents", { limit: 100, q: q || undefined }) });
  const [ids, setIds] = useState<string[]>(selected);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Choose documents</DialogTitle>
          <DialogDescription>The assistant answers only from these documents (up to 20).</DialogDescription>
        </DialogHeader>
        <Input placeholder="Search documents" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search documents" />
        <ul className="grid max-h-72 gap-0.5 overflow-y-auto">
          {docs.isLoading && <ListSkeleton />}
          {docs.data?.items.length === 0 && <p className="py-6 text-center text-sm text-muted-foreground">No documents yet. <Link className="text-primary underline" to="/vault?tab=documents">Upload one</Link>.</p>}
          {docs.data?.items.map((d) => (
            <li key={d.id}>
              <label className="flex items-center gap-3 rounded-lg px-2 py-2 hover:bg-muted/60">
                <Checkbox checked={ids.includes(d.id)} onCheckedChange={(v) => setIds((prev) => (v === true ? [...prev, d.id].slice(0, 20) : prev.filter((x) => x !== d.id)))} />
                <span className="min-w-0 flex-1 truncate text-sm">{d.title}</span>
                {d.text_status !== "ready" && <Badge variant="outline">{d.text_status}</Badge>}
              </label>
            </li>
          ))}
        </ul>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={() => { onChange(ids); onClose(); }}>Use {ids.length} document{ids.length === 1 ? "" : "s"}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

const PROVIDER_LABELS: Record<string, string> = { groq: "Groq", gemini: "Google Gemini" };

function providerLabel(provider: string | undefined): string {
  return (provider && PROVIDER_LABELS[provider]) || "the configured AI provider";
}

function ConsentCard({ provider }: { provider?: string }) {
  const update = useUpdateAccountSettings();
  const qc = useQueryClient();
  return (
    <Card className="border-primary/30">
      <CardHeader>
        <div className="grid gap-1">
          <CardTitle className="flex items-center gap-2"><ShieldCheck className="size-4 text-primary" /> Allow the assistant to use your data?</CardTitle>
          <CardDescription>
            In this mode, relevant tasks, events, notes and document passages are sent to the AI provider ({providerLabel(provider)}) to answer you. Nothing is shared in General mode.
            You can turn this off anytime in Settings → Privacy; doing so also deletes the AI search index built from your data.
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <Button
          loading={update.isPending}
          onClick={() => update.mutate({ privacy_ai_use_personal_data: true }, { onSuccess: () => void qc.invalidateQueries({ queryKey: ["ai-status"] }) })}
        >
          <Lock /> Allow for my account
        </Button>
      </CardContent>
    </Card>
  );
}

function ConversationList({ activeId, onSelect, onNew }: { activeId: string | null; onSelect: (id: string) => void; onNew: () => void }) {
  const convs = conversationsRes.useList();
  const remove = conversationsRes.useRemove();
  const update = conversationsRes.useUpdate();
  const [renaming, setRenaming] = useState<string | null>(null);
  const [name, setName] = useState("");
  return (
    <div className="grid content-start gap-2">
      <Button onClick={onNew} className="w-full"><MessageSquarePlus /> New chat</Button>
      {convs.isLoading ? (
        <ListSkeleton rows={4} />
      ) : !convs.data?.items.length ? (
        <p className="px-2 py-4 text-caption text-muted-foreground">Your conversations will be listed here.</p>
      ) : (
        <ul className="grid gap-0.5">
          {convs.data.items.map((c) => (
            <li key={c.id} className={cn("group flex items-center gap-1 rounded-lg pr-1 hover:bg-muted/60", c.id === activeId && "bg-muted")}>
              {renaming === c.id ? (
                <form className="flex-1 p-1" onSubmit={(e) => { e.preventDefault(); if (name.trim()) update.mutate({ id: c.id, title: name.trim() }); setRenaming(null); }}>
                  <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} onBlur={() => setRenaming(null)} aria-label="Conversation name" className="h-8" />
                </form>
              ) : (
                <button type="button" onClick={() => onSelect(c.id)} className="focus-ring grid min-w-0 flex-1 rounded-lg px-2 py-1.5 text-left">
                  <span className="truncate text-sm">{c.title}</span>
                  <span className="text-caption text-muted-foreground">{MODES.find((m) => m.value === c.mode)?.label} · {timeAgo(c.updated_at)}</span>
                </button>
              )}
              <Button variant="ghost" size="icon-sm" className="sm:opacity-0 sm:group-hover:opacity-100" aria-label={`Rename "${c.title}"`} onClick={() => { setRenaming(c.id); setName(c.title); }}><Pencil /></Button>
              <ConfirmDialog
                trigger={<Button variant="ghost" size="icon-sm" className="sm:opacity-0 sm:group-hover:opacity-100" aria-label={`Delete "${c.title}"`}><Trash2 /></Button>}
                title="Delete this conversation?"
                description="Its messages are permanently removed."
                confirmLabel="Delete"
                destructive
                onConfirm={() => remove.mutate(c.id)}
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function AssistantPage() {
  const status = useAIStatus();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const activeId = params.get("c");
  const convs = conversationsRes.useList();
  const active: Conversation | undefined = convs.data?.items.find((c) => c.id === activeId);
  const messages = useMessages(activeId);
  // Start a document conversation from the vault: /assistant?doc=<id>
  const [mode, setMode] = useState<AIMode>(() => (params.get("doc") ? "documents" : "general"));
  const [docIds, setDocIds] = useState<string[]>(() => (params.get("doc") ? [params.get("doc") as string] : []));
  const [picking, setPicking] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<{ user: string; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const currentMode = active?.mode ?? mode;
  const currentDocs = active ? active.document_ids : docIds;
  const needsConsent = currentMode !== "general" && status.data && !status.data.personal_data_allowed;

  useEffect(() => {
    if (params.get("doc")) setParams({}, { replace: true });
  }, [params, setParams]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages.data, pending?.text]);

  const startNew = () => {
    setParams({}, { replace: true });
    setMode("general");
    setDocIds([]);
    setHistoryOpen(false);
    setError(null);
  };

  const send = async (text: string) => {
    const content = text.trim();
    if (!content || pending) return;
    setError(null);
    let convId = activeId;
    try {
      if (!convId) {
        const c = await api.post<Conversation>("/ai/conversations", { mode, document_ids: docIds });
        convId = c.id;
        void qc.invalidateQueries({ queryKey: ["conversations"] });
        setParams({ c: c.id }, { replace: true });
      }
      setInput("");
      setPending({ user: content, text: "" });
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      await api.stream(
        `/ai/conversations/${convId}/messages`,
        { content, stream: true },
        (e) => {
          if (e.type === "delta") setPending((p) => (p ? { ...p, text: p.text + (e.text ?? "") } : p));
          if (e.type === "error") setError(e.text ?? (e as { message?: string }).message ?? "The assistant couldn't answer.");
        },
        ctrl.signal,
      );
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError(e instanceof ApiError ? e.message : "The assistant couldn't answer. Please try again.");
    } finally {
      abortRef.current = null;
      setPending(null);
      void qc.invalidateQueries({ queryKey: ["conversations"] });
      void qc.invalidateQueries({ queryKey: ["ai-usage"] });
    }
  };

  const changeMode = async (m: AIMode) => {
    if (active) {
      await api.patch(`/ai/conversations/${active.id}`, { mode: m });
      void qc.invalidateQueries({ queryKey: ["conversations"] });
    } else setMode(m);
  };
  const changeDocs = async (ids: string[]) => {
    if (active) {
      await api.patch(`/ai/conversations/${active.id}`, { document_ids: ids });
      void qc.invalidateQueries({ queryKey: ["conversations"] });
    } else setDocIds(ids);
  };

  const list = useMemo(() => messages.data ?? [], [messages.data]);
  const showEmpty = !activeId && !pending;

  if (status.isLoading) return <ListSkeleton rows={6} />;

  if (status.data && !status.data.configured) {
    return (
      <div className="mx-auto grid max-w-2xl gap-4">
        <h1 className="text-display font-semibold">Assistant</h1>
        <Card>
          <CardHeader>
            <div className="grid gap-1">
              <CardTitle className="flex items-center gap-2"><Bot className="size-5 text-primary" /> AI isn't set up on this server</CardTitle>
              <CardDescription>LifeOS works fully without AI. To enable the assistant, the server administrator adds a Groq API key.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm">
            <ol className="list-decimal space-y-1 pl-5 text-muted-foreground">
              <li>Create an API key at console.groq.com/keys.</li>
              <li>Set <code className="rounded bg-muted px-1">AI_PROVIDER=groq</code> and <code className="rounded bg-muted px-1">GROQ_API_KEY=…</code> in the server's <code className="rounded bg-muted px-1">.env</code> file (never in the web app).</li>
              <li>Restart the backend. This page will then show the assistant.</li>
            </ol>
            <p className="text-muted-foreground">Until then, search, quick add, documents and every other module keep working normally.</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[16rem_minmax(0,1fr)]">
      <aside className="hidden lg:block">
        <ConversationList activeId={activeId} onSelect={(id) => setParams({ c: id })} onNew={startNew} />
      </aside>
      <Sheet open={historyOpen} onOpenChange={setHistoryOpen}>
        <SheetContent side="left" className="p-4 pt-12 lg:hidden">
          <SheetTitle className="sr-only">Conversations</SheetTitle>
          <SheetDescription className="sr-only">Previous chats</SheetDescription>
          <ConversationList activeId={activeId} onSelect={(id) => { setParams({ c: id }); setHistoryOpen(false); }} onNew={startNew} />
        </SheetContent>
      </Sheet>

      <section className="flex min-h-[calc(100dvh-10rem)] flex-col rounded-xl border bg-surface shadow-card" aria-label="Chat">
        <header className="flex flex-wrap items-center gap-2 border-b px-3 py-2">
          <Button variant="ghost" size="icon-sm" className="lg:hidden" aria-label="Show conversations" onClick={() => setHistoryOpen(true)}><History /></Button>
          <h1 className="min-w-0 flex-1 truncate text-sm font-semibold">{active?.title ?? "New chat"}</h1>
          <NativeSelect aria-label="Assistant mode" value={currentMode} onChange={(e) => void changeMode(e.target.value as AIMode)} className="h-8 w-auto text-caption">
            {MODES.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
          </NativeSelect>
          {currentMode === "documents" && (
            <Button size="sm" variant="secondary" onClick={() => setPicking(true)}><FileText /> {currentDocs.length ? `${currentDocs.length} document${currentDocs.length > 1 ? "s" : ""}` : "Choose documents"}</Button>
          )}
        </header>
        <p className="border-b bg-muted/40 px-4 py-1.5 text-caption text-muted-foreground">{MODES.find((m) => m.value === currentMode)?.hint}</p>

        <div className="flex-1 overflow-y-auto px-3 py-4 sm:px-5">
          {needsConsent && <div className="mb-4"><ConsentCard provider={status.data?.provider} /></div>}
          {showEmpty ? (
            <div className="grid justify-items-center gap-4 py-8 text-center">
              <div className="flex size-12 items-center justify-center rounded-full bg-accent text-accent-foreground"><Sparkles className="size-5" /></div>
              <div className="grid gap-1">
                <p className="font-medium">How can I help?</p>
                <p className="text-caption text-muted-foreground">Answers can be wrong. Anything that would change your data is shown for you to confirm first.</p>
              </div>
              <div className="grid w-full max-w-lg gap-2 sm:grid-cols-2">
                {SUGGESTIONS[currentMode].map((s) => (
                  <button key={s} type="button" disabled={Boolean(needsConsent) || (currentMode === "documents" && !currentDocs.length)} onClick={() => (s.endsWith(": ") ? setInput(s) : void send(s))} className="focus-ring rounded-lg border bg-surface px-3 py-2 text-left text-sm hover:bg-muted disabled:opacity-50">
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : messages.isLoading ? (
            <div className="grid gap-3"><Skeleton className="h-12 w-2/3" /><Skeleton className="ml-auto h-10 w-1/2" /></div>
          ) : (
            <ul className="grid gap-4">
              {list.map((m) => <MessageBubble key={m.id} m={m} />)}
              {pending && (
                <>
                  {!(list[list.length - 1]?.role === "user" && list[list.length - 1]?.content === pending.user) && (
                    <li className="flex justify-end"><div className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-foreground">{pending.user}</div></li>
                  )}
                  <li className="flex gap-3">
                    <div className="mt-1 flex size-7 shrink-0 items-center justify-center rounded-full bg-accent text-accent-foreground"><Bot className="size-4" aria-hidden /></div>
                    <div className="max-w-[85%] rounded-2xl rounded-bl-md border bg-surface px-4 py-2.5 text-sm" aria-live="polite">
                      {pending.text ? <Markdown>{pending.text.replace(/```lifeos-actions[\s\S]*$/, "")}</Markdown> : <span className="inline-flex gap-1 text-muted-foreground">Thinking<span className="animate-pulse">…</span></span>}
                    </div>
                  </li>
                </>
              )}
            </ul>
          )}
          {error && (
            <div role="alert" className="mt-4 flex items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
              {error}
              <Button size="sm" variant="ghost" onClick={() => setError(null)}>Dismiss</Button>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form
          className="flex items-end gap-2 border-t p-3"
          onSubmit={(e) => {
            e.preventDefault();
            void send(input);
          }}
        >
          <Textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send(input);
              }
            }}
            rows={1}
            maxLength={8000}
            placeholder={currentMode === "documents" && !currentDocs.length ? "Choose documents first…" : "Message the assistant (Enter to send, Shift+Enter for a new line)"}
            aria-label="Message"
            className="max-h-40 min-h-10 flex-1 resize-none"
            disabled={Boolean(needsConsent) || (currentMode === "documents" && !currentDocs.length)}
          />
          {pending ? (
            <Button type="button" variant="secondary" size="icon" aria-label="Stop" onClick={() => abortRef.current?.abort()}><Square /></Button>
          ) : (
            <Button type="submit" size="icon" aria-label="Send" disabled={!input.trim() || Boolean(needsConsent)}><Send /></Button>
          )}
        </form>
      </section>
      {picking && <DocumentPicker selected={currentDocs} onChange={(ids) => void changeDocs(ids)} onClose={() => setPicking(false)} />}
      {convs.isError && <EmptyState icon={Bot} title="Couldn't load conversations" />}
    </div>
  );
}
