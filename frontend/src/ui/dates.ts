// Dates are `YYYY-MM-DD` strings. Only integer arithmetic here, so no time zone can shift a day.

interface CivilDay {
  year: number;
  month: number;
  day: number;
}

// Day number 0 (0000-03-01) is a Wednesday.
const WEEKDAYS = ["Wed", "Thu", "Fri", "Sat", "Sun", "Mon", "Tue"];
const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

function daysInMonth(year: number, month: number): number {
  if (month === 2) {
    const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
    return leap ? 29 : 28;
  }
  return [4, 6, 9, 11].includes(month) ? 30 : 31;
}

function parse(text: string): CivilDay {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  const [year, month, day] = match ? match.slice(1).map(Number) : [0, 0, 0];
  if (year < 1 || month < 1 || month > 12 || day < 1 || day > daysInMonth(year, month)) {
    throw new RangeError(`Not a real YYYY-MM-DD date: ${JSON.stringify(text)}`);
  }
  return { year, month, day };
}

/** Days since 0000-03-01. Years are counted from March, so a leap day is the last day of one. */
function dayNumber({ year, month, day }: CivilDay): number {
  const marchYear = month <= 2 ? year - 1 : year;
  const monthsSinceMarch = (month + 9) % 12;
  const leapDays =
    Math.floor(marchYear / 4) - Math.floor(marchYear / 100) + Math.floor(marchYear / 400);
  return marchYear * 365 + leapDays + Math.floor((153 * monthsSinceMarch + 2) / 5) + day - 1;
}

/**
 * Display text such as `Fri 18 Dec`, with the year added when it isn't the year of `today`.
 * `today` is the server's. Throws a `RangeError` when either isn't a real `YYYY-MM-DD` date.
 */
export function formatDate(date: string, today: string): string {
  const civil = parse(date);
  const weekday = WEEKDAYS[dayNumber(civil) % 7];
  const text = `${weekday} ${civil.day} ${MONTHS[civil.month - 1]}`;
  return civil.year === parse(today).year ? text : `${text} ${civil.year}`;
}

/**
 * Whole days from `from` to `to`, negative when `to` is earlier. Days overdue is
 * `daysBetween(due, today)`. Throws a `RangeError` when either isn't a real `YYYY-MM-DD` date.
 */
export function daysBetween(from: string, to: string): number {
  return dayNumber(parse(to)) - dayNumber(parse(from));
}
