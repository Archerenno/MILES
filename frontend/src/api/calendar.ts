import { apiFetch, apiWrite } from "./client";

export type CalendarSource = "google" | "icloud";

export type Workspace = "work" | "personal";

export interface CalendarEvent {
  id: number;
  source: CalendarSource;
  workspace: Workspace;
  calendar_name: string;
  title: string;
  location: string;
  description: string;
  all_day: boolean;
  /** `YYYY-MM-DD` when `all_day`, else local time with its offset. */
  start: string;
  /** As `start`. An all-day `end` is exclusive. */
  end: string;
  shows_as: "busy" | "free";
  response: "none" | "accepted" | "tentative" | "needs_action";
}

export interface CalendarEvents {
  today: string;
  start: string;
  end: string;
  events: CalendarEvent[];
}

export type SourceState =
  | "not_configured"
  | "signing_in"
  | "needs_sign_in"
  | "never_pulled"
  | "ok"
  | "partial"
  | "auth_failed"
  | "unreachable"
  | "rejected"
  | "storage_failed";

export interface SourceStatus {
  source: CalendarSource;
  workspace: Workspace;
  state: SourceState;
  sign_in_failed: boolean;
  missing: string[];
  reason: "missing" | "invalid" | "unsafe_private_dir" | null;
  last_attempt_at: string | null;
  last_success_at: string | null;
  covered_start: string | null;
  covered_end: string | null;
}

export interface CalendarStatus {
  today: string;
  pulling: boolean;
  window: { start: string; end: string };
  sources: SourceStatus[];
}

export interface CalendarRefresh extends CalendarStatus {
  /** False when a pull was already running or no source is configured. */
  started: boolean;
}

/** Events on the local days from `start` up to but not including `end`, both `YYYY-MM-DD`. */
export function getEvents(
  start: string,
  end: string,
  signal?: AbortSignal,
): Promise<CalendarEvents> {
  const query = new URLSearchParams({ start, end });
  return apiFetch<CalendarEvents>(`/calendar/events?${query}`, { signal });
}

export function getStatus(signal?: AbortSignal): Promise<CalendarStatus> {
  return apiFetch<CalendarStatus>("/calendar/status", { signal });
}

export function refresh(signal?: AbortSignal): Promise<CalendarRefresh> {
  return apiWrite<CalendarRefresh>("POST", "/calendar/refresh", {}, { signal });
}

export function signInToGoogle(signal?: AbortSignal): Promise<CalendarStatus> {
  return apiWrite<CalendarStatus>("POST", "/calendar/google/sign-in", {}, { signal });
}
