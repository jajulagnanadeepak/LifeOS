import { AlertTriangle, CheckCircle2, Download, FileJson, FileSpreadsheet, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLogout } from "@/features/auth/api";
import { api, ApiError, saveBlob } from "@/services/api";

const CSV = [
  { id: "tasks", label: "Tasks" },
  { id: "notes", label: "Notes" },
  { id: "transactions", label: "Transactions" },
  { id: "bookmarks", label: "Bookmarks" },
  { id: "events", label: "Events" },
  { id: "skills", label: "Skills" },
  { id: "study_sessions", label: "Study sessions" },
  { id: "practice", label: "Practice" },
  { id: "applications", label: "Job applications" },
];

interface Preview {
  job_id: string;
  expires_at: string;
  preview: {
    exported_at: string | null;
    source_email: string | null;
    same_account: boolean;
    datasets: { name: string; rows: number; already_present: number; conflicts_other_account: number; missing_files: number }[];
    total_rows: number;
    already_present: number;
    files_included: number;
    has_preferences: boolean;
    warnings: string[];
  };
}

interface RestoreResult {
  datasets: Record<string, { inserted: number; skipped_existing: number; skipped_invalid: number }>;
  totals: { inserted: number; skipped_existing: number; skipped_invalid: number };
  preferences_restored: boolean;
}

function RestoreWizard() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [strategy, setStrategy] = useState<"skip_existing" | "import_as_copies">("skip_existing");
  const [prefsToo, setPrefsToo] = useState(false);
  const [result, setResult] = useState<RestoreResult | null>(null);

  const reset = () => {
    setPreview(null);
    setResult(null);
    setError(null);
    setPrefsToo(false);
  };

  const upload = async (file: File) => {
    reset();
    setBusy(true);
    const form = new FormData();
    form.append("file", file);
    try {
      setPreview(await api.upload<Preview>("/data/restore/preview", form));
    } catch (e) {
      if (e instanceof ApiError) {
        const details = (e as ApiError & { details?: unknown }).message;
        setError(details);
      } else setError("The file couldn't be read.");
    } finally {
      setBusy(false);
    }
  };

  const confirm = async () => {
    if (!preview) return;
    setBusy(true);
    try {
      setResult(await api.post<RestoreResult>(`/data/restore/${preview.job_id}/confirm`, { strategy, restore_preferences: prefsToo }));
      setPreview(null);
      toast.success("Restore complete");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The restore failed. No data was changed.");
    } finally {
      setBusy(false);
    }
  };

  const cancel = async () => {
    if (preview) await api.delete(`/data/restore/${preview.job_id}`).catch(() => undefined);
    reset();
  };

  return (
    <Card>
      <CardHeader>
        <div className="grid gap-0.5">
          <CardTitle>Restore from a backup</CardTitle>
          <CardDescription>Upload a LifeOS backup (.json or .zip). You'll see what's inside before anything is imported. Existing records are never overwritten.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="grid gap-4">
        {!preview && !result && (
          <div>
            <Button variant="secondary" loading={busy} onClick={() => inputRef.current?.click()}><Upload /> Choose backup file</Button>
            <input ref={inputRef} type="file" accept=".json,.zip,application/json,application/zip" className="sr-only" aria-label="Backup file" onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f); e.target.value = ""; }} />
          </div>
        )}
        {error && <p role="alert" className="flex items-start gap-2 text-sm text-destructive"><AlertTriangle className="mt-0.5 size-4 shrink-0" /> {error}</p>}
        {preview && (
          <div className="grid gap-3">
            <p className="text-sm">
              Backup from {preview.preview.exported_at ? new Date(preview.preview.exported_at).toLocaleString() : "an unknown date"}
              {preview.preview.source_email && <> · account <strong>{preview.preview.source_email}</strong></>}
              {!preview.preview.same_account && <Badge variant="warning" className="ml-2">Different account</Badge>}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-caption">
                <thead><tr className="text-left text-muted-foreground"><th className="py-1 font-medium">Data</th><th className="text-right font-medium">Records</th><th className="text-right font-medium">Already here</th><th className="text-right font-medium">Notes</th></tr></thead>
                <tbody>
                  {preview.preview.datasets.filter((d) => d.rows).map((d) => (
                    <tr key={d.name} className="border-t">
                      <td className="py-1 capitalize">{d.name.replace(/_/g, " ")}</td>
                      <td className="text-right tabular-nums">{d.rows}</td>
                      <td className="text-right tabular-nums">{d.already_present}</td>
                      <td className="text-right">{d.missing_files ? `${d.missing_files} file(s) not in backup` : d.conflicts_other_account ? "imported as copies" : ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {preview.preview.warnings.map((w) => <p key={w} className="text-caption text-warning">{w}</p>)}
            {preview.preview.already_present > 0 && (
              <fieldset className="grid gap-2 rounded-lg border p-3">
                <legend className="px-1 text-sm font-medium">{preview.preview.already_present} records already exist</legend>
                <label className="flex items-start gap-2 text-sm"><input type="radio" name="strategy" checked={strategy === "skip_existing"} onChange={() => setStrategy("skip_existing")} className="mt-1 accent-[var(--primary)]" /> <span><strong>Skip them</strong> (recommended). Only missing records are added.</span></label>
                <label className="flex items-start gap-2 text-sm"><input type="radio" name="strategy" checked={strategy === "import_as_copies"} onChange={() => setStrategy("import_as_copies")} className="mt-1 accent-[var(--primary)]" /> <span><strong>Import everything as copies.</strong> You may see duplicates.</span></label>
              </fieldset>
            )}
            {preview.preview.has_preferences && (
              <label className="flex items-center gap-2 text-sm"><Checkbox checked={prefsToo} onCheckedChange={(v) => setPrefsToo(v === true)} /> Also restore appearance and locale preferences (replaces your current ones)</label>
            )}
            <div className="flex gap-2">
              <Button loading={busy} onClick={() => void confirm()}>Restore {preview.preview.total_rows} records</Button>
              <Button variant="secondary" onClick={() => void cancel()}>Cancel</Button>
            </div>
          </div>
        )}
        {result && (
          <div className="grid gap-2">
            <p className="flex items-center gap-2 text-sm font-medium text-success"><CheckCircle2 className="size-4" /> {result.totals.inserted} records restored</p>
            <p className="text-caption text-muted-foreground">
              {result.totals.skipped_existing} already existed and were left unchanged{result.totals.skipped_invalid ? ` · ${result.totals.skipped_invalid} couldn't be imported (missing files or conflicting links)` : ""}
              {result.preferences_restored ? " · preferences restored" : ""}.
            </p>
            <Button variant="secondary" className="w-fit" onClick={reset}>Restore another file</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function DeleteAccount() {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const logout = useLogout();
  const remove = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.delete("/users/me", undefined, { password, confirm });
      toast.success("Your account and data were deleted");
      logout.mutate();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't delete the account");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card className="border-destructive/30">
      <CardHeader>
        <div className="grid gap-0.5">
          <CardTitle className="text-destructive">Delete account</CardTitle>
          <CardDescription>Permanently deletes your account, every record and every uploaded file. This can't be undone. Download a backup first.</CardDescription>
        </div>
      </CardHeader>
      <CardFooter>
        <Button variant="destructive" onClick={() => setOpen(true)}><Trash2 /> Delete my account</Button>
      </CardFooter>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete your account?</DialogTitle>
            <DialogDescription>All data is removed immediately. Type DELETE and enter your password to confirm.</DialogDescription>
          </DialogHeader>
          <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); void remove(); }}>
            <FormField label="Password"><Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></FormField>
            <FormField label="Type DELETE"><Input value={confirm} onChange={(e) => setConfirm(e.target.value)} /></FormField>
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" variant="destructive" loading={busy} disabled={confirm !== "DELETE" || !password}>Delete everything</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

export function DataSettings() {
  const [busy, setBusy] = useState<string | null>(null);
  const [withFiles, setWithFiles] = useState(true);
  const download = async (key: string, path: string, query?: Record<string, string | boolean>, fallback = "lifeos-export") => {
    setBusy(key);
    try {
      const { blob, filename } = await api.blob(path, { query });
      saveBlob(blob, filename ?? fallback);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader>
          <div className="grid gap-0.5">
            <CardTitle>Full backup</CardTitle>
            <CardDescription>Everything in your account in the documented LifeOS backup format. Keep it somewhere safe: it contains your private data.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <label className="flex items-center gap-2 text-sm"><Checkbox checked={withFiles} onCheckedChange={(v) => setWithFiles(v === true)} /> Include uploaded documents (downloads a .zip)</label>
        </CardContent>
        <CardFooter>
          <Button loading={busy === "backup"} onClick={() => void download("backup", "/data/backup", { include_files: withFiles }, withFiles ? "lifeos-backup.zip" : "lifeos-backup.json")}><Download /> Download backup</Button>
        </CardFooter>
      </Card>
      <RestoreWizard />
      <Card>
        <CardHeader>
          <div className="grid gap-0.5">
            <CardTitle>Spreadsheet exports</CardTitle>
            <CardDescription>CSV files you can open in Excel, Sheets or Power BI.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {CSV.map((c) => (
            <Button key={c.id} size="sm" variant="secondary" loading={busy === c.id} onClick={() => void download(c.id, `/data/export/${c.id}.csv`, undefined, `lifeos-${c.id}.csv`)}>
              <FileSpreadsheet /> {c.label}
            </Button>
          ))}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <div className="grid gap-0.5">
            <CardTitle>Quick JSON export</CardTitle>
            <CardDescription>The simple Phase 1 export (tasks, notes, reminders and expenses).</CardDescription>
          </div>
        </CardHeader>
        <CardFooter>
          <Label className="sr-only">Quick export</Label>
          <Button size="sm" variant="secondary" loading={busy === "quick"} onClick={() => void download("quick", "/users/me/export", undefined, "lifeos-export.json")}><FileJson /> Download</Button>
        </CardFooter>
      </Card>
      <DeleteAccount />
    </div>
  );
}
