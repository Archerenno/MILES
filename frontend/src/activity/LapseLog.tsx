import { useCallback, useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { ApiError } from "../api/client";
import { logLapse, type LapseCause, type NewLapse } from "../api/lapses";
import { useKeepValueOnWheel } from "../forms/useKeepValueOnWheel";
import { localToday } from "../localToday";
import { useHeldKeyGuard } from "../ui/useHeldKeyGuard";
import { ChoiceList } from "./ChoiceList";
import { digitHandler, type Choice } from "./keys";
import { LAPSE_LOGGED, OPEN_LAPSE_LOG } from "./openLapseLog";

const CAUSES: readonly Choice<LapseCause>[] = [
  { value: "tired", label: "Tired" },
  { value: "low_mood", label: "Low mood" },
  { value: "avoiding_task", label: "Avoiding a task" },
  { value: "someone_asked", label: "Someone asked" },
  { value: "distracted", label: "Distracted" },
  { value: "forgot_rule", label: "Forgot the rule" },
];

const SAVED = "Lapse logged";
const NOT_SAVED = "The lapse wasn't saved";
const CHECK = "Check the day and time, then try again.";

/** `LAPSE_MAX_MINUTES` in `miles.activity.lapses`. */
const MAX_MINUTES = 240;

/** What the backend said was wrong. Its text is fixed and never holds a sent value. */
function refusal(error: unknown): string {
  const item =
    error instanceof ApiError ? error.errors?.find(({ type }) => type === "invalid_entry") : null;
  return item?.msg ?? CHECK;
}

/** Older days are taken for a mistyped year. */
const FIRST_DAY = "2000-01-01";

/** The "Log a lapse" button, its dialog and the line that says what came of it. */
export function LapseLog() {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const button = useRef<HTMLButtonElement>(null);
  const openedFrom = useRef<Element | null>(null);
  // A held Enter would otherwise open the dialog again straight after a save.
  const guardButton = useHeldKeyGuard();

  const show = useCallback(() => {
    openedFrom.current = document.activeElement;
    setMessage("");
    setOpen(true);
  }, []);

  useEffect(() => {
    window.addEventListener(OPEN_LAPSE_LOG, show);
    return () => window.removeEventListener(OPEN_LAPSE_LOG, show);
  }, [show]);

  return (
    <div className="lapse-log">
      <button
        ref={button}
        type="button"
        className="button"
        aria-haspopup="dialog"
        onClick={show}
        {...guardButton}
      >
        Log a lapse
      </button>
      {/* Stays mounted, so that a screen reader hears each message. */}
      <p className="lapse-log-status" role="status">
        {message}
      </p>
      {open && (
        <LapseDialog
          onResult={(saved) => setMessage(saved ? SAVED : NOT_SAVED)}
          onClose={() => {
            setOpen(false);
            // Back to where the owner was, or to the button if that was nowhere.
            const from = openedFrom.current;
            const stillThere =
              from instanceof HTMLElement && from !== document.body && from.isConnected;
            (stillThere ? from : button.current)?.focus();
          }}
        />
      )}
    </div>
  );
}

interface LapseDialogProps {
  /** A save ended: stored, or failed after the dialog was closed. */
  onResult: (saved: boolean) => void;
  onClose: () => void;
}

/** Mounted only while open, so each opening starts empty. */
function LapseDialog({ onResult, onClose }: LapseDialogProps) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const sending = useRef(false);
  const minutesInput = useRef<HTMLInputElement>(null);
  useKeepValueOnWheel(minutesInput);
  const guardHeldKeys = useHeldKeyGuard();
  const [today] = useState(localToday);
  const [cause, setCause] = useState<LapseCause | null>(null);
  const [problem, setProblem] = useState<"cause" | { save: string } | null>(null);

  useEffect(() => {
    // StrictMode runs this twice.
    if (!dialog.current?.open) {
      dialog.current?.showModal();
    }
  }, []);

  const pickByDigit = digitHandler(CAUSES, setCause);

  function onKeyDown(event: KeyboardEvent) {
    pickByDigit(event);
    // The dialog is modal: its plain keys aren't for anything listening on the page.
    if (!event.ctrlKey && !event.altKey && !event.metaKey) {
      event.stopPropagation();
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (cause === null) {
      setProblem("cause");
      return;
    }
    // A lapse can't be removed, so a second Enter must not send a second one.
    if (sending.current) {
      return;
    }
    sending.current = true;
    setProblem(null);

    const fields = new FormData(event.currentTarget);
    const day = String(fields.get("day"));
    const time = String(fields.get("time"));
    const note = String(fields.get("note")).trim();
    const minutes = String(fields.get("minutes"));
    const lapse: NewLapse = { cause };
    // Today with no time means now, which the backend decides.
    if (day && (time || day !== localToday())) {
      lapse.day = day;
    }
    if (time) {
      lapse.time = time;
    }
    if (minutes) {
      lapse.minutes = Number(minutes);
    }
    if (note) {
      lapse.note = note;
    }

    logLapse(lapse).then(
      () => {
        window.dispatchEvent(new Event(LAPSE_LOGGED));
        onResult(true);
        dialog.current?.close();
      },
      (error: unknown) => {
        // Nothing is logged to the console: the error stays here.
        sending.current = false;
        if (dialog.current?.open) {
          setProblem({ save: refusal(error) });
        } else {
          onResult(false);
        }
      },
    );
  }

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby={`${id}-title`}
      onClose={onClose}
      onKeyDown={onKeyDown}
      {...guardHeldKeys}
    >
      <form className="dialog-body" autoComplete="off" onSubmit={save}>
        <h2 id={`${id}-title`}>Log a lapse</h2>
        <ChoiceList label="Cause" options={CAUSES} value={cause} onChange={setCause} />
        <div className="field-row">
          <label className="field">
            Minutes lost (optional)
            <input
              ref={minutesInput}
              type="number"
              name="minutes"
              min={1}
              max={MAX_MINUTES}
              step={1}
            />
          </label>
          <label className="field">
            Day
            <input type="date" name="day" defaultValue={today} min={FIRST_DAY} max={today} />
          </label>
          <label className="field">
            Time (optional)
            <input type="time" name="time" />
          </label>
        </div>
        <label className="field">
          Note (optional)
          <input type="text" name="note" maxLength={500} />
        </label>
        {problem === "cause" && cause === null && (
          <p className="dialog-error" role="alert">
            Choose a cause.
          </p>
        )}
        {typeof problem === "object" && problem !== null && (
          <p className="dialog-error" role="alert">
            {NOT_SAVED}. {problem.save}
          </p>
        )}
        <div className="dialog-actions">
          <button type="submit" className="button button-main">
            Save
          </button>
          <button type="button" className="button" onClick={() => dialog.current?.close()}>
            Cancel
          </button>
        </div>
      </form>
    </dialog>
  );
}
