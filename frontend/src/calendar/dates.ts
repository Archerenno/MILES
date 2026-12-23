// Calendar day logic on year, month and day numbers only. The server is the authority on local
// time, so nothing here uses JavaScript's Date or the machine's zone.

import type { CalendarEvent } from "../api/calendar";

export interface CalendarDate {
  year: number;
  /** 1 to 12. */
  month: number;
  day: number;
}

export type CalendarView = "day" | "week";

export interface DayEntry {
  event: CalendarEvent;
  /** A timed event's `HH:MM` start, on the day it starts. */
  time: string | null;
  /** A timed event's `HH:MM` end, on each day after the one it starts. */
  until: string | null;
}

export interface DayEvents {
  date: CalendarDate;
  entries: DayEntry[];
}

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

function daysInMonth(year: number, month: number): number {
  if (month === 2) {
    return year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0) ? 29 : 28;
  }
  return [4, 6, 9, 11].includes(month) ? 30 : 31;
}

export function isRealDate({ year, month, day }: CalendarDate): boolean {
  return (
    Number.isInteger(year) &&
    Number.isInteger(month) &&
    Number.isInteger(day) &&
    year >= 1 &&
    year <= 9999 &&
    month >= 1 &&
    month <= 12 &&
    day >= 1 &&
    day <= daysInMonth(year, month)
  );
}

/** A real date written exactly as `YYYY-MM-DD`, else null. */
export function parseDate(text: string): CalendarDate | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (match === null) {
    return null;
  }
  const date = { year: Number(match[1]), month: Number(match[2]), day: Number(match[3]) };
  return isRealDate(date) ? date : null;
}

export function formatDate({ year, month, day }: CalendarDate): string {
  const pad = (value: number, width: number) => String(value).padStart(width, "0");
  return `${pad(year, 4)}-${pad(month, 2)}-${pad(day, 2)}`;
}

// The two conversions below count days from 1970-01-01. The year is taken to start in March,
// which puts the leap day at its end.

function toDayNumber({ year, month, day }: CalendarDate): number {
  const marchYear = month <= 2 ? year - 1 : year;
  const era = Math.floor(marchYear / 400);
  const yearOfEra = marchYear - era * 400;
  const dayOfYear = Math.floor((153 * ((month + 9) % 12) + 2) / 5) + day - 1;
  const dayOfEra =
    yearOfEra * 365 + Math.floor(yearOfEra / 4) - Math.floor(yearOfEra / 100) + dayOfYear;
  return era * 146097 + dayOfEra - 719468;
}

function fromDayNumber(dayNumber: number): CalendarDate {
  const shifted = dayNumber + 719468;
  const era = Math.floor(shifted / 146097);
  const dayOfEra = shifted - era * 146097;
  const yearOfEra = Math.floor(
    (dayOfEra -
      Math.floor(dayOfEra / 1460) +
      Math.floor(dayOfEra / 36524) -
      Math.floor(dayOfEra / 146096)) /
      365,
  );
  const dayOfYear =
    dayOfEra - (365 * yearOfEra + Math.floor(yearOfEra / 4) - Math.floor(yearOfEra / 100));
  const marchMonth = Math.floor((5 * dayOfYear + 2) / 153);
  const month = marchMonth < 10 ? marchMonth + 3 : marchMonth - 9;
  return {
    year: yearOfEra + era * 400 + (month <= 2 ? 1 : 0),
    month,
    day: dayOfYear - Math.floor((153 * marchMonth + 2) / 5) + 1,
  };
}

export function addDays(date: CalendarDate, days: number): CalendarDate {
  return fromDayNumber(toDayNumber(date) + days);
}

/** 0 for Monday to 6 for Sunday. Day 0 (1970-01-01) was a Thursday. */
function weekday(date: CalendarDate): number {
  return (((toDayNumber(date) + 3) % 7) + 7) % 7;
}

/** The seven days, Monday to Sunday, of the week holding `date`. */
export function weekOf(date: CalendarDate): CalendarDate[] {
  const monday = addDays(date, -weekday(date));
  return WEEKDAYS.map((_, offset) => addDays(monday, offset));
}

const STEP: Record<CalendarView, number> = { day: 1, week: 7 };

export function previousDate(view: CalendarView, date: CalendarDate): CalendarDate {
  return addDays(date, -STEP[view]);
}

export function nextDate(view: CalendarView, date: CalendarDate): CalendarDate {
  return addDays(date, STEP[view]);
}

/** "Tuesday 1 April 2031" */
export function dayHeading(date: CalendarDate): string {
  return `${WEEKDAYS[weekday(date)]} ${date.day} ${MONTHS[date.month - 1]} ${date.year}`;
}

/** "1 April 2031" */
export function longDate({ year, month, day }: CalendarDate): string {
  return `${day} ${MONTHS[month - 1]} ${year}`;
}

/** "31 March to 6 April 2031", for the week holding `date`. */
export function weekHeading(date: CalendarDate): string {
  const days = weekOf(date);
  const first = days[0]!;
  const last = days[6]!;
  let start = String(first.day);
  if (first.year !== last.year) {
    start += ` ${MONTHS[first.month - 1]} ${first.year}`;
  } else if (first.month !== last.month) {
    start += ` ${MONTHS[first.month - 1]}`;
  }
  return `${start} to ${last.day} ${MONTHS[last.month - 1]} ${last.year}`;
}

/**
 * The date and `HH:MM` as written in an ISO 8601 local time, else null. The offset is ignored:
 * the text already holds the owner's wall-clock time.
 */
export function readLocalTime(text: string): { date: CalendarDate; time: string } | null {
  const match = /^(\d{4}-\d{2}-\d{2})T((?:[01]\d|2[0-3]):[0-5]\d)(?!\d)/.exec(text);
  if (match === null) {
    return null;
  }
  const date = parseDate(match[1]!);
  return date === null ? null : { date, time: match[2]! };
}

/**
 * `view` and `date` from a query string. A missing or bad view is the week; a missing or bad date
 * is null, for the caller to take the server's today.
 */
export function readQuery(query: string | URLSearchParams): {
  view: CalendarView;
  date: CalendarDate | null;
} {
  const params = new URLSearchParams(query);
  return {
    view: params.get("view") === "day" ? "day" : "week",
    date: parseDate(params.get("date") ?? ""),
  };
}

/** The entry `event` has on the day written `day`, or null when it isn't on that day. */
function entryOn(event: CalendarEvent, day: string): DayEntry | null {
  if (event.all_day) {
    // The end is exclusive.
    if (parseDate(event.start) === null || parseDate(event.end) === null) {
      return null;
    }
    return event.start <= day && day < event.end ? { event, time: null, until: null } : null;
  }
  const start = readLocalTime(event.start);
  const end = readLocalTime(event.end);
  if (start === null || end === null) {
    return null;
  }
  const first = formatDate(start.date);
  if (day === first) {
    return { event, time: start.time, until: null };
  }
  // Ending at midnight doesn't touch the day that begins then.
  const last = formatDate(end.time === "00:00" ? addDays(end.date, -1) : end.date);
  return first < day && day <= last ? { event, time: null, until: end.time } : null;
}

/** Each of `days` with its events, in the order the API sent them. */
export function splitByDay(
  events: readonly CalendarEvent[],
  days: readonly CalendarDate[],
): DayEvents[] {
  return days.map((date) => {
    const day = formatDate(date);
    return {
      date,
      entries: events.map((event) => entryOn(event, day)).filter((entry) => entry !== null),
    };
  });
}
