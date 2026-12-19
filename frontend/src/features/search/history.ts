const KEY = "lifeos-search-history";
const MAX = 6;

export function readHistory(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]") as unknown;
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string").slice(0, MAX) : [];
  } catch {
    return [];
  }
}

export function pushHistory(q: string) {
  const query = q.trim();
  if (!query) return;
  const next = [query, ...readHistory().filter((h) => h.toLowerCase() !== query.toLowerCase())].slice(0, MAX);
  localStorage.setItem(KEY, JSON.stringify(next));
}

export function clearHistory() {
  localStorage.removeItem(KEY);
}
