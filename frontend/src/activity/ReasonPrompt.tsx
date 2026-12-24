import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
} from "react";

import { ChoiceList } from "./ChoiceList";
import { digitHandler } from "./keys";
import { shouldIgnoreKey } from "../actions/shortcuts";
import { useHeldKeyGuard } from "../ui/useHeldKeyGuard";
import {
  AskReasonContext,
  postReason,
  REASON_OPTIONS,
  type AskReason,
  type Reason,
  type ReasonAnswer,
} from "./reason";

export const REASON_PROMPT_MS = 30_000;
/** The route's limit. */
const NOTE_MAX_LENGTH = 500;

const ANNOUNCEMENT = `Why? Press ${REASON_OPTIONS.map(
  ({ label }, index) => `${index + 1} for ${label}`,
).join(", ")}, N for a note, or Escape to dismiss.`;

interface Prompt {
  entryId: number;
  /** Differs for every call, so that each prompt starts fresh. */
  key: number;
}

/**
 * Gives `useAskReason` to everything inside, and shows the prompt after it.
 * Mounted once, in the shell.
 */
export function ReasonPromptProvider({ children }: { children: ReactNode }) {
  const [prompt, setPrompt] = useState<Prompt | null>(null);
  const asked = useRef(0);

  const askReason = useCallback<AskReason>((entryId) => {
    if (entryId === null || entryId === undefined) {
      return;
    }
    asked.current += 1;
    setPrompt({ entryId, key: asked.current });
  }, []);
  const close = useCallback(() => setPrompt(null), []);

  return (
    <AskReasonContext value={askReason}>
      {children}
      {/* Stays mounted, so that a screen reader hears each new prompt. */}
      <p className="visually-hidden" role="status">
        {prompt && <span key={prompt.key}>{ANNOUNCEMENT}</span>}
      </p>
      {prompt && <ReasonStrip key={prompt.key} entryId={prompt.entryId} onClose={close} />}
    </AskReasonContext>
  );
}

interface ReasonStripProps {
  entryId: number;
  onClose: () => void;
}

/** The strip itself. It never takes focus by appearing. */
function ReasonStrip({ entryId, onClose }: ReasonStripProps) {
  const [chosen, setChosen] = useState<Reason | null>(null);
  const [noteOpen, setNoteOpen] = useState(false);
  const [note, setNote] = useState("");
  const [focusInside, setFocusInside] = useState(false);
  const noteField = useRef<HTMLInputElement>(null);
  const timeLeft = useRef(REASON_PROMPT_MS);
  const sent = useRef(false);
  // Or the repeats of the N that opened the note field would be typed into it.
  const guardNote = useHeldKeyGuard();

  // The time runs only while focus is elsewhere.
  useEffect(() => {
    if (focusInside) {
      return;
    }
    const started = Date.now();
    const timer = setTimeout(onClose, timeLeft.current);
    return () => {
      clearTimeout(timer);
      timeLeft.current -= Date.now() - started;
    };
  }, [focusInside, onClose]);

  useEffect(() => {
    if (noteOpen) {
      noteField.current?.focus();
    }
  }, [noteOpen]);

  const send = useCallback(
    (reason: Reason | null) => {
      const text = note.trim();
      if (sent.current || (reason === null && text === "")) {
        return;
      }
      sent.current = true;
      const answer: ReasonAnswer = {};
      if (reason !== null) {
        answer.reason = reason;
      }
      if (text !== "") {
        answer.note = text;
      }
      postReason(entryId, answer);
      onClose();
    },
    [entryId, note, onClose],
  );

  const openNote = useCallback(() => {
    setNoteOpen(true);
    noteField.current?.focus();
  }, []);

  // The one page-level key listener, only while the prompt shows. These keys are the prompt's own, not registry actions (docs/architecture.md).
  useEffect(() => {
    const pickByDigit = digitHandler(REASON_OPTIONS, send);
    function onKeyDown(event: KeyboardEvent) {
      const { target } = event;
      // A key that something else took, a held key, or one for a dialog isn't the prompt's.
      if (
        event.defaultPrevented ||
        event.repeat ||
        (target instanceof Element && target.closest("dialog"))
      ) {
        return;
      }
      pickByDigit(event);
      if (event.defaultPrevented || shouldIgnoreKey(event)) {
        return;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      } else if (event.key.toLowerCase() === "n") {
        // Or the letter would be typed into the field it opens.
        event.preventDefault();
        openNote();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [send, openNote, onClose]);

  // Esc from the prompt's own fields too, which the page listener leaves alone.
  function onKeyDownInside(event: ReactKeyboardEvent) {
    if (event.key === "Escape" && !event.ctrlKey && !event.altKey && !event.metaKey) {
      event.preventDefault();
      onClose();
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    send(chosen);
  }

  return (
    <div className="reason-dock">
      <form
        className="reason-prompt"
        aria-label="Reason prompt"
        onSubmit={onSubmit}
        onKeyDown={onKeyDownInside}
        onFocus={() => setFocusInside(true)}
        onBlur={(event) => {
          // When only the window loses focus, the field is still the active element.
          const form = event.currentTarget;
          if (!form.contains(event.relatedTarget) && !form.contains(document.activeElement)) {
            setFocusInside(false);
          }
        }}
      >
        <ChoiceList label="Why?" options={REASON_OPTIONS} value={chosen} onChange={setChosen} />
        {noteOpen && (
          <label className="reason-note">
            <span>Note</span>
            <input
              ref={noteField}
              type="text"
              value={note}
              maxLength={NOTE_MAX_LENGTH}
              autoComplete="off"
              onChange={(event) => setNote(event.target.value)}
              onKeyDownCapture={guardNote}
            />
          </label>
        )}
        <div className="reason-actions">
          {(noteOpen || chosen !== null) && (
            <button type="submit" className="button button-main">
              Send <kbd className="button-key">Enter</kbd>
            </button>
          )}
          {!noteOpen && (
            <button type="button" className="button" onClick={openNote}>
              Add a note <kbd className="button-key">N</kbd>
            </button>
          )}
          <button type="button" className="button" onClick={onClose}>
            Dismiss <kbd className="button-key">Esc</kbd>
          </button>
        </div>
      </form>
    </div>
  );
}
