import { useEffect, useId, useRef, useState } from "react";

import { clearChat } from "../api/chat";
import { ApiError } from "../api/client";

interface ClearDialogProps {
  /** The chat is empty now. */
  onCleared: () => void;
  onClose: () => void;
}

/** Why the chat wasn't cleared. */
export function clearProblem(error: unknown): string {
  return error instanceof ApiError && error.code === "reply_in_progress"
    ? "MILES is still answering. Try again once it has."
    : "Couldn't clear the chat.";
}

/** Asks before the chat is cleared. Mounted only while open. */
export function ClearDialog({ onCleared, onClose }: ClearDialogProps) {
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const sending = useRef(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    // StrictMode runs this twice.
    if (!dialog.current?.open) {
      dialog.current?.showModal();
    }
    // The safe choice takes the focus, so a stray Enter clears nothing.
    cancel.current?.focus();
  }, []);

  function confirm() {
    if (sending.current) {
      return;
    }
    sending.current = true;
    setProblem(null);
    clearChat().then(
      () => {
        dialog.current?.close();
        onCleared();
      },
      (error: unknown) => {
        sending.current = false;
        setProblem(clearProblem(error));
      },
    );
  }

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby={titleId}
      onClose={onClose}
      onKeyDown={(event) => {
        // The dialog is modal: its plain keys aren't for anything listening on the page.
        if (!event.ctrlKey && !event.altKey && !event.metaKey) {
          event.stopPropagation();
        }
      }}
    >
      <div className="dialog-body">
        <h2 id={titleId}>Clear chat</h2>
        <p>The messages leave the screen and stay saved.</p>
        {problem && (
          <p className="dialog-error" role="alert">
            {problem}
          </p>
        )}
        <div className="dialog-actions">
          <button type="button" className="button" onClick={confirm}>
            Clear
          </button>
          <button
            ref={cancel}
            type="button"
            className="button"
            onClick={() => dialog.current?.close()}
          >
            Cancel
          </button>
        </div>
      </div>
    </dialog>
  );
}
