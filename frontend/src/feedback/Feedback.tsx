import { useCallback, useEffect, useRef, useState } from "react";

import { getNotes, sendNote, type FeedbackNote } from "../api/feedback";
import { Button } from "../forms/Button";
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

/** The Feedback section: every note, newest first, with `send` for any not sent. */
export default function Feedback() {
  const [notes, setNotes] = useState<FeedbackNote[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [sending, setSending] = useState<ReadonlySet<number>>(new Set());
  const [problem, setProblem] = useState("");
  const underWay = useRef(new Set<number>());
  // The last load asked for is the one shown, so a slow old answer can't undo a newer one.
  const asked = useRef(0);

  const load = useCallback(() => {
    const turn = ++asked.current;
    getNotes().then(
      (answer) => {
        if (turn === asked.current) {
          setNotes(answer.notes);
          setLoadFailed(false);
        }
      },
      () => {
        if (turn === asked.current) {
          setLoadFailed(true);
        }
      },
    );
  }, []);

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
    setProblem("");
    // Taken now: the button goes away once the note is sent.
    const row = button.closest("li");
    try {
      const note = await sendNote(id);
      const hadFocus = document.activeElement === button;
      setNotes((current) => current?.map((old) => (old.id === note.id ? note : old)) ?? null);
      if (note.issue_number != null && hadFocus) {
        // After the row has been drawn with its link.
        setTimeout(() => row?.querySelector("a")?.focus());
      }
    } catch {
      setProblem("MILES couldn't send the note.");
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
      {loadFailed && (
        <p className="feedback-attention" role="alert">
          Couldn't load your notes.
        </p>
      )}
      {problem && (
        <p className="feedback-attention" role="alert">
          {problem}
        </p>
      )}
      {notes?.length === 0 && <p>No notes yet.</p>}
      {notes && notes.length > 0 && (
        <ul className="rows" aria-label="Notes">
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
