import type { Recurrence } from "@/types/api";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function recurrenceLabel(r: Recurrence | null | undefined): string | null {
  if (!r) return null;
  const every = r.interval > 1 ? `Every ${r.interval} ` : "Every ";
  const unit = { daily: "day", weekly: "week", monthly: "month", yearly: "year" }[r.freq];
  let s = r.interval > 1 ? `${every}${unit}s` : r.freq === "daily" ? "Daily" : r.freq === "weekly" ? "Weekly" : r.freq === "monthly" ? "Monthly" : "Yearly";
  if (r.freq === "weekly" && r.weekdays.length) s += ` on ${r.weekdays.map((d) => DAYS[d]).join(", ")}`;
  if (r.until) s += ` until ${r.until}`;
  return s;
}
