import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/select";
import { formatJson } from "./lib";
import { CopyButton, TextArea, ToolCard } from "./shared";

function JsonTool() {
  const [text, setText] = useState("");
  const [out, setOut] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const run = (indent: number) => {
    const r = formatJson(text, indent);
    if (r.ok) {
      setOut(indent ? r.value : JSON.stringify(JSON.parse(text)));
      setMsg({ ok: true, text: "Valid JSON" });
    } else {
      setOut("");
      setMsg({ ok: false, text: r.error });
    }
  };
  return (
    <ToolCard>
      <TextArea id="json-in" label="JSON" value={text} onChange={setText} rows={10} placeholder='{"hello": "world"}' />
      <div className="flex flex-wrap gap-2"><Button onClick={() => run(2)}>Format</Button><Button variant="secondary" onClick={() => run(0)}>Minify</Button><Button variant="secondary" onClick={() => run(2)}>Validate</Button></div>
      {msg && <p role="status" className={msg.ok ? "text-sm text-success" : "text-sm text-destructive"}>{msg.text}</p>}
      <TextArea id="json-out" label="Result" value={out} readOnly rows={10} />
      <div><CopyButton value={out} /></div>
    </ToolCard>
  );
}

function SqlTool() {
  const [text, setText] = useState("select id, name from users u join orders o on o.user_id = u.id where o.total > 100 order by name");
  const [dialect, setDialect] = useState("postgresql");
  const [out, setOut] = useState("");
  const [error, setError] = useState<string | null>(null);
  const run = async () => {
    try {
      const { format } = await import("sql-formatter");
      setOut(format(text, { language: dialect as "postgresql", keywordCase: "upper" }));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <ToolCard>
      <TextArea id="sql-in" label="SQL" value={text} onChange={setText} rows={8} />
      <div className="flex flex-wrap items-center gap-2">
        <NativeSelect aria-label="Dialect" className="w-auto" value={dialect} onChange={(e) => setDialect(e.target.value)}>
          {["postgresql", "mysql", "sqlite", "tsql", "bigquery", "snowflake", "sql"].map((d) => <option key={d} value={d}>{d}</option>)}
        </NativeSelect>
        <Button onClick={() => void run()}>Format</Button>
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <TextArea id="sql-out" label="Formatted" value={out} readOnly rows={12} />
      <div><CopyButton value={out} /></div>
    </ToolCard>
  );
}

function RegexTool() {
  const [pattern, setPattern] = useState("\\b\\w+@\\w+\\.\\w+\\b");
  const [flags, setFlags] = useState("g");
  const [text, setText] = useState("Contact ada@example.com or bob@test.org.");
  const result = useMemo(() => {
    try {
      const re = new RegExp(pattern, flags.includes("g") ? flags : flags + "g");
      const matches = [...text.matchAll(re)].slice(0, 500);
      return { matches, error: null as string | null };
    } catch (e) {
      return { matches: [], error: (e as Error).message };
    }
  }, [pattern, flags, text]);
  return (
    <ToolCard>
      <div className="grid gap-3 sm:grid-cols-[1fr_6rem]">
        <div className="grid gap-1.5"><Label htmlFor="re-p">Pattern</Label><Input id="re-p" value={pattern} onChange={(e) => setPattern(e.target.value)} className="font-mono" spellCheck={false} /></div>
        <div className="grid gap-1.5"><Label htmlFor="re-f">Flags</Label><Input id="re-f" value={flags} onChange={(e) => setFlags(e.target.value.replace(/[^gimsuy]/g, ""))} className="font-mono" /></div>
      </div>
      <TextArea id="re-t" label="Test text" value={text} onChange={setText} rows={6} />
      {result.error ? <p role="alert" className="text-sm text-destructive">{result.error}</p> : (
        <div className="grid gap-2">
          <p className="text-sm font-medium">{result.matches.length} match{result.matches.length === 1 ? "" : "es"}</p>
          <ul className="grid max-h-64 gap-1 overflow-y-auto text-caption">
            {result.matches.map((m, i) => (
              <li key={i} className="rounded bg-muted/60 px-2 py-1 font-mono">
                [{m.index}] {m[0]}{m.length > 1 && <span className="text-muted-foreground"> · groups: {m.slice(1).map((g) => g ?? "∅").join(", ")}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </ToolCard>
  );
}

function TimestampTool() {
  const [now, setNow] = useState(() => Math.floor(Date.now() / 1000));
  const [ts, setTs] = useState(String(now));
  const [iso, setIso] = useState("");
  useEffect(() => {
    const id = setInterval(() => setNow(Math.floor(Date.now() / 1000)), 1000);
    return () => clearInterval(id);
  }, []);
  const n = Number(ts);
  const date = Number.isFinite(n) && ts.trim() ? new Date((ts.trim().length > 11 ? n : n * 1000)) : null;
  const fromIso = iso ? new Date(iso) : null;
  return (
    <ToolCard>
      <p className="text-sm">Current Unix time: <span className="font-mono font-semibold">{now}</span> <CopyButton value={String(now)} /></p>
      <div className="grid gap-1.5"><Label htmlFor="ts">Timestamp (seconds or milliseconds)</Label><Input id="ts" value={ts} onChange={(e) => setTs(e.target.value)} className="font-mono" /></div>
      {date && !Number.isNaN(date.getTime()) ? (
        <dl className="grid gap-1 text-sm">
          <div><dt className="inline text-muted-foreground">UTC: </dt><dd className="inline font-mono">{date.toISOString()}</dd></div>
          <div><dt className="inline text-muted-foreground">Local: </dt><dd className="inline font-mono">{date.toString()}</dd></div>
        </dl>
      ) : <p className="text-sm text-destructive">Not a valid timestamp</p>}
      <div className="grid gap-1.5"><Label htmlFor="iso">Date to timestamp</Label><Input id="iso" type="datetime-local" value={iso} onChange={(e) => setIso(e.target.value)} /></div>
      {fromIso && !Number.isNaN(fromIso.getTime()) && <p className="text-sm">Seconds: <span className="font-mono">{Math.floor(fromIso.getTime() / 1000)}</span> · Milliseconds: <span className="font-mono">{fromIso.getTime()}</span></p>}
    </ToolCard>
  );
}

function UrlTool() {
  const [text, setText] = useState("");
  const [out, setOut] = useState("");
  const [error, setError] = useState<string | null>(null);
  const run = (fn: (s: string) => string) => {
    try {
      setOut(fn(text));
      setError(null);
    } catch {
      setError("That text contains an invalid percent-encoding.");
    }
  };
  return (
    <ToolCard>
      <TextArea id="url-in" label="Input" value={text} onChange={setText} rows={5} />
      <div className="flex gap-2"><Button onClick={() => run(encodeURIComponent)}>Encode</Button><Button variant="secondary" onClick={() => run(decodeURIComponent)}>Decode</Button></div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <TextArea id="url-out" label="Output" value={out} readOnly rows={5} />
      <div><CopyButton value={out} /></div>
    </ToolCard>
  );
}

function UuidTool() {
  const [count, setCount] = useState(5);
  const [ids, setIds] = useState<string[]>(() => Array.from({ length: 5 }, () => crypto.randomUUID()));
  return (
    <ToolCard>
      <div className="flex items-end gap-2">
        <div className="grid gap-1.5"><Label htmlFor="uuid-n">How many</Label><Input id="uuid-n" type="number" min={1} max={100} value={count} onChange={(e) => setCount(Math.max(1, Math.min(100, Number(e.target.value) || 1)))} className="w-24" /></div>
        <Button onClick={() => setIds(Array.from({ length: count }, () => crypto.randomUUID()))}>Generate</Button>
        <CopyButton value={ids.join("\n")} label="Copy all" />
      </div>
      <pre className="max-h-80 overflow-auto rounded-lg bg-muted/50 p-3 font-mono text-[13px]">{ids.join("\n")}</pre>
    </ToolCard>
  );
}

function HashTool() {
  const [text, setText] = useState("");
  const [algo, setAlgo] = useState("SHA-256");
  const [out, setOut] = useState("");
  useEffect(() => {
    let cancelled = false;
    void crypto.subtle.digest(algo, new TextEncoder().encode(text)).then((buf) => {
      if (!cancelled) setOut([...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join(""));
    });
    return () => {
      cancelled = true;
    };
  }, [text, algo]);
  return (
    <ToolCard>
      <p className="text-caption text-muted-foreground">For checksums and identifiers only. Never use a plain hash to store passwords.</p>
      <TextArea id="hash-in" label="Text" value={text} onChange={setText} rows={5} />
      <NativeSelect aria-label="Algorithm" className="w-auto" value={algo} onChange={(e) => setAlgo(e.target.value)}>
        {["SHA-1", "SHA-256", "SHA-384", "SHA-512"].map((a) => <option key={a}>{a}</option>)}
      </NativeSelect>
      <div className="grid gap-1.5"><Label>Hash</Label><code className="rounded-lg bg-muted/50 p-3 font-mono text-[13px] break-all">{out}</code></div>
      <div><CopyButton value={out} /></div>
    </ToolCard>
  );
}

export default function DevTools({ tool }: { tool: string }) {
  switch (tool) {
    case "json": return <JsonTool />;
    case "sql": return <SqlTool />;
    case "regex": return <RegexTool />;
    case "timestamp": return <TimestampTool />;
    case "url": return <UrlTool />;
    case "uuid": return <UuidTool />;
    case "hash": return <HashTool />;
    default: return null;
  }
}
