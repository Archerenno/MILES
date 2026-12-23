// Invented status answers for the Calendar tests.

import type { CalendarStatus, SourceStatus } from "../api/calendar";

export function sourceStatus(fields: Partial<SourceStatus> = {}): SourceStatus {
  return {
    source: "google",
    workspace: "work",
    state: "ok",
    sign_in_failed: false,
    missing: [],
    reason: null,
    last_attempt_at: "2031-04-01T08:12:00+13:00",
    last_success_at: "2031-04-01T08:12:00+13:00",
    covered_start: "2000-01-01",
    covered_end: "2100-01-01",
    ...fields,
  };
}

export const icloudStatus = (fields: Partial<SourceStatus> = {}) =>
  sourceStatus({ source: "icloud", workspace: "personal", ...fields });

export function calendarStatus(fields: Partial<CalendarStatus> = {}): CalendarStatus {
  return {
    today: "2031-04-01",
    pulling: false,
    window: { start: "2031-03-01", end: "2031-10-01" },
    sources: [sourceStatus(), icloudStatus()],
    ...fields,
  };
}
