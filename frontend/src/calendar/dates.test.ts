import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CalendarEvent } from "../api/calendar";
import {
  addDays,
  dayHeading,
  formatDate,
  isRealDate,
  nextDate,
  parseDate,
  previousDate,
  readLocalTime,
  readQuery,
  splitByDay,
  weekHeading,
  weekOf,
  type CalendarDate,
} from "./dates";

// Any use of Date fails the test, so no result can depend on the machine's zone.
beforeEach(() => {
  vi.stubGlobal(
    "Date",
    new Proxy(function () {}, {
      get() {
        throw new Error("Date must not be used");
      },
      apply() {
        throw new Error("Date must not be used");
      },
      construct() {
        throw new Error("Date must not be used");
      },
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function date(text: string): CalendarDate {
  const parsed = parseDate(text);
  if (parsed === null) {
    throw new Error(`bad test date ${text}`);
  }
  return parsed;
}

describe("parseDate and formatDate", () => {
  it.each(["2031-04-01", "2031-01-31", "2031-12-31", "2032-02-29", "2000-02-29", "0099-03-05"])(
    "round-trips %s",
    (text) => {
      expect(formatDate(date(text))).toBe(text);
    },
  );

  it("reads the numbers", () => {
    expect(parseDate("2031-04-09")).toEqual({ year: 2031, month: 4, day: 9 });
  });

  it.each([
    "",
    "tomorrow",
    "2031-4-1",
    "31-04-01",
    "12031-04-01",
    "2031-04-011",
    " 2031-04-01",
    "2031-04-01T09:00:00+13:00",
    "2031/04/01",
    "2031-00-10",
    "2031-13-01",
    "2031-04-00",
    "2031-04-31",
    "2031-01-32",
    "2031-02-29",
    "2100-02-29",
    "0000-01-01",
  ])("rejects %j", (text) => {
    expect(parseDate(text)).toBeNull();
  });

  it("rejects numbers that aren't whole", () => {
    expect(isRealDate({ year: 2031, month: 4, day: 1.5 })).toBe(false);
    expect(isRealDate({ year: 2031, month: 4, day: 1 })).toBe(true);
  });
});

describe("addDays", () => {
  it.each([
    ["2031-04-30", 1, "2031-05-01"],
    ["2031-05-01", -1, "2031-04-30"],
    ["2031-12-31", 1, "2032-01-01"],
    ["2032-01-01", -1, "2031-12-31"],
    ["2031-02-28", 1, "2031-03-01"],
    ["2032-02-28", 1, "2032-02-29"],
    ["2032-03-01", -1, "2032-02-29"],
    ["2100-02-28", 1, "2100-03-01"],
    ["2000-02-28", 1, "2000-02-29"],
    ["2031-01-01", 365, "2032-01-01"],
    ["2032-01-01", 366, "2033-01-01"],
    ["2031-04-01", 0, "2031-04-01"],
    ["1969-12-31", 1, "1970-01-01"],
  ])("moves %s by %i to %s", (from, days, to) => {
    expect(formatDate(addDays(date(from), days))).toBe(to);
  });

  it("visits every real date once, in order, across 400 years", () => {
    let current = date("1900-01-01");
    let previous = formatDate(current);
    for (let step = 0; step < 146097; step++) {
      current = addDays(current, 1);
      const text = formatDate(current);
      if (!isRealDate(current) || text <= previous) {
        throw new Error(`${previous} was followed by ${text}`);
      }
      previous = text;
    }
    expect(previous).toBe("2300-01-01");
  });
});

describe("weeks and steps", () => {
  it.each([
    ["2031-03-31", "2031-03-31"],
    ["2031-04-03", "2031-03-31"],
    ["2031-04-06", "2031-03-31"],
    ["2031-04-07", "2031-04-07"],
    ["2032-01-01", "2031-12-29"],
    ["1969-12-28", "1969-12-22"],
  ])("puts %s in the week from Monday %s", (text, monday) => {
    const week = weekOf(date(text)).map(formatDate);
    expect(week).toHaveLength(7);
    expect(week[0]).toBe(monday);
    expect(week).toContain(text);
  });

  it("lists a week that crosses a year boundary", () => {
    expect(weekOf(date("2032-01-02")).map(formatDate)).toEqual([
      "2031-12-29",
      "2031-12-30",
      "2031-12-31",
      "2032-01-01",
      "2032-01-02",
      "2032-01-03",
      "2032-01-04",
    ]);
  });

  it("steps a day or a week", () => {
    const from = date("2031-12-31");
    expect(formatDate(previousDate("day", from))).toBe("2031-12-30");
    expect(formatDate(nextDate("day", from))).toBe("2032-01-01");
    expect(formatDate(previousDate("week", from))).toBe("2031-12-24");
    expect(formatDate(nextDate("week", from))).toBe("2032-01-07");
  });
});

describe("headings", () => {
  it.each([
    ["2031-04-01", "Tuesday 1 April 2031"],
    ["2031-12-29", "Monday 29 December 2031"],
    ["2032-02-29", "Sunday 29 February 2032"],
  ])("names the day %s", (text, heading) => {
    expect(dayHeading(date(text))).toBe(heading);
  });

  it.each([
    ["2031-04-01", "31 March to 6 April 2031"],
    ["2031-04-10", "7 to 13 April 2031"],
    ["2032-01-01", "29 December 2031 to 4 January 2032"],
  ])("names the week holding %s", (text, heading) => {
    expect(weekHeading(date(text))).toBe(heading);
  });
});

describe("readLocalTime", () => {
  it.each([
    ["2031-04-01T09:05:00+13:00", "2031-04-01", "09:05"],
    ["2031-04-01T00:00:00-11:00", "2031-04-01", "00:00"],
    ["2031-12-31T23:59:59.500+00:00", "2031-12-31", "23:59"],
  ])("reads %s as written", (text, day, time) => {
    expect(readLocalTime(text)).toEqual({ date: date(day), time });
  });

  it.each([
    "",
    "2031-04-01",
    "2031-02-29T09:00:00+13:00",
    "2031-04-01T24:00:00+13:00",
    "2031-04-01T09:60:00+13:00",
    "2031-04-01T9:00:00+13:00",
    "2031-04-01T09:000",
    "on 2031-04-01T09:00:00+13:00",
  ])("rejects %j", (text) => {
    expect(readLocalTime(text)).toBeNull();
  });
});

describe("readQuery", () => {
  it.each([
    ["", "week", null],
    ["?view=day", "day", null],
    ["?view=week&date=2031-05-09", "week", "2031-05-09"],
    ["?view=day&date=2031-05-09", "day", "2031-05-09"],
    ["?date=2031-05-09", "week", "2031-05-09"],
    ["?view=month&date=2031-05-09", "week", "2031-05-09"],
    ["?view=DAY", "week", null],
    ["?view=day&date=2031-02-29", "day", null],
    ["?view=day&date=soon", "day", null],
    ["?view=day&date=", "day", null],
  ])("reads %j", (query, view, day) => {
    const expected = { view, date: day === null ? null : date(day) };
    expect(readQuery(query)).toEqual(expected);
    expect(readQuery(new URLSearchParams(query))).toEqual(expected);
  });
});

describe("splitByDay", () => {
  const week = () => weekOf(date("2031-04-01"));

  function event(id: number, start: string, end: string): CalendarEvent {
    return {
      id,
      source: "google",
      workspace: "work",
      calendar_name: "Example team",
      title: `Invented ${id}`,
      location: "",
      description: "",
      all_day: !start.includes("T"),
      start,
      end,
      shows_as: "busy",
      response: "none",
    };
  }

  const timed = (id: number, start: string, end: string) =>
    event(id, `${start}:00+13:00`, `${end}:00+13:00`);

  /** The days an event is on, each as its date, start time and "until" time. */
  function placed(one: CalendarEvent) {
    return splitByDay([one], week()).flatMap(({ date: day, entries }) =>
      entries.map(({ time, until }) => [formatDate(day), time, until]),
    );
  }

  it("gives every day asked for, with or without events", () => {
    const days = splitByDay([], week());
    expect(days.map((day) => formatDate(day.date))).toEqual(week().map(formatDate));
    expect(days.every((day) => day.entries.length === 0)).toBe(true);
  });

  it("puts an all-day event on each day it covers, the end excluded", () => {
    expect(placed(event(1, "2031-04-02", "2031-04-04"))).toEqual([
      ["2031-04-02", null, null],
      ["2031-04-03", null, null],
    ]);
  });

  it("keeps only the shown days of a longer all-day event", () => {
    expect(placed(event(1, "2031-03-01", "2031-04-02"))).toEqual([
      ["2031-03-31", null, null],
      ["2031-04-01", null, null],
    ]);
  });

  it("puts a timed event on its one day with its start time", () => {
    expect(placed(timed(1, "2031-04-01T09:00", "2031-04-01T10:00"))).toEqual([
      ["2031-04-01", "09:00", null],
    ]);
  });

  it("says until when on the day after midnight", () => {
    expect(placed(timed(1, "2031-04-01T23:00", "2031-04-02T02:00"))).toEqual([
      ["2031-04-01", "23:00", null],
      ["2031-04-02", null, "02:00"],
    ]);
  });

  it("says until when on every later day of a long event", () => {
    expect(placed(timed(1, "2031-04-01T10:00", "2031-04-03T14:00"))).toEqual([
      ["2031-04-01", "10:00", null],
      ["2031-04-02", null, "14:00"],
      ["2031-04-03", null, "14:00"],
    ]);
  });

  it("shows an event that started before the shown days", () => {
    expect(placed(timed(1, "2031-03-30T22:00", "2031-03-31T01:00"))).toEqual([
      ["2031-03-31", null, "01:00"],
    ]);
  });

  it("leaves off the day that begins when the event ends", () => {
    expect(placed(timed(1, "2031-04-01T22:00", "2031-04-02T00:00"))).toEqual([
      ["2031-04-01", "22:00", null],
    ]);
    expect(placed(timed(1, "2031-04-01T22:00", "2031-04-03T00:00"))).toEqual([
      ["2031-04-01", "22:00", null],
      ["2031-04-02", null, "00:00"],
    ]);
  });

  it("keeps an event with no length at midnight on the day it starts", () => {
    expect(placed(timed(1, "2031-04-02T00:00", "2031-04-02T00:00"))).toEqual([
      ["2031-04-02", "00:00", null],
    ]);
  });

  it("keeps the API's order within each day", () => {
    const events = [
      timed(3, "2031-03-31T23:00", "2031-04-01T01:00"),
      event(2, "2031-04-01", "2031-04-02"),
      timed(9, "2031-04-01T15:00", "2031-04-01T16:00"),
      timed(1, "2031-04-01T08:00", "2031-04-01T09:00"),
    ];
    const tuesday = splitByDay(events, [date("2031-04-01")])[0]!;
    expect(tuesday.entries.map((entry) => entry.event)).toEqual(events);
  });

  it.each([
    ["soon", "2031-04-03"],
    ["2031-04-01", "later"],
  ])("leaves out an all-day event from %s to %s", (start, end) => {
    expect(placed({ ...event(1, "2031-04-01", "2031-04-02"), start, end })).toEqual([]);
  });

  it("leaves out an event whose times can't be read", () => {
    const good = timed(2, "2031-04-01T09:00", "2031-04-01T10:00");
    const badStart = { ...good, id: 3, start: "soon" };
    const badEnd = { ...good, id: 4, end: "later" };
    const days = splitByDay([badStart, badEnd, good], week());
    expect(days.flatMap((day) => day.entries.map((entry) => entry.event.id))).toEqual([2]);
  });
});
