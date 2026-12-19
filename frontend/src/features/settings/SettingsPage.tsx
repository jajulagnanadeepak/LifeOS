import { zodResolver } from "@hookform/resolvers/zod";
import { Bell, Database, KeyRound, LogOut, Monitor, Palette, Shield, User } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "react-router";
import { toast } from "sonner";
import { z } from "zod";
import { THEME_OPTIONS, useSetTheme } from "@/hooks/use-set-theme";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/ui/page-header";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useQueryClient } from "@tanstack/react-query";
import { useLogout } from "@/features/auth/api";
import { useAIStatus, useCapabilities } from "@/hooks/use-capabilities";
import { DataSettings } from "./DataSettings";
import { changePasswordSchema, type ChangePasswordValues } from "@/features/auth/schemas";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { useAuthStore } from "@/stores/auth";
import { useThemeStore } from "@/stores/theme";
import type { DateFormat, Preferences, Settings } from "@/types/api";
import { browserTimezone, formatDay, timeAgo } from "@/utils/format";
import {
  useAccountSettings,
  useChangePassword,
  usePreferences,
  useRevokeSession,
  useSessions,
  useUpdateAccountSettings,
  useUpdatePreferences,
  useUpdateProfile,
} from "./api";

const TIMEZONES: string[] = (() => {
  try {
    return Intl.supportedValuesOf("timeZone");
  } catch {
    return ["UTC"];
  }
})();
const DATE_FORMATS: DateFormat[] = ["MMM d, yyyy", "dd/MM/yyyy", "MM/dd/yyyy", "yyyy-MM-dd"];
const CURRENCIES = ["USD", "EUR", "GBP", "INR", "JPY", "CAD", "AUD", "SGD", "AED", "CHF", "CNY"];

function Row({ title, description, children }: { title: string; description?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
      <div className="grid gap-0.5">
        <p className="text-sm font-medium">{title}</p>
        {description && <p className="text-caption text-muted-foreground">{description}</p>}
      </div>
      <div className="shrink-0 sm:w-64">{children}</div>
    </div>
  );
}

function ToggleRow({ id, title, description, checked, onChange, disabled }: { id: string; title: string; description: string; checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-4 py-4 first:pt-0 last:pb-0">
      <div className="grid gap-0.5">
        <Label htmlFor={id}>{title}</Label>
        <p className="text-caption text-muted-foreground">{description}</p>
      </div>
      <Switch id={id} checked={checked} onCheckedChange={onChange} disabled={disabled} />
    </div>
  );
}

// ---------- Profile ----------
const profileSchema = z.object({ full_name: z.string().trim().min(1, "Name is required").max(120) });

function ProfileTab() {
  const user = useAuthStore((s) => s.user);
  const update = useUpdateProfile();
  const form = useForm<z.infer<typeof profileSchema>>({ resolver: zodResolver(profileSchema), values: { full_name: user?.full_name ?? "" } });
  if (!user) return null;
  return (
    <Card>
      <form noValidate onSubmit={form.handleSubmit((v) => update.mutate(v))}>
        <CardHeader>
          <div className="grid gap-0.5">
            <CardTitle>Profile</CardTitle>
            <CardDescription>How you appear in LifeOS.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-4 sm:max-w-md">
          <FormField label="Full name" error={form.formState.errors.full_name?.message}>
            <Input autoComplete="name" {...form.register("full_name")} />
          </FormField>
          <FormField label="Email" hint="Changing your email isn't supported yet.">
            <Input value={user.email} readOnly disabled />
          </FormField>
          <p className="text-caption text-muted-foreground">Member since {formatDay(user.created_at.slice(0, 10))}</p>
        </CardContent>
        <CardFooter className="justify-end">
          <Button type="submit" loading={update.isPending} disabled={!form.formState.isDirty}>Save profile</Button>
        </CardFooter>
      </form>
    </Card>
  );
}

// ---------- Appearance & region ----------
function AppearanceTab({ prefs }: { prefs: Preferences }) {
  const theme = useThemeStore((s) => s.theme);
  const setTheme = useSetTheme();
  const update = useUpdatePreferences();
  const detected = browserTimezone();
  const set = (patch: Partial<Preferences>) => update.mutate(patch);
  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader><CardTitle>Theme</CardTitle></CardHeader>
        <CardContent>
          <div role="radiogroup" aria-label="Theme" className="grid grid-cols-3 gap-3 sm:max-w-md">
            {THEME_OPTIONS.map((o) => (
              <button
                key={o.value}
                type="button"
                role="radio"
                aria-checked={theme === o.value}
                onClick={() => setTheme(o.value)}
                className={cn(
                  "focus-ring grid justify-items-center gap-2 rounded-lg border bg-surface p-3 text-sm font-medium transition-colors hover:bg-muted",
                  theme === o.value && "border-primary ring-1 ring-primary",
                )}
              >
                <o.icon className="size-5 text-muted-foreground" aria-hidden /> {o.label}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <div className="grid gap-0.5">
            <CardTitle>Region & format</CardTitle>
            <CardDescription>Used for "today", due dates, reminders and the dashboard.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="divide-y">
          <Row
            title="Time zone"
            description={
              detected !== prefs.timezone ? (
                <>This device is in {detected}. <button type="button" className="focus-ring rounded text-primary hover:underline" onClick={() => set({ timezone: detected })}>Use it</button></>
              ) : "Matches this device."
            }
          >
            <NativeSelect aria-label="Time zone" value={prefs.timezone} onChange={(e) => set({ timezone: e.target.value })}>
              {(TIMEZONES.includes(prefs.timezone) ? TIMEZONES : [prefs.timezone, ...TIMEZONES]).map((tz) => <option key={tz} value={tz}>{tz.replaceAll("_", " ")}</option>)}
            </NativeSelect>
          </Row>
          <Row title="Date format">
            <NativeSelect aria-label="Date format" value={prefs.date_format} onChange={(e) => set({ date_format: e.target.value as DateFormat })}>
              {DATE_FORMATS.map((f) => <option key={f} value={f}>{formatDay("2026-03-14", f)}</option>)}
            </NativeSelect>
          </Row>
          <Row title="Time format">
            <NativeSelect aria-label="Time format" value={prefs.time_format} onChange={(e) => set({ time_format: e.target.value as Preferences["time_format"] })}>
              <option value="12h">12-hour (2:30 PM)</option>
              <option value="24h">24-hour (14:30)</option>
            </NativeSelect>
          </Row>
          <Row title="Week starts on">
            <NativeSelect aria-label="Week starts on" value={prefs.week_starts_on} onChange={(e) => set({ week_starts_on: e.target.value as Preferences["week_starts_on"] })}>
              <option value="monday">Monday</option>
              <option value="sunday">Sunday</option>
            </NativeSelect>
          </Row>
          <Row title="Default currency" description="Used when you log an expense.">
            <NativeSelect aria-label="Default currency" value={prefs.default_currency} onChange={(e) => set({ default_currency: e.target.value })}>
              {(CURRENCIES.includes(prefs.default_currency) ? CURRENCIES : [prefs.default_currency, ...CURRENCIES]).map((c) => <option key={c} value={c}>{c}</option>)}
            </NativeSelect>
          </Row>
        </CardContent>
      </Card>
    </div>
  );
}

// ---------- Notifications ----------
const DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function BrowserNotifications() {
  const supported = typeof window !== "undefined" && "Notification" in window;
  const [permission, setPermission] = useState<NotificationPermission | "unsupported">(supported ? Notification.permission : "unsupported");
  const [enabled, setEnabled] = useState(() => localStorage.getItem("lifeos-browser-notify") === "1");
  const toggle = async (on: boolean) => {
    if (on && supported && Notification.permission !== "granted") {
      const p = await Notification.requestPermission();
      setPermission(p);
      if (p !== "granted") return toast.error("Your browser blocked notifications. Allow them in the site settings.");
    }
    localStorage.setItem("lifeos-browser-notify", on ? "1" : "0");
    setEnabled(on);
  };
  return (
    <ToggleRow
      id="n-browser"
      title="Browser notifications"
      description={permission === "unsupported" ? "This browser doesn't support notifications." : permission === "denied" ? "Blocked in your browser settings." : "Pop-up alerts on this device while LifeOS is open. Asks for permission first."}
      checked={enabled && permission === "granted"}
      onChange={(v) => void toggle(v)}
      disabled={permission === "unsupported" || permission === "denied"}
    />
  );
}

function NotificationsTab({ settings }: { settings: Settings }) {
  const update = useUpdateAccountSettings();
  const caps = useCapabilities();
  const set = (patch: Partial<Settings>) => update.mutate(patch);
  const types: { key: keyof Settings; title: string; description: string }[] = [
    { key: "notify_reminders", title: "Reminders", description: "When a reminder you set is due." },
    { key: "notify_tasks", title: "Task reminders", description: "When a task's reminder time arrives." },
    { key: "notify_deadlines", title: "Deadlines", description: "The day before a task is due." },
    { key: "notify_events", title: "Calendar", description: "Before events that have a reminder." },
    { key: "notify_study", title: "Study sessions", description: "When a scheduled session or revision starts." },
    { key: "notify_career", title: "Career", description: "Follow-ups and upcoming interviews." },
    { key: "notify_subscriptions", title: "Subscriptions", description: "Before a subscription renews." },
    { key: "notify_budget", title: "Budgets", description: "At 80% of a budget and when you go over." },
    { key: "notify_automations", title: "Automations", description: "Messages from your automations." },
  ];
  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader>
          <div className="grid gap-0.5">
            <CardTitle>Channels</CardTitle>
            <CardDescription>Where notifications reach you.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="divide-y">
          <ToggleRow id="n-inapp" title="In-app notifications" description="Show notifications in the bell menu and Notifications page." checked={settings.notify_in_app} onChange={(v) => set({ notify_in_app: v })} />
          <BrowserNotifications />
          <ToggleRow
            id="n-email"
            title="Email notifications"
            description={caps.data?.email ? "Also send notifications to your email address. Delivery status is shown on the Notifications page." : "Email isn't configured on this server, so nothing is emailed. Your choice is saved for later."}
            checked={settings.notify_email}
            onChange={(v) => set({ notify_email: v })}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader><div className="grid gap-0.5"><CardTitle>What to notify me about</CardTitle><CardDescription>Turn off anything you don't need.</CardDescription></div></CardHeader>
        <CardContent className="divide-y">
          {types.map((t) => (
            <ToggleRow key={t.key} id={`n-${t.key}`} title={t.title} description={t.description} checked={Boolean(settings[t.key])} onChange={(v) => set({ [t.key]: v } as Partial<Settings>)} />
          ))}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><div className="grid gap-0.5"><CardTitle>Briefings</CardTitle><CardDescription>Get your daily briefing and weekly review as a notification.</CardDescription></div></CardHeader>
        <CardContent className="divide-y">
          <ToggleRow id="b-daily" title="Daily briefing" description="A short summary of today's events, due tasks and deadlines." checked={settings.briefing_daily_enabled} onChange={(v) => set({ briefing_daily_enabled: v })} />
          <Row title="Briefing time" description="In your time zone.">
            <Input type="time" value={settings.briefing_time} onChange={(e) => e.target.value && set({ briefing_time: e.target.value })} aria-label="Briefing time" />
          </Row>
          <ToggleRow id="b-weekly" title="Weekly review" description="What you completed, what's still open and next week's priorities." checked={settings.weekly_review_enabled} onChange={(v) => set({ weekly_review_enabled: v })} />
          <Row title="Weekly review day">
            <NativeSelect aria-label="Weekly review day" value={settings.weekly_review_day} onChange={(e) => set({ weekly_review_day: Number(e.target.value) })}>
              {DAY_NAMES.map((d, i) => <option key={d} value={i}>{d}</option>)}
            </NativeSelect>
          </Row>
        </CardContent>
      </Card>
    </div>
  );
}

// ---------- Privacy ----------
function PrivacyTab({ settings }: { settings: Settings }) {
  const update = useUpdateAccountSettings();
  const ai = useAIStatus();
  const qc = useQueryClient();
  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader><CardTitle>Privacy</CardTitle></CardHeader>
        <CardContent className="divide-y">
          <ToggleRow
            id="p-history"
            title="Remember recent searches"
            description="Stored only in this browser."
            checked={settings.privacy_store_search_history}
            onChange={(v) => {
              update.mutate({ privacy_store_search_history: v });
              if (!v) localStorage.removeItem("lifeos-search-history");
            }}
          />
          <ToggleRow
            id="p-ai"
            title="Use my data with AI"
            description={
              ai.data?.configured
                ? "When on, the assistant can read your tasks, events, notes and documents to answer you, and your notes and documents are indexed for meaning-based search. That text is sent to the AI provider. Turning this off deletes that index."
                : "AI isn't configured on this server. If it's enabled later, this controls whether it may read your data."
            }
            checked={settings.privacy_ai_use_personal_data}
            onChange={(v) => update.mutate({ privacy_ai_use_personal_data: v }, { onSuccess: () => void qc.invalidateQueries({ queryKey: ["ai-status"] }) })}
          />
        </CardContent>
      </Card>
      {ai.data?.configured && (
        <Card>
          <CardHeader><div className="grid gap-0.5"><CardTitle>AI status</CardTitle><CardDescription>Provider: {ai.data.provider} · model {ai.data.model}</CardDescription></div></CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            {ai.data.indexed_chunks} passages indexed for search · {ai.data.embedded_chunks} prepared for meaning-based search.
          </CardContent>
        </Card>
      )}
    </div>
  );
}

// ---------- Security ----------
function SecurityTab() {
  const change = useChangePassword();
  const sessions = useSessions();
  const revoke = useRevokeSession();
  const logout = useLogout();
  const form = useForm<ChangePasswordValues>({ resolver: zodResolver(changePasswordSchema), defaultValues: { current_password: "", new_password: "", confirm: "" } });
  const { errors } = form.formState;
  return (
    <div className="grid gap-4">
      <Card>
        <form
          noValidate
          onSubmit={form.handleSubmit(async (v) => {
            try {
              await change.mutateAsync({ current_password: v.current_password, new_password: v.new_password });
              form.reset();
            } catch (e) {
              form.setError(e instanceof ApiError && e.message.toLowerCase().includes("current") ? "current_password" : "root", {
                message: e instanceof Error ? e.message : "Could not change password",
              });
            }
          })}
        >
          <CardHeader>
            <div className="grid gap-0.5">
              <CardTitle>Change password</CardTitle>
              <CardDescription>Other devices will be signed out.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-4 sm:max-w-md">
            <FormField label="Current password" error={errors.current_password?.message}>
              <Input type="password" autoComplete="current-password" {...form.register("current_password")} />
            </FormField>
            <FormField label="New password" error={errors.new_password?.message}>
              <Input type="password" autoComplete="new-password" {...form.register("new_password")} />
            </FormField>
            <FormField label="Confirm new password" error={errors.confirm?.message}>
              <Input type="password" autoComplete="new-password" {...form.register("confirm")} />
            </FormField>
            {errors.root && <p role="alert" className="text-sm text-destructive">{errors.root.message}</p>}
          </CardContent>
          <CardFooter className="justify-end">
            <Button type="submit" loading={change.isPending}><KeyRound /> Update password</Button>
          </CardFooter>
        </form>
      </Card>
      <Card>
        <CardHeader>
          <div className="grid gap-0.5">
            <CardTitle>Active sessions</CardTitle>
            <CardDescription>Devices currently signed in to your account.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {sessions.isLoading ? (
            <ListSkeleton />
          ) : (
            <ul className="divide-y">
              {sessions.data?.map((s) => (
                <li key={s.id} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
                  <Monitor className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                  <div className="grid min-w-0 flex-1">
                    <span className="truncate text-sm">{s.user_agent ?? "Unknown device"}</span>
                    <span className="text-caption text-muted-foreground">
                      {s.ip_address ?? "Unknown IP"} · signed in {timeAgo(s.created_at)}
                    </span>
                  </div>
                  {s.current ? (
                    <Badge variant="success">This device</Badge>
                  ) : (
                    <Button variant="ghost" size="sm" loading={revoke.isPending && revoke.variables === s.id} onClick={() => revoke.mutate(s.id)}>
                      Sign out
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
        <CardFooter className="justify-end">
          <ConfirmDialog
            trigger={<Button variant="secondary"><LogOut /> Sign out</Button>}
            title="Sign out of LifeOS?"
            description="You'll need to sign in again on this device."
            confirmLabel="Sign out"
            onConfirm={() => logout.mutate()}
          />
        </CardFooter>
      </Card>
    </div>
  );
}

const TABS = [
  { value: "profile", label: "Profile", icon: User },
  { value: "appearance", label: "Appearance", icon: Palette },
  { value: "notifications", label: "Notifications", icon: Bell },
  { value: "privacy", label: "Privacy & AI", icon: Shield },
  { value: "data", label: "Data & backup", icon: Database },
  { value: "security", label: "Security", icon: KeyRound },
] as const;

export function SettingsPage() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.find((t) => t.value === params.get("tab"))?.value ?? "profile";
  const prefs = usePreferences();
  const settings = useAccountSettings();
  return (
    <>
      <PageHeader title="Settings" description="Manage your profile, preferences and account security." breadcrumbs={[{ label: "Home", to: "/" }, { label: "Settings" }]} />
      <Tabs value={tab} onValueChange={(v) => setParams({ tab: v }, { replace: true })} className="grid gap-2 lg:grid-cols-[13rem_minmax(0,1fr)] lg:gap-8" orientation="vertical">
        <TabsList className="h-auto w-full justify-start overflow-x-auto lg:flex-col lg:items-stretch lg:bg-transparent lg:p-0">
          {TABS.map((t) => (
            <TabsTrigger key={t.value} value={t.value} className="lg:h-9 lg:justify-start lg:px-3 lg:data-[state=active]:bg-surface">
              <t.icon /> {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <div className="min-w-0 max-w-3xl">
          <TabsContent value="profile" className="mt-0"><ProfileTab /></TabsContent>
          <TabsContent value="appearance" className="mt-0">{prefs.data ? <AppearanceTab prefs={prefs.data} /> : <ListSkeleton />}</TabsContent>
          <TabsContent value="notifications" className="mt-0">{settings.data ? <NotificationsTab settings={settings.data} /> : <ListSkeleton />}</TabsContent>
          <TabsContent value="privacy" className="mt-0">{settings.data ? <PrivacyTab settings={settings.data} /> : <ListSkeleton />}</TabsContent>
          <TabsContent value="data" className="mt-0"><DataSettings /></TabsContent>
          <TabsContent value="security" className="mt-0"><SecurityTab /></TabsContent>
        </div>
      </Tabs>
    </>
  );
}
