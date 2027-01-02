// What the timer's commands do, and the fix or the checklist they can ask for.

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { getParking, startFlowBlock } from "../api/parking";
import { getPresessionItems, type PresessionItem } from "../api/presession";
import {
  getTimer,
  pauseTimer,
  resumeTimer,
  startTimer,
  stopTimer,
  type TimerState,
} from "../api/timer";
import { TIMER_COMMAND, type TimerCommand } from "./commands";
import { parkingNotice } from "./parkingEvents";

/** Why a flow block can't start, from `flow_refusal` in `miles.api.parking`. */
const FLOW_REFUSALS: Record<string, string> = {
  flow_limit_reached: "No flow blocks are left today.",
  flow_already_running: "A flow block is already under way.",
};

async function startFlow(): Promise<TimerState> {
  try {
    return await startFlowBlock();
  } catch (error) {
    const told = error instanceof ApiError && FLOW_REFUSALS[error.code ?? ""];
    if (told) {
      parkingNotice(told);
    }
    throw error;
  }
}

/** The write that `command` means in `timer`'s state, or null if it doesn't fit. */
function writeFor(command: TimerCommand, { state }: TimerState): (() => Promise<TimerState>) | null {
  switch (command) {
    case "start":
      if (state === "idle") {
        return startTimer;
      }
      return state === "paused" ? resumeTimer : null;
    case "need":
      return state === "running" ? () => pauseTimer("needs") : null;
    case "off_task":
      return state === "running" ? () => pauseTimer("off_task") : null;
    case "stop":
      return state === "running" || state === "paused" ? stopTimer : null;
    case "flow":
      return state === "flagged" ? null : startFlow;
  }
}

/** The longest a start waits for the checklist. */
export const ITEMS_WAIT_MS = 2000;

/** The checklist to show before a start. Empty if it can't be had, so that the start goes ahead. */
function itemsToCheck(): Promise<PresessionItem[]> {
  return new Promise((resolve) => {
    const controller = new AbortController();
    const settle = (items: PresessionItem[]) => {
      clearTimeout(timeout);
      resolve(items);
    };
    const timeout = setTimeout(() => {
      controller.abort();
      settle([]);
    }, ITEMS_WAIT_MS);
    // Nothing is logged to the console: the items are private.
    getPresessionItems(controller.signal).then(
      (answer) => settle(Array.isArray(answer?.items) ? answer.items : []),
      () => settle([]),
    );
  });
}

type TakeTurn = () => (state: TimerState | null) => void;

/**
 * Listens for the timer's commands. Each one reads the state first, so a readout that is behind
 * never decides. `takeTurn` is `useTimer`'s, and applies what comes back.
 */
export function useTimerCommands(takeTurn: TakeTurn) {
  /** The flagged state being fixed, while the dialog is open. */
  const [fixing, setFixing] = useState<TimerState | null>(null);
  const [failed, setFailed] = useState(false);
  /** The checklist to confirm before a start, while its dialog is open. */
  const [checking, setChecking] = useState<PresessionItem[] | null>(null);
  /** What confirming the checklist starts. */
  const confirmed = useRef(startTimer);
  const busy = useRef(false);

  /** Loads and shows the state. */
  const reload = useCallback(async () => {
    const apply = takeTurn();
    const state = await getTimer();
    apply(state);
    return state;
  }, [takeTurn]);

  /** Shows a write's answer. Its turn is taken now, so no load asked before it can undo it. */
  const written = useCallback((state: TimerState) => takeTurn()(state), [takeTurn]);

  /** Runs one command's requests. Another asked for before they end is dropped. */
  const perform = useCallback(
    (task: () => Promise<void>) => {
      if (busy.current) {
        return;
      }
      busy.current = true;
      setFailed(false);
      task()
        .catch(async (error: unknown) => {
          // 409: something else changed the timer in between. The reload shows what it is now.
          if (!(error instanceof ApiError && error.status === 409)) {
            setFailed(true);
          }
          // Nothing is logged to the console: the error stays here.
          await reload().catch(() => {});
        })
        .finally(() => {
          busy.current = false;
        });
    },
    [reload],
  );

  useEffect(() => {
    async function run(command: TimerCommand) {
      // Asked for beside the state, so that a start waits for the slower of the two, not both.
      const asked = command === "start" || command === "flow" ? itemsToCheck() : null;
      // If it can't be had, the server still decides.
      const allowed = command === "flow" ? getParking().catch(() => null) : null;
      if (command === "flow") {
        parkingNotice(null);
      }
      const state = await reload();
      // Not on top of a dialog opened since the chord.
      const covered = () => document.querySelector("dialog[open]") !== null;
      if (state.state === "flagged") {
        if (!covered()) {
          setFixing(state);
        }
        return;
      }
      // Before the checklist, so that nobody ticks through it for a block that is refused.
      const refusal = FLOW_REFUSALS[(await allowed)?.flow_refusal ?? ""];
      if (refusal) {
        parkingNotice(refusal);
        return;
      }
      if (asked && state.state === "idle") {
        const items = await asked;
        if (items.length > 0) {
          if (!covered()) {
            confirmed.current = command === "flow" ? startFlow : startTimer;
            setChecking(items);
          }
          return;
        }
      }
      const write = writeFor(command, state);
      if (write) {
        written(await write());
      }
    }

    function onCommand(event: Event) {
      perform(() => run((event as CustomEvent<TimerCommand>).detail));
    }

    window.addEventListener(TIMER_COMMAND, onCommand);
    return () => window.removeEventListener(TIMER_COMMAND, onCommand);
  }, [perform, reload, written]);

  return {
    fixing,
    /** The last command didn't get through. */
    failed,
    written,
    reload,
    checking,
    startChecked: useCallback(
      () => perform(async () => written(await confirmed.current())),
      [perform, written],
    ),
    closeChecklist: useCallback(() => setChecking(null), []),
    closeFix: useCallback(() => setFixing(null), []),
    fixFailed: useCallback(() => setFailed(true), []),
  };
}
