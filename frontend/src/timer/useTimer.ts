// Loading the timer's state for the readout, and counting on from the answer.

import { useCallback, useEffect, useRef, useState } from "react";

import { LAPSE_LOGGED } from "../activity/openLapseLog";
import { getTimer, type TimerState } from "../api/timer";
import { parkingChanged } from "./parkingEvents";

export const RELOAD_MS = 60_000;
/** How often the value is worked out again while it runs. It sends nothing. */
const TICK_MS = 250;

/** A state and when it arrived, on the browser's own two clocks. */
export interface Answer {
  state: TimerState;
  performanceAt: number;
  dateAt: number;
}

export type Load =
  | { kind: "loading" }
  | { kind: "failed" }
  | { kind: "loaded"; answer: Answer };

/**
 * Whole seconds since the answer arrived. `Date.now()` also counts the time the computer slept, and
 * `performance.now()` still counts if the clock is set back, so the larger of the two is right.
 */
export function secondsSince({
  performanceAt,
  dateAt,
}: Pick<Answer, "performanceAt" | "dateAt">): number {
  return Math.max(performance.now() - performanceAt, Date.now() - dateAt) / 1000;
}

const isVisible = () => document.visibilityState !== "hidden";

export function useTimer() {
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [visible, setVisible] = useState(isVisible);
  const [reloads, setReloads] = useState(0);

  // Answers are applied in the order they were asked for, so a slow old one can't undo a newer one.
  const turns = useRef({ taken: 0, applied: 0 });
  /** Call before asking; then call what it returns with the answer, or with null for a failure. */
  const takeTurn = useCallback(() => {
    const turn = ++turns.current.taken;
    return (state: TimerState | null) => {
      if (turn > turns.current.applied) {
        turns.current.applied = turn;
        setLoad(
          state === null
            ? { kind: "failed" }
            : {
                kind: "loaded",
                answer: { state, performanceAt: performance.now(), dateAt: Date.now() },
              },
        );
        parkingChanged();
      }
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const apply = takeTurn();
    getTimer(signal).then(
      (state) => {
        if (!signal.aborted) {
          apply(state);
        }
      },
      () => {
        if (!signal.aborted) {
          apply(null);
        }
      },
    );
    return () => controller.abort();
  }, [reloads, takeTurn]);

  // Coming back to the window or tab loads again.
  useEffect(() => {
    const look = () => {
      setVisible(isVisible());
      if (isVisible()) {
        setReloads((count) => count + 1);
      }
    };
    // A lapse takes time off the run, so it loads again too.
    const lapsed = () => setReloads((count) => count + 1);
    document.addEventListener("visibilitychange", look);
    window.addEventListener("focus", look);
    window.addEventListener(LAPSE_LOGGED, lapsed);
    return () => {
      document.removeEventListener("visibilitychange", look);
      window.removeEventListener("focus", look);
      window.removeEventListener(LAPSE_LOGGED, lapsed);
    };
  }, []);

  useEffect(() => {
    if (!visible) {
      return;
    }
    const timer = setInterval(() => setReloads((count) => count + 1), RELOAD_MS);
    return () => clearInterval(timer);
  }, [visible]);

  /** Loads again, as the interval does. */
  const refresh = useCallback(() => setReloads((count) => count + 1), []);

  const answer = load.kind === "loaded" ? load.answer : null;
  const ticking = visible && answer?.state.state === "running";
  const [tick, setTick] = useState<{ answer: Answer | null; seconds: number }>({
    answer: null,
    seconds: 0,
  });
  useEffect(() => {
    if (answer === null || !ticking) {
      return;
    }
    // Worked out from the arrival each time, never counted, so a late tick loses nothing.
    const update = () => {
      const seconds = Math.floor(secondsSince(answer));
      setTick((last) =>
        last.answer === answer && last.seconds === seconds ? last : { answer, seconds },
      );
    };
    update();
    const timer = setInterval(update, TICK_MS);
    return () => clearInterval(timer);
  }, [answer, ticking]);

  const elapsed = tick.answer === answer ? tick.seconds : 0;
  return {
    load,
    /** On-task seconds since the last break, now. */
    seconds: (answer?.state.interval_seconds ?? 0) + elapsed,
    takeTurn,
    visible,
    refresh,
  };
}
