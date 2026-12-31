import { apiWrite } from "./client";

/** A cause of a lapse: `LAPSE_CAUSES` in `miles.activity.entries`. */
export type LapseCause =
  | "tired"
  | "low_mood"
  | "avoiding_task"
  | "someone_asked"
  | "distracted"
  | "forgot_rule";

/** A field left out means none. With no `day` and no `time`, the lapse is for now. */
export interface NewLapse {
  cause: LapseCause;
  note?: string;
  /** `YYYY-MM-DD`, the owner's local day. */
  day?: string;
  /** `HH:MM`, local. */
  time?: string;
  /** Minutes lost, 1 to 240. */
  minutes?: number;
}

/** Stores one lapse. It can't be removed afterwards, so call this once for each Save. */
export function logLapse(lapse: NewLapse): Promise<{ id: number }> {
  return apiWrite("POST", "/activity/lapses", lapse);
}
