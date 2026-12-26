import { apiFetch, apiWrite } from "./client";

/** `/api/days-off`: marked days as `YYYY-MM-DD`, in order. */
export interface DaysOffAnswer {
  days: string[];
}

/** Every marked day from `start` onwards. */
export function getDaysOff(start: string, signal?: AbortSignal): Promise<DaysOffAnswer> {
  return apiFetch(`/days-off?start=${start}`, { signal });
}

/** Both ends included, at most 62 days. Answers with the marked days from today onwards. */
export function markDays(start: string, end: string): Promise<DaysOffAnswer> {
  return apiWrite("POST", "/days-off", { start, end });
}

export function unmarkDays(start: string, end: string): Promise<DaysOffAnswer> {
  return apiWrite("POST", "/days-off/remove", { start, end });
}
