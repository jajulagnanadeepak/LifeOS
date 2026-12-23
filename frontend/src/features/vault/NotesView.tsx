import { useQuery } from "@tanstack/react-query";
import { Archive, ArchiveRestore, ArrowLeft, Check, Eye, Folder, NotebookPen, Pencil, Pin, Plus, Search, Star, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { Markdown } from "@/components/common/Markdown";
import { TagInput } from "@/components/common/TagInput";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Input, Textarea } from "@/components/ui/input";
import { ListSkeleton } from "@/components/ui/skeleton";
import { useDebouncedValue } from "@/hooks/use-debounce";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";
import type { Note } from "@/types/api";
import { timeAgo } from "@/utils/format";
import { notesRes } from "../resources";

function NoteEditor({ note, onBack }: { note: Note; onBack: () => void }) {
  const update = notesRes.useUpdate();
  const remove = notesRes.useRemove();
  const [title, setTitle] = useState(note.title);
  const [content, setContent] = useState(note.content);
  const [folder, setFolder] = useState(note.folder ?? "");
  const [tags, setTags] = useState(note.tags);
  const [preview, setPreview] = useState(false);
  const snapshot = (v: { title: string; content: string; folder: string; tags: string[] }) => JSON.stringify(v);
  const [savedSnapshot, setSavedSnapshot] = useState(() => snapshot({ title: note.title, content: note.content, folder: note.folder ?? "", tags: note.tags }));
  const current = snapshot({ title, content, folder, tags });
  const debounced = useDebouncedValue(current, 800);
  const folders = useQuery({ queryKey: ["notes", "folders"], queryFn: () => api.get<{ name: string | null }[]>("/notes/folders") });
  const saved: "saved" | "saving" | "dirty" = update.isPending ? "saving" : current === savedSnapshot ? "saved" : "dirty";

  // Autosave after a short pause in typing.
  useEffect(() => {
    if (debounced === savedSnapshot) return;
    const v = JSON.parse(debounced) as { title: string; content: string; folder: string; tags: string[] };
    if (!v.title.trim()) return;
    update.mutate(
      { id: note.id, title: v.title.trim(), content: v.content, folder: v.folder.trim() || null, tags: v.tags },
      { onSuccess: () => setSavedSnapshot(debounced) },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  return (
    <Card className="grid gap-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" onClick={onBack}><ArrowLeft /> Notes</Button>
        <span className="ml-auto flex items-center gap-1 text-caption text-muted-foreground" aria-live="polite">
          {saved === "saved" ? <><Check className="size-3" /> Saved</> : saved === "saving" ? "Saving…" : title.trim() ? "Unsaved changes" : "A title is required to save"}
        </span>
        <Button variant="secondary" size="sm" onClick={() => setPreview((p) => !p)} aria-pressed={preview}>{preview ? <><Pencil /> Edit</> : <><Eye /> Preview</>}</Button>
        <Button variant="ghost" size="icon-sm" aria-label={note.is_pinned ? "Unpin" : "Pin"} aria-pressed={note.is_pinned} onClick={() => update.mutate({ id: note.id, is_pinned: !note.is_pinned })}><Pin className={cn(note.is_pinned && "fill-current text-primary")} /></Button>
        <Button variant="ghost" size="icon-sm" aria-label={note.is_favorite ? "Remove from favorites" : "Add to favorites"} aria-pressed={note.is_favorite} onClick={() => update.mutate({ id: note.id, is_favorite: !note.is_favorite })}><Star className={cn(note.is_favorite && "fill-current text-warning")} /></Button>
        <Button variant="ghost" size="icon-sm" aria-label={note.is_archived ? "Unarchive" : "Archive"} onClick={() => update.mutate({ id: note.id, is_archived: !note.is_archived }, { onSuccess: onBack })}>{note.is_archived ? <ArchiveRestore /> : <Archive />}</Button>
        <ConfirmDialog
          trigger={<Button variant="ghost" size="icon-sm" aria-label="Delete note"><Trash2 /></Button>}
          title="Delete this note?"
          description="This permanently removes the note. It can't be undone."
          confirmLabel="Delete"
          destructive
          onConfirm={() => remove.mutate(note.id, { onSuccess: onBack })}
        />
      </div>
      <Input value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Title" className="h-11 border-transparent px-1 text-xl font-semibold shadow-none hover:border-transparent focus-visible:ring-0" maxLength={300} />
      <div className="grid gap-2 sm:grid-cols-[14rem_1fr]">
        <Input list="note-folders" value={folder} onChange={(e) => setFolder(e.target.value)} placeholder="Folder (optional)" aria-label="Folder" maxLength={100} />
        <datalist id="note-folders">{folders.data?.filter((f) => f.name).map((f) => <option key={f.name} value={f.name ?? ""} />)}</datalist>
        <TagInput value={tags} onChange={setTags} />
      </div>
      {preview ? (
        <div className="min-h-[50vh] rounded-md border p-4">{content.trim() ? <Markdown>{content}</Markdown> : <p className="text-muted-foreground">Nothing to preview yet.</p>}</div>
      ) : (
        <Textarea value={content} onChange={(e) => setContent(e.target.value)} aria-label="Content" placeholder="Write in Markdown: # Heading, **bold**, - lists, [links](https://…)" className="min-h-[50vh] font-mono text-[13px]" />
      )}
      <p className="text-caption text-muted-foreground">Created {timeAgo(note.created_at)} · Markdown supported</p>
    </Card>
  );
}

export function NotesView() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState("");
  const [folder, setFolder] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "favorites" | "archived">("all");
  const debounced = useDebouncedValue(q, 250);
  const create = notesRes.useCreate({ silent: true });
  const selectedId = params.get("note");
  const selected = notesRes.useOne(selectedId);
  const folders = useQuery({ queryKey: ["notes", "folders"], queryFn: () => api.get<{ name: string | null; count: number }[]>("/notes/folders") });
  const notes = notesRes.useList({
    kind: "note",
    q: debounced || undefined,
    folder: folder ?? undefined,
    favorite: filter === "favorites" ? true : undefined,
    archived: filter === "archived",
  });

  const open = (id: string) => setParams((p) => { p.set("note", id); return p; });
  const back = () => setParams((p) => { p.delete("note"); return p; }, { replace: true });

  if (selectedId) {
    if (selected.isLoading) return <ListSkeleton rows={6} />;
    if (selected.data) return <NoteEditor key={selected.data.id} note={selected.data} onBack={back} />;
  }

  return (
    <div className="grid gap-4 md:grid-cols-[13rem_minmax(0,1fr)]">
      <nav aria-label="Folders" className="flex gap-1 overflow-x-auto md:grid md:content-start">
        {[{ key: "all", label: "All notes" }, { key: "favorites", label: "Favorites" }, { key: "archived", label: "Archive" }].map((f) => (
          <button key={f.key} type="button" onClick={() => { setFilter(f.key as typeof filter); setFolder(null); }} className={cn("focus-ring flex h-8 shrink-0 items-center gap-2 rounded-md px-2.5 text-sm text-muted-foreground hover:bg-muted", filter === f.key && folder === null && "bg-muted font-medium text-foreground")}>
            {f.key === "favorites" ? <Star className="size-4" /> : f.key === "archived" ? <Archive className="size-4" /> : <NotebookPen className="size-4" />} {f.label}
          </button>
        ))}
        {folders.data?.filter((f) => f.name).map((f) => (
          <button key={f.name} type="button" onClick={() => { setFolder(f.name); setFilter("all"); }} className={cn("focus-ring flex h-8 shrink-0 items-center gap-2 rounded-md px-2.5 text-sm text-muted-foreground hover:bg-muted", folder === f.name && "bg-muted font-medium text-foreground")}>
            <Folder className="size-4" /> <span className="truncate">{f.name}</span> <span className="ml-auto text-caption">{f.count}</span>
          </button>
        ))}
      </nav>
      <div className="grid content-start gap-3">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
            <Input className="pl-8" placeholder="Search notes" aria-label="Search notes" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Button loading={create.isPending} onClick={() => create.mutate({ title: "Untitled note", content: "", folder }, { onSuccess: (n) => open(n.id) })}><Plus /> New note</Button>
        </div>
        {notes.isLoading ? (
          <ListSkeleton rows={5} />
        ) : !notes.data?.items.length ? (
          <EmptyState icon={NotebookPen} title={q ? "No matching notes" : filter === "archived" ? "Archive is empty" : "No notes yet"} description="Notes are private to your account and searchable from anywhere with Ctrl/⌘ K." />
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {notes.data.items.map((n) => (
              <li key={n.id}>
                <button type="button" onClick={() => open(n.id)} className="focus-ring grid h-full w-full content-start gap-1.5 rounded-xl border bg-surface p-4 text-left shadow-card transition-shadow hover:shadow-pop">
                  <span className="flex items-center gap-1.5">
                    {n.is_pinned && <Pin className="size-3.5 shrink-0 fill-current text-primary" aria-label="Pinned" />}
                    {n.is_favorite && <Star className="size-3.5 shrink-0 fill-current text-warning" aria-label="Favorite" />}
                    <span className="truncate font-medium">{n.title}</span>
                  </span>
                  {n.content && <span className="line-clamp-3 text-sm text-muted-foreground">{n.content.replace(/[#*_>`-]/g, "")}</span>}
                  <span className="flex flex-wrap gap-x-2 text-caption text-muted-foreground">
                    {n.folder && <span>{n.folder}</span>}
                    {n.tags.slice(0, 3).map((t) => <span key={t}>#{t}</span>)}
                    <span className="ml-auto">{timeAgo(n.updated_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
