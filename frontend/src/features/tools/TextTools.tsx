import { useMemo, useState } from "react";
import { Markdown } from "@/components/common/Markdown";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { base64Decode, base64Encode, cleanText, convertCase, textStats, type CaseKind } from "./lib";
import { CopyButton, TextArea, ToolCard } from "./shared";

function WordCounter() {
  const [text, setText] = useState("");
  const s = useMemo(() => textStats(text), [text]);
  return (
    <ToolCard>
      <TextArea id="wc" label="Your text" value={text} onChange={setText} rows={10} placeholder="Paste or type text…" />
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {[["Words", s.words], ["Characters", s.characters], ["Without spaces", s.charactersNoSpaces], ["Sentences", s.sentences], ["Paragraphs", s.paragraphs], ["Reading time", `${s.readingMinutes} min`]].map(([k, v]) => (
          <div key={k} className="rounded-lg bg-muted/50 p-3"><dt className="text-caption text-muted-foreground">{k}</dt><dd className="text-lg font-semibold tabular-nums">{v}</dd></div>
        ))}
      </dl>
    </ToolCard>
  );
}

const CASES: { kind: CaseKind; label: string }[] = [
  { kind: "upper", label: "UPPERCASE" }, { kind: "lower", label: "lowercase" }, { kind: "title", label: "Title Case" }, { kind: "sentence", label: "Sentence case" },
  { kind: "camel", label: "camelCase" }, { kind: "snake", label: "snake_case" }, { kind: "kebab", label: "kebab-case" },
];

function CaseConverter() {
  const [text, setText] = useState("");
  const [kind, setKind] = useState<CaseKind>("title");
  const out = convertCase(text, kind);
  return (
    <ToolCard>
      <TextArea id="case-in" label="Text" value={text} onChange={setText} rows={5} />
      <div className="flex flex-wrap gap-1.5">{CASES.map((c) => <Button key={c.kind} size="sm" variant={kind === c.kind ? "subtle" : "secondary"} onClick={() => setKind(c.kind)}>{c.label}</Button>)}</div>
      <TextArea id="case-out" label="Result" value={out} readOnly rows={5} />
      <div><CopyButton value={out} /></div>
    </ToolCard>
  );
}

function TextCleaner() {
  const [text, setText] = useState("");
  const [opts, setOpts] = useState({ trimLines: true, collapseSpaces: true, removeEmptyLines: false, stripNonPrintable: true });
  const out = cleanText(text, opts);
  const labels: Record<keyof typeof opts, string> = { trimLines: "Trim each line", collapseSpaces: "Collapse repeated spaces", removeEmptyLines: "Remove empty lines", stripNonPrintable: "Remove invisible characters" };
  return (
    <ToolCard>
      <TextArea id="clean-in" label="Messy text" value={text} onChange={setText} rows={6} />
      <div className="grid gap-2 sm:grid-cols-2">
        {(Object.keys(opts) as (keyof typeof opts)[]).map((k) => (
          <label key={k} className="flex items-center gap-2 text-sm"><Checkbox checked={opts[k]} onCheckedChange={(v) => setOpts((o) => ({ ...o, [k]: v === true }))} /> {labels[k]}</label>
        ))}
      </div>
      <TextArea id="clean-out" label="Clean text" value={out} readOnly rows={6} />
      <div><CopyButton value={out} /></div>
    </ToolCard>
  );
}

function MarkdownPreview() {
  const [text, setText] = useState("# Hello\n\nWrite **Markdown** here:\n\n- lists\n- [links](https://example.com)\n\n| a | b |\n|---|---|\n| 1 | 2 |");
  return (
    <ToolCard>
      <div className="grid gap-4 lg:grid-cols-2">
        <TextArea id="md" label="Markdown" value={text} onChange={setText} rows={16} />
        <div className="grid content-start gap-1.5"><span className="text-sm font-medium">Preview</span><div className="min-h-64 rounded-md border p-4"><Markdown>{text}</Markdown></div></div>
      </div>
    </ToolCard>
  );
}

function Base64Tool() {
  const [text, setText] = useState("");
  const [out, setOut] = useState("");
  const [error, setError] = useState<string | null>(null);
  const run = (fn: (s: string) => string) => {
    try {
      setOut(fn(text));
      setError(null);
    } catch {
      setError("That isn't valid Base64 (or isn't UTF-8 text).");
      setOut("");
    }
  };
  return (
    <ToolCard>
      <TextArea id="b64-in" label="Input" value={text} onChange={setText} rows={6} />
      <div className="flex gap-2"><Button onClick={() => run(base64Encode)}>Encode</Button><Button variant="secondary" onClick={() => run(base64Decode)}>Decode</Button></div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <TextArea id="b64-out" label="Output" value={out} readOnly rows={6} />
      <div><CopyButton value={out} /></div>
    </ToolCard>
  );
}

export default function TextTools({ tool }: { tool: string }) {
  switch (tool) {
    case "word-counter": return <WordCounter />;
    case "case": return <CaseConverter />;
    case "cleaner": return <TextCleaner />;
    case "markdown": return <MarkdownPreview />;
    case "base64": return <Base64Tool />;
    default: return null;
  }
}
