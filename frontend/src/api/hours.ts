import { apiFetch } from "./client";

/** `GET /api/hours`: the server's local today and its week. Times are whole seconds. */
export interface Hours {
  day: string;
  week_start: string;
  today_seconds: number;
  week_seconds: number;
  working_days: number;
  /** Null on a Monday, when the week has no finished day yet. */
  average_seconds: number | null;
  off_task_today_seconds: number;
  /** True when a run is left out of the totals until it is fixed. */
  flagged: boolean;
}

export function getHours(signal?: AbortSignal): Promise<Hours> {
  return apiFetch("/hours", { signal });
}
