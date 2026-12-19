import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, CircleDollarSign, CreditCard, Pause, Pencil, PieChart, Play, Plus, Receipt, Repeat, Search, Trash2, Wallet } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { useSearchParams } from "react-router";
import { toast } from "sonner";
import { Progress } from "@/components/common/Progress";
import { RecordDialog, type FieldSpec } from "@/components/common/RecordDialog";
import { Segmented, Stat } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { NativeSelect } from "@/components/ui/select";
import { ListSkeleton, Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePreferences } from "@/features/settings/api";
import { useDebouncedValue } from "@/hooks/use-debounce";
import { useInvalidate } from "@/lib/resource";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";
import type { BudgetStatus, FinanceSummary, Preferences, Subscription, Transaction } from "@/types/api";
import { formatDay, formatMoney, todayInZone } from "@/utils/format";
import { subscriptionsRes, transactionsRes } from "../resources";

const MonthlyChart = lazy(() => import("./FinanceCharts").then((m) => ({ default: m.MonthlyChart })));
const PAYMENT_METHODS = ["Cash", "UPI", "Debit card", "Credit card", "Bank transfer", "Wallet"];

function useCategories() {
  return useQuery({ queryKey: ["finance", "categories"], queryFn: () => api.get<{ expense: string[]; income: string[] }>("/finance/categories"), staleTime: 60_000 });
}

function txFields(cats: { expense: string[]; income: string[] } | undefined, prefs: Preferences): FieldSpec[] {
  return [
    { name: "kind", label: "Type", type: "select", required: true, half: true, options: [{ value: "expense", label: "Expense" }, { value: "income", label: "Income" }] },
    { name: "amount", label: "Amount", type: "money", required: true, half: true, placeholder: "0.00" },
    { name: "description", label: "Description", required: true, placeholder: "Groceries, salary…" },
    { name: "category", label: "Category", half: true, list: [...new Set([...(cats?.expense ?? []), ...(cats?.income ?? [])])], hint: "Pick one or type your own" },
    { name: "spent_on", label: "Date", type: "date", half: true },
    { name: "currency", label: "Currency", half: true, placeholder: prefs.default_currency },
    { name: "payment_method", label: "Payment method", half: true, list: PAYMENT_METHODS },
    { name: "notes", label: "Notes", type: "textarea" },
  ];
}

function thisMonth(prefs: Preferences) {
  return todayInZone(prefs.timezone).slice(0, 7);
}

function Overview({ prefs, goTo }: { prefs: Preferences; goTo: (t: string) => void }) {
  const [currency, setCurrency] = useState(prefs.default_currency);
  const month = thisMonth(prefs);
  const summary = useQuery({ queryKey: ["finance", "summary", month, currency], queryFn: () => api.get<FinanceSummary>("/finance/summary", { month, currency }) });
  const budgets = useQuery({ queryKey: ["finance", "budgets", "status", month], queryFn: () => api.get<BudgetStatus[]>("/finance/budgets/status", { month }) });
  const subs = subscriptionsRes.useList();
  if (summary.isLoading) return <ListSkeleton rows={6} />;
  const s = summary.data;
  if (!s) return null;
  const change = s.expense_change_pct;
  return (
    <div className="grid gap-4">
      {s.other_currencies.length > 0 && (
        <div className="flex items-center gap-2 text-caption text-muted-foreground">
          Showing
          <NativeSelect aria-label="Currency" className="h-8 w-auto" value={currency} onChange={(e) => setCurrency(e.target.value)}>
            {[s.currency, ...s.other_currencies].filter((c, i, a) => a.indexOf(c) === i).map((c) => <option key={c}>{c}</option>)}
          </NativeSelect>
          · other currencies are reported separately, never converted.
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon={ArrowDownRight} label={`Income · ${formatDay(`${month}-01`, "MMMM")}`} value={formatMoney(s.income, s.currency)} />
        <Stat icon={ArrowUpRight} label="Expenses" value={formatMoney(s.expense, s.currency)} hint={change === null ? "No data last month" : `${change > 0 ? "+" : ""}${change}% vs last month`} />
        <Stat icon={CircleDollarSign} label="Net" value={<span className={cn(Number(s.net) < 0 && "text-destructive")}>{formatMoney(s.net, s.currency)}</span>} />
        <Stat icon={Repeat} label="Subscriptions / month" value={formatMoney(s.subscriptions_monthly, s.currency)} />
      </div>
      {s.transactions === 0 && (
        <EmptyState icon={Wallet} title="No transactions this month" description="Every number here comes from transactions you record. Nothing is estimated." action={<Button onClick={() => goTo("transactions")}><Plus /> Add a transaction</Button>} />
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        {s.top_categories.length > 0 && (
          <Card>
            <CardHeader><CardTitle>Where your money went</CardTitle></CardHeader>
            <CardContent className="grid gap-2.5">
              {s.top_categories.map((c) => (
                <div key={c.category} className="grid gap-1">
                  <div className="flex justify-between text-sm"><span className="capitalize">{c.category}</span><span className="tabular-nums">{formatMoney(c.total, s.currency)}</span></div>
                  <Progress value={(Number(c.total) / Number(s.expense || 1)) * 100} label={c.category} />
                </div>
              ))}
            </CardContent>
          </Card>
        )}
        <Card>
          <CardHeader>
            <CardTitle>Budgets</CardTitle>
            <Button size="sm" variant="ghost" onClick={() => goTo("budgets")}>Manage</Button>
          </CardHeader>
          <CardContent className="grid gap-2.5">
            {!budgets.data?.length ? <p className="text-caption text-muted-foreground">Set a monthly budget to see how much is left.</p> : budgets.data.map((b) => <BudgetBar key={b.budget_id} b={b} />)}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Upcoming renewals</CardTitle><Button size="sm" variant="ghost" onClick={() => goTo("subscriptions")}>All</Button></CardHeader>
          <CardContent className="grid gap-2">
            {!subs.data?.items.filter((x) => x.is_active).length ? <p className="text-caption text-muted-foreground">No active subscriptions.</p> : subs.data.items.filter((x) => x.is_active).slice(0, 5).map((x) => (
              <div key={x.id} className="flex justify-between text-sm"><span>{x.name}</span><span className="text-caption text-muted-foreground">{formatDay(x.next_payment_date, prefs.date_format)} · {formatMoney(x.amount, x.currency)}</span></div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function BudgetBar({ b }: { b: BudgetStatus }) {
  return (
    <div className="grid gap-1">
      <div className="flex justify-between gap-2 text-sm">
        <span className="capitalize">{b.category ?? "Overall"}{b.recurring ? "" : " (this month)"}</span>
        <span className="tabular-nums">{formatMoney(b.spent, b.currency)} <span className="text-muted-foreground">/ {formatMoney(b.amount, b.currency)}</span></span>
      </div>
      <Progress value={b.utilization} label={`${b.category ?? "Overall"} budget`} tone={b.status === "over" ? "destructive" : b.status === "warning" ? "warning" : "success"} />
      <span className={cn("text-caption", b.status === "over" ? "text-destructive" : "text-muted-foreground")}>
        {b.status === "over" ? `Over by ${formatMoney(Math.abs(Number(b.remaining)), b.currency)}` : `${formatMoney(b.remaining, b.currency)} left · ${b.utilization}% used`}
      </span>
    </div>
  );
}

function TransactionsView({ prefs }: { prefs: Preferences }) {
  const [kind, setKind] = useState("");
  const [month, setMonth] = useState(thisMonth(prefs));
  const [q, setQ] = useState("");
  const debounced = useDebouncedValue(q, 250);
  const list = transactionsRes.useList({ kind: kind || undefined, month: month || undefined, q: debounced || undefined });
  const create = transactionsRes.useCreate();
  const update = transactionsRes.useUpdate({ silent: false });
  const remove = transactionsRes.useRemove();
  const cats = useCategories();
  const [editing, setEditing] = useState<Transaction | null | undefined>(undefined);
  return (
    <div className="grid gap-3">
      <div className="grid gap-2 sm:grid-cols-[1fr_auto_auto_auto]">
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input className="pl-8" placeholder="Search transactions" aria-label="Search transactions" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <Input type="month" aria-label="Month" value={month} onChange={(e) => setMonth(e.target.value)} className="w-auto" />
        <NativeSelect aria-label="Type" value={kind} onChange={(e) => setKind(e.target.value)} className="w-auto">
          <option value="">Income & expenses</option>
          <option value="expense">Expenses</option>
          <option value="income">Income</option>
        </NativeSelect>
        <Button onClick={() => setEditing(null)}><Plus /> Add</Button>
      </div>
      {list.isLoading ? <ListSkeleton rows={6} /> : !list.data?.items.length ? (
        <EmptyState icon={Receipt} title="No transactions" description={month ? "Nothing recorded for this month." : "Record income and expenses to see reports."} action={<Button onClick={() => setEditing(null)}><Plus /> Add transaction</Button>} />
      ) : (
        <ul className="grid divide-y rounded-xl border bg-surface shadow-card">
          {list.data.items.map((t) => (
            <li key={t.id} className="group flex items-center gap-3 px-3 py-2.5">
              <div className={cn("flex size-8 shrink-0 items-center justify-center rounded-full", t.kind === "income" ? "bg-success/12 text-success" : "bg-muted text-muted-foreground")}>
                {t.kind === "income" ? <ArrowDownRight className="size-4" /> : <CreditCard className="size-4" />}
              </div>
              <div className="grid min-w-0 flex-1">
                <span className="truncate text-sm font-medium">{t.description}</span>
                <span className="truncate text-caption text-muted-foreground capitalize">{formatDay(t.spent_on, prefs.date_format)} · {t.category}{t.payment_method ? ` · ${t.payment_method}` : ""}</span>
              </div>
              <span className={cn("text-sm font-medium tabular-nums", t.kind === "income" && "text-success")}>{t.kind === "income" ? "+" : "−"}{formatMoney(t.amount, t.currency)}</span>
              <div className="flex sm:opacity-0 sm:group-hover:opacity-100">
                <Button variant="ghost" size="icon-sm" aria-label={`Edit ${t.description}`} onClick={() => setEditing(t)}><Pencil /></Button>
                <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${t.description}`}><Trash2 /></Button>} title="Delete this transaction?" description={`${t.description} · ${formatMoney(t.amount, t.currency)}`} confirmLabel="Delete" destructive onConfirm={() => remove.mutate(t.id)} />
              </div>
            </li>
          ))}
        </ul>
      )}
      {editing !== undefined && (
        <RecordDialog
          title={editing ? "Edit transaction" : "Add transaction"}
          timezone={prefs.timezone}
          initial={editing ?? { kind: "expense", category: "food", spent_on: todayInZone(prefs.timezone), currency: prefs.default_currency }}
          fields={txFields(cats.data, prefs)}
          onClose={() => setEditing(undefined)}
          onSubmit={(v) => {
            const body = { ...v, category: String(v.category ?? "other").toLowerCase(), currency: v.currency ? String(v.currency).toUpperCase() : null };
            return editing ? update.mutateAsync({ id: editing.id, ...body }) : create.mutateAsync(body);
          }}
        />
      )}
    </div>
  );
}

function BudgetsView({ prefs }: { prefs: Preferences }) {
  const [month, setMonth] = useState(thisMonth(prefs));
  const invalidate = useInvalidate();
  const status = useQuery({ queryKey: ["finance", "budgets", "status", month], queryFn: () => api.get<BudgetStatus[]>("/finance/budgets/status", { month }) });
  const cats = useCategories();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<BudgetStatus | null>(null);
  const del = useMutation({ mutationFn: (id: string) => api.delete(`/finance/budgets/${id}`), onSuccess: () => { invalidate(["finance"]); toast.success("Budget deleted"); } });
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Input type="month" aria-label="Month" value={month} onChange={(e) => setMonth(e.target.value)} className="w-auto" />
        <Button onClick={() => setAdding(true)}><Plus /> Budget</Button>
      </div>
      {status.isLoading ? <ListSkeleton rows={4} /> : !status.data?.length ? (
        <EmptyState icon={PieChart} title="No budgets yet" description="Set an overall monthly limit or one per category. You'll be notified at 80% and when you go over." action={<Button onClick={() => setAdding(true)}><Plus /> Create a budget</Button>} />
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {status.data.map((b) => (
            <li key={b.budget_id} className="group grid gap-2 rounded-xl border bg-surface p-4 shadow-card">
              <BudgetBar b={b} />
              <div className="flex justify-end gap-1 sm:opacity-0 sm:group-hover:opacity-100">
                <Button size="sm" variant="ghost" onClick={() => setEditing(b)}><Pencil /> Edit</Button>
                <ConfirmDialog trigger={<Button size="sm" variant="ghost"><Trash2 /> Delete</Button>} title="Delete this budget?" description="Your transactions are not affected." confirmLabel="Delete" destructive onConfirm={() => del.mutate(b.budget_id)} />
              </div>
            </li>
          ))}
        </ul>
      )}
      {adding && (
        <RecordDialog
          title="New budget"
          timezone={prefs.timezone}
          initial={{ currency: prefs.default_currency }}
          fields={[
            { name: "category", label: "Category", list: cats.data?.expense, hint: "Leave empty for an overall budget" },
            { name: "amount", label: "Monthly amount", type: "money", required: true, half: true },
            { name: "currency", label: "Currency", half: true },
            { name: "month", label: "Only for one month (optional)", hint: "Format YYYY-MM. Leave empty to repeat every month", placeholder: month },
          ]}
          onClose={() => setAdding(false)}
          onSubmit={async (v) => {
            await api.post("/finance/budgets", { ...v, category: v.category ? String(v.category).toLowerCase() : null, currency: v.currency ? String(v.currency).toUpperCase() : null });
            invalidate(["finance"]);
            toast.success("Budget created");
          }}
        />
      )}
      {editing && (
        <RecordDialog
          title={`Edit ${editing.category ?? "overall"} budget`}
          timezone={prefs.timezone}
          initial={{ amount: editing.amount }}
          fields={[{ name: "amount", label: "Monthly amount", type: "money", required: true }]}
          onClose={() => setEditing(null)}
          onSubmit={async (v) => {
            await api.patch(`/finance/budgets/${editing.budget_id}`, v);
            invalidate(["finance"]);
          }}
        />
      )}
    </div>
  );
}

function SubscriptionsView({ prefs }: { prefs: Preferences }) {
  const list = subscriptionsRes.useList();
  const create = subscriptionsRes.useCreate();
  const update = subscriptionsRes.useUpdate({ silent: false });
  const remove = subscriptionsRes.useRemove();
  const invalidate = useInvalidate();
  const [editing, setEditing] = useState<Subscription | null | undefined>(undefined);
  const paid = useMutation({
    mutationFn: (id: string) => api.post<Subscription>(`/finance/subscriptions/${id}/mark-paid`),
    onSuccess: (s) => { invalidate(["subscriptions"], ["transactions"], ["finance"]); toast.success(`Payment logged. Next: ${s.next_payment_date}`); },
    onError: (e) => toast.error(e.message),
  });
  return (
    <div className="grid gap-3">
      <div className="flex justify-end"><Button onClick={() => setEditing(null)}><Plus /> Subscription</Button></div>
      {list.isLoading ? <ListSkeleton rows={4} /> : !list.data?.items.length ? (
        <EmptyState icon={Repeat} title="No subscriptions" description="Track streaming, software and memberships. You'll get a reminder before each renewal." action={<Button onClick={() => setEditing(null)}><Plus /> Add subscription</Button>} />
      ) : (
        <ul className="grid gap-2">
          {list.data.items.map((s) => (
            <li key={s.id} className={cn("group flex flex-wrap items-center gap-3 rounded-xl border bg-surface px-3 py-3 shadow-card", !s.is_active && "opacity-60")}>
              <div className="grid min-w-0 flex-1">
                <span className="truncate font-medium">{s.name} {!s.is_active && <Badge variant="outline">Paused</Badge>}</span>
                <span className="text-caption text-muted-foreground capitalize">{formatMoney(s.amount, s.currency)} · {s.billing_cycle} · next {formatDay(s.next_payment_date, prefs.date_format)}</span>
              </div>
              {s.is_active && <Button size="sm" variant="secondary" loading={paid.isPending && paid.variables === s.id} onClick={() => paid.mutate(s.id)}>Mark paid</Button>}
              <div className="flex">
                <Button variant="ghost" size="icon-sm" aria-label={s.is_active ? `Pause ${s.name}` : `Resume ${s.name}`} onClick={() => update.mutate({ id: s.id, is_active: !s.is_active })}>{s.is_active ? <Pause /> : <Play />}</Button>
                <Button variant="ghost" size="icon-sm" aria-label={`Edit ${s.name}`} onClick={() => setEditing(s)}><Pencil /></Button>
                <ConfirmDialog trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${s.name}`}><Trash2 /></Button>} title={`Delete ${s.name}?`} description="Logged payments stay in your transactions." confirmLabel="Delete" destructive onConfirm={() => remove.mutate(s.id)} />
              </div>
            </li>
          ))}
        </ul>
      )}
      {editing !== undefined && (
        <RecordDialog
          title={editing ? `Edit ${editing.name}` : "Add subscription"}
          timezone={prefs.timezone}
          initial={editing ?? { billing_cycle: "monthly", category: "bills", remind_days_before: 3, currency: prefs.default_currency, next_payment_date: todayInZone(prefs.timezone) }}
          fields={[
            { name: "name", label: "Name", required: true, placeholder: "Netflix, Spotify, gym…" },
            { name: "amount", label: "Amount", type: "money", required: true, half: true },
            { name: "currency", label: "Currency", half: true },
            { name: "billing_cycle", label: "Billing", type: "select", required: true, half: true, options: [{ value: "weekly", label: "Weekly" }, { value: "monthly", label: "Monthly" }, { value: "quarterly", label: "Quarterly" }, { value: "yearly", label: "Yearly" }] },
            { name: "next_payment_date", label: "Next payment", type: "date", required: true, half: true },
            { name: "remind_days_before", label: "Remind days before", type: "number", min: 0, max: 30, half: true },
            { name: "category", label: "Category", half: true },
            { name: "payment_method", label: "Payment method", list: PAYMENT_METHODS },
            { name: "url", label: "Manage link", type: "url" },
            { name: "notes", label: "Notes", type: "textarea" },
          ]}
          onClose={() => setEditing(undefined)}
          onSubmit={(v) => {
            const body = { ...v, currency: v.currency ? String(v.currency).toUpperCase() : null, category: String(v.category ?? "bills").toLowerCase(), remind_days_before: v.remind_days_before ?? 3 };
            return editing ? update.mutateAsync({ id: editing.id, ...body }) : create.mutateAsync(body);
          }}
        />
      )}
    </div>
  );
}

function ReportsView({ prefs }: { prefs: Preferences }) {
  const [months, setMonths] = useState("6");
  const [month, setMonth] = useState(thisMonth(prefs));
  const currency = prefs.default_currency;
  const series = useQuery({ queryKey: ["finance", "monthly", months, currency], queryFn: () => api.get<{ month: string; income: string; expense: string; net: string }[]>("/finance/reports/monthly", { months, currency }) });
  const cats = useQuery({ queryKey: ["finance", "categories-report", month, currency], queryFn: () => api.get<{ category: string; total: string; count: number }[]>("/finance/reports/categories", { month, currency }) });
  const data = (series.data ?? []).map((r) => ({ month: formatDay(`${r.month}-01`, "MMM yy"), income: Number(r.income), expense: Number(r.expense) }));
  const total = (cats.data ?? []).reduce((a, c) => a + Number(c.total), 0);
  const hasData = data.some((d) => d.income || d.expense);
  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader>
          <div className="grid gap-0.5"><CardTitle>Income vs expenses</CardTitle><CardDescription>{currency} · from your recorded transactions</CardDescription></div>
          <Segmented label="Range" value={months} onChange={setMonths} options={[{ value: "6", label: "6 months" }, { value: "12", label: "12 months" }]} />
        </CardHeader>
        <CardContent>
          {series.isLoading ? <Skeleton className="h-64" /> : !hasData ? <EmptyState compact icon={PieChart} title="Not enough data yet" description="Reports appear once you've recorded transactions." /> : (
            <Suspense fallback={<Skeleton className="h-64" />}><MonthlyChart data={data} currency={currency} /></Suspense>
          )}
          {hasData && (
            <table className="mt-3 w-full text-caption">
              <thead><tr className="text-left text-muted-foreground"><th className="py-1 font-medium">Month</th><th className="text-right font-medium">Income</th><th className="text-right font-medium">Expenses</th><th className="text-right font-medium">Net</th></tr></thead>
              <tbody>{(series.data ?? []).slice().reverse().map((r) => <tr key={r.month} className="border-t"><td className="py-1">{r.month}</td><td className="text-right tabular-nums">{formatMoney(r.income, currency)}</td><td className="text-right tabular-nums">{formatMoney(r.expense, currency)}</td><td className={cn("text-right tabular-nums", Number(r.net) < 0 && "text-destructive")}>{formatMoney(r.net, currency)}</td></tr>)}</tbody>
            </table>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Category breakdown</CardTitle>
          <Input type="month" aria-label="Month" value={month} onChange={(e) => setMonth(e.target.value)} className="w-auto" />
        </CardHeader>
        <CardContent className="grid gap-2.5">
          {!cats.data?.length ? <p className="text-caption text-muted-foreground">No expenses in this month.</p> : cats.data.map((c) => (
            <div key={c.category} className="grid gap-1">
              <div className="flex justify-between text-sm"><span className="capitalize">{c.category} <span className="text-caption text-muted-foreground">({c.count})</span></span><span className="tabular-nums">{formatMoney(c.total, currency)} · {Math.round((Number(c.total) / total) * 100)}%</span></div>
              <Progress value={(Number(c.total) / total) * 100} label={c.category} />
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

const TABS = [
  { value: "overview", label: "Overview" },
  { value: "transactions", label: "Transactions" },
  { value: "budgets", label: "Budgets" },
  { value: "subscriptions", label: "Subscriptions" },
  { value: "reports", label: "Reports" },
];

export function FinancePage() {
  const prefs = usePreferences();
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.value === params.get("tab")) ? (params.get("tab") as string) : "overview";
  const goTo = (t: string) => setParams({ tab: t }, { replace: true });
  return (
    <>
      <PageHeader title="Finance" description="A private record of your income, spending, budgets and subscriptions. No bank connection needed." />
      {!prefs.data ? <ListSkeleton rows={6} /> : (
        <Tabs value={tab} onValueChange={goTo}>
          <TabsList className="max-w-full justify-start overflow-x-auto">{TABS.map((t) => <TabsTrigger key={t.value} value={t.value}>{t.label}</TabsTrigger>)}</TabsList>
          <TabsContent value="overview"><Overview prefs={prefs.data} goTo={goTo} /></TabsContent>
          <TabsContent value="transactions"><TransactionsView prefs={prefs.data} /></TabsContent>
          <TabsContent value="budgets"><BudgetsView prefs={prefs.data} /></TabsContent>
          <TabsContent value="subscriptions"><SubscriptionsView prefs={prefs.data} /></TabsContent>
          <TabsContent value="reports"><ReportsView prefs={prefs.data} /></TabsContent>
        </Tabs>
      )}
    </>
  );
}
