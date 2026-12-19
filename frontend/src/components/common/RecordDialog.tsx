import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { FormField } from "@/components/ui/form-field";
import { Input, Textarea } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { isoToLocalInput } from "@/features/tasks/TaskEditor";
import { ApiError } from "@/services/api";
import { zonedLocalToISO } from "@/utils/format";
import { TagInput } from "./TagInput";

export type FieldType = "text" | "textarea" | "number" | "date" | "datetime" | "select" | "tags" | "url" | "checkbox" | "money";

export interface FieldSpec {
  name: string;
  label: string;
  type?: FieldType;
  required?: boolean;
  options?: { value: string; label: string }[];
  placeholder?: string;
  hint?: ReactNode;
  min?: number;
  max?: number;
  /** Half-width on larger screens. */
  half?: boolean;
  list?: string[];
}

type Values = Record<string, unknown>;

interface RecordDialogProps {
  title: string;
  description?: ReactNode;
  fields: FieldSpec[];
  initial?: object;
  timezone: string;
  submitLabel?: string;
  onSubmit: (values: Values) => Promise<unknown>;
  onClose: () => void;
  footer?: ReactNode;
}

function toForm(field: FieldSpec, v: unknown, tz: string): unknown {
  if (field.type === "datetime") return typeof v === "string" ? isoToLocalInput(v, tz) : "";
  if (field.type === "tags") return Array.isArray(v) ? v : [];
  if (field.type === "checkbox") return Boolean(v);
  return v === null || v === undefined ? "" : String(v);
}

function fromForm(field: FieldSpec, v: unknown, tz: string): unknown {
  if (field.type === "tags" || field.type === "checkbox") return v;
  const s = typeof v === "string" ? v.trim() : v;
  if (s === "" || s === undefined) return null;
  if (field.type === "number") return Number(s);
  if (field.type === "datetime") return zonedLocalToISO(String(s), tz);
  return s;
}

/** A small schema-driven form dialog used across learning, career and finance screens. */
export function RecordDialog({ title, description, fields, initial, timezone, submitLabel = "Save", onSubmit, onClose, footer }: RecordDialogProps) {
  const [values, setValues] = useState<Values>(() => Object.fromEntries(fields.map((f) => [f.name, toForm(f, (initial as Values | undefined)?.[f.name], timezone)])));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (name: string, v: unknown) => setValues((prev) => ({ ...prev, [name]: v }));

  const submit = async () => {
    const errs: Record<string, string> = {};
    for (const f of fields) {
      const v = values[f.name];
      if (f.required && (v === "" || v === undefined || v === null)) errs[f.name] = `${f.label} is required`;
      if (f.type === "url" && typeof v === "string" && v.trim() && !/^https?:\/\//i.test(v.trim())) errs[f.name] = "Use a full address starting with https://";
      if (f.type === "money" && typeof v === "string" && v.trim() && !/^\d{1,10}(\.\d{1,2})?$/.test(v.trim())) errs[f.name] = "Enter an amount like 12.50";
    }
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setPending(true);
    setFormError(null);
    try {
      await onSubmit(Object.fromEntries(fields.map((f) => [f.name, fromForm(f, values[f.name], timezone)])));
      onClose();
    } catch (e) {
      if (e instanceof ApiError) {
        setErrors(e.fieldErrors);
        setFormError(e.message);
      } else setFormError("Couldn't save. Please try again.");
    } finally {
      setPending(false);
    }
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        <form
          noValidate
          className="grid grid-cols-2 gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          {fields.map((f, i) => {
            const v = values[f.name];
            const span = f.half ? "col-span-2 sm:col-span-1" : "col-span-2";
            if (f.type === "checkbox") {
              return (
                <label key={f.name} className={`${span} flex items-center gap-2 text-sm`}>
                  <Checkbox checked={Boolean(v)} onCheckedChange={(c) => set(f.name, c === true)} /> {f.label}
                </label>
              );
            }
            let control: React.ReactElement<Record<string, unknown>>;
            if (f.type === "textarea") control = <Textarea rows={3} value={String(v)} placeholder={f.placeholder} onChange={(e) => set(f.name, e.target.value)} />;
            else if (f.type === "select") {
              control = (
                <NativeSelect value={String(v)} onChange={(e) => set(f.name, e.target.value)}>
                  {!f.required && <option value="">—</option>}
                  {f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </NativeSelect>
              );
            } else if (f.type === "tags") control = <TagInput value={(v as string[]) ?? []} onChange={(t) => set(f.name, t)} />;
            else {
              const type = ({ number: "number", date: "date", datetime: "datetime-local", url: "url", money: "text" } as Record<string, string>)[f.type ?? ""] ?? "text";
              control = (
                <Input
                  autoFocus={i === 0}
                  type={type}
                  inputMode={f.type === "money" ? "decimal" : undefined}
                  min={f.min}
                  max={f.max}
                  list={f.list ? `${f.name}-list` : undefined}
                  value={String(v)}
                  placeholder={f.placeholder}
                  onChange={(e) => set(f.name, e.target.value)}
                />
              );
            }
            return (
              <div key={f.name} className={span}>
                <FormField label={f.label} error={errors[f.name]} hint={f.hint}>
                  {control}
                </FormField>
                {f.list && <datalist id={`${f.name}-list`}>{f.list.map((o) => <option key={o} value={o} />)}</datalist>}
              </div>
            );
          })}
          {formError && <p role="alert" className="col-span-2 text-sm text-destructive">{formError}</p>}
          <div className="col-span-2 flex items-center justify-between gap-2 pt-1">
            <div>{footer}</div>
            <div className="flex gap-2">
              <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
              <Button type="submit" loading={pending}>{submitLabel}</Button>
            </div>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
