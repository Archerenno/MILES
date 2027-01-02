// What the calendar shows for each day. The day arithmetic is in `ui/dates.ts`. The server is the
// authority on local time, so nothing here uses JavaScript's Date or the machine's zone.

import type { CalendarEvent } from "../api/calendar";
import {
  addDays,
  isRealDate,
  MONTHS,
  parseDate,
  WEEKDAYS,
  weekday,
  type CalendarDate,
} from "../ui/dates";

export { addDays, isRealDate, parseDate, type CalendarDate };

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

export function formatDate({ year, month, day }: CalendarDate): string {
  const pad = (value: number, width: number) => String(value).padStart(width, "0");
  return `${pad(year, 4)}-${pad(month, 2)}-${pad(day, 2)}`;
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

/** An all-day event's bar across `days`: the columns it covers, and its line in the strip. */
export interface Bar {
  event: CalendarEvent;
  /** The first and last column, counted from 0. */
  first: number;
  last: number;
  lane: number;
}

/** A bar for each all-day event on `days`, in the highest lane where it overlaps no other. */
export function allDayBars(
  events: readonly CalendarEvent[],
  days: readonly CalendarDate[],
): Bar[] {
  const dates = days.map(formatDate);
  const spans = events.flatMap((event) => {
    if (!event.all_day) {
      return [];
    }
    const covered = dates.flatMap((day, column) => (entryOn(event, day) ? [column] : []));
    return covered.length > 0 ? [{ event, first: covered[0]!, last: covered.at(-1)! }] : [];
  });
  // Earliest first, then longest. The sort keeps the API's order otherwise.
  spans.sort((a, b) => a.first - b.first || b.last - a.last);
  /** The last column taken in each lane. */
  const taken: number[] = [];
  return spans.map((span) => {
    const free = taken.findIndex((last) => last < span.first);
    const lane = free === -1 ? taken.length : free;
    taken[lane] = span.last;
    return { ...span, lane };
  });
}
