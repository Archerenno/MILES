// The pop-up that warns before a run is flagged. It isn't a `<dialog>`: it takes no focus, so
// nothing being typed is lost, and it leaves the registry shortcuts running. Only its close button
// and that button's chord close it.

import { useId } from "react";

import { minutesAndSeconds } from "./format";
import type { Warning } from "./useFlagWarning";

interface WarningPopupProps extends Warning {
  /** When the stretch began. Shown only while it is still the run's stretch. */
  since: string;
  closeChord: string;
  fixChord: string;
  onClose: () => void;
}

export function WarningPopup({
  phase,
  secondsLeft,
  stale,
  since,
  closeChord,
  fixChord,
  onClose,
}: WarningPopupProps) {
  const id = useId();
  return (
    <div className="timer-warning" role="dialog" aria-labelledby={id}>
      <div className="dialog-body">
        <h2 id={id}>Timer warning</h2>
        {phase === "left" && (
          <>
            <p>
              Nothing has started, paused, resumed or stopped the timer since {since}. The run will
              be flagged in
            </p>
            <p className="timer-warning-time">{minutesAndSeconds(secondsLeft)}</p>
          </>
        )}
        {phase === "due" && <p>The time is up. Checking the timer…</p>}
        {phase === "flagged" && (
          <p>
            The run has been flagged. Press <kbd className="timer-key">{fixChord}</kbd> to fix it.
          </p>
        )}
        {phase === "ended" && <p>The run has ended, so there is nothing left to flag.</p>}
        {phase === "changed" && (
          <p>
            The timer has been started, paused or resumed since, so this warning no longer applies.
          </p>
        )}
        {stale && <p className="dialog-error">The timer can't be read, so this may be out of date.</p>}
        <div className="dialog-actions">
          <button type="button" className="button" onClick={onClose}>
            Close <kbd className="button-key">{closeChord}</kbd>
          </button>
        </div>
      </div>
    </div>
  );
}
