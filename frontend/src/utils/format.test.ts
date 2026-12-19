import { describe, expect, it } from "vitest";
import { greeting, relativeDay, todayInZone, zonedLocalToISO } from "./format";

describe("timezone helpers", () => {
  it("computes today in the user's zone, not the browser's", () => {
    const instant = new Date("2026-12-18T20:30:00Z");
    expect(todayInZone("Asia/Kolkata", instant)).toBe("2026-12-19");
    expect(todayInZone("America/New_York", instant)).toBe("2026-12-18");
  });

  it("converts wall-clock time in a zone to UTC, across DST", () => {
    expect(zonedLocalToISO("2026-12-19T09:00", "Asia/Kolkata")).toBe("2026-12-19T03:30:00.000Z");
    expect(zonedLocalToISO("2026-07-01T09:00", "Europe/Berlin")).toBe("2026-07-01T07:00:00.000Z");
    expect(zonedLocalToISO("2026-01-01T09:00", "Europe/Berlin")).toBe("2026-01-01T08:00:00.000Z");
  });

  it("labels days relative to the given today", () => {
    expect(relativeDay("2026-12-19", "2026-12-19")).toBe("Today");
    expect(relativeDay("2026-12-20", "2026-12-19")).toBe("Tomorrow");
    expect(relativeDay("2026-12-18", "2026-12-19")).toBe("Yesterday");
  });

  it("greets by local hour", () => {
    expect(greeting("UTC", new Date("2026-12-18T09:00:00Z"))).toBe("Good morning");
    expect(greeting("Asia/Kolkata", new Date("2026-12-18T09:00:00Z"))).toBe("Good afternoon");
  });
});
