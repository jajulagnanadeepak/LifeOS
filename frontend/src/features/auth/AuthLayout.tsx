import type { ReactNode } from "react";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";

export function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="relative grid min-h-dvh lg:grid-cols-[1fr_minmax(0,560px)]">
      <aside className="relative hidden overflow-hidden border-r bg-surface-2 lg:flex lg:flex-col lg:justify-between lg:p-10">
        <Logo />
        <div className="grid max-w-md gap-4">
          <p className="text-[2rem] leading-tight font-semibold tracking-tight">
            Everything you need.
            <br />
            <span className="text-muted-foreground">One simple workspace.</span>
          </p>
          <p className="text-sm text-muted-foreground">
            Tasks, notes, reminders and spending in one private place, with documents, learning and AI assistance on the way.
          </p>
        </div>
        <p className="text-caption text-muted-foreground">Your data stays in your account and is never shared.</p>
        <div aria-hidden className="pointer-events-none absolute -right-24 -bottom-24 size-96 rounded-full bg-primary/10 blur-3xl" />
      </aside>
      <main className="flex flex-col px-5 py-6 sm:px-10">
        <div className="flex items-center justify-between">
          <span className="lg:invisible"><Logo /></span>
          <ThemeToggle />
        </div>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
          <h1 className="text-display font-semibold">{title}</h1>
          <p className="mt-1.5 mb-8 text-sm text-muted-foreground">{subtitle}</p>
          {children}
          {footer && <div className="mt-6 text-center text-sm text-muted-foreground">{footer}</div>}
        </div>
      </main>
    </div>
  );
}
