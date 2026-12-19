import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Download, File, FileImage, FileSpreadsheet, FileText, Loader2, RefreshCw, Search, Sparkles, Star, Trash2, Upload } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import { Markdown } from "@/components/common/Markdown";
import { Progress } from "@/components/common/Progress";
import { TagInput } from "@/components/common/TagInput";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton, Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAIStatus } from "@/hooks/use-capabilities";
import { useDebouncedValue } from "@/hooks/use-debounce";
import { useObjectUrl } from "@/hooks/use-object-url";
import { useInvalidate } from "@/lib/resource";
import { cn } from "@/lib/utils";
import { api, ApiError, saveBlob } from "@/services/api";
import type { DocumentItem } from "@/types/api";
import { timeAgo } from "@/utils/format";
import { documentsRes } from "../resources";

const ACCEPT = ".pdf,.docx,.xlsx,.txt,.md,.csv,.png,.jpg,.jpeg,.gif,.webp";
const ALLOWED = new Set(ACCEPT.split(",").map((e) => e.slice(1)));
const IMAGE = new Set(["png", "jpg", "jpeg", "gif", "webp"]);
const TEXTY = new Set(["txt", "md", "csv"]);

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}

function DocIcon({ ext, className }: { ext: string; className?: string }) {
  const Icon = IMAGE.has(ext) ? FileImage : ext === "xlsx" || ext === "csv" ? FileSpreadsheet : ext === "pdf" || ext === "docx" || TEXTY.has(ext) ? FileText : File;
  return <Icon className={className} aria-hidden />;
}

interface Storage {
  used_bytes: number;
  quota_bytes: number;
  max_upload_bytes: number;
  count: number;
  ocr_available: boolean;
}

function useStorage() {
  return useQuery({ queryKey: ["document-storage"], queryFn: () => api.get<Storage>("/documents/storage") });
}

function Uploader({ storage }: { storage?: Storage }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState<string[]>([]);
  const invalidate = useInvalidate();

  const uploadFiles = async (files: FileList | File[]) => {
    for (const f of Array.from(files)) {
      const ext = f.name.split(".").pop()?.toLowerCase() ?? "";
      if (!ALLOWED.has(ext)) {
        toast.error(`${f.name}: this file type isn't supported`);
        continue;
      }
      if (storage && f.size > storage.max_upload_bytes) {
        toast.error(`${f.name} is larger than ${formatBytes(storage.max_upload_bytes)}`);
        continue;
      }
      setBusy((b) => [...b, f.name]);
      const form = new FormData();
      form.append("file", f);
      try {
        await api.upload<DocumentItem>("/documents", form);
        toast.success(`Uploaded ${f.name}`);
      } catch (e) {
        toast.error(`${f.name}: ${e instanceof ApiError ? e.message : "upload failed"}`);
      } finally {
        setBusy((b) => b.filter((x) => x !== f.name));
        invalidate(["documents"], ["document-storage"]);
      }
    }
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    if (e.dataTransfer.files.length) void uploadFiles(e.dataTransfer.files);
  };

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={onDrop}
      className={cn("grid justify-items-center gap-2 rounded-xl border-2 border-dashed p-6 text-center transition-colors", drag ? "border-primary bg-accent/40" : "border-border")}
    >
      <Upload className="size-6 text-muted-foreground" aria-hidden />
      <p className="text-sm"><span className="font-medium">Drop files here</span> or</p>
      <Button size="sm" variant="secondary" onClick={() => inputRef.current?.click()}>Choose files</Button>
      <input ref={inputRef} type="file" multiple accept={ACCEPT} className="sr-only" aria-label="Upload documents" onChange={(e) => { if (e.target.files) void uploadFiles(e.target.files); e.target.value = ""; }} />
      <p className="text-caption text-muted-foreground">PDF, Word, Excel, text, CSV or images · up to {storage ? formatBytes(storage.max_upload_bytes) : "…"} each</p>
      {busy.length > 0 && <p className="flex items-center gap-2 text-caption text-muted-foreground" aria-live="polite"><Loader2 className="size-3 animate-spin" /> Uploading {busy.join(", ")}</p>}
    </div>
  );
}

function Preview({ doc }: { doc: DocumentItem }) {
  const inlineOk = doc.extension === "pdf" || IMAGE.has(doc.extension);
  const file = useObjectUrl(inlineOk ? `/documents/${doc.id}/download` : null, { inline: true });
  const text = useQuery({
    queryKey: ["documents", "text", doc.id],
    queryFn: () => api.get<{ content: string; total_chars: number; has_more: boolean }>(`/documents/${doc.id}/text`, { limit: 60_000 }),
    enabled: !inlineOk && doc.text_status === "ready",
  });
  if (inlineOk) {
    if (file.loading) return <Skeleton className="h-96" />;
    if (file.error || !file.url) return <p className="text-sm text-destructive">{file.error ?? "Preview unavailable"}</p>;
    // The blob is served by our own origin with a sandboxing CSP; nothing is publicly reachable.
    return doc.extension === "pdf" ? (
      <iframe title={`Preview of ${doc.title}`} src={file.url} className="h-[65vh] w-full rounded-lg border" />
    ) : (
      <img src={file.url} alt={doc.title} className="max-h-[65vh] w-full rounded-lg border object-contain" />
    );
  }
  if (doc.text_status === "pending" || doc.text_status === "processing") return <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" /> Extracting text…</p>;
  if (text.isLoading) return <Skeleton className="h-72" />;
  if (!text.data) return <p className="text-sm text-muted-foreground">{doc.text_error ?? "No preview available. Download the file to open it."}</p>;
  return (
    <div className="grid gap-2">
      <pre className="max-h-[60vh] overflow-auto rounded-lg border bg-muted/40 p-3 text-[12.5px] leading-relaxed whitespace-pre-wrap">{text.data.content}</pre>
      {text.data.has_more && <p className="text-caption text-muted-foreground">Showing the first part of {text.data.total_chars.toLocaleString()} characters. Download for the full file.</p>}
    </div>
  );
}

function AIAssist({ doc }: { doc: DocumentItem }) {
  const status = useAIStatus();
  const navigate = useNavigate();
  const [result, setResult] = useState<{ task: string; text: string; truncated: boolean } | null>(null);
  const assist = useMutation({
    mutationFn: (task: string) => api.post<{ text: string; truncated: boolean }>(`/ai/documents/${doc.id}/assist`, { task }),
    onSuccess: (r, task) => setResult({ task, text: r.text, truncated: r.truncated }),
    onError: (e) => toast.error(e.message),
  });
  if (!status.data?.configured) return <p className="text-sm text-muted-foreground">AI isn't configured on this server, so document summaries are unavailable. Everything else works.</p>;
  if (!status.data.personal_data_allowed)
    return (
      <p className="text-sm text-muted-foreground">
        To let AI read this document, allow it in <a href="/settings?tab=privacy" className="text-primary underline">Settings → Privacy</a>. The document text is then sent to the AI provider when you ask.
      </p>
    );
  if (doc.text_status !== "ready") return <p className="text-sm text-muted-foreground">AI can read this document once its text has been extracted.</p>;
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap gap-2">
        {[["summary", "Summarise"], ["key_points", "Key points"], ["action_items", "Action items"], ["explain", "Explain simply"]].map(([k, label]) => (
          <Button key={k} size="sm" variant={result?.task === k ? "subtle" : "secondary"} loading={assist.isPending && assist.variables === k} onClick={() => assist.mutate(k ?? "summary")}><Sparkles /> {label}</Button>
        ))}
        <Button size="sm" onClick={() => void navigate(`/assistant?doc=${doc.id}`)}><Bot /> Ask questions</Button>
      </div>
      {result && (
        <div className="rounded-lg border bg-surface p-3">
          <Markdown>{result.text}</Markdown>
          {result.truncated && <p className="mt-2 text-caption text-muted-foreground">This is a long document; only the beginning was analysed.</p>}
          <p className="mt-2 text-caption text-muted-foreground">Generated by AI from this document. Check important details.</p>
        </div>
      )}
    </div>
  );
}

function DocumentDialog({ doc, onClose }: { doc: DocumentItem; onClose: () => void }) {
  const update = documentsRes.useUpdate({ silent: false });
  const remove = documentsRes.useRemove();
  const qc = useQueryClient();
  const [title, setTitle] = useState(doc.title);
  const [folder, setFolder] = useState(doc.folder ?? "");
  const [tags, setTags] = useState(doc.tags);
  const reindex = useMutation({
    mutationFn: () => api.post(`/documents/${doc.id}/reindex`),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["documents"] }); toast.success("Text extraction restarted"); },
    onError: (e) => toast.error(e.message),
  });
  const download = async () => {
    try {
      const { blob } = await api.blob(`/documents/${doc.id}/download`);
      saveBlob(blob, doc.original_filename);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 pr-6"><DocIcon ext={doc.extension} className="size-5 shrink-0 text-muted-foreground" /> <span className="truncate">{doc.title}</span></DialogTitle>
          <DialogDescription>
            {doc.original_filename} · {formatBytes(doc.size_bytes)}{doc.page_count ? ` · ${doc.page_count} page${doc.page_count > 1 ? "s" : ""}` : ""} · uploaded {timeAgo(doc.created_at)}
          </DialogDescription>
        </DialogHeader>
        <Tabs defaultValue="preview">
          <TabsList>
            <TabsTrigger value="preview">Preview</TabsTrigger>
            <TabsTrigger value="ai"><Sparkles /> AI</TabsTrigger>
            <TabsTrigger value="details">Details</TabsTrigger>
          </TabsList>
          <TabsContent value="preview"><Preview doc={doc} /></TabsContent>
          <TabsContent value="ai"><AIAssist doc={doc} /></TabsContent>
          <TabsContent value="details">
            <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); update.mutate({ id: doc.id, title: title.trim() || doc.title, folder: folder.trim() || null, tags }); }}>
              <FormField label="Name"><Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} /></FormField>
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField label="Folder"><Input value={folder} onChange={(e) => setFolder(e.target.value)} maxLength={100} placeholder="e.g. Finance" /></FormField>
                <FormField label="Tags"><TagInput value={tags} onChange={setTags} /></FormField>
              </div>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-caption">
                <dt className="text-muted-foreground">Text</dt>
                <dd>{doc.text_status}{doc.text_chars ? ` · ${doc.text_chars.toLocaleString()} characters` : ""}{doc.text_error ? ` · ${doc.text_error}` : ""}</dd>
                <dt className="text-muted-foreground">SHA-256</dt>
                <dd className="truncate font-mono">{doc.sha256}</dd>
              </dl>
              <div className="flex flex-wrap justify-between gap-2">
                <div className="flex gap-2">
                  <ConfirmDialog trigger={<Button type="button" variant="ghost" className="text-destructive"><Trash2 /> Delete</Button>} title="Delete this document?" description="The file is permanently removed from storage." confirmLabel="Delete" destructive onConfirm={() => remove.mutate(doc.id, { onSuccess: onClose })} />
                  {(doc.text_status === "failed" || doc.text_status === "ready") && <Button type="button" variant="ghost" loading={reindex.isPending} onClick={() => reindex.mutate()}><RefreshCw /> Re-extract</Button>}
                </div>
                <Button type="submit" loading={update.isPending}>Save details</Button>
              </div>
            </form>
          </TabsContent>
        </Tabs>
        <div className="flex justify-end"><Button variant="secondary" onClick={() => void download()}><Download /> Download</Button></div>
      </DialogContent>
    </Dialog>
  );
}

export function DocumentsView() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [folder, setFolder] = useState<string>("__all");
  const debounced = useDebouncedValue(q, 250);
  const storage = useStorage();
  const folders = useQuery({ queryKey: ["documents", "folders"], queryFn: () => api.get<{ name: string | null; count: number }[]>("/documents/folders") });
  const docs = documentsRes.useList({ q: debounced || undefined, type: type || undefined, folder: folder === "__all" ? undefined : folder });
  const update = documentsRes.useUpdate();
  const selectedId = params.get("document");
  const selected = documentsRes.useOne(selectedId);
  const processing = docs.data?.items.some((d) => d.text_status === "pending" || d.text_status === "processing");
  const qc = useQueryClient();
  // Poll briefly while text extraction runs in the background.
  useQuery({ queryKey: ["documents", "poll"], queryFn: async () => { await qc.invalidateQueries({ queryKey: ["documents", "list"] }); return Date.now(); }, enabled: Boolean(processing), refetchInterval: 2500 });

  const pct = storage.data ? (storage.data.used_bytes / storage.data.quota_bytes) * 100 : 0;
  return (
    <div className="grid gap-4">
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_16rem]">
        <Uploader storage={storage.data} />
        <div className="grid content-center gap-2 rounded-xl border bg-surface p-4 shadow-card">
          <p className="text-sm font-medium">Storage</p>
          <Progress value={pct} tone={pct > 90 ? "destructive" : pct > 75 ? "warning" : "primary"} label="Storage used" />
          <p className="text-caption text-muted-foreground">{storage.data ? `${formatBytes(storage.data.used_bytes)} of ${formatBytes(storage.data.quota_bytes)} · ${storage.data.count} files` : "…"}</p>
          {storage.data && !storage.data.ocr_available && <p className="text-caption text-muted-foreground">Text in images (OCR) isn't available on this server.</p>}
        </div>
      </div>
      <div className="grid gap-2 sm:grid-cols-[1fr_10rem_10rem]">
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input className="pl-8" placeholder="Search by name" aria-label="Search documents" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <NativeSelect aria-label="Type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All types</option>
          <option value="pdf">PDF</option>
          <option value="docx">Word</option>
          <option value="xlsx">Excel</option>
          <option value="text">Text & CSV</option>
          <option value="image">Images</option>
        </NativeSelect>
        <NativeSelect aria-label="Folder" value={folder} onChange={(e) => setFolder(e.target.value)}>
          <option value="__all">All folders</option>
          <option value="">No folder</option>
          {folders.data?.filter((f) => f.name).map((f) => <option key={f.name} value={f.name ?? ""}>{f.name} ({f.count})</option>)}
        </NativeSelect>
      </div>
      {docs.isLoading ? (
        <ListSkeleton rows={5} />
      ) : !docs.data?.items.length ? (
        <EmptyState icon={FileText} title={q || type ? "No matching documents" : "No documents yet"} description="Upload files to keep them private, searchable and readable by your assistant (if you allow it)." />
      ) : (
        <ul className="grid gap-2">
          {docs.data.items.map((d) => (
            <li key={d.id} className="group flex items-center gap-3 rounded-xl border bg-surface px-3 py-2.5 shadow-card">
              <DocIcon ext={d.extension} className="size-5 shrink-0 text-muted-foreground" />
              <button type="button" className="focus-ring grid min-w-0 flex-1 rounded text-left" onClick={() => setParams((p) => { p.set("document", d.id); return p; })}>
                <span className="truncate text-sm font-medium">{d.title}</span>
                <span className="truncate text-caption text-muted-foreground">
                  {d.extension.toUpperCase()} · {formatBytes(d.size_bytes)} · {timeAgo(d.created_at)}{d.folder ? ` · ${d.folder}` : ""}{d.tags.length ? ` · ${d.tags.map((t) => `#${t}`).join(" ")}` : ""}
                </span>
              </button>
              {d.text_status === "processing" || d.text_status === "pending" ? (
                <Badge variant="outline"><Loader2 className="animate-spin" /> Reading</Badge>
              ) : d.text_status === "failed" ? (
                <Badge variant="destructive" title={d.text_error ?? undefined}>Text failed</Badge>
              ) : null}
              <Button variant="ghost" size="icon-sm" aria-label={d.is_favorite ? "Remove from favorites" : "Add to favorites"} aria-pressed={d.is_favorite} onClick={() => update.mutate({ id: d.id, is_favorite: !d.is_favorite })}>
                <Star className={cn(d.is_favorite && "fill-current text-warning")} />
              </Button>
            </li>
          ))}
        </ul>
      )}
      {selectedId && selected.data && <DocumentDialog doc={selected.data} onClose={() => setParams((p) => { p.delete("document"); return p; }, { replace: true })} />}
    </div>
  );
}
