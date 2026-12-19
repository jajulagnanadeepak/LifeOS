import { useQuery } from "@tanstack/react-query";
import { Bookmark as BookmarkIcon, ExternalLink, Pencil, Plus, Search, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import { TagInput } from "@/components/common/TagInput";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { FormField } from "@/components/ui/form-field";
import { Input, Textarea } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton } from "@/components/ui/skeleton";
import { useDebouncedValue } from "@/hooks/use-debounce";
import { cn } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import type { Bookmark } from "@/types/api";
import { bookmarksRes } from "../resources";

export function BookmarkDialog({ bookmark, onClose, initialUrl = "" }: { bookmark: Bookmark | null; onClose: () => void; initialUrl?: string }) {
  const create = bookmarksRes.useCreate();
  const update = bookmarksRes.useUpdate({ silent: false });
  const [url, setUrl] = useState(bookmark?.url ?? initialUrl);
  const [title, setTitle] = useState(bookmark?.title ?? "");
  const [description, setDescription] = useState(bookmark?.description ?? "");
  const [category, setCategory] = useState(bookmark?.category ?? "");
  const [tags, setTags] = useState(bookmark?.tags ?? []);
  const [error, setError] = useState<string | null>(null);
  const categories = useQuery({ queryKey: ["bookmarks", "categories"], queryFn: () => api.get<string[]>("/bookmarks/categories") });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{bookmark ? "Edit bookmark" : "Save a link"}</DialogTitle>
          <DialogDescription>Links are stored privately. LifeOS doesn't visit the page.</DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-4"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            const u = url.trim();
            if (!/^https?:\/\//i.test(u)) return setError("Enter a full address starting with https://");
            const body = { url: u, title: title.trim() || null, description: description.trim() || null, category: category.trim() || null, tags };
            const opts = { onSuccess: onClose, onError: (err: Error) => setError(err instanceof ApiError ? (err.fieldErrors.url ?? err.message) : err.message) };
            if (bookmark) update.mutate({ id: bookmark.id, ...body }, opts);
            else create.mutate(body, opts);
          }}
        >
          <FormField label="Web address" error={error ?? undefined}>
            <Input autoFocus type="url" inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" />
          </FormField>
          <FormField label="Title" hint="Leave empty to use the site's name"><Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} /></FormField>
          <FormField label="Description"><Textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} /></FormField>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label="Category">
              <Input list="bm-categories" value={category} onChange={(e) => setCategory(e.target.value)} maxLength={60} />
            </FormField>
            <FormField label="Tags"><TagInput value={tags} onChange={setTags} /></FormField>
          </div>
          <datalist id="bm-categories">{categories.data?.map((c) => <option key={c} value={c} />)}</datalist>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
            <Button type="submit" loading={create.isPending || update.isPending}>Save</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function BookmarksView() {
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [favorites, setFavorites] = useState(false);
  const [editing, setEditing] = useState<Bookmark | null | undefined>(undefined);
  const debounced = useDebouncedValue(q, 250);
  const list = bookmarksRes.useList({ q: debounced || undefined, category: category || undefined, favorite: favorites || undefined });
  const update = bookmarksRes.useUpdate();
  const remove = bookmarksRes.useRemove();
  const categories = useQuery({ queryKey: ["bookmarks", "categories"], queryFn: () => api.get<string[]>("/bookmarks/categories") });
  return (
    <div className="grid gap-4">
      <div className="grid gap-2 sm:grid-cols-[1fr_12rem_auto_auto]">
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input className="pl-8" placeholder="Search bookmarks" aria-label="Search bookmarks" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <NativeSelect aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {categories.data?.map((c) => <option key={c} value={c}>{c}</option>)}
        </NativeSelect>
        <Button variant={favorites ? "subtle" : "secondary"} aria-pressed={favorites} onClick={() => setFavorites((f) => !f)}><Star /> Favorites</Button>
        <Button onClick={() => setEditing(null)}><Plus /> Add link</Button>
      </div>
      {list.isLoading ? (
        <ListSkeleton rows={4} />
      ) : !list.data?.items.length ? (
        <EmptyState icon={BookmarkIcon} title={q ? "No matching bookmarks" : "No bookmarks yet"} description="Save articles, docs and tools you want to find again." action={<Button onClick={() => setEditing(null)}><Plus /> Save a link</Button>} />
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {list.data.items.map((b) => {
            let host = b.url;
            try {
              host = new URL(b.url).hostname;
            } catch {
              /* keep raw */
            }
            return (
              <li key={b.id} className="group grid content-start gap-1.5 rounded-xl border bg-surface p-4 shadow-card">
                <div className="flex items-start gap-2">
                  <a href={b.url} target="_blank" rel="noopener noreferrer nofollow" className="focus-ring min-w-0 flex-1 rounded">
                    <span className="block truncate font-medium hover:underline">{b.title}</span>
                    <span className="flex items-center gap-1 truncate text-caption text-muted-foreground">{host} <ExternalLink className="size-3" aria-hidden /></span>
                  </a>
                  <Button variant="ghost" size="icon-sm" aria-label={b.is_favorite ? "Remove from favorites" : "Add to favorites"} aria-pressed={b.is_favorite} onClick={() => update.mutate({ id: b.id, is_favorite: !b.is_favorite })}>
                    <Star className={cn(b.is_favorite && "fill-current text-warning")} />
                  </Button>
                </div>
                {b.description && <p className="line-clamp-2 text-sm text-muted-foreground">{b.description}</p>}
                <div className="flex flex-wrap items-center gap-x-2 text-caption text-muted-foreground">
                  {b.category && <span className="font-medium">{b.category}</span>}
                  {b.tags.map((t) => <span key={t}>#{t}</span>)}
                  <span className="ml-auto flex gap-1 sm:opacity-0 sm:group-hover:opacity-100">
                    <Button variant="ghost" size="icon-sm" aria-label={`Edit "${b.title}"`} onClick={() => setEditing(b)}><Pencil /></Button>
                    <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete "${b.title}"`}><Trash2 /></Button>} title="Delete this bookmark?" description={b.url} confirmLabel="Delete" destructive onConfirm={() => remove.mutate(b.id)} />
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {editing !== undefined && <BookmarkDialog bookmark={editing} onClose={() => setEditing(undefined)} />}
    </div>
  );
}
