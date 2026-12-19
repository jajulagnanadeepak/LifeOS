/** Pure helpers behind the everyday tools (unit-tested in tools.test.ts). */

// ---------------------------------------------------------------- text
export function textStats(text: string) {
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  const sentences = text.split(/[.!?]+(?:\s|$)/).filter((s) => s.trim()).length;
  const paragraphs = text.split(/\n\s*\n/).filter((p) => p.trim()).length;
  return {
    characters: text.length,
    charactersNoSpaces: text.replace(/\s/g, "").length,
    words,
    sentences,
    paragraphs,
    readingMinutes: Math.max(words ? 1 : 0, Math.round(words / 230)),
  };
}

export type CaseKind = "upper" | "lower" | "title" | "sentence" | "camel" | "snake" | "kebab";

function wordsOf(s: string): string[] {
  return s
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .split(/[^A-Za-z0-9]+/)
    .filter(Boolean);
}

export function convertCase(s: string, kind: CaseKind): string {
  switch (kind) {
    case "upper":
      return s.toUpperCase();
    case "lower":
      return s.toLowerCase();
    case "title":
      return s.toLowerCase().replace(/\b\p{L}/gu, (c) => c.toUpperCase());
    case "sentence":
      return s.toLowerCase().replace(/(^\s*|[.!?]\s+)(\p{L})/gu, (_, p: string, c: string) => p + c.toUpperCase());
    case "camel":
      return wordsOf(s).map((w, i) => (i ? w[0]!.toUpperCase() + w.slice(1).toLowerCase() : w.toLowerCase())).join("");
    case "snake":
      return wordsOf(s).map((w) => w.toLowerCase()).join("_");
    case "kebab":
      return wordsOf(s).map((w) => w.toLowerCase()).join("-");
  }
}

export function cleanText(s: string, opts: { trimLines: boolean; collapseSpaces: boolean; removeEmptyLines: boolean; stripNonPrintable: boolean }): string {
  let out = s;
  // eslint-disable-next-line no-control-regex -- removing control characters is the point
  if (opts.stripNonPrintable) out = out.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F\u200B-\u200D\uFEFF]/g, "");
  if (opts.collapseSpaces) out = out.replace(/[ \t]+/g, " ");
  if (opts.trimLines) out = out.split("\n").map((l) => l.trim()).join("\n");
  if (opts.removeEmptyLines) out = out.split("\n").filter((l) => l.trim()).join("\n");
  return out;
}

// ---------------------------------------------------------------- encoding
export function base64Encode(s: string): string {
  const bytes = new TextEncoder().encode(s);
  let bin = "";
  bytes.forEach((b) => (bin += String.fromCharCode(b)));
  return btoa(bin);
}

export function base64Decode(s: string): string {
  const bin = atob(s.replace(/\s/g, ""));
  const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
  return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
}

export function formatJson(s: string, indent = 2): { ok: true; value: string } | { ok: false; error: string } {
  try {
    return { ok: true, value: JSON.stringify(JSON.parse(s), null, indent) };
  } catch (e) {
    return { ok: false, error: (e as Error).message };
  }
}

// ---------------------------------------------------------------- calculator (no eval)
type Token = { t: "num"; v: number } | { t: "op"; v: string } | { t: "fn"; v: string } | { t: "("; v: "(" } | { t: ")"; v: ")" };
const PREC: Record<string, number> = { "+": 1, "-": 1, "*": 2, "/": 2, "%": 2, "^": 3, "u-": 4 };
const FNS: Record<string, (x: number) => number> = { sqrt: Math.sqrt, abs: Math.abs, round: Math.round, log: Math.log10, ln: Math.log, sin: Math.sin, cos: Math.cos, tan: Math.tan };

function tokenize(expr: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  const s = expr.replace(/×/g, "*").replace(/÷/g, "/").replace(/\s+/g, "");
  while (i < s.length) {
    const c = s[i]!;
    if (/[0-9.]/.test(c)) {
      let j = i;
      while (j < s.length && /[0-9.]/.test(s[j]!)) j++;
      const n = Number(s.slice(i, j));
      if (Number.isNaN(n)) throw new Error("Invalid number");
      tokens.push({ t: "num", v: n });
      i = j;
    } else if (/[a-z]/i.test(c)) {
      let j = i;
      while (j < s.length && /[a-z]/i.test(s[j]!)) j++;
      const name = s.slice(i, j).toLowerCase();
      if (name === "pi") tokens.push({ t: "num", v: Math.PI });
      else if (name === "e") tokens.push({ t: "num", v: Math.E });
      else if (FNS[name]) tokens.push({ t: "fn", v: name });
      else throw new Error(`Unknown name "${name}"`);
      i = j;
    } else if ("+-*/%^".includes(c)) {
      const prev = tokens[tokens.length - 1];
      const unary = c === "-" && (!prev || prev.t === "op" || prev.t === "(" || prev.t === "fn");
      tokens.push({ t: "op", v: unary ? "u-" : c });
      i++;
    } else if (c === "(" || c === ")") {
      tokens.push(c === "(" ? { t: "(", v: "(" } : { t: ")", v: ")" });
      i++;
    } else throw new Error(`Unexpected "${c}"`);
  }
  return tokens;
}

/** Evaluates arithmetic with a shunting-yard parser. Never uses eval/Function. */
export function calculate(expr: string): number {
  const out: Token[] = [];
  const ops: Token[] = [];
  for (const tok of tokenize(expr)) {
    if (tok.t === "num") out.push(tok);
    else if (tok.t === "fn" || tok.t === "(") ops.push(tok);
    else if (tok.t === "op") {
      while (ops.length) {
        const top = ops[ops.length - 1]!;
        if (top.t !== "op") break;
        const rightAssoc = tok.v === "^" || tok.v === "u-";
        if (PREC[top.v]! > PREC[tok.v]! || (PREC[top.v] === PREC[tok.v] && !rightAssoc)) out.push(ops.pop()!);
        else break;
      }
      ops.push(tok);
    } else {
      while (ops.length && ops[ops.length - 1]!.t !== "(") out.push(ops.pop()!);
      if (!ops.length) throw new Error("Mismatched parentheses");
      ops.pop();
      if (ops.length && ops[ops.length - 1]!.t === "fn") out.push(ops.pop()!);
    }
  }
  while (ops.length) {
    const op = ops.pop()!;
    if (op.t === "(") throw new Error("Mismatched parentheses");
    out.push(op);
  }
  const stack: number[] = [];
  for (const tok of out) {
    if (tok.t === "num") stack.push(tok.v);
    else if (tok.t === "fn") stack.push(FNS[tok.v]!(stack.pop() ?? Number.NaN));
    else if (tok.t === "op") {
      if (tok.v === "u-") {
        stack.push(-(stack.pop() ?? Number.NaN));
        continue;
      }
      const b = stack.pop();
      const a = stack.pop();
      if (a === undefined || b === undefined) throw new Error("Incomplete expression");
      const r = { "+": a + b, "-": a - b, "*": a * b, "/": a / b, "%": a % b, "^": a ** b }[tok.v];
      stack.push(r ?? Number.NaN);
    }
  }
  if (stack.length !== 1 || Number.isNaN(stack[0])) throw new Error("Incomplete expression");
  if (!Number.isFinite(stack[0]!)) throw new Error("Result is not a finite number (division by zero?)");
  return Number(stack[0]!.toPrecision(12));
}

// ---------------------------------------------------------------- units
export const UNITS = {
  length: { m: 1, km: 1000, cm: 0.01, mm: 0.001, mi: 1609.344, yd: 0.9144, ft: 0.3048, in: 0.0254 },
  mass: { kg: 1, g: 0.001, mg: 1e-6, lb: 0.45359237, oz: 0.028349523125, t: 1000 },
  volume: { l: 1, ml: 0.001, "m³": 1000, gal: 3.785411784, qt: 0.946352946, cup: 0.2365882365 },
  speed: { "m/s": 1, "km/h": 1 / 3.6, mph: 0.44704, knot: 0.514444 },
  data: { B: 1, KB: 1024, MB: 1024 ** 2, GB: 1024 ** 3, TB: 1024 ** 4 },
  temperature: { "°C": 1, "°F": 1, K: 1 },
} as const;
export type UnitGroup = keyof typeof UNITS;

export function convertUnit(group: UnitGroup, value: number, from: string, to: string): number {
  if (group === "temperature") {
    const c = from === "°C" ? value : from === "°F" ? ((value - 32) * 5) / 9 : value - 273.15;
    const r = to === "°C" ? c : to === "°F" ? (c * 9) / 5 + 32 : c + 273.15;
    return Number(r.toPrecision(10));
  }
  const table = UNITS[group] as Record<string, number>;
  return Number(((value * table[from]!) / table[to]!).toPrecision(10));
}

// ---------------------------------------------------------------- dates
export function dateDiff(a: string, b: string) {
  const d1 = new Date(`${a}T00:00:00Z`);
  const d2 = new Date(`${b}T00:00:00Z`);
  const days = Math.round((d2.getTime() - d1.getTime()) / 86_400_000);
  let weekdays = 0;
  const step = days >= 0 ? 1 : -1;
  for (let i = 0; i !== days; i += step) {
    const d = new Date(d1.getTime() + i * 86_400_000).getUTCDay();
    if (d !== 0 && d !== 6) weekdays++;
  }
  const [s, e] = days >= 0 ? [d1, d2] : [d2, d1];
  let months = (e.getUTCFullYear() - s.getUTCFullYear()) * 12 + e.getUTCMonth() - s.getUTCMonth();
  if (e.getUTCDate() < s.getUTCDate()) months--;
  return { days, weeks: Math.trunc(days / 7), weekdays, months: Math.abs(months) * step, years: Math.trunc(Math.abs(months) / 12) * step };
}
