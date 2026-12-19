import { Check, Copy } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function CopyButton({ value, label = "Copy" }: { value: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <Button
      type="button"
      size="sm"
      variant="secondary"
      disabled={!value}
      onClick={() => {
        void navigator.clipboard?.writeText(value);
        setDone(true);
        setTimeout(() => setDone(false), 1200);
      }}
    >
      {done ? <Check /> : <Copy />} {done ? "Copied" : label}
    </Button>
  );
}

export function ToolCard({ children }: { children: ReactNode }) {
  return (
    <Card className="max-w-4xl">
      <CardContent className="grid gap-4 pt-5">{children}</CardContent>
    </Card>
  );
}

export function TextArea({ id, label, value, onChange, rows = 8, readOnly, placeholder }: { id: string; label: string; value: string; onChange?: (v: string) => void; rows?: number; readOnly?: boolean; placeholder?: string }) {
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Textarea id={id} rows={rows} value={value} readOnly={readOnly} placeholder={placeholder} onChange={(e) => onChange?.(e.target.value)} className="font-mono text-[13px]" spellCheck={false} />
    </div>
  );
}
