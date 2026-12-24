// What the Calendar section says about its sources. The API sends codes only; the words are here.

import type { CalendarStatus, SourceStatus } from "../api/calendar";
import { addDays, formatDate, longDate, parseDate, readLocalTime } from "./dates";

export const SETUP_GUIDE = "docs/setup/calendar-credentials.md";

export const sourceLabel = ({ workspace, source }: SourceStatus) => `${workspace} · ${source}`;

function notSetUp({ missing, reason }: SourceStatus): string {
  const names = missing.join(" and ");
  if (reason === "invalid") {
    return `not set up: ${names} isn't a valid Desktop client file`;
  }
  if (reason === "unsafe_private_dir") {
    return `not set up: the private folder isn't a safe place for ${names}`;
  }
  return `not set up: ${names} missing`;
}

/** The words for the state, or null for `ok`, where the update time says it all. */
function stateWords(source: SourceStatus, pulling: boolean): string | null {
  switch (source.state) {
    case "not_configured":
      return notSetUp(source);
    case "signing_in":
      return "waiting for the Google sign-in";
    case "needs_sign_in":
      return "needs a Google sign-in";
    case "never_pulled":
      return pulling ? "fetching for the first time" : "not fetched yet";
    case "ok":
      return null;
    case "partial":
      return "some calendars couldn't be read";
    case "auth_failed":
      return "the sign-in was refused";
    case "unreachable":
      return "couldn't reach it";
    case "rejected":
      return "the request was refused or the answer couldn't be read";
    case "storage_failed":
      return "couldn't save what was fetched";
  }
}

/** "updated 08:12", with the date when that wasn't today. Null if it never succeeded. */
function updated({ last_success_at }: SourceStatus, today: string): string | null {
  const at = last_success_at === null ? null : readLocalTime(last_success_at);
  if (at === null) {
    return null;
  }
  if (formatDate(at.date) === today) {
    return `updated ${at.time}`;
  }
  // The year only when it isn't this one.
  const date = longDate(at.date);
  const thisYear = ` ${today.slice(0, 4)}`;
  return `updated ${date.endsWith(thisYear) ? date.slice(0, -thisYear.length) : date} ${at.time}`;
}

/** What follows the source's name on its line. */
export function sourceWords(source: SourceStatus, { today, pulling }: CalendarStatus): string {
  return [
    stateWords(source, pulling),
    source.sign_in_failed ? "the last sign-in didn't finish" : null,
    updated(source, today),
  ]
    .filter((part) => part !== null)
    .join(" · ");
}

/** Whether the line is in the attention colour. */
export function needsAttention({ state }: SourceStatus, pulling: boolean): boolean {
  return !(state === "ok" || state === "signing_in" || (state === "never_pulled" && pulling));
}

export function nothingConnected({ sources }: CalendarStatus): boolean {
  return sources.every((source) => source.state === "not_configured");
}

/** Whether some day from `start` up to `end` is in no source's covered dates. */
export function partlyUncovered(status: CalendarStatus, start: string, end: string): boolean {
  for (let day = parseDate(start); day !== null && formatDate(day) < end; day = addDays(day, 1)) {
    const text = formatDate(day);
    const covered = status.sources.some(
      ({ covered_start, covered_end }) =>
        covered_start !== null &&
        covered_end !== null &&
        covered_start <= text &&
        text < covered_end,
    );
    if (!covered) {
      return true;
    }
  }
  return false;
}

export function windowWords({ window }: CalendarStatus): string {
  const first = parseDate(window.start);
  const end = parseDate(window.end);
  const range =
    first && end ? ` MILES pulls ${longDate(first)} to ${longDate(addDays(end, -1))}.` : "";
  return `Some of these dates haven't been fetched.${range}`;
}

/** What is announced when a pull ends. */
export function pullResult(status: CalendarStatus): string {
  const connected = status.sources.filter((source) => source.state !== "not_configured");
  if (connected.length === 0) {
    return "No calendar is connected.";
  }
  const results = connected.map(
    (source) => `${sourceLabel(source)}: ${sourceWords(source, status)}.`,
  );
  return ["Finished fetching.", ...results].join(" ");
}
