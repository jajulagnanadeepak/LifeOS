import { useMutation } from "@tanstack/react-query";
import { Sparkles, Wand2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ListSkeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePreferences } from "@/features/settings/api";
import { useAIStatus } from "@/hooks/use-capabilities";
import { api, ApiError } from "@/services/api";
import { useUiStore, type QuickAddKind } from "@/stores/ui";
import type { QuickCaptureProposal } from "@/types/api";
import { QUICK_ADD_KINDS } from "./kinds";
import { BookmarkForm, EventForm, ExpenseForm, NoteForm, ReminderForm, TaskForm, type Prefill } from "./QuickAddForms";

/** Natural-language capture: AI proposes a structured record, the user reviews it in the normal form. */
function SmartCapture({ onProposal }: { onProposal: (p: QuickCaptureProposal) => void }) {
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const parse = useMutation({
    mutationFn: () => api.post<QuickCaptureProposal>("/ai/quick-capture", { text }),
    onSuccess: (p) => {
      setError(null);
      onProposal(p);
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Couldn't interpret that. Use the form below."),
  });
  return (
    <form
      className="grid gap-1.5"
      onSubmit={(e) => {
        e.preventDefault();
        if (text.trim()) parse.mutate();
      }}
    >
      <div className="flex gap-2">
        <div className="relative flex-1">
          <Sparkles className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-primary" aria-hidden />
          <Input value={text} onChange={(e) => setText(e.target.value)} className="pl-8" placeholder="Remind me tomorrow at 9 AM to review my project" aria-label="Describe what to capture" maxLength={1000} />
        </div>
        <Button type="submit" variant="subtle" loading={parse.isPending} disabled={!text.trim()}>
          {!parse.isPending && <Wand2 />} Interpret
        </Button>
      </div>
      {error && <p role="alert" className="text-caption text-destructive">{error}</p>}
    </form>
  );
}

export function QuickAddDialog() {
  const { quickAddOpen, setQuickAddOpen, quickAddKind, setQuickAddKind } = useUiStore();
  const prefs = usePreferences();
  const ai = useAIStatus();
  const [prefill, setPrefill] = useState<{ kind: QuickAddKind; fields: Prefill; explanation: string | null; n: number } | null>(null);
  const close = () => {
    setQuickAddOpen(false);
    setPrefill(null);
  };
  const initialFor = (k: QuickAddKind) => (prefill && prefill.kind === k ? prefill.fields : undefined);
  const keyFor = (k: QuickAddKind) => `${k}-${prefill?.kind === k ? prefill.n : 0}`;

  return (
    <Dialog open={quickAddOpen} onOpenChange={(o) => (o ? setQuickAddOpen(true) : close())}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Quick add</DialogTitle>
          <DialogDescription>Capture it now, organize it later.</DialogDescription>
        </DialogHeader>
        {ai.data?.configured && (
          <SmartCapture
            onProposal={(p) => {
              setQuickAddKind(p.kind);
              setPrefill((prev) => ({ kind: p.kind, fields: p.fields, explanation: p.explanation, n: (prev?.n ?? 0) + 1 }));
            }}
          />
        )}
        {prefill && (
          <p className="rounded-lg bg-accent/60 px-3 py-2 text-caption text-accent-foreground" role="status">
            <Sparkles className="mr-1 inline size-3" aria-hidden />
            Interpreted as a <strong>{prefill.kind}</strong>{prefill.explanation ? `: ${prefill.explanation}` : ""}. Review and edit below, then save.
          </p>
        )}
        <Tabs value={quickAddKind} onValueChange={(v) => setQuickAddKind(v as QuickAddKind)}>
          <TabsList className="flex h-auto w-full justify-start overflow-x-auto">
            {QUICK_ADD_KINDS.map((k) => (
              <TabsTrigger key={k.kind} value={k.kind} className="h-auto shrink-0 gap-1 px-2.5 py-1.5 text-[12.5px]">
                <k.icon aria-hidden /> {k.label}
              </TabsTrigger>
            ))}
          </TabsList>
          {!prefs.data ? (
            <div className="mt-4"><ListSkeleton /></div>
          ) : (
            <>
              <TabsContent value="task"><TaskForm key={keyFor("task")} prefs={prefs.data} onDone={close} initial={initialFor("task")} /></TabsContent>
              <TabsContent value="reminder"><ReminderForm key={keyFor("reminder")} prefs={prefs.data} onDone={close} initial={initialFor("reminder")} /></TabsContent>
              <TabsContent value="event"><EventForm key={keyFor("event")} prefs={prefs.data} onDone={close} initial={initialFor("event")} /></TabsContent>
              <TabsContent value="note"><NoteForm key={keyFor("note")} kind="note" prefs={prefs.data} onDone={close} initial={initialFor("note")} /></TabsContent>
              <TabsContent value="idea"><NoteForm key={keyFor("idea")} kind="idea" prefs={prefs.data} onDone={close} initial={initialFor("idea")} /></TabsContent>
              <TabsContent value="expense"><ExpenseForm key={keyFor("expense")} prefs={prefs.data} onDone={close} initial={initialFor("expense")} /></TabsContent>
              <TabsContent value="bookmark"><BookmarkForm key={keyFor("bookmark")} prefs={prefs.data} onDone={close} initial={initialFor("bookmark")} /></TabsContent>
            </>
          )}
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
