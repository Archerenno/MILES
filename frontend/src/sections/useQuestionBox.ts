import { useLayoutEffect, useRef, useState } from "react";

import type { Question } from "../api/questions";
import { EMPTY, reduce, viewOf, type Action, type Outcome, type QuestionSet } from "./questionSet";
import type { AnswerOutcome } from "./useQuestions";

interface Options {
  questions: readonly Question[];
  answer: (id: number, text: string, other: boolean) => Promise<AnswerOutcome>;
  outcomeOf: (id: number) => Outcome;
  /** A message to MILES is in the box. */
  messaging: boolean;
  /** For screen readers. */
  announce: (text: string) => void;
}

const NOTHING: ReadonlySet<number> = new Set();

/** How long the check ignores a send, so that a double press can't pass it unread. */
const CONFIRM_PAUSE_MS = 500;

/** The set of waiting questions as the text box and the panel use it, and its sending. */
export function useQuestionBox({ questions, answer, outcomeOf, messaging, announce }: Options) {
  const [stored, setStored] = useState<QuestionSet>(EMPTY);
  const [sending, setSending] = useState<ReadonlySet<number>>(NOTHING);
  /** Set at once, so that two key presses before the next render send one answer. */
  const busy = useRef(false);
  /** The number key that last chose, so that the box ignores it while it stays held. */
  const chosenBy = useRef<string | null>(null);
  const checkShownAt = useRef(0);
  const heldAt = useRef(-CONFIRM_PAUSE_MS);
  const held = () => performance.now() - heldAt.current < CONFIRM_PAUSE_MS;

  const pending = questions.filter((question) => question.status === "pending");
  // Brought up to date while rendering, so that no key meets a question that has gone.
  const set = reduce(stored, { type: "sync", pending, outcomeOf, sending, messaging });
  if (set !== stored) {
    setStored(set);
  }
  const view = viewOf(set, messaging);

  // Also when Esc or a sent message brings the check back.
  useLayoutEffect(() => {
    if (view === "confirm") {
      checkShownAt.current = performance.now();
    }
  }, [view]);

  const dispatch = (action: Action) => setStored((old) => reduce(old, action));

  /** One at a time, oldest first. The answers are those of `from`, as the owner saw it. */
  async function send(ids: readonly number[], from: QuestionSet) {
    if (busy.current || ids.length === 0) {
      return;
    }
    busy.current = true;
    setSending(new Set(ids));
    dispatch({ type: "sendStarted" });
    announce("");
    let saved = 0;
    let stopped = false;
    for (const id of ids) {
      const { prompt, picked, words, choices } = from.entries.get(id)!;
      const result = await answer(
        id,
        picked === "words" ? words : String(picked),
        picked === "words" && choices !== null,
      );
      if (result.kind === "answered") {
        saved += 1;
        dispatch({ type: "sent", id });
      } else if (result.kind === "resolved") {
        dispatch({ type: "dropped", id, outcome: outcomeOf(id), messaging });
      } else {
        stopped = true;
        if (result.kind === "refused") {
          dispatch({ type: "unpick", id });
          dispatch({
            type: "error",
            text: `MILES didn't accept that answer, so nothing was stored for: ${prompt}`,
          });
        } else {
          dispatch({ type: "error", text: result.detail ?? "Couldn't send the answer." });
        }
        break;
      }
    }
    if (!stopped && from.at === "confirm") {
      dispatch({ type: "sendDone" });
    }
    if (saved > 0) {
      announce(saved === 1 ? "Answer saved." : `${saved} answers saved.`);
    }
    setSending(NOTHING);
    busy.current = false;
  }

  /** Does `action`, and with a single question sends what it picked straight away. */
  function answerWith(action: Action) {
    if (busy.current) {
      return;
    }
    const next = reduce(set, action);
    setStored(next);
    const id = set.at;
    if (!next.several && typeof id === "number" && next !== set) {
      // Opening "Other" picks nothing.
      const picked = next.entries.get(id)!.picked;
      const choseOther =
        action.type === "choose" && action.index === next.entries.get(id)!.choices!.length - 1;
      if (picked !== null && !choseOther) {
        void send([id], next);
      }
    }
  }

  const listedAnswers = set.listed.filter((id) => set.entries.get(id)?.picked != null);

  return {
    set,
    view,
    messaging,
    chosenBy,
    /** Makes Enter wait, after a press of it that moved the focus to the question. */
    hold: () => {
      heldAt.current = performance.now();
    },
    held,
    sending: sending.size > 0,
    dispatch,
    choose: (index: number) => answerWith({ type: "choose", index }),
    take: () => answerWith({ type: "take" }),
    listedAnswers,
    /** Sends exactly what the confirm view lists, once that has been up long enough. */
    confirm: () => {
      if (!held() && performance.now() - checkShownAt.current >= CONFIRM_PAUSE_MS) {
        void send(listedAnswers, set);
      }
    },
  };
}

export type QuestionBox = ReturnType<typeof useQuestionBox>;
