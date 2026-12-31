import { apiFetch, apiWrite } from "./client";
import type { TimerState } from "./timer";

export type Change = "split" | "next_action" | "asked_for_help" | "rescheduled" | "dropped";

/** A task that is back today: `WaitingResponse` in `miles.api.parking`. */
export interface Waiting {
  park_id: number;
  name: string;
  reason: string;
  remaining_seconds: number;
}

/** `ParkingResponse` in `miles.api.parking`. */
export interface ParkingStatus {
  debt_seconds: number;
  /** What the next park will cost. */
  price_seconds: number;
  /** Tasks parked before and not dropped, last parked first. */
  tasks: string[];
  waiting: Waiting[];
  /** Whether the first waiting task's time is running. */
  counting: boolean;
  flow: { block_id: number; remaining_seconds: number; counting: boolean } | null;
  flow_refusal: string | null;
}

function usable(answer: ParkingStatus): ParkingStatus {
  if (!Array.isArray(answer.waiting) || !Array.isArray(answer.tasks)) {
    throw new Error("The server sent no usable parking status");
  }
  return answer;
}

export async function getParking(signal?: AbortSignal): Promise<ParkingStatus> {
  return usable(await apiFetch<ParkingStatus>("/parking", { signal }));
}

export interface NewPark {
  name: string;
  reason: string;
  change?: Change;
}

export async function parkTask(park: NewPark): Promise<ParkingStatus> {
  return usable(await apiWrite<ParkingStatus>("POST", "/parking/parks", park));
}

/** Starts a flow block, and the timer if it is idle. Answers with the timer. */
export function startFlowBlock(): Promise<TimerState> {
  return apiWrite<TimerState>("POST", "/parking/flow-blocks", {});
}
