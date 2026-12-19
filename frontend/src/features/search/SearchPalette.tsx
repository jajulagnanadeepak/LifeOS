import { useQuery } from "@tanstack/react-query";
import { Command } from "cmdk";
import { BellRing, Bookmark, Briefcase, CalendarDays, CheckSquare, Clock, CornerDownLeft, Dumbbell, FileText, FolderKanban, GraduationCap, Lightbulb, MessageCircleQuestion, NotebookPen, Plus, Search, Sparkles, Target, Wallet, X, type LucideIcon } from "lucide-react";
import { Dialog as DialogPrimitive } from "radix-ui";
import { useState } from "react";
import { useNavigate } from "react-router";
import { DialogOverlay } from "@/components/ui/dialog";
import { Kbd } from "@/components/ui/kbd";
import { Spinner } from "@/components/ui/spinner";
import { useAccountSettings } from "@/features/settings/api";
import { useAIStatus } from "@/hooks/use-capabilities";
import { useDebouncedValue } from "@/hooks/use-debounce";
import { PRIMARY_NAV, SECONDARY_NAV } from "@/layouts/navigation";
import { api } from "@/services/api";
import { qk } from "@/services/query-client";
import { useUiStore } from "@/stores/ui";
import type { SearchResponse, SearchType } from "@/types/api";
import { QUICK_ADD_KINDS } from "@/features/quick-add/kinds";
import { clearHistory, pushHistory, readHistory } from "./history";

const TYPE_ICON: Record<SearchType, LucideIcon> = {
  task: CheckSquare, project: FolderKanban, note: NotebookPen, idea: Lightbulb, document: FileText, event: CalendarDays,
  bookmark: Bookmark, reminder: BellRing, expense: Wallet, skill: GraduationCap, goal: Target, practice: Dumbbell,
  application: Briefcase, question: MessageCircleQuestion,
};

const itemCls =
  "flex cursor-default items-center gap-3 rounded-md px-2.5 py-2 text-sm aria-selected:bg-muted data-[disabled=true]:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:text-muted-foreground";
const groupCls =
  "[&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:pb-1.5 [&_[cmdk-group-heading]]:text-caption [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-muted-foreground";

export function SearchPalette() {
  const { searchOpen, setSearchOpen, openQuickAdd } = useUiStore();
  const navigate = useNavigate();
  const settings = useAccountSettings();
  const keepHistory = settings.data?.privacy_store_search_history ?? false;
  const [query, setQuery] = useState("");
  const [history, setHistory] = useState<string[]>([]);
  const [semantic, setSemantic] = useState(false);
  const ai = useAIStatus();
  const canSemantic = Boolean(ai.data?.configured && ai.data.personal_data_allowed);
  const q = useDebouncedValue(query.trim(), 200);

  const results = useQuery({
    queryKey: [...qk.search(q), semantic && canSemantic],
    queryFn: ({ signal }) => api.get<SearchResponse>("/search", { q, limit: 6, semantic: semantic && canSemantic }, signal),
    enabled: searchOpen && q.length > 0,
    placeholderData: (prev) => prev,
  });

  const onOpenChange = (open: boolean) => {
    setSearchOpen(open);
    if (open) setHistory(keepHistory ? readHistory() : []);
    else setQuery("");
  };

  const go = (url: string) => {
    if (keepHistory && query.trim()) pushHistory(query);
    onOpenChange(false);
    void navigate(url);
  };

  // Results arrive after typing, so select the first hit once they do.
  const [selected, setSelected] = useState("");
  const firstHit = results.data?.groups[0];
  const firstValue = firstHit?.items[0] ? `${firstHit.type}-${firstHit.items[0].id}` : "";
  const [seenFirst, setSeenFirst] = useState("");
  if (firstValue !== seenFirst) {
    setSeenFirst(firstValue);
    if (firstValue) setSelected(firstValue);
  }

  const pages = [...PRIMARY_NAV, ...SECONDARY_NAV].filter((p) => !q || p.label.toLowerCase().includes(q.toLowerCase()));
  const showResults = q.length > 0;
  const stale = results.isFetching || query.trim() !== q;

  return (
    <DialogPrimitive.Root open={searchOpen} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogOverlay />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          className="fixed top-[max(1rem,10vh)] left-1/2 z-50 w-[calc(100vw-1.5rem)] max-w-xl -translate-x-1/2 overflow-hidden rounded-xl border bg-surface shadow-pop outline-none animate-enter"
        >
          <DialogPrimitive.Title className="sr-only">Search LifeOS</DialogPrimitive.Title>
          <Command shouldFilter={false} loop label="Search LifeOS" value={selected} onValueChange={setSelected}>
            <div className="flex items-center gap-2 border-b px-3.5">
              <Search className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              <Command.Input
                value={query}
                onValueChange={setQuery}
                placeholder="Search tasks, notes, documents, events…"
                className="h-12 flex-1 bg-transparent text-[15px] outline-none placeholder:text-muted-foreground"
              />
              {showResults && stale && <Spinner className="text-muted-foreground" label="Searching" />}
              {canSemantic && (
                <button
                  type="button"
                  aria-pressed={semantic}
                  title="Also find notes and documents related by meaning"
                  onClick={() => setSemantic((v) => !v)}
                  className={`focus-ring flex items-center gap-1 rounded-md px-1.5 py-1 text-caption ${semantic ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-muted"}`}
                >
                  <Sparkles className="size-3.5" /> Meaning
                </button>
              )}
              <DialogPrimitive.Close className="focus-ring rounded-md p-1 text-muted-foreground hover:bg-muted" aria-label="Close search">
                <X className="size-4" />
              </DialogPrimitive.Close>
            </div>

            <Command.List className="max-h-[min(60vh,26rem)] overflow-y-auto p-1.5">
              {showResults && !stale && results.data?.total === 0 && pages.length === 0 && (
                <Command.Empty className="px-3 py-10 text-center text-sm text-muted-foreground">
                  No results for “{q}”. Try a different word.
                </Command.Empty>
              )}
              {showResults && results.isError && (
                <p role="alert" className="px-3 py-6 text-center text-sm text-destructive">Search failed: {results.error.message}</p>
              )}

              {showResults &&
                results.data?.groups.map((g) => {
                  const Icon = TYPE_ICON[g.type];
                  return (
                    <Command.Group key={g.type} heading={g.label} className={groupCls}>
                      {g.items.map((hit) => (
                        <Command.Item key={hit.id} value={`${g.type}-${hit.id}`} onSelect={() => go(hit.url)} className={itemCls}>
                          {hit.semantic ? <Sparkles /> : <Icon />}
                          <span className="grid min-w-0 flex-1">
                            <span className="truncate">{hit.title}</span>
                            {hit.snippet && <span className="truncate text-caption text-muted-foreground">{hit.snippet}</span>}
                          </span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  );
                })}

              {showResults && !stale && results.data?.total === 0 && pages.length > 0 && (
                <p className="px-3 pt-4 pb-1 text-caption text-muted-foreground">No matching records for “{q}”.</p>
              )}

              {!showResults && history.length > 0 && (
                <Command.Group heading="Recent searches" className={groupCls}>
                  {history.map((h) => (
                    <Command.Item key={h} value={`history-${h}`} onSelect={() => setQuery(h)} className={itemCls}>
                      <Clock /> <span className="flex-1 truncate">{h}</span>
                    </Command.Item>
                  ))}
                  <Command.Item
                    value="clear-history"
                    onSelect={() => {
                      clearHistory();
                      setHistory([]);
                    }}
                    className={`${itemCls} text-muted-foreground`}
                  >
                    <X /> Clear recent searches
                  </Command.Item>
                </Command.Group>
              )}

              {!showResults && (
                <Command.Group heading="Create" className={groupCls}>
                  {QUICK_ADD_KINDS.map((k) => (
                    <Command.Item key={k.kind} value={`create-${k.kind}`} onSelect={() => openQuickAdd(k.kind)} className={itemCls}>
                      <Plus /> New {k.label.toLowerCase()}
                    </Command.Item>
                  ))}
                </Command.Group>
              )}

              {pages.length > 0 && (
                <Command.Group heading="Go to" className={groupCls}>
                  {pages.map((p) => (
                    <Command.Item key={p.to} value={`page-${p.to}`} onSelect={() => go(p.to)} className={itemCls}>
                      <p.icon /> <span className="flex-1">{p.label}</span>
                      {p.hint && <span className="hidden truncate text-caption text-muted-foreground sm:inline">{p.hint}</span>}
                    </Command.Item>
                  ))}
                </Command.Group>
              )}
            </Command.List>

            <div className="flex items-center gap-4 border-t px-3.5 py-2 text-caption text-muted-foreground">
              <span className="flex items-center gap-1"><Kbd>↑</Kbd><Kbd>↓</Kbd> navigate</span>
              <span className="flex items-center gap-1"><Kbd><CornerDownLeft className="size-3" /></Kbd> open</span>
              <span className="flex items-center gap-1"><Kbd>Esc</Kbd> close</span>
            </div>
          </Command>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
