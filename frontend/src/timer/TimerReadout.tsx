// The focus timer's line in the command dock, on every screen, and the fix dialog. The line holds
// nothing that can take focus.

import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router";

import { actions } from "../actions/registry";
import { formatShortcut } from "../actions/shortcuts";
import type { TimerState } from "../api/timer";
import ErrorBoundary from "../shell/ErrorBoundary";
import { FixDialog } from "./FixDialog";
import { useTimer } from "./useTimer";
import { useTimerCommands } from "./useTimerCommands";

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

/** The chord that starts the timer, and fixes a flagged run. */
function startChord(): string {
  const shortcut = actions.find(({ id }) => id === "timer-start")?.shortcut;
  return shortcut ? formatShortcut(shortcut) : "";
}

function stretchSince({ stretch_started_at }: TimerState): string {
  return since.format(new Date(stretch_started_at ?? ""));
}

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
  const { load, seconds, takeTurn } = useTimer();
  const { fixing, failed, written, reload, closeFix, fixFailed } = useTimerCommands(takeTurn);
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

  useEffect(() => {
    if (failed) {
      setAnnouncement("Timer action failed");
    }
  }, [failed]);

  const note = failed && <span className="timer-failed">timer action failed</span>;

  return (
    <>
      {load.kind === "failed" && unavailable}
      {state && (
        <p className="timer-readout" data-state={state.state} data-mark={marked || undefined}>
          {state.state === "idle" && (
            <>
              <span>timer idle</span>
              <span>
                <kbd className="timer-key">{startChord()}</kbd> start
              </span>
            </>
          )}
          {open && (
            <>
              <span className="timer-value">{minutesAndSeconds(seconds)}</span>
              <span>{words(state)}</span>
              {marked && <span className="timer-mark">15 min reached</span>}
            </>
          )}
          {state.state === "flagged" && (
            <>
              <span>{`flagged · left going since ${stretchSince(state)}`}</span>
              {/* No room for both: the line must not be cut off at 800 px. */}
              {!failed && (
                <span>
                  <kbd className="timer-key">{startChord()}</kbd> fix
                </span>
              )}
            </>
          )}
          {note}
        </p>
      )}
      {/* Stays mounted, so that a screen reader hears it. The ticking value is not in it. */}
      <p className="visually-hidden" aria-live="polite">
        {announcement}
      </p>
      {fixing && (
        <FixDialog
          since={stretchSince(fixing)}
          maxMinutes={fixing.fix_max_minutes}
          onFixed={written}
          onGone={() => void reload().catch(() => {})}
          onFailedLate={fixFailed}
          onClose={closeFix}
        />
      )}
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
