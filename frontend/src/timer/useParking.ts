// Loading what is back and the flow block for the parking card, and counting down from the answer.

import { useCallback, useEffect, useRef, useState } from "react";

import { getParking, type ParkingStatus } from "../api/parking";
import { PARKING_CHANGED } from "./parkingEvents";
import { secondsSince } from "./useTimer";

const TICK_MS = 250;

interface Answer {
  status: ParkingStatus;
  performanceAt: number;
  dateAt: number;
}

export function useParking() {
  const [answer, setAnswer] = useState<Answer | null>(null);
  const turns = useRef({ taken: 0, applied: 0 });

  /** Call before asking; then call what it returns. A slow old answer can't undo a newer one. */
  const takeTurn = useCallback(() => {
    const turn = ++turns.current.taken;
    return (status: ParkingStatus) => {
      if (turn > turns.current.applied) {
        turns.current.applied = turn;
        setAnswer({ status, performanceAt: performance.now(), dateAt: Date.now() });
      }
    };
  }, []);

  /** A failed load keeps the last answer. */
  const reload = useCallback(() => {
    const apply = takeTurn();
    getParking().then(apply, () => {});
  }, [takeTurn]);

  // With every answer the timer gets: on opening, when the window is seen again, each minute while
  // it is visible, and after a command. So the card keeps no clock of its own for that.
  useEffect(() => {
    window.addEventListener(PARKING_CHANGED, reload);
    return () => window.removeEventListener(PARKING_CHANGED, reload);
  }, [reload]);

  const ticking = Boolean(answer && (answer.status.counting || answer.status.flow?.counting));
  const [tick, setTick] = useState<{ answer: Answer | null; seconds: number }>({
    answer: null,
    seconds: 0,
  });
  useEffect(() => {
    if (answer === null || !ticking) {
      return;
    }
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

  const status = answer?.status ?? null;
  const elapsed = tick.answer === answer ? tick.seconds : 0;
  const left = (seconds: number, counting: boolean) =>
    Math.max(0, Math.ceil(seconds - (counting ? elapsed : 0)));
  const first = status?.waiting[0];
  const taskLeft = first && status ? left(first.remaining_seconds, status.counting) : null;
  const flowLeft = status?.flow ? left(status.flow.remaining_seconds, status.flow.counting) : null;

  // A countdown that reaches zero asks the server, which marks the return.
  const due = Boolean(
    (status?.counting && taskLeft === 0) || (status?.flow?.counting && flowLeft === 0),
  );
  useEffect(() => {
    if (due) {
      reload();
    }
  }, [due, reload]);

  return { status, taskLeft, flowLeft, takeTurn, reload };
}
