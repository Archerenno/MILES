// Ranges of days as `YYYY-MM-DD` text. The arithmetic is on year, month and day numbers, so no
// zone or clock change can move a day.

import { addDays, dayHeading, formatDate, parseDate, type CalendarDate } from "../calendar/dates";

/** The most days one request to mark or unmark may hold. */
export const MAX_DAYS = 62;

/** Both ends included. */
export interface DayRange {
  start: string;
  end: string;
}

function toDate(day: string): CalendarDate {
  const date = parseDate(day);
  if (date === null) {
    throw new Error("Not a day");
  }
  return date;
}

const later = (day: string, days: number) => formatDate(addDays(toDate(day), days));

/** Sorted `days` with days in a row joined. */
export function joinDays(days: readonly string[]): DayRange[] {
  const ranges: DayRange[] = [];
  for (const day of days) {
    const last = ranges[ranges.length - 1];
    if (last && later(last.end, 1) === day) {
      last.end = day;
    } else {
      ranges.push({ start: day, end: day });
    }
  }
  return ranges;
}

export function isTooLong({ start, end }: DayRange): boolean {
  return end > later(start, MAX_DAYS - 1);
}

/** `range` cut into pieces one request can hold. */
export function splitRange({ start, end }: DayRange): DayRange[] {
  const pieces: DayRange[] = [];
  for (let first = start; first <= end; first = later(first, MAX_DAYS)) {
    const last = later(first, MAX_DAYS - 1);
    pieces.push({ start: first, end: last < end ? last : end });
  }
  return pieces;
}

/** "Tuesday 1 April 2031", or two of them joined with "to". */
export function rangeName({ start, end }: DayRange): string {
  const first = dayHeading(toDate(start));
  return start === end ? first : `${first} to ${dayHeading(toDate(end))}`;
}
