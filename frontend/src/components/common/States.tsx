import { AlertCircle, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";

export function ErrorState({ error, onRetry, compact }: { error: Error | null; onRetry?: () => void; compact?: boolean }) {
  return (
    <EmptyState
      compact={compact}
      icon={AlertCircle}
      title="Something went wrong"
      description={error?.message ?? "Please try again."}
      action={onRetry ? <Button size="sm" variant="secondary" onClick={onRetry}>Try again</Button> : undefined}
    />
  );
}

export function Stat({ label, value, icon: Icon, hint }: { label: string; value: ReactNode; icon?: LucideIcon; hint?: ReactNode }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border bg-surface p-4 shadow-card">
      {Icon && (
        <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground">
          <Icon className="size-[18px]" aria-hidden />
        </div>
      )}
      <div className="grid min-w-0">
        <span className="truncate text-xl leading-7 font-semibold tabular-nums">{value}</span>
        <span className="truncate text-caption text-muted-foreground">{label}</span>
        {hint && <span className="truncate text-caption text-muted-foreground">{hint}</span>}
      </div>
    </div>
  );
}

/** Pills for switching between a few options (filters, view modes). */
export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap gap-1 rounded-lg bg-muted p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={
            "focus-ring h-8 rounded-md px-3 text-[13px] font-medium text-muted-foreground transition-colors hover:text-foreground aria-checked:bg-surface aria-checked:text-foreground aria-checked:shadow-card"
          }
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
