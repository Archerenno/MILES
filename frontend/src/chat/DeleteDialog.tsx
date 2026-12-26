import { useEffect, useId, useRef, useState } from "react";

import { deleteConversation } from "../api/chat";
import { ApiError } from "../api/client";

interface DeleteDialogProps {
  conversationId: number;
  /** The conversation is gone. */
  onDeleted: () => void;
  onClose: () => void;
}

/** Asks before a conversation is deleted. Mounted only while open. */
export function DeleteDialog({ conversationId, onDeleted, onClose }: DeleteDialogProps) {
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
    // The safe choice takes the focus, so a stray Enter deletes nothing.
    cancel.current?.focus();
  }, []);

  function deleted() {
    dialog.current?.close();
    onDeleted();
  }

  function confirm() {
    if (sending.current) {
      return;
    }
    sending.current = true;
    setProblem(null);
    deleteConversation(conversationId).then(deleted, (error: unknown) => {
      // Already gone is what was asked for.
      if (error instanceof ApiError && error.code === "not_found") {
        deleted();
        return;
      }
      sending.current = false;
      setProblem(
        error instanceof ApiError && error.code === "reply_in_progress"
          ? "MILES is still answering. Try again once it has."
          : "Couldn't delete the conversation.",
      );
    });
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
        <h2 id={titleId}>Delete conversation</h2>
        <p>Every message in it is removed for good.</p>
        {problem && (
          <p className="dialog-error" role="alert">
            {problem}
          </p>
        )}
        <div className="dialog-actions">
          <button type="button" className="button" onClick={confirm}>
            Delete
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
