import { Plus, Search } from "lucide-react";
import { useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import { Kbd } from "@/components/ui/kbd";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { Tooltip } from "@/components/ui/tooltip";
import { NotificationsMenu } from "@/features/notifications/NotificationsMenu";
import { QuickAddDialog } from "@/features/quick-add/QuickAddDialog";
import { SearchPalette } from "@/features/search/SearchPalette";
import { useUiStore } from "@/stores/ui";
import { useHotkeys, modKeyLabel } from "@/hooks/use-hotkeys";
import { MobileBottomNav } from "./MobileNav";
import { SidebarNav } from "./Sidebar";
import { UserMenu } from "./UserMenu";

export function AppLayout() {
  const [menuOpen, setMenuOpen] = useState(false);
  const { openSearch, openQuickAdd } = useUiStore();
  const location = useLocation();
  const navigate = useNavigate();
  const [goMode, setGoModeState] = useState(false);
  const setGoMode = (on: boolean) => {
    setGoModeState(on);
    if (on) window.setTimeout(() => setGoModeState(false), 1500);
  };
  const go = (to: string) => {
    setGoModeState(false);
    void navigate(to);
  };

  useHotkeys([
    { key: "k", mod: true, handler: openSearch },
    { key: "/", bare: true, handler: openSearch },
    { key: "q", bare: true, handler: () => openQuickAdd() },
    { key: "g", bare: true, handler: () => setGoMode(true) },
    ...(goMode
      ? [
          { key: "h", bare: true, handler: () => go("/") },
          { key: "d", bare: true, handler: () => go("/my-day") },
          { key: "c", bare: true, handler: () => go("/calendar") },
          { key: "a", bare: true, handler: () => go("/assistant") },
          { key: "v", bare: true, handler: () => go("/vault") },
          { key: "l", bare: true, handler: () => go("/learning") },
          { key: "f", bare: true, handler: () => go("/finance") },
          { key: "t", bare: true, handler: () => go("/tools") },
        ]
      : []),
  ]);

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[248px_minmax(0,1fr)]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[60] focus:rounded-md focus:bg-surface focus:px-3 focus:py-2 focus:shadow-pop">
        Skip to content
      </a>

      <aside className="sticky top-0 hidden h-dvh border-r bg-surface-2/60 lg:block">
        <SidebarNav />
      </aside>

      <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
        <SheetContent side="left" className="lg:hidden">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SheetDescription className="sr-only">All LifeOS sections</SheetDescription>
          <SidebarNav onNavigate={() => setMenuOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b bg-background/85 px-3 backdrop-blur sm:px-5">
          <button
            type="button"
            onClick={openSearch}
            className="focus-ring flex h-9 min-w-0 flex-1 items-center gap-2 rounded-md border bg-surface px-3 text-sm text-muted-foreground shadow-xs transition-colors hover:border-muted-foreground/40 sm:max-w-sm"
          >
            <Search className="size-4 shrink-0" aria-hidden />
            <span className="truncate">Search everything…</span>
            <span className="ml-auto hidden items-center gap-0.5 sm:flex">
              <Kbd>{modKeyLabel}</Kbd>
              <Kbd>K</Kbd>
            </span>
          </button>
          <div className="ml-auto flex items-center gap-1">
            <Tooltip content={<span>Quick add <Kbd className="ml-1 border-background/30 bg-transparent text-background">Q</Kbd></span>}>
              <Button size="sm" onClick={() => openQuickAdd()} className="h-9 px-3">
                <Plus /> <span className="hidden sm:inline">Quick add</span>
              </Button>
            </Tooltip>
            <NotificationsMenu />
            <ThemeToggle />
            <UserMenu />
          </div>
        </header>

        <main id="main" key={location.pathname} className="mx-auto w-full max-w-6xl flex-1 animate-enter px-4 pt-6 pb-24 sm:px-6 lg:px-8 lg:pb-10">
          <Outlet />
        </main>
      </div>

      <MobileBottomNav onOpenMenu={() => setMenuOpen(true)} />
      <SearchPalette />
      <QuickAddDialog />
    </div>
  );
}
