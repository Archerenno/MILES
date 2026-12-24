// The focus timer's line in the command dock, on every screen. It only displays.

import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router";

import type { TimerState } from "../api/timer";
import ErrorBoundary from "../shell/ErrorBoundary";
import { useTimer } from "./useTimer";

/** 15 minutes on task: `INTERVAL_SECONDS` in `miles.timer.rules`. */
const MARK_SECONDS = 900;

const since = new Intl.DateTimeFormat("en-GB", {
  weekday: "short",
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function words({ state, pause_kind }: TimerState): string {
  if (state === "paused") {
    return pause_kind === "off_task" ? "paused · off task" : "paused · need";
  }
  return state;
}

function minutesAndSeconds(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

const unavailable = <p className="timer-readout">timer unavailable</p>;

function Readout() {
  const { load, seconds } = useTimer();
  const state = load.kind === "loaded" ? load.answer.state : null;
  const open = state?.state === "running" || state?.state === "paused";
  const marked = open && seconds >= MARK_SECONDS;

  // Announced: each change of state, and the mark once. The first answer is no change.
  const [announcement, setAnnouncement] = useState("");
  const heard = useRef<{ words: string; run: number | null; marked: boolean } | null>(null);
  useEffect(() => {
    if (state === null) {
      return;
    }
    const last = heard.current;
    const now = { words: words(state), run: state.run_id, marked };
    heard.current = now;
    if (last === null) {
      return;
    }
    const news = [];
    if (now.words !== last.words) {
      news.push(`Timer ${now.words}`);
    }
    if (marked && !(last.marked && last.run === now.run)) {
      news.push("15 minutes reached");
    }
    if (news.length > 0) {
      setAnnouncement(news.join(". "));
    }
  }, [state, marked]);

  return (
    <>
      {load.kind === "failed" && unavailable}
      {state && (
        <p className="timer-readout" data-state={state.state} data-mark={marked || undefined}>
          {state.state === "idle" && "timer idle"}
          {open && (
            <>
              <span className="timer-value">{minutesAndSeconds(seconds)}</span>
              <span>{words(state)}</span>
              {marked && <span className="timer-mark">15 min reached</span>}
            </>
          )}
          {state.state === "flagged" &&
            `flagged · left going since ${since.format(new Date(state.stretch_started_at ?? ""))}`}
        </p>
      )}
      {/* Stays mounted, so that a screen reader hears it. The ticking value is not in it. */}
      <p className="visually-hidden" aria-live="polite">
        {announcement}
      </p>
    </>
  );
}

export default function TimerReadout() {
  const { pathname } = useLocation();
  // A failed readout tries again on the next screen.
  return (
    <ErrorBoundary fallback={unavailable} resetKey={pathname}>
      <Readout />
    </ErrorBoundary>
  );
}
