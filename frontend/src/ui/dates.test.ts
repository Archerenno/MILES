import { afterEach, describe, expect, it } from "vitest";

import { daysBetween, shortDate } from "./dates";
import source from "./dates.ts?raw";

const differences: [from: string, to: string, days: number][] = [
  ["2026-12-18", "2026-12-18", 0],
  ["2026-12-18", "2026-12-19", 1],
  ["2026-12-19", "2026-12-18", -1],
  ["2026-04-30", "2026-05-01", 1],
  ["2026-12-31", "2027-01-01", 1],
  ["2026-01-01", "2027-01-01", 365],
  ["2028-02-28", "2028-03-01", 2],
  ["2100-02-28", "2100-03-01", 1],
  ["2000-02-28", "2000-03-01", 2],
  ["1970-01-01", "2000-01-01", 10957],
  // The US and EU clock changes of 2026.
  ["2026-03-07", "2026-03-09", 2],
  ["2026-10-31", "2026-11-02", 2],
  ["2026-03-28", "2026-03-30", 2],
  ["2026-10-24", "2026-10-26", 2],
];

const displays: [date: string, today: string, text: string][] = [
  ["2026-12-18", "2026-12-18", "Fri 18 Dec"],
  ["2026-02-03", "2026-12-18", "Tue 3 Feb"],
  ["2027-12-18", "2026-12-18", "Sat 18 Dec 2027"],
  ["2026-01-01", "2026-12-31", "Thu 1 Jan"],
  ["2026-12-31", "2026-01-01", "Thu 31 Dec"],
  ["2027-01-01", "2026-12-31", "Fri 1 Jan 2027"],
  ["2026-12-31", "2027-01-01", "Thu 31 Dec 2026"],
  ["1969-07-20", "2026-12-18", "Sun 20 Jul 1969"],
  ["2000-02-29", "2026-12-18", "Tue 29 Feb 2000"],
  ["2040-01-01", "2026-12-18", "Sun 1 Jan 2040"],
];

function expectAllCases() {
  for (const [from, to, days] of differences) {
    expect(daysBetween(from, to), `${from} to ${to}`).toBe(days);
  }
  for (const [date, today, text] of displays) {
    expect(shortDate(date, today)).toBe(text);
  }
}

describe("dates", () => {
  it.each(differences)("counts the days from %s to %s", (from, to, days) => {
    expect(daysBetween(from, to)).toBe(days);
  });

  it.each(displays)("shows %s, when today is %s, as %s", (date, today, text) => {
    expect(shortDate(date, today)).toBe(text);
  });

  it("names every month", () => {
    const names = Array.from({ length: 12 }, (_, index) => {
      const month = String(index + 1).padStart(2, "0");
      return shortDate(`2026-${month}-01`, "2026-01-01").split(" ")[2];
    });
    expect(names.join(" ")).toBe("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec");
  });

  it.each([
    "",
    "2026-02-30",
    "2100-02-29",
    "2026-04-31",
    "2026-13-01",
    "2026-00-10",
    "2026-01-00",
    "0000-01-01",
    "2026-2-3",
    "2026-12-18T00:00:00",
    "2026-12-18\n",
    "tomorrow",
  ])("rejects %j, naming it", (bad) => {
    const good = "2026-12-18";
    for (const call of [
      () => shortDate(bad, good),
      () => shortDate(good, bad),
      () => daysBetween(bad, good),
      () => daysBetween(good, bad),
    ]) {
      expect(call).toThrow(RangeError);
      expect(call).toThrow(JSON.stringify(bad));
    }
  });

  describe("under different time zones", () => {
    const originalZone = process.env.TZ;

    afterEach(() => {
      if (originalZone === undefined) {
        delete process.env.TZ;
      } else {
        process.env.TZ = originalZone;
      }
    });

    it("gives the same results", () => {
      const offsets = new Set<number>();
      for (const zone of ["UTC", "Pacific/Kiritimati", "Pacific/Pago_Pago", "America/New_York"]) {
        process.env.TZ = zone;
        offsets.add(new Date(2026, 11, 18).getTimezoneOffset());
        expectAllCases();
      }
      // Fails where setting TZ has no effect, which would make the runs above meaningless.
      expect(offsets.size).toBe(4);
    });
  });

  it("uses no time-zone-aware API", () => {
    expect(source).toContain("export function shortDate");
    expect(source).toContain("function fromDayNumber");
    expect(source).not.toMatch(/\bDate\b/);
    expect(source).not.toMatch(/\bIntl\b/);
  });
});
