import { createContext, useContext } from "react";

import { apiWrite } from "../api/client";
import type { Choice } from "./keys";

/** The backend's `REASONS`, in the order of their keys. */
export const REASON_OPTIONS = [
  { value: "no_time", label: "No time" },
  { value: "not_feeling_it", label: "Not feeling it" },
  { value: "wrong_timing", label: "Wrong timing" },
  { value: "rule_wrong", label: "The rule is wrong" },
] as const satisfies readonly Choice[];

export type Reason = (typeof REASON_OPTIONS)[number]["value"];

/** At least one of the two. Each entry can be answered once. */
export interface ReasonAnswer {
  reason?: Reason;
  note?: string;
}

/**
 * Sends the answer and drops any failure, with no console output: the entry then
 * keeps no reason. That includes a 409, which means it already has its answer.
 */
export function postReason(entryId: number, answer: ReasonAnswer): void {
  void apiWrite("POST", `/activity/${entryId}/reason`, answer).catch(() => {});
}

/**
 * Shows the reason prompt for a stored entry, replacing any prompt already
 * shown. With no id, because recording failed, it does nothing.
 */
export type AskReason = (entryId: number | null | undefined) => void;

export const AskReasonContext = createContext<AskReason | null>(null);

/**
 * `askReason`, for a section to call after a skip or an override, with the entry
 * id its own route answered with. Works below the shell's `ReasonPromptProvider`.
 */
export function useAskReason(): AskReason {
  const askReason = useContext(AskReasonContext);
  if (!askReason) {
    throw new Error("useAskReason needs a ReasonPromptProvider above it");
  }
  return askReason;
}
