import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { flushSync } from "react-dom";
import { Link, useLocation } from "react-router";

import { saveNote, sendNote, type FeedbackNote } from "../api/feedback";
import { Button } from "../forms/Button";
import { TextArea } from "../forms/fields";
import type { Section } from "../sections/registry";
import { sectionFor } from "../sections/sectionFor";
import { useHeldKeyGuard } from "../ui/useHeldKeyGuard";
import { announceFeedbackChange, OPEN_FEEDBACK } from "./events";
import { reasonFor } from "./reasons";

/** A note being written. Its token belongs to this text alone. */
interface Draft {
  text: string;
  token: string;
}

const EMPTY: Draft = { text: "", token: "" };
/** The backend's limit, `MAX_TEXT` in `miles.feedback.notes`. */
const MAX_TEXT = 10_000;

/** Opens the feedback dialog on request, from any screen. Mounted once, in the shell. */
export function FeedbackDialog({ sections }: { sections: readonly Section[] }) {
  const { pathname } = useLocation();
  // The section that was open when the dialog was, or null while it's closed.
  const [open, setOpen] = useState<{ section: string | null } | null>(null);
  // Unsaved text to bring back: it couldn't be saved, or the owner went to look at past notes.
  const kept = useRef<Draft>(EMPTY);
  const section = sectionFor(sections, pathname)?.id ?? null;

  const show = useCallback(() => {
    if (!document.querySelector("dialog[open]")) {
      // At once: what is typed straight after the key belongs in the box. The request is a custom
      // event, so React would otherwise draw the dialog later, behind keys already waiting.
      flushSync(() => setOpen({ section }));
    }
  }, [section]);

  useEffect(() => {
    window.addEventListener(OPEN_FEEDBACK, show);
    return () => window.removeEventListener(OPEN_FEEDBACK, show);
  }, [show]);

  return (
    open && (
      <NoteDialog
        section={open.section}
        initial={kept.current}
        onKeep={(draft) => {
          kept.current = draft;
        }}
        onReplace={(old, next) => {
          // Only the kept text this dialog holds: other kept text isn't its to change.
          if (old !== EMPTY && kept.current === old) {
            kept.current = next;
          }
        }}
        onSaved={(token) => {
          if (kept.current.token === token) {
            kept.current = EMPTY;
          }
        }}
        // The browser gives focus back to where the owner was.
        onClose={() => setOpen(null)}
      />
    )
  );
}

interface NoteDialogProps {
  section: string | null;
  initial: Draft;
  onKeep: (draft: Draft) => void;
  onReplace: (old: Draft, next: Draft) => void;
  onSaved: (token: string) => void;
  onClose: () => void;
}

/** Mounted only while open, so each opening starts fresh. */
function NoteDialog({ section, initial, onKeep, onReplace, onSaved, onClose }: NoteDialogProps) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const result = useRef<HTMLDivElement>(null);
  const busy = useRef(false);
  const guardHeldKeys = useHeldKeyGuard();
  const draft = useRef(initial);
  const [text, setText] = useState(initial.text);
  const [working, setWorking] = useState(false);
  const [problem, setProblem] = useState("");
  // The note as stored, once it is.
  const [saved, setSaved] = useState<FeedbackNote | null>(null);

  useEffect(() => {
    // StrictMode runs this twice.
    if (!dialog.current?.open) {
      dialog.current?.showModal();
      // Ready to type, after any text kept from last time.
      const box = dialog.current?.querySelector("textarea");
      box?.focus();
      box?.setSelectionRange(box.value.length, box.value.length);
    }
  }, []);

  // The text box is gone, so focus goes to the main button left.
  useEffect(() => {
    if (saved && !working) {
      result.current?.querySelector("button")?.focus();
    }
  }, [saved, working]);

  async function send() {
    // A second press while the first is under way must do nothing.
    if (busy.current || saved?.issue_number != null) {
      return;
    }
    if (!saved && text.trim() === "") {
      setProblem("Write something first.");
      return;
    }
    busy.current = true;
    setWorking(true);
    setProblem("");

    let note = saved;
    if (!note) {
      if (draft.current.text !== text || !draft.current.token) {
        const next = { text, token: crypto.randomUUID() };
        // So that saving the new text also clears what was kept of the old.
        onReplace(draft.current, next);
        draft.current = next;
      }
      const sending = draft.current;
      try {
        note = await saveNote({ text, section, client_token: sending.token });
      } catch {
        // Nothing is logged to the console: the error stays here.
        onKeep(sending);
        setProblem("The note wasn't saved. It's kept here: try again.");
        busy.current = false;
        setWorking(false);
        return;
      }
      onSaved(sending.token);
      setSaved(note);
      announceFeedbackChange();
      // Closed while saving: the owner cancelled, so this press publishes nothing. The dialog is
      // asked directly, because its `close` event and the unmount come later.
      if (!dialog.current?.open) {
        return;
      }
    }

    try {
      setSaved(await sendNote(note.id));
    } catch {
      setProblem("MILES couldn't send it.");
    }
    announceFeedbackChange();
    busy.current = false;
    setWorking(false);
  }

  function closed() {
    // A box left empty discards the text it was opened with.
    if (!saved && text.trim() === "") {
      onReplace(draft.current, EMPTY);
    }
    onClose();
  }

  function leaveForPastNotes() {
    if (!saved && text.trim() !== "") {
      // The same text keeps its token, in case a save of it got no answer.
      const token = draft.current.text === text ? draft.current.token : "";
      onKeep({ text, token });
    }
    dialog.current?.close();
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      // A held key must not close the dialog before the issue's link is seen.
      if (event.repeat) {
        return;
      }
      if (saved?.issue_number != null) {
        dialog.current?.close();
      } else {
        void send();
      }
    }
    // The dialog is modal: its plain keys aren't for anything listening on the page.
    if (!event.ctrlKey && !event.altKey && !event.metaKey) {
      event.stopPropagation();
    }
  }

  const sent = saved?.issue_number != null;
  const failure = saved?.failure_code ? reasonFor(saved.failure_code) : "";

  return (
    <dialog
      ref={dialog}
      className="dialog feedback-dialog"
      aria-labelledby={`${id}-title`}
      onClose={closed}
      {...guardHeldKeys}
      onKeyDown={onKeyDown}
    >
      <div className="dialog-body">
        <h2 id={`${id}-title`}>Send feedback</h2>
        {!sent && <p>This becomes a public issue on GitHub. Anyone can read it.</p>}
        {!saved && (
          <TextArea
            label="Note (the first line is the title)"
            value={text}
            onChange={setText}
            rows={6}
            maxLength={MAX_TEXT}
            readOnly={working}
          />
        )}
        {/* Stays mounted, so that a screen reader hears each message. */}
        <div role="status">
          {working && "Sending…"}
          {!working && saved && !sent && `Saved, not sent. ${failure || problem}`}
          {sent && (
            <>
              Sent as{" "}
              <a className="feedback-link" href={saved.issue_url!} target="_blank" rel="noreferrer">
                issue #{saved.issue_number}
              </a>
            </>
          )}
        </div>
        {!saved && problem && (
          <p className="dialog-error" role="alert">
            {problem}
          </p>
        )}
        <div className="dialog-actions" ref={result}>
          {!sent && (
            <Button variant="main" aria-disabled={working} onClick={() => void send()}>
              {saved && !working ? "Send again" : "Send"} <kbd className="button-key">Ctrl Enter</kbd>
            </Button>
          )}
          <Button onClick={() => dialog.current?.close()}>
            {saved ? "Close" : "Cancel"} <kbd className="button-key">Esc</kbd>
          </Button>
          {/* Not while a send is under way: following it would close the dialog. */}
          {!working && (
            <Link className="feedback-link feedback-past" to="/feedback" onClick={leaveForPastNotes}>
              Past notes
            </Link>
          )}
        </div>
      </div>
    </dialog>
  );
}
