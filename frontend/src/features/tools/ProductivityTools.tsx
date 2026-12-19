import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { calculate, convertUnit, dateDiff, UNITS, type UnitGroup } from "./lib";
import { ToolCard } from "./shared";

function CalculatorTool() {
  const [expr, setExpr] = useState("");
  const [history, setHistory] = useState<{ expr: string; result: number }[]>([]);
  const [error, setError] = useState<string | null>(null);
  let preview: string | null = null;
  try {
    preview = expr.trim() ? String(calculate(expr)) : null;
  } catch {
    preview = null;
  }
  const run = () => {
    try {
      const r = calculate(expr);
      setHistory((h) => [{ expr, result: r }, ...h].slice(0, 10));
      setExpr(String(r));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const keys = ["7", "8", "9", "/", "4", "5", "6", "*", "1", "2", "3", "-", "0", ".", "(", ")", "^", "%", "sqrt(", "+"];
  return (
    <ToolCard>
      <form className="grid gap-2" onSubmit={(e) => { e.preventDefault(); run(); }}>
        <Label htmlFor="calc">Expression</Label>
        <Input id="calc" value={expr} onChange={(e) => setExpr(e.target.value)} className="h-12 font-mono text-lg" placeholder="(12.5 + 7) * 3 / 2" autoComplete="off" />
        <p className="h-5 text-caption text-muted-foreground" aria-live="polite">{preview !== null && preview !== expr ? `= ${preview}` : ""}</p>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <div className="grid max-w-sm grid-cols-4 gap-1.5">
          {keys.map((k) => <Button key={k} type="button" variant="secondary" className="h-11 font-mono" onClick={() => setExpr((e) => e + k)}>{k.replace("sqrt(", "√")}</Button>)}
          <Button type="button" variant="ghost" className="h-11" onClick={() => setExpr("")}>C</Button>
          <Button type="button" variant="ghost" className="h-11" onClick={() => setExpr((e) => e.slice(0, -1))}>⌫</Button>
          <Button type="submit" className="col-span-2 h-11">=</Button>
        </div>
      </form>
      {history.length > 0 && (
        <ul className="grid gap-1 text-sm" aria-label="History">
          {history.map((h, i) => <li key={i} className="font-mono text-muted-foreground">{h.expr} = <span className="text-foreground">{h.result}</span></li>)}
        </ul>
      )}
    </ToolCard>
  );
}

function DateDiffTool() {
  const today = new Date().toISOString().slice(0, 10);
  const [a, setA] = useState(today);
  const [b, setB] = useState(today);
  const r = a && b ? dateDiff(a, b) : null;
  return (
    <ToolCard>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="grid gap-1.5"><Label htmlFor="d1">From</Label><Input id="d1" type="date" value={a} onChange={(e) => setA(e.target.value)} /></div>
        <div className="grid gap-1.5"><Label htmlFor="d2">To</Label><Input id="d2" type="date" value={b} onChange={(e) => setB(e.target.value)} /></div>
      </div>
      {r && (
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[["Days", r.days], ["Weeks", r.weeks], ["Working days", r.weekdays], ["Months", r.months]].map(([k, v]) => (
            <div key={k} className="rounded-lg bg-muted/50 p-3"><dt className="text-caption text-muted-foreground">{k}</dt><dd className="text-lg font-semibold tabular-nums">{v}</dd></div>
          ))}
        </dl>
      )}
      <p className="text-caption text-muted-foreground">Working days exclude Saturdays and Sundays (public holidays are not considered).</p>
    </ToolCard>
  );
}

function CountdownTool() {
  const [target, setTarget] = useState(() => localStorage.getItem("lifeos-countdown") ?? "");
  const [label, setLabel] = useState(() => localStorage.getItem("lifeos-countdown-label") ?? "");
  const [, tick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    localStorage.setItem("lifeos-countdown", target);
    localStorage.setItem("lifeos-countdown-label", label);
  }, [target, label]);
  const ms = target ? new Date(target).getTime() - Date.now() : 0;
  const parts = [Math.floor(ms / 86_400_000), Math.floor((ms / 3_600_000) % 24), Math.floor((ms / 60_000) % 60), Math.floor((ms / 1000) % 60)];
  return (
    <ToolCard>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="grid gap-1.5"><Label htmlFor="cd-label">Event</Label><Input id="cd-label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Exam, trip, launch…" /></div>
        <div className="grid gap-1.5"><Label htmlFor="cd-t">Date and time</Label><Input id="cd-t" type="datetime-local" value={target} onChange={(e) => setTarget(e.target.value)} /></div>
      </div>
      {target && (ms > 0 ? (
        <div className="grid grid-cols-4 gap-2 text-center" aria-live="off">
          {["days", "hours", "minutes", "seconds"].map((u, i) => (
            <div key={u} className="rounded-xl bg-muted/50 p-3"><div className="text-3xl font-semibold tabular-nums">{parts[i]}</div><div className="text-caption text-muted-foreground">{u}</div></div>
          ))}
        </div>
      ) : <p className="text-sm font-medium">{label || "The date"} has arrived.</p>)}
      <p className="text-caption text-muted-foreground">Saved on this device only.</p>
    </ToolCard>
  );
}

function UnitTool() {
  const [group, setGroup] = useState<UnitGroup>("length");
  const units = Object.keys(UNITS[group]);
  const [from, setFrom] = useState(units[0]!);
  const [to, setTo] = useState(units[1]!);
  const [value, setValue] = useState("1");
  const change = (g: UnitGroup) => {
    const u = Object.keys(UNITS[g]);
    setGroup(g);
    setFrom(u[0]!);
    setTo(u[1]!);
  };
  const n = Number(value);
  const out = value.trim() && Number.isFinite(n) ? convertUnit(group, n, from, to) : null;
  return (
    <ToolCard>
      <div className="flex flex-wrap gap-1.5">{(Object.keys(UNITS) as UnitGroup[]).map((g) => <Button key={g} size="sm" variant={g === group ? "subtle" : "secondary"} className="capitalize" onClick={() => change(g)}>{g}</Button>)}</div>
      <div className="grid items-end gap-3 sm:grid-cols-[1fr_8rem_auto_8rem]">
        <div className="grid gap-1.5"><Label htmlFor="u-v">Value</Label><Input id="u-v" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} /></div>
        <NativeSelect aria-label="From unit" value={from} onChange={(e) => setFrom(e.target.value)}>{units.map((u) => <option key={u}>{u}</option>)}</NativeSelect>
        <span className="pb-2 text-center text-muted-foreground">→</span>
        <NativeSelect aria-label="To unit" value={to} onChange={(e) => setTo(e.target.value)}>{units.map((u) => <option key={u}>{u}</option>)}</NativeSelect>
      </div>
      <p className="text-2xl font-semibold tabular-nums" aria-live="polite">{out === null ? "—" : `${out.toLocaleString(undefined, { maximumFractionDigits: 8 })} ${to}`}</p>
    </ToolCard>
  );
}

function ChecklistTool() {
  const [items, setItems] = useState<{ id: string; text: string; done: boolean }[]>(() => {
    try {
      return JSON.parse(localStorage.getItem("lifeos-checklist") ?? "[]") as { id: string; text: string; done: boolean }[];
    } catch {
      return [];
    }
  });
  const [text, setText] = useState("");
  useEffect(() => localStorage.setItem("lifeos-checklist", JSON.stringify(items)), [items]);
  return (
    <ToolCard>
      <p className="text-caption text-muted-foreground">A quick scratch list stored on this device. For anything important, create tasks instead.</p>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) { setItems((x) => [...x, { id: crypto.randomUUID(), text: text.trim(), done: false }]); setText(""); } }}>
        <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="Add an item" aria-label="New item" />
        <Button type="submit" aria-label="Add item"><Plus /></Button>
      </form>
      <ul className="grid gap-1">
        {items.map((it) => (
          <li key={it.id} className="group flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-muted/60">
            <Checkbox checked={it.done} onCheckedChange={(v) => setItems((x) => x.map((i) => (i.id === it.id ? { ...i, done: v === true } : i)))} aria-label={it.text} />
            <span className={cn("flex-1 text-sm", it.done && "text-muted-foreground line-through")}>{it.text}</span>
            <Button variant="ghost" size="icon-sm" aria-label={`Remove ${it.text}`} onClick={() => setItems((x) => x.filter((i) => i.id !== it.id))}><Trash2 /></Button>
          </li>
        ))}
      </ul>
      {items.some((i) => i.done) && <Button variant="ghost" size="sm" className="w-fit" onClick={() => setItems((x) => x.filter((i) => !i.done))}>Clear completed</Button>}
    </ToolCard>
  );
}

export default function ProductivityTools({ tool }: { tool: string }) {
  switch (tool) {
    case "calculator": return <CalculatorTool />;
    case "date-diff": return <DateDiffTool />;
    case "countdown": return <CountdownTool />;
    case "units": return <UnitTool />;
    case "checklist": return <ChecklistTool />;
    default: return null;
  }
}
