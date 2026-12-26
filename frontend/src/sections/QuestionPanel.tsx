import {
  useId,
  useLayoutEffect,
  type KeyboardEvent,
  type MouseEvent,
  type Ref,
} from "react";

import { current, type Entry } from "./questionSet";
import { choiceText } from "./QuestionRow";
import type { QuestionBox } from "./useQuestionBox";

interface PanelProps {
  box: QuestionBox;
  /** Takes the focus while choices are showing. */
  choicesRef: Ref<HTMLUListElement>;
  /** Takes the focus in the confirm view. */
  reviewRef: Ref<HTMLOListElement>;
  /** Esc, and Page Up and Page Down, which do the same as in the text box. */
  onSharedKey: (event: KeyboardEvent<HTMLElement>) => void;
}

/** What the confirm view says will happen to one question. */
function outcomeLine(entry: Entry): string {
  if (entry.picked === "words") {
    return `${entry.choices ? "Your own answer" : "Your answer"}: ${entry.words}`;
  }
  if (entry.picked !== null) {
    return `Your answer: ${choiceText(entry.choices![entry.picked - 1]!)}`;
  }
  if (entry.words.trim() !== "") {
    return "No answer: your words weren't entered with Enter. It stays waiting.";
  }
  return "No answer, so it stays waiting.";
}

function keysLine(box: QuestionBox): string {
  const { set, view } = box;
  if (view === "gone") {
    return "Empty the box to answer this one.";
  }
  if (view === "message") {
    return set.left
      ? "Writing to MILES. Esc on an empty box returns to the question."
      : "Writing to MILES. Send or empty the box to answer.";
  }
  // With words typed, an arrow moves the caret until it can't go further that way.
  const typed = view === "words" && current(set)!.words !== "";
  const across = typed ? "← at the start, → at the end: other questions" : "← → other questions";
  const move = set.several ? [across] : [];
  const leave = "Esc write to MILES";
  if (view === "confirm") {
    return ["Enter sends", "← goes back", leave].join(" · ");
  }
  if (view === "choices") {
    return ["↑ ↓ move", "Enter or a number chooses", ...move, leave].join(" · ");
  }
  const entry = current(set)!;
  return [
    set.several ? "Enter takes your words" : "Enter sends",
    ...(entry.choices ? [`↑ ${typed ? "at the start: " : ""}back to the choices`] : []),
    ...move,
    leave,
  ].join(" · ");
}

/** The one waiting question on screen, or the check before several answers are sent. */
export default function QuestionPanel({ box, choicesRef, reviewRef, onSharedKey }: PanelProps) {
  const { set, view, sending, listedAnswers } = box;
  const id = useId();
  const entry = current(set);
  const paused = view === "message" || view === "gone";
  /** A message or left-over words keep the box, so a click chooses nothing. Esc alone doesn't. */
  const keepsBox = set.gone !== null || box.messaging;
  /** A click on a paused list must not take the focus from the box, where keys still work. */
  const keepFocus = paused ? (event: MouseEvent) => event.preventDefault() : undefined;
  const optionId = (index: number) => `${id}-option-${index}`;

  // Keeps the highlighted choice in sight when the panel has to scroll.
  useLayoutEffect(() => {
    if (entry) {
      document.getElementById(optionId(entry.highlight))?.scrollIntoView?.({ block: "nearest" });
    }
  }, [set.at, entry?.highlight]);

  if (set.at === null) {
    return null;
  }

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) {
      return;
    }
    onSharedKey(event);
    if (event.defaultPrevented) {
      return;
    }
    const { key } = event;
    // A button does its own Enter, but not again while the key is held.
    if (key === "Enter" && event.target instanceof HTMLButtonElement) {
      if (event.repeat) {
        event.preventDefault();
      }
      return;
    }
    const move = key === "ArrowUp" ? -1 : key === "ArrowDown" ? 1 : 0;
    const across = key === "ArrowLeft" ? -1 : key === "ArrowRight" ? 1 : 0;
    const digit = /^[1-9]$/.test(key) ? Number(key) : 0;
    // In the confirm view, Up and Down scroll the list.
    if (!(key === "Enter" || across || (view !== "confirm" && (move || digit)))) {
      return;
    }
    event.preventDefault();
    // A held key, or one pressed while an answer is on its way, answers nothing.
    if (event.repeat || sending || paused) {
      return;
    }
    if (across) {
      box.dispatch({ type: "step", by: across });
    } else if (view === "confirm") {
      if (key === "Enter") {
        box.confirm();
      }
    } else if (entry?.choices) {
      if (move) {
        box.dispatch({ type: "highlight", index: entry.highlight + move });
      } else {
        if (digit) {
          box.chosenBy.current = key;
        }
        box.choose(digit ? digit - 1 : entry.highlight);
      }
    }
  }

  /**
   * For every click in the panel. The second click of a double click does nothing: what is
   * under the pointer has changed by then.
   */
  const once = (act: () => void) => (event: MouseEvent) => {
    if (event.detail <= 1 && !sending) {
      act();
    }
  };

  const step = (by: 1 | -1) => once(() => box.dispatch({ type: "step", by }));

  function clickChoice(index: number) {
    if (!keepsBox) {
      box.choose(index);
    }
  }

  if (set.at === "confirm") {
    return (
      <section className="question-panel" aria-label="Check your answers" onKeyDown={onKeyDown}>
        <p className="question-panel-meta">
          <span id={`${id}-heading`} className="question-waiting">
            check your answers before they're sent
          </span>
        </p>
        <ol
          ref={reviewRef}
          className="question-review"
          tabIndex={0}
          aria-labelledby={`${id}-heading`}
          onMouseDown={keepFocus}
        >
          {set.listed.map((listed) => {
            const item = set.entries.get(listed)!;
            return (
              <li key={listed}>
                <p className="question-prompt">{item.prompt}</p>
                <p className={item.picked === null ? "question-unanswered" : "question-answer"}>
                  {outcomeLine(item)}
                </p>
              </li>
            );
          })}
        </ol>
        {set.order.length > set.listed.length && (
          <p className="question-keys">
            Another question has arrived. It isn't part of this send and comes up afterwards.
          </p>
        )}
        {listedAnswers.length === 0 && (
          <p className="question-keys">Nothing to send. Go back to answer.</p>
        )}
        <div className="question-footer">
          {!paused && (
            <div className="question-buttons">
              <button
                type="button"
                className="button button-main"
                aria-disabled={sending || listedAnswers.length === 0}
                onClick={once(box.confirm)}
              >
                {listedAnswers.length === 1 ? "send 1 answer" : `send ${listedAnswers.length} answers`}
              </button>
              <button type="button" className="button" aria-disabled={sending} onClick={step(-1)}>
                back
              </button>
            </div>
          )}
          <p className="question-keys">{keysLine(box)}</p>
        </div>
      </section>
    );
  }

  const place = set.order.indexOf(set.at) + 1;

  return (
    // A new one for each question: it starts at its top, and its list is read out anew.
    <section
      key={set.at}
      className="question-panel"
      aria-label="Waiting question"
      onKeyDown={onKeyDown}
    >
      <p className="question-panel-meta">
        <span className="question-waiting">waiting for your answer</span>
        {set.several && <span>{`question ${place} of ${set.order.length}`}</span>}
      </p>
      <p id={`${id}-prompt`} className="question-prompt">
        {entry!.prompt}
      </p>
      {entry!.choices && (
        <ul
          ref={choicesRef}
          className={paused ? "question-options question-options-paused" : "question-options"}
          role="listbox"
          aria-labelledby={`${id}-prompt`}
          aria-activedescendant={paused ? undefined : optionId(entry!.highlight)}
          aria-disabled={sending || keepsBox}
          tabIndex={paused ? -1 : 0}
          onMouseDown={keepFocus}
        >
          {entry!.choices.map((choice, index) => (
            <li
              key={choice.number}
              id={optionId(index)}
              className="question-option"
              role="option"
              aria-selected={!paused && index === entry!.highlight}
              onClick={once(() => clickChoice(index))}
            >
              <span className="question-marker" aria-hidden="true">
                ›
              </span>
              <span>{choiceText(choice)}</span>
              {entry!.picked === choice.number && (
                <span className="question-picked">{sending ? "sending" : "picked, not sent"}</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {entry!.picked === "words" && (
        <p className="question-picked">{sending ? "sending" : "words taken, not sent"}</p>
      )}
      <div className="question-footer">
        {set.several && !paused && (
          <div className="question-buttons">
            <button
              type="button"
              className="button"
              aria-disabled={sending || place === 1}
              onClick={step(-1)}
            >
              previous question
            </button>
            <button type="button" className="button" aria-disabled={sending} onClick={step(1)}>
              {place === set.order.length ? "check answers" : "next question"}
            </button>
          </div>
        )}
        <p className="question-keys">{keysLine(box)}</p>
      </div>
    </section>
  );
}
