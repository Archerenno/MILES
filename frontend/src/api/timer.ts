import { apiFetch, apiWrite } from "./client";

const STATES = ["idle", "running", "paused", "flagged"] as const;

/** The timer as at `as_of`, the server's time: `TimerResponse` in `miles.api.timer`. */
export interface TimerState {
  state: (typeof STATES)[number];
  as_of: string;
  run_id: number | null;
  started_at: string | null;
  pause_kind: "needs" | "off_task" | null;
  stretch_started_at: string | null;
  on_task_seconds: number | null;
  /** On-task time since the last break. */
  interval_seconds: number | null;
  /** From `as_of` until the warning is due, 0 or less once it is. Only running or paused. */
  warn_in_seconds: number | null;
  /** From `as_of` until the run is flagged, which is below 0. Only running or paused. */
  flag_in_seconds: number | null;
  /** The most of a flagged stretch that a fix can keep, always sent. */
  fix_max_minutes: number;
}

function usable(answer: TimerState): TimerState {
  // Anything else would be shown as if it were a state.
  if (!STATES.includes(answer.state)) {
    throw new Error("The server sent no usable timer state");
  }
  return answer;
}

export async function getTimer(signal?: AbortSignal): Promise<TimerState> {
  return usable(await apiFetch<TimerState>("/timer", { signal }));
}

/** The writes. Each answers with the new state; a refused one is a 409. */
async function change(path: string, body: unknown = {}): Promise<TimerState> {
  return usable(await apiWrite<TimerState>("POST", `/timer/${path}`, body));
}

export const startTimer = () => change("start");
export const pauseTimer = (kind: "needs" | "off_task") => change("pause", { kind });
export const resumeTimer = () => change("resume");
export const stopTimer = () => change("stop");
export const fixTimer = (minutes: number) => change("fix", { minutes });
