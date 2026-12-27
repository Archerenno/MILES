// The dialog for a run that was left going: how much of its last stretch to keep.

import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { ApiError } from "../api/client";
import { fixTimer, type TimerState } from "../api/timer";

interface FixDialogProps {
  /** When the stretch that was left going began, as shown to the owner. */
  since: string;
  maxMinutes: number;
  onFixed: (state: TimerState) => void;
  /** The run no longer needs fixing: something else got there first. */
  onGone: () => void;
  /** A fix failed after the dialog was closed. */
  onFailedLate: () => void;
  onClose: () => void;
}

/** Keys that may repeat in the field. Any other held key is left over from before. */
const REPEATABLE = /^(Arrow|Backspace$|Delete$)/;

/** Mounted only while open. The browser gives focus back when it closes. */
export function FixDialog({
  since,
  maxMinutes,
  onFixed,
  onGone,
  onFailedLate,
  onClose,
}: FixDialogProps) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const sending = useRef(false);
  const [problem, setProblem] = useState<"minutes" | "save" | null>(null);

  useEffect(() => {
    // StrictMode runs this twice.
    if (!dialog.current?.open) {
      dialog.current?.showModal();
      // So that typing replaces the 0.
      field.current?.select();
    }
  }, []);

  function onKeyDown(event: KeyboardEvent) {
    // A held Enter would confirm a dialog it has only just opened.
    if (event.repeat && !REPEATABLE.test(event.key)) {
      event.preventDefault();
    }
    // The dialog is modal: its plain keys aren't for anything listening on the page.
    if (!event.ctrlKey && !event.altKey && !event.metaKey) {
      event.stopPropagation();
    }
  }

  function confirm(event: FormEvent) {
    event.preventDefault();
    const typed = field.current?.value ?? "";
    const minutes = Number(typed);
    if (!/^\d+$/.test(typed) || minutes > maxMinutes) {
      setProblem("minutes");
      return;
    }
    // A fix is permanent, so a second Enter must not send a second one.
    if (sending.current) {
      return;
    }
    sending.current = true;
    setProblem(null);
    fixTimer(minutes).then(
      (state) => {
        onFixed(state);
        dialog.current?.close();
      },
      (error: unknown) => {
        sending.current = false;
        if (error instanceof ApiError && error.status === 409) {
          onGone();
          dialog.current?.close();
        } else if (dialog.current?.open) {
          setProblem("save");
        } else {
          onFailedLate();
        }
      },
    );
  }

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-since`}
      onClose={onClose}
      onKeyDown={onKeyDown}
    >
      {/* Our own check, so that the message is the same in every browser. */}
      <form className="dialog-body" autoComplete="off" noValidate onSubmit={confirm}>
        <h2 id={`${id}-title`}>Fix the timer</h2>
        <p id={`${id}-since`}>This stretch began {since} and was left going.</p>
        <label className="field">
          Minutes to keep
          <input
            ref={field}
            type="number"
            inputMode="numeric"
            defaultValue="0"
            min={0}
            max={maxMinutes}
          />
        </label>
        {problem === "minutes" && (
          <p className="dialog-error" role="alert">
            Enter a whole number from 0 to {maxMinutes}.
          </p>
        )}
        {problem === "save" && (
          <p className="dialog-error" role="alert">
            The run wasn't fixed. Try again.
          </p>
        )}
        <div className="dialog-actions">
          <button type="submit" className="button button-main">
            Fix <kbd className="button-key">Enter</kbd>
          </button>
          <button type="button" className="button" onClick={() => dialog.current?.close()}>
            Cancel <kbd className="button-key">Esc</kbd>
          </button>
        </div>
      </form>
    </dialog>
  );
}
