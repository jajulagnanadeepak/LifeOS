import { Download, Loader2, Upload } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/select";
import { useCapabilities } from "@/hooks/use-capabilities";
import { api, ApiError, saveBlob } from "@/services/api";
import { CopyButton, TextArea, ToolCard } from "./shared";

function FilePicker({ accept, multiple, onFiles, files }: { accept: string; multiple?: boolean; onFiles: (f: File[]) => void; files: File[] }) {
  return (
    <div className="grid gap-1.5">
      <Label htmlFor="tool-file">{multiple ? "Files" : "File"}</Label>
      <Input id="tool-file" type="file" accept={accept} multiple={multiple} onChange={(e) => onFiles(Array.from(e.target.files ?? []))} />
      {files.length > 0 && <p className="text-caption text-muted-foreground">{files.map((f) => f.name).join(", ")}</p>}
      <p className="text-caption text-muted-foreground">Processed on your server and not stored.</p>
    </div>
  );
}

function useRunner() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, run };
}

function ExtractText({ ocr }: { ocr?: boolean }) {
  const [files, setFiles] = useState<File[]>([]);
  const [out, setOut] = useState<{ text: string; pages: number | null; characters: number } | null>(null);
  const caps = useCapabilities();
  const { busy, error, run } = useRunner();
  if (ocr && caps.data && !caps.data.ocr)
    return <ToolCard><p className="text-sm text-muted-foreground">OCR isn't available on this server. An administrator can enable it by installing Tesseract OCR on the backend host.</p></ToolCard>;
  return (
    <ToolCard>
      <FilePicker accept={ocr ? ".png,.jpg,.jpeg,.gif,.webp" : ".pdf,.docx,.xlsx,.txt,.md,.csv"} files={files} onFiles={setFiles} />
      <Button className="w-fit" disabled={!files.length} loading={busy} onClick={() => void run(async () => {
        const form = new FormData();
        form.append("file", files[0]!);
        setOut(await api.upload("/tools/extract-text", form));
      })}><Upload /> Extract text</Button>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {out && (
        <>
          <p className="text-caption text-muted-foreground">{out.characters.toLocaleString()} characters{out.pages ? ` · ${out.pages} pages` : ""}</p>
          <TextArea id="extracted" label="Text" value={out.text} readOnly rows={14} />
          <div className="flex gap-2"><CopyButton value={out.text} /><Button size="sm" variant="secondary" onClick={() => saveBlob(new Blob([out.text], { type: "text/plain" }), "extracted.txt")}><Download /> Save as .txt</Button></div>
        </>
      )}
    </ToolCard>
  );
}

function Merge() {
  const [files, setFiles] = useState<File[]>([]);
  const { busy, error, run } = useRunner();
  return (
    <ToolCard>
      <FilePicker accept=".pdf" multiple files={files} onFiles={setFiles} />
      <p className="text-caption text-muted-foreground">Files are merged in the order shown above (2 to 20 files).</p>
      <Button className="w-fit" disabled={files.length < 2} loading={busy} onClick={() => void run(async () => {
        const form = new FormData();
        files.forEach((f) => form.append("files", f));
        const { blob } = await api.blob("/tools/pdf/merge", { method: "POST", form });
        saveBlob(blob, "merged.pdf");
      })}><Download /> Merge and download</Button>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </ToolCard>
  );
}

function Split() {
  const [files, setFiles] = useState<File[]>([]);
  const [ranges, setRanges] = useState("1-1");
  const { busy, error, run } = useRunner();
  return (
    <ToolCard>
      <FilePicker accept=".pdf" files={files} onFiles={setFiles} />
      <div className="grid gap-1.5"><Label htmlFor="ranges">Page ranges</Label><Input id="ranges" value={ranges} onChange={(e) => setRanges(e.target.value)} placeholder="1-3, 5, 7-9" /><p className="text-caption text-muted-foreground">Each range becomes its own PDF. Several ranges download as a ZIP.</p></div>
      <Button className="w-fit" disabled={!files.length || !ranges.trim()} loading={busy} onClick={() => void run(async () => {
        const form = new FormData();
        form.append("file", files[0]!);
        form.append("ranges", ranges);
        const { blob, filename } = await api.blob("/tools/pdf/split", { method: "POST", form });
        saveBlob(blob, filename ?? "split.pdf");
      })}><Download /> Split and download</Button>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </ToolCard>
  );
}

function Convert() {
  const [files, setFiles] = useState<File[]>([]);
  const [target, setTarget] = useState("txt");
  const { busy, error, run } = useRunner();
  return (
    <ToolCard>
      <FilePicker accept=".xlsx,.docx,.pdf" files={files} onFiles={setFiles} />
      <div className="grid gap-1.5">
        <Label htmlFor="target">Convert to</Label>
        <NativeSelect id="target" className="w-auto" value={target} onChange={(e) => setTarget(e.target.value)}>
          <option value="txt">Plain text (.txt) from Word or PDF</option>
          <option value="csv">CSV (.csv) from Excel</option>
        </NativeSelect>
      </div>
      <Button className="w-fit" disabled={!files.length} loading={busy} onClick={() => void run(async () => {
        const form = new FormData();
        form.append("file", files[0]!);
        form.append("target", target);
        const { blob, filename } = await api.blob("/tools/convert", { method: "POST", form });
        saveBlob(blob, filename ?? `converted.${target}`);
      })}>{busy ? <Loader2 className="animate-spin" /> : <Download />} Convert</Button>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </ToolCard>
  );
}

export default function FileTools({ tool }: { tool: string }) {
  switch (tool) {
    case "extract-text": return <ExtractText />;
    case "ocr": return <ExtractText ocr />;
    case "pdf-merge": return <Merge />;
    case "pdf-split": return <Split />;
    case "convert": return <Convert />;
    default: return null;
  }
}
