import { useCallback, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

import { getNotes, sendNote, type FeedbackNote } from "../api/feedback";
import { Button } from "../forms/Button";
import StatusMessage, { useStatusMessage } from "../ui/StatusMessage";
import { useHeldKeyGuard } from "../ui/useHeldKeyGuard";
import { FEEDBACK_CHANGED } from "./events";
import { reasonFor } from "./reasons";

const WHEN = new Intl.DateTimeFormat("en-NZ", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** The past notes page: every note, newest first, with `send` for any not sent. */
export default function Feedback() {
  const [notes, setNotes] = useState<FeedbackNote[] | null>(null);
  const [sending, setSending] = useState<ReadonlySet<number>>(new Set());
  const { message, show, clear } = useStatusMessage();
  const underWay = useRef(new Set<number>());
  // Enter can still be held when focus arrives in the list: on a "send" button as the dialog
  // closes, or on the issue link after a send. So the guard is on the list, which holds both.
  const guardList = useHeldKeyGuard();
  // The last load asked for is the one shown, so a slow old answer can't undo a newer one.
  const asked = useRef(0);

  const load = useCallback(() => {
    const turn = ++asked.current;
    getNotes().then(
      (answer) => {
        if (turn === asked.current) {
          setNotes(answer.notes);
        }
      },
      () => {
        if (turn === asked.current) {
          show("Couldn't load your notes.", "error");
        }
      },
    );
  }, [show]);

  useEffect(() => {
    load();
    window.addEventListener(FEEDBACK_CHANGED, load);
    return () => window.removeEventListener(FEEDBACK_CHANGED, load);
  }, [load]);

  async function send(id: number, button: HTMLButtonElement) {
    if (underWay.current.has(id)) {
      return;
    }
    underWay.current.add(id);
    setSending(new Set(underWay.current));
    clear();
    // Taken now: the button goes away once the note is sent.
    const row = button.closest("li");
    try {
      const note = await sendNote(id);
      const hadFocus = document.activeElement === button;
      // Drawn now, not when React next gets to it, so that the link is there to focus.
      flushSync(() => {
        setNotes((current) => current?.map((old) => (old.id === note.id ? note : old)) ?? null);
      });
      if (note.issue_number != null && hadFocus) {
        row?.querySelector("a")?.focus();
      }
    } catch {
      show("MILES couldn't send the note.", "error");
    }
    underWay.current.delete(id);
    setSending(new Set(underWay.current));
  }

  return (
    <div className="card feedback">
      <h1>Feedback</h1>
      <p>
        Press <kbd className="key">Alt F</kbd> anywhere to write a note. Sending one makes a public
        GitHub issue.
      </p>
      <StatusMessage message={message} />
      {notes?.length === 0 && <p>No notes yet.</p>}
      {notes && notes.length > 0 && (
        <ul className="rows" aria-label="Notes" {...guardList}>
          {notes.map((note) => (
            <li key={note.id} className="row feedback-note">
              <p className="feedback-text">{note.text}</p>
              <p className="feedback-meta">
                <span>{WHEN.format(new Date(note.created_at))}</span>
                {note.issue_number != null ? (
                  <>
                    <span>sent</span>
                    <a
                      className="feedback-link"
                      href={note.issue_url!}
                      target="_blank"
                      rel="noreferrer"
                    >
                      issue #{note.issue_number}
                    </a>
                  </>
                ) : (
                  <span className="feedback-attention">
                    {sending.has(note.id)
                      ? "sending…"
                      : `not sent${note.failure_code ? `. ${reasonFor(note.failure_code)}` : ""}`}
                  </span>
                )}
              </p>
              {note.issue_number == null && (
                <Button
                  size="small"
                  aria-disabled={sending.has(note.id)}
                  onClick={(event) => void send(note.id, event.currentTarget)}
                >
                  Send
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
