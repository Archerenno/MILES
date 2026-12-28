// The focus timer's line in the command dock, on every screen, and its dialogs. The line holds
// nothing that can take focus.

import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router";

import { actions } from "../actions/registry";
import { formatShortcut } from "../actions/shortcuts";
import type { TimerState } from "../api/timer";
import ErrorBoundary from "../shell/ErrorBoundary";
import { ChecklistDialog } from "./ChecklistDialog";
import { FixDialog } from "./FixDialog";
import { minutesAndSeconds } from "./format";
import { useFlagWarning } from "./useFlagWarning";
import { useTimer } from "./useTimer";
import { useTimerCommands } from "./useTimerCommands";
import { WarningPopup } from "./WarningPopup";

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

function chord(actionId: string): string {
  const shortcut = actions.find(({ id }) => id === actionId)?.shortcut;
  return shortcut ? formatShortcut(shortcut) : "";
}

/** The chord that starts the timer, and fixes a flagged run. */
const startChord = () => chord("timer-start");

function stretchSince({ stretch_started_at }: TimerState): string {
  return since.format(new Date(stretch_started_at ?? ""));
}

function words({ state, pause_kind }: TimerState): string {
  if (state === "paused") {
    return pause_kind === "off_task" ? "paused · off task" : "paused · need";
  }
  return state;
}

const unavailable = <p className="timer-readout">timer unavailable</p>;

function Readout() {
  const { load, seconds, takeTurn, visible, refresh } = useTimer();
  const warning = useFlagWarning(load, visible, refresh);
  const {
    fixing,
    failed,
    written,
    reload,
    closeFix,
    fixFailed,
    checking,
    startChecked,
    closeChecklist,
  } = useTimerCommands(takeTurn);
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

  const warned = warning.shown?.key;
  useEffect(() => {
    if (warned !== undefined) {
      setAnnouncement(
        `Timer warning: the run will be flagged soon. ${chord("timer-warning-close")} closes the warning`,
      );
    }
  }, [warned]);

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
              {/* The date gives way to the note: the line must not be cut off at 800 px. */}
              <span>{failed ? "flagged" : `flagged · left going since ${stretchSince(state)}`}</span>
              <span>
                <kbd className="timer-key">{startChord()}</kbd> fix
              </span>
            </>
          )}
          {note}
        </p>
      )}
      {/* Stays mounted, so that a screen reader hears it. The ticking value is not in it. */}
      <p className="visually-hidden" aria-live="polite">
        {announcement}
      </p>
      {warning.shown && (
        <WarningPopup
          {...warning.shown}
          // An ended run has no stretch to give the time of.
          since={warning.shown.phase === "left" ? stretchSince(warning.shown.state) : ""}
          closeChord={chord("timer-warning-close")}
          fixChord={startChord()}
          onClose={warning.close}
        />
      )}
      {checking && (
        <ChecklistDialog items={checking} onConfirm={startChecked} onClose={closeChecklist} />
      )}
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
