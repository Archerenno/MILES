// The warning before a run is flagged: when it shows, and what it still knows. The server says when
// it is due; this only asks again once an answer's own countdown has run out.

import { useCallback, useEffect, useRef, useState } from "react";

import type { TimerState } from "../api/timer";
import { CLOSE_TIMER_WARNING } from "./commands";
import { secondsSince, type Answer, type Load } from "./useTimer";

const TICK_MS = 250;

export interface Warning {
  /** The stretch warned about. */
  key: string;
  /** The last state read, which may have moved on from that stretch. */
  state: TimerState;
  /**
   * `left` counts down to the flag. `due` means the countdown ran out and the server hasn't
   * confirmed it. `changed` means the run has a new stretch.
   */
  phase: "left" | "due" | "flagged" | "ended" | "changed";
  /** Whole seconds until the flag, in the `left` phase. */
  secondsLeft: number;
  /** The last load failed, so what is shown may be out of date. */
  stale: boolean;
}

const stretchKey = ({ run_id, stretch_started_at }: TimerState) => `${run_id}:${stretch_started_at}`;

/** Rounded up, so that "0:00" never shows while there is still time. */
const secondsLeft = (answer: Answer) =>
  Math.ceil((answer.state.flag_in_seconds ?? 0) - secondsSince(answer));

export function useFlagWarning(load: Load, visible: boolean, refresh: () => void) {
  const answer = load.kind === "loaded" ? load.answer : null;
  /** The stretch warned about and the last answer read since. */
  const [warned, setWarned] = useState<{ key: string; answer: Answer } | null>(null);
  /** The stretch whose warning the owner closed: once for each stretch. */
  const closed = useRef<string | null>(null);

  useEffect(() => {
    if (answer === null) {
      return;
    }
    const { state } = answer;
    const key = stretchKey(state);
    const due = state.warn_in_seconds !== null && state.warn_in_seconds <= 0;
    if (due && key !== closed.current) {
      setWarned({ key, answer });
    } else {
      setWarned((last) => last && { key: last.key, answer });
    }
  }, [answer]);

  // Runs for a paused run too. It asks the server again once, when a point the answer had still
  // ahead has passed.
  const [, setTick] = useState(0);
  useEffect(() => {
    const { warn_in_seconds: warnIn, flag_in_seconds: flagIn } = answer?.state ?? {};
    if (answer === null || !visible || warnIn == null || flagIn == null) {
      return;
    }
    let asked = false;
    const update = () => {
      const passed = secondsSince(answer);
      // At exactly the limit the run isn't flagged yet.
      if (!asked && ((warnIn > 0 && passed >= warnIn) || passed > flagIn)) {
        asked = true;
        refresh();
      }
      setTick(Math.ceil(flagIn - passed));
    };
    update();
    const timer = setInterval(update, TICK_MS);
    return () => clearInterval(timer);
  }, [answer, visible, refresh]);

  const key = warned?.key;
  const close = useCallback(() => {
    if (key !== undefined) {
      closed.current = key;
      setWarned(null);
    }
  }, [key]);

  useEffect(() => {
    window.addEventListener(CLOSE_TIMER_WARNING, close);
    return () => window.removeEventListener(CLOSE_TIMER_WARNING, close);
  }, [close]);

  let shown: Warning | null = null;
  if (warned) {
    const { state } = warned.answer;
    let phase: Warning["phase"];
    let left = 0;
    if (state.state === "flagged") {
      phase = "flagged";
    } else if (state.state === "idle") {
      phase = "ended";
    } else if (stretchKey(state) !== warned.key) {
      phase = "changed";
    } else {
      left = Math.max(secondsLeft(warned.answer), 0);
      phase = left > 0 ? "left" : "due";
    }
    shown = {
      key: warned.key,
      state,
      phase,
      secondsLeft: left,
      stale: load.kind === "failed",
    };
  }
  return { shown, close };
}
