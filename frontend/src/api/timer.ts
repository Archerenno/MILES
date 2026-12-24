import { apiFetch } from "./client";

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
}

export async function getTimer(signal?: AbortSignal): Promise<TimerState> {
  const answer = await apiFetch<TimerState>("/timer", { signal });
  // Anything else would be shown as if it were a state.
  if (!STATES.includes(answer.state)) {
    throw new Error("The server sent no usable timer state");
  }
  return answer;
}
