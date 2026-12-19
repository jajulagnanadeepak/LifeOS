import { ArrowLeft, Binary, Braces, Calculator, CalendarRange, CaseSensitive, CheckSquare, Clock, Code2, Combine, Database, FileOutput, FileSearch, FileText, Fingerprint, Hash, Link2, ListChecks, Ruler, ScanText, Scissors, Sparkles, Timer, Type, type LucideIcon } from "lucide-react";
import { lazy, Suspense } from "react";
import { Link, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";

const T = {
  text: lazy(() => import("./TextTools")),
  dev: lazy(() => import("./DevTools")),
  productivity: lazy(() => import("./ProductivityTools")),
  files: lazy(() => import("./FileTools")),
};

interface ToolDef {
  id: string;
  name: string;
  description: string;
  icon: LucideIcon;
  group: keyof typeof T | "link";
  href?: string;
}

const TOOLS: { section: string; items: ToolDef[] }[] = [
  {
    section: "Documents",
    items: [
      { id: "extract-text", name: "Extract text", description: "Text from PDF, Word, Excel or text files", icon: FileSearch, group: "files" },
      { id: "pdf-merge", name: "Merge PDFs", description: "Combine several PDFs into one", icon: Combine, group: "files" },
      { id: "pdf-split", name: "Split PDF", description: "Extract page ranges", icon: Scissors, group: "files" },
      { id: "ocr", name: "Image OCR", description: "Read text from an image (if the server supports it)", icon: ScanText, group: "files" },
      { id: "convert", name: "Convert file", description: "Excel → CSV, Word/PDF → text", icon: FileOutput, group: "files" },
    ],
  },
  {
    section: "Text",
    items: [
      { id: "word-counter", name: "Word & character counter", description: "Words, characters, reading time", icon: Type, group: "text" },
      { id: "case", name: "Case converter", description: "UPPER, lower, Title, camelCase, snake_case", icon: CaseSensitive, group: "text" },
      { id: "cleaner", name: "Text cleaner", description: "Trim, collapse spaces, remove empty lines", icon: Sparkles, group: "text" },
      { id: "markdown", name: "Markdown preview", description: "Write Markdown, see it rendered", icon: FileText, group: "text" },
      { id: "base64", name: "Base64", description: "Encode and decode (UTF-8 safe)", icon: Binary, group: "text" },
    ],
  },
  {
    section: "Developer",
    items: [
      { id: "json", name: "JSON formatter", description: "Validate, pretty-print or minify", icon: Braces, group: "dev" },
      { id: "sql", name: "SQL formatter", description: "Readable SQL for several dialects", icon: Database, group: "dev" },
      { id: "regex", name: "Regex tester", description: "Test patterns and see matches", icon: Code2, group: "dev" },
      { id: "timestamp", name: "Unix timestamp", description: "Convert timestamps and dates", icon: Clock, group: "dev" },
      { id: "url", name: "URL encode / decode", description: "Percent-encoding", icon: Link2, group: "dev" },
      { id: "uuid", name: "UUID generator", description: "Random v4 UUIDs", icon: Fingerprint, group: "dev" },
      { id: "hash", name: "Hash generator", description: "SHA-1/256/384/512 (not for passwords)", icon: Hash, group: "dev" },
    ],
  },
  {
    section: "Productivity",
    items: [
      { id: "calculator", name: "Calculator", description: "Arithmetic with parentheses and functions", icon: Calculator, group: "productivity" },
      { id: "date-diff", name: "Date difference", description: "Days, weeks and working days between dates", icon: CalendarRange, group: "productivity" },
      { id: "countdown", name: "Countdown", description: "Time left until a date", icon: Timer, group: "productivity" },
      { id: "units", name: "Unit converter", description: "Length, mass, volume, temperature, data", icon: Ruler, group: "productivity" },
      { id: "checklist", name: "Simple checklist", description: "A scratch list kept on this device", icon: ListChecks, group: "productivity" },
      { id: "pomodoro", name: "Pomodoro timer", description: "Opens Focus mode", icon: CheckSquare, group: "link", href: "/focus" },
    ],
  },
];

const ALL = TOOLS.flatMap((s) => s.items);

export function ToolsPage() {
  const [params, setParams] = useSearchParams();
  const tool = ALL.find((t) => t.id === params.get("tool"));
  if (tool && tool.group !== "link") {
    const Group = T[tool.group];
    return (
      <>
        <PageHeader
          title={tool.name}
          description={tool.description}
          breadcrumbs={[{ label: "Tools", to: "/tools" }, { label: tool.name }]}
          actions={<Button variant="secondary" onClick={() => setParams({})}><ArrowLeft /> All tools</Button>}
        />
        <Suspense fallback={<Skeleton className="h-64" />}>
          <Group tool={tool.id} />
        </Suspense>
      </>
    );
  }
  return (
    <>
      <PageHeader title="Tools" description="Everyday utilities that run in your browser. File tools process uploads on your server and don't store them." />
      <div className="grid gap-6">
        {TOOLS.map((s) => (
          <section key={s.section} aria-labelledby={`tools-${s.section}`}>
            <h2 id={`tools-${s.section}`} className="mb-2 text-sm font-semibold text-muted-foreground">{s.section}</h2>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {s.items.map((t) => (
                <li key={t.id}>
                  <Card className="h-full transition-shadow hover:shadow-pop">
                    <Link to={t.href ?? `/tools?tool=${t.id}`} className="focus-ring flex h-full items-start gap-3 rounded-xl p-4">
                      <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground"><t.icon className="size-[18px]" aria-hidden /></div>
                      <div className="grid gap-0.5"><span className="text-sm font-medium">{t.name}</span><span className="text-caption text-muted-foreground">{t.description}</span></div>
                    </Link>
                  </Card>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  );
}
