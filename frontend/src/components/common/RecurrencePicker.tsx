import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/select";
import { cn } from "@/lib/utils";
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

export function RecurrencePicker({ value, onChange, idPrefix = "rec" }: { value: Recurrence | null; onChange: (r: Recurrence | null) => void; idPrefix?: string }) {
  const set = (patch: Partial<Recurrence>) => onChange({ freq: "daily", interval: 1, weekdays: [], until: null, ...value, ...patch });
  return (
    <div className="grid gap-3">
      <div className="grid grid-cols-[1fr_auto] gap-2">
        <NativeSelect
          aria-label="Repeat"
          value={value?.freq ?? "none"}
          onChange={(e) => (e.target.value === "none" ? onChange(null) : set({ freq: e.target.value as Recurrence["freq"] }))}
        >
          <option value="none">Doesn't repeat</option>
          <option value="daily">Daily</option>
          <option value="weekly">Weekly</option>
          <option value="monthly">Monthly</option>
          <option value="yearly">Yearly</option>
        </NativeSelect>
        {value && (
          <div className="flex items-center gap-2">
            <Label htmlFor={`${idPrefix}-interval`} className="text-caption text-muted-foreground">every</Label>
            <Input id={`${idPrefix}-interval`} type="number" min={1} max={365} className="w-16" value={value.interval} onChange={(e) => set({ interval: Math.max(1, Number(e.target.value) || 1) })} />
          </div>
        )}
      </div>
      {value?.freq === "weekly" && (
        <div className="flex flex-wrap gap-1" role="group" aria-label="Repeat on">
          {DAYS.map((d, i) => {
            const on = value.weekdays.includes(i);
            return (
              <button
                key={d}
                type="button"
                aria-pressed={on}
                onClick={() => set({ weekdays: on ? value.weekdays.filter((x) => x !== i) : [...value.weekdays, i].sort() })}
                className={cn("focus-ring h-8 min-w-10 rounded-md border px-2 text-caption font-medium", on ? "border-primary bg-primary text-primary-foreground" : "bg-surface text-muted-foreground hover:bg-muted")}
              >
                {d}
              </button>
            );
          })}
        </div>
      )}
      {value && (
        <div className="flex items-center gap-2">
          <Label htmlFor={`${idPrefix}-until`} className="shrink-0 text-caption text-muted-foreground">Ends</Label>
          <Input id={`${idPrefix}-until`} type="date" value={value.until ?? ""} onChange={(e) => set({ until: e.target.value || null })} />
        </div>
      )}
    </div>
  );
}
