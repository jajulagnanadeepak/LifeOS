import { differenceInCalendarDays, format, formatDistanceToNowStrict, parseISO } from "date-fns";
import type { DateFormat, Preferences } from "@/types/api";

/** Formats an instant in the user's IANA timezone using Intl (no hardcoded zone). */
export function formatInZone(iso: string, prefs: Pick<Preferences, "timezone" | "time_format">, withDate = true): string {
  const d = new Date(iso);
  const opts: Intl.DateTimeFormatOptions = {
    timeZone: prefs.timezone,
    hour: "numeric",
    minute: "2-digit",
    hour12: prefs.time_format === "12h",
  };
  if (withDate) Object.assign(opts, { month: "short", day: "numeric" });
  return new Intl.DateTimeFormat(undefined, opts).format(d);
}

/** Formats a calendar date (yyyy-MM-dd) with the user's preferred pattern. */
export function formatDay(isoDate: string, pattern: DateFormat | (string & {}) = "MMM d, yyyy"): string {
  return format(parseISO(isoDate), pattern);
}

/** Labels a calendar date relative to `today` (yyyy-MM-dd in the user's timezone). */
export function relativeDay(isoDate: string, today: string, pattern: DateFormat = "MMM d, yyyy"): string {
  const diff = differenceInCalendarDays(parseISO(isoDate), parseISO(today));
  if (diff === 0) return "Today";
  if (diff === 1) return "Tomorrow";
  if (diff === -1) return "Yesterday";
  return format(parseISO(isoDate), pattern);
}

export function timeAgo(iso: string): string {
  return formatDistanceToNowStrict(new Date(iso), { addSuffix: true });
}

export function formatMoney(amount: string | number, currency: string): string {
  const n = typeof amount === "string" ? Number(amount) : amount;
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 }).format(n);
  } catch {
    return `${currency} ${n.toFixed(2)}`;
  }
}

export function greeting(timezone: string, now = new Date()): string {
  const hour = Number(new Intl.DateTimeFormat("en-US", { hour: "numeric", hourCycle: "h23", timeZone: timezone }).format(now));
  if (hour < 5) return "Hello";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

/** Today's date in the user's timezone, as yyyy-MM-dd. */
export function todayInZone(timezone: string, now = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}

export function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase() ?? "").join("") || "?";
}

export function browserTimezone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

function zoneOffsetMs(utcMs: number, timezone: string): number {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: timezone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit",
  }).formatToParts(new Date(utcMs));
  const get = (t: string) => Number(parts.find((p) => p.type === t)?.value);
  const asUtc = Date.UTC(get("year"), get("month") - 1, get("day"), get("hour"), get("minute"), get("second"));
  return asUtc - utcMs;
}

/** Converts a wall-clock "yyyy-MM-ddTHH:mm" in `timezone` to a UTC ISO string. */
export function zonedLocalToISO(local: string, timezone: string): string {
  const [datePart = "", timePart = "00:00"] = local.split("T");
  const [y, m, d] = datePart.split("-").map(Number);
  const [hh, mm] = timePart.split(":").map(Number);
  const naive = Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1, hh ?? 0, mm ?? 0);
  let guess = naive - zoneOffsetMs(naive, timezone);
  guess = naive - zoneOffsetMs(guess, timezone); // second pass settles DST edges
  return new Date(guess).toISOString();
}

/** Current wall-clock time in `timezone` plus `addMinutes`, as "yyyy-MM-ddTHH:mm" for <input type=datetime-local>. */
export function nowLocalInput(timezone: string, addMinutes = 60): string {
  const t = Date.now() + addMinutes * 60_000;
  const local = new Date(t + zoneOffsetMs(t, timezone));
  return local.toISOString().slice(0, 16);
}

/** "yyyy-MM-ddTHH:mm" in the user's zone for an ISO instant (for datetime-local inputs). */
export function isoToLocalInput(iso: string | null, timezone: string): string {
  if (!iso) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "00";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}
