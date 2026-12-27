// What the timer's commands do, and the fix they can ask for.

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import {
  getTimer,
  pauseTimer,
  resumeTimer,
  startTimer,
  stopTimer,
  type TimerState,
} from "../api/timer";
import { TIMER_COMMAND, type TimerCommand } from "./commands";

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
  }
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

  useEffect(() => {
    async function run(command: TimerCommand) {
      const state = await reload();
      if (state.state === "flagged") {
        // Not on top of a dialog opened since the chord.
        if (!document.querySelector("dialog[open]")) {
          setFixing(state);
        }
        return;
      }
      const write = writeFor(command, state);
      if (write) {
        written(await write());
      }
    }

    function onCommand(event: Event) {
      if (busy.current) {
        return;
      }
      busy.current = true;
      setFailed(false);
      run((event as CustomEvent<TimerCommand>).detail)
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
    }

    window.addEventListener(TIMER_COMMAND, onCommand);
    return () => window.removeEventListener(TIMER_COMMAND, onCommand);
  }, [reload, written]);

  return {
    fixing,
    /** The last command didn't get through. */
    failed,
    written,
    reload,
    closeFix: useCallback(() => setFixing(null), []),
    fixFailed: useCallback(() => setFailed(true), []),
  };
}
