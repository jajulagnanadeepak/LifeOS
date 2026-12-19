import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
  compact?: boolean;
}

export function EmptyState({ icon: Icon, title, description, action, className, compact }: EmptyStateProps) {
  return (
    <div className={cn("flex flex-col items-center justify-center text-center", compact ? "gap-2 py-6" : "gap-3 py-12", className)}>
      <div className={cn("flex items-center justify-center rounded-full bg-muted text-muted-foreground", compact ? "size-9" : "size-12")}>
        <Icon className={compact ? "size-4" : "size-5"} aria-hidden />
      </div>
      <div className="grid max-w-sm gap-1">
        <p className="text-sm font-medium">{title}</p>
        {description && <p className="text-caption text-muted-foreground">{description}</p>}
      </div>
      {action}
    </div>
  );
}
