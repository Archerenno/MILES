import { MONTHS, parseDate } from "../ui/dates";

/** `2031-04-07` and the like as "7 Apr 2031, ...". The year always shows: old chat can be old. */
export function olderDates(dates: string[]): string {
  return dates
    .map((text) => {
      const date = parseDate(text);
      return date ? `${date.day} ${MONTHS[date.month - 1]!.slice(0, 3)} ${date.year}` : text;
    })
    .join(", ");
}
