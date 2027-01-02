import { apiFetch, apiWrite } from "./client";

/** A finished work block, its times as the server's local day and time. */
export interface Block {
  id: number;
  /** `YYYY-MM-DD`. */
  start_day: string;
  /** `HH:MM`. */
  start_time: string;
  end_day: string;
  end_time: string;
  on_task_seconds: number;
  off_task_seconds: number;
  /** True when the owner added or corrected it. */
  by_hand: boolean;
}

/** A local day and time. */
export interface Moment {
  day: string;
  time: string;
}

/** With no `day` and no `time`, the block ends now. */
export interface NewBlock {
  minutes: number;
  off_task_minutes?: number;
  day?: string;
  time?: string;
}

/** Only what changes. */
export interface BlockChange {
  start?: Moment;
  end?: Moment;
  off_task_minutes?: number;
}

/** The finished blocks that ended last, the latest first. */
export function getBlocks(signal?: AbortSignal): Promise<{ blocks: Block[] }> {
  return apiFetch("/hours/blocks", { signal });
}

export function addBlock(block: NewBlock): Promise<{ id: number }> {
  return apiWrite("POST", "/hours/blocks", block);
}

export function correctBlock(id: number, change: BlockChange): Promise<{ id: number }> {
  return apiWrite("POST", `/hours/blocks/${id}`, change);
}
