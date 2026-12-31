import { useEffect, useId, useRef, type KeyboardEvent } from "react";

import { shouldIgnoreKey } from "../actions/shortcuts";
import { formatTime } from "../sections/formatTime";
import { useHeldKeyGuard } from "../ui/useHeldKeyGuard";
import {
  approveDraft,
  askQuestions,
  discardDesign,
  makeDraft,
  reviseDraft,
  updateDesign,
  type Design,
} from "./design";

const BUSY: Record<NonNullable<Design["busy"]>, string> = {
  asking: "MILES is reading your systems…",
  drafting: "MILES is drafting. This can take a few minutes…",
  saving: "Saving…",
};

/** Pixels left above a part that is scrolled to, so that its focus outline shows whole. */
const OUTLINE_ROOM = 8;

interface DesignSystemProps {
  design: Design;
  /** Gives the focus back to the chat box. `key` is the key that did it, if one did. */
  onLeave: (key: string | null) => void;
}

/**
 * A system being designed, as an entry in the conversation: a few questions, then a draft to
 * revise, approve or discard. Mounting it gives it the focus. Every part is plain text: model
 * output is never read as HTML or Markdown.
 */
export default function DesignSystem({ design, onLeave }: DesignSystemProps) {
  const { at, stage, goal, questions, answers, picked, draft, change, busy, error } = design;
  const row = useRef<HTMLLIElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const firstAnswer = useRef<HTMLInputElement>(null);
  const draftText = useRef<HTMLDivElement>(null);
  const mounted = useRef(false);
  /** The key that approved the draft. */
  const approvedBy = useRef<string | null>(null);
  // Buttons use aria-disabled, which keeps the focus and so the keys; the store ignores a press
  // while busy.
  const guardHeldKeys = useHeldKeyGuard();
  const choicesId = useId();
  const changeId = useId();

  // The focus goes to what each stage is for, so that the keys act on it. It is never taken from
  // the chat box: a letter typed there as a draft arrives must not approve or discard it.
  useEffect(() => {
    const active = document.activeElement;
    // A field that is gone, or was moved with the entry, has lost it.
    const lost = !active || active === document.body;
    const first = !mounted.current;
    mounted.current = true;
    if (!first && !lost && (error || !row.current?.contains(active))) {
      return;
    }
    if (stage === "saved") {
      onLeave(approvedBy.current);
      return;
    }
    const target = { goal: row, questions: firstAnswer, draft: draftText }[stage];
    target.current?.focus({ preventScroll: true });
    // Read from its start, however long it is.
    const log = row.current?.closest(".chat-log");
    if (log && body.current) {
      const top = body.current.getBoundingClientRect().top - log.getBoundingClientRect().top;
      log.scrollTop += top - OUTLINE_ROOM;
    }
  }, [stage, draft, at]);

  function discard(key: string | null = null) {
    if (busy !== "saving") {
      discardDesign();
      onLeave(key);
    }
  }

  function answer(index: number, value: string, isPick: boolean) {
    updateDesign({
      answers: answers.map((old, at) => (at === index ? value : old)),
      picked: picked.map((old, at) => (at === index ? isPick : old)),
    });
  }

  /** What Ctrl+Enter does at this stage. */
  function next() {
    if (stage === "goal") {
      askQuestions();
    } else if (stage === "questions") {
      makeDraft();
    } else if (stage === "draft") {
      reviseDraft();
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLLIElement>) {
    if (event.nativeEvent.isComposing || event.defaultPrevented) {
      return;
    }
    const { key, ctrlKey, altKey, metaKey, shiftKey, repeat } = event;
    if (key === "Escape") {
      event.preventDefault();
      onLeave(key);
    } else if (key === "Enter" && ctrlKey && !altKey && !metaKey && !shiftKey) {
      event.preventDefault();
      if (!repeat) {
        next();
      }
    } else if (stage === "draft" && !shiftKey && !shouldIgnoreKey(event.nativeEvent)) {
      const letter = key.toLowerCase();
      if (letter === "a" || letter === "d") {
        event.preventDefault();
        if (repeat) {
          return;
        }
        if (letter === "a") {
          approvedBy.current = key;
          approveDraft();
        } else {
          discard(key);
        }
      }
    }
  }

  return (
    // Focusable, so that the keys still work after a click beside the fields.
    <li
      ref={row}
      className="message design"
      tabIndex={-1}
      onKeyDown={onKeyDown}
      {...guardHeldKeys}
    >
      <p className="message-meta">
        <span>you</span>
        {at && <time dateTime={at}>{formatTime(at)}</time>}
      </p>
      <p className="message-text">/design {goal}</p>

      <div ref={body} className="design-body">
        {stage === "questions" &&
          questions.map(({ question, suggestions }, index) => (
            <fieldset key={index} className="design-question">
              <legend>{question}</legend>
              <div className="design-choices">
                {suggestions.map((suggestion) => (
                  <label key={suggestion} className="design-choice">
                    <input
                      type="radio"
                      name={`${choicesId}-${index}`}
                      checked={picked[index] && answers[index] === suggestion}
                      onChange={() => answer(index, suggestion, true)}
                    />
                    {suggestion}
                  </label>
                ))}
              </div>
              <input
                ref={index === 0 ? firstAnswer : undefined}
                type="text"
                className="text-field"
                maxLength={1000}
                placeholder="Your own answer"
                aria-label={`Your own answer to: ${question}`}
                value={picked[index] ? "" : answers[index]}
                readOnly={busy !== null}
                onChange={(event) => answer(index, event.target.value, false)}
              />
            </fieldset>
          ))}

        {stage === "draft" && (
          <>
            {design.downgraded && (
              <p className="chat-notice">
                The monthly cap is reached, so the smaller Haiku model wrote this draft.
              </p>
            )}
            <div ref={draftText} className="design-draft" tabIndex={0}>
              {draft}
            </div>
            <div className="composer">
              <label htmlFor={changeId}>What should change?</label>
              <textarea
                id={changeId}
                className="text-field"
                rows={2}
                maxLength={4000}
                value={change}
                readOnly={busy !== null}
                onChange={(event) => updateDesign({ change: event.target.value })}
              />
            </div>
          </>
        )}

        {stage === "saved" && (
          <p>
            Saved to your designed systems as {design.fileName}. You can ask MILES about it here.
          </p>
        )}

        {busy && <p>{BUSY[busy]}</p>}
        {error && <p className="chat-error">{error}</p>}

        {stage !== "saved" && (
          <div className="design-actions">
            {stage === "goal" && error && (
              <>
                <button type="button" className="button button-main" onClick={next}>
                  Try again <span className="button-key">Ctrl Enter</span>
                </button>
                <button type="button" className="button" onClick={() => makeDraft(true)}>
                  Draft without questions
                </button>
              </>
            )}
            {stage === "questions" && (
              <>
                <button type="button" className="button button-main" onClick={next} aria-disabled={!!busy}>
                  Draft it <span className="button-key">Ctrl Enter</span>
                </button>
                <button type="button" className="button" onClick={() => makeDraft(true)} aria-disabled={!!busy}>
                  Skip the questions
                </button>
              </>
            )}
            {stage === "draft" && (
              <>
                <button
                  type="button"
                  className="button button-main"
                  onClick={approveDraft}
                  aria-disabled={!!busy}
                >
                  Approve and save <span className="button-key">A</span>
                </button>
                <button type="button" className="button" onClick={next} aria-disabled={!!busy}>
                  Revise <span className="button-key">Ctrl Enter</span>
                </button>
              </>
            )}
            <button
              type="button"
              className="button"
              onClick={() => discard()}
              aria-disabled={busy === "saving"}
            >
              Discard {stage === "draft" && <span className="button-key">D</span>}
            </button>
          </div>
        )}
      </div>
    </li>
  );
}
