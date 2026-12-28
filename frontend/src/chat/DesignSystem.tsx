import { useEffect, useId, useRef, type KeyboardEvent } from "react";

import { shouldIgnoreKey } from "../actions/shortcuts";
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

const close = () => updateDesign({ open: false });

/** Back to the chat, with nothing kept. */
const discard = () => discardDesign();

/**
 * Designs a system in Chat's place: a goal, a few questions, a draft to revise, approve or
 * discard. Every part is plain text: model output is never read as HTML or Markdown.
 */
export default function DesignSystem({ design }: { design: Design }) {
  const { stage, goal, questions, answers, picked, draft, change, busy, error } = design;
  const main = useRef<HTMLTextAreaElement>(null);
  const firstAnswer = useRef<HTMLInputElement>(null);
  const draftText = useRef<HTMLDivElement>(null);
  const done = useRef<HTMLButtonElement>(null);
  // Buttons use aria-disabled, which keeps the focus and so the keys; the store ignores a press
  // while busy.
  const guardHeldKeys = useHeldKeyGuard();
  const goalId = useId();
  const changeId = useId();

  // The focus goes to what each stage is for, so that the keys act on it.
  useEffect(() => {
    const target = {
      goal: main,
      questions: firstAnswer,
      draft: draftText,
      saved: done,
    }[stage];
    target.current?.focus();
  }, [stage, draft]);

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

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.nativeEvent.isComposing || event.defaultPrevented) {
      return;
    }
    const { key, ctrlKey, altKey, metaKey, shiftKey, repeat } = event;
    if (key === "Escape") {
      event.preventDefault();
      close();
    } else if (key === "Enter" && ctrlKey && !altKey && !metaKey && !shiftKey) {
      event.preventDefault();
      if (!repeat) {
        next();
      }
    } else if (stage === "draft" && !shiftKey && !shouldIgnoreKey(event.nativeEvent)) {
      const act = { a: approveDraft, d: discard }[key.toLowerCase()];
      if (act) {
        event.preventDefault();
        if (!repeat) {
          act();
        }
      }
    }
  }

  return (
    // Focusable, so that the keys still work after a click beside the fields.
    <div className="card chat design" tabIndex={-1} onKeyDown={onKeyDown} {...guardHeldKeys}>
      <div className="chat-heading">
        <h1>Design a system</h1>
        <button type="button" className="button" onClick={close}>
          Back to chat <span className="button-key">Esc</span>
        </button>
      </div>

      <div className="design-body">
        {stage === "goal" && (
          <div className="composer">
            <label htmlFor={goalId}>What is the system for?</label>
            <textarea
              ref={main}
              id={goalId}
              className="text-field"
              rows={4}
              maxLength={4000}
              value={goal}
              readOnly={busy !== null}
              onChange={(event) => updateDesign({ goal: event.target.value })}
            />
          </div>
        )}

        {stage === "questions" &&
          questions.map(({ question, suggestions }, index) => (
            <fieldset key={index} className="design-question">
              <legend>{question}</legend>
              <div className="design-choices">
                {suggestions.map((suggestion) => (
                  <label key={suggestion} className="design-choice">
                    <input
                      type="radio"
                      name={`${goalId}-${index}`}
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
            Saved to your designed systems as {design.fileName}. You can ask MILES about it in the
            chat.
          </p>
        )}
      </div>

      <div className="chat-status">
        {busy && <p>{BUSY[busy]}</p>}
        {error && <p className="chat-error">{error}</p>}
      </div>

      <div className="design-actions">
        {stage === "goal" && (
          <>
            <button type="button" className="button button-main" onClick={next} aria-disabled={!!busy}>
              Ask me questions <span className="button-key">Ctrl Enter</span>
            </button>
            <button type="button" className="button" onClick={() => makeDraft(true)} aria-disabled={!!busy}>
              Draft now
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
        {stage === "saved" ? (
          <button
            ref={done}
            type="button"
            className="button button-main"
            onClick={discard}
          >
            Done
          </button>
        ) : (
          <button
            type="button"
            className="button"
            onClick={discard}
            aria-disabled={busy === "saving"}
          >
            Discard {stage === "draft" && <span className="button-key">D</span>}
          </button>
        )}
      </div>
    </div>
  );
}
