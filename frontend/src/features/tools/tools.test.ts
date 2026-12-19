import { describe, expect, it } from "vitest";
import { base64Decode, base64Encode, calculate, cleanText, convertCase, convertUnit, dateDiff, formatJson, textStats } from "./lib";

describe("calculator (no eval)", () => {
  it("respects precedence, parentheses, powers and unary minus", () => {
    expect(calculate("2 + 3 * 4")).toBe(14);
    expect(calculate("(2 + 3) * 4")).toBe(20);
    expect(calculate("2 ^ 3 ^ 2")).toBe(512);
    expect(calculate("-3 + 5")).toBe(2);
    expect(calculate("sqrt(16) + abs(-2)")).toBe(6);
    expect(calculate("10 % 4")).toBe(2);
    expect(calculate("0.1 + 0.2")).toBe(0.3);
  });
  it("rejects anything that isn't arithmetic", () => {
    expect(() => calculate("alert(1)")).toThrow();
    expect(() => calculate("1 / 0")).toThrow(/finite/);
    expect(() => calculate("(1 + 2")).toThrow(/parentheses/);
    expect(() => calculate("2 +")).toThrow();
  });
});

describe("text utilities", () => {
  it("counts words, characters and sentences", () => {
    const s = textStats("Hello world. How are you?\n\nFine!");
    expect(s.words).toBe(6);
    expect(s.sentences).toBe(3);
    expect(s.paragraphs).toBe(2);
    expect(s.characters).toBe(32);
  });
  it("converts case", () => {
    expect(convertCase("hello big world", "title")).toBe("Hello Big World");
    expect(convertCase("Hello big world", "camel")).toBe("helloBigWorld");
    expect(convertCase("helloBigWorld", "snake")).toBe("hello_big_world");
    expect(convertCase("Hello Big World", "kebab")).toBe("hello-big-world");
    expect(convertCase("HELLO. WORLD", "sentence")).toBe("Hello. World");
  });
  it("cleans text", () => {
    expect(cleanText("  a   b  \n\n c\u200B ", { trimLines: true, collapseSpaces: true, removeEmptyLines: true, stripNonPrintable: true })).toBe("a b\nc");
  });
  it("round-trips UTF-8 through Base64", () => {
    const s = "नमस्ते ✓ café";
    expect(base64Decode(base64Encode(s))).toBe(s);
    expect(() => base64Decode("%%%")).toThrow();
  });
  it("formats and validates JSON", () => {
    expect(formatJson('{"a":1}')).toEqual({ ok: true, value: '{\n  "a": 1\n}' });
    expect(formatJson("{a:1}").ok).toBe(false);
  });
});

describe("units and dates", () => {
  it("converts units", () => {
    expect(convertUnit("length", 1, "km", "m")).toBe(1000);
    expect(convertUnit("temperature", 100, "°C", "°F")).toBe(212);
    expect(convertUnit("temperature", 0, "°C", "K")).toBe(273.15);
    expect(convertUnit("data", 1, "GB", "MB")).toBe(1024);
  });
  it("computes date differences and working days", () => {
    const r = dateDiff("2027-01-04", "2027-01-11"); // Monday to next Monday
    expect(r.days).toBe(7);
    expect(r.weekdays).toBe(5);
    expect(dateDiff("2027-01-31", "2027-03-01").months).toBe(1);
  });
});
