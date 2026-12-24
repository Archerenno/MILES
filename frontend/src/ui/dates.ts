// Calendar day logic on year, month and day numbers only. Dates from the server are `YYYY-MM-DD`
// strings. Only integer arithmetic here, so no time zone can shift a day.

export interface CalendarDate {
  year: number;
  /** 1 to 12. */
  month: number;
  day: number;
}

export const WEEKDAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export const MONTHS = [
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
export function weekday(date: CalendarDate): number {
  return (((toDayNumber(date) + 3) % 7) + 7) % 7;
}

function read(text: string): CalendarDate {
  const date = parseDate(text);
  if (date === null) {
    throw new RangeError(`Not a real YYYY-MM-DD date: ${JSON.stringify(text)}`);
  }
  return date;
}

/**
 * Display text such as `Fri 18 Dec`, with the year added when it isn't the year of `today`.
 * `today` is the server's. Throws a `RangeError` when either isn't a real `YYYY-MM-DD` date.
 */
export function shortDate(date: string, today: string): string {
  const civil = read(date);
  // Every English short name is the first three letters.
  const day = WEEKDAYS[weekday(civil)]!.slice(0, 3);
  const month = MONTHS[civil.month - 1]!.slice(0, 3);
  const text = `${day} ${civil.day} ${month}`;
  return civil.year === read(today).year ? text : `${text} ${civil.year}`;
}

/**
 * Whole days from `from` to `to`, negative when `to` is earlier. Days overdue is
 * `daysBetween(due, today)`. Throws a `RangeError` when either isn't a real `YYYY-MM-DD` date.
 */
export function daysBetween(from: string, to: string): number {
  return toDayNumber(read(to)) - toDayNumber(read(from));
}
