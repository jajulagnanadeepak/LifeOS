import { create } from "zustand";

export type QuickAddKind = "task" | "note" | "reminder" | "expense" | "idea" | "event" | "bookmark";

interface UiState {
  searchOpen: boolean;
  quickAddOpen: boolean;
  quickAddKind: QuickAddKind;
  openSearch: () => void;
  setSearchOpen: (open: boolean) => void;
  openQuickAdd: (kind?: QuickAddKind) => void;
  setQuickAddOpen: (open: boolean) => void;
  setQuickAddKind: (kind: QuickAddKind) => void;
}

export const useUiStore = create<UiState>()((set) => ({
  searchOpen: false,
  quickAddOpen: false,
  quickAddKind: "task",
  openSearch: () => set({ searchOpen: true, quickAddOpen: false }),
  setSearchOpen: (searchOpen) => set({ searchOpen }),
  openQuickAdd: (kind) => set((s) => ({ quickAddOpen: true, searchOpen: false, quickAddKind: kind ?? s.quickAddKind })),
  setQuickAddOpen: (quickAddOpen) => set({ quickAddOpen }),
  setQuickAddKind: (quickAddKind) => set({ quickAddKind }),
}));
