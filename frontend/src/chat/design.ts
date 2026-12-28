/**
 * The system design under way (ML-42). It is kept here, outside the view, so that it survives
 * switching sections and a paid draft that arrives meanwhile isn't lost. A reload ends it.
 */
import { useSyncExternalStore } from "react";

import { ApiError } from "../api/client";
import {
  askDesignQuestions,
  draftDesign,
  saveDesign,
  type DesignQuestion,
  type DraftRequest,
} from "../api/design";
import { reasonFor } from "./failures";

/** The window event that asks Chat to start a design, or go back to the one under way. */
export const DESIGN_SYSTEM = "miles:design-system";

export function requestDesign(): void {
  window.dispatchEvent(new CustomEvent(DESIGN_SYSTEM));
}

export interface Design {
  /** Whether the design view takes the chat's place. */
  open: boolean;
  stage: "goal" | "questions" | "draft" | "saved";
  goal: string;
  questions: DesignQuestion[];
  /** One for each question: empty when it is left unanswered. */
  answers: string[];
  /** One for each question: whether its answer is a picked suggestion, not typed. */
  picked: boolean[];
  draft: string;
  downgraded: boolean;
  change: string;
  busy: "asking" | "drafting" | "saving" | null;
  error: string | null;
  fileName: string;
}

const EMPTY: Design = {
  open: false,
  stage: "goal",
  goal: "",
  questions: [],
  answers: [],
  picked: [],
  draft: "",
  downgraded: false,
  change: "",
  busy: null,
  error: null,
  fileName: "",
};

const REASONS: Record<string, string> = {
  design_cut_off: "The reply was cut off, so none of it is shown. Ask for something shorter.",
  design_refused: "Claude refused the request.",
  design_bad_reply: "Claude's reply couldn't be used.",
  design_not_saved:
    "The system couldn't be saved. Check that MILES's private folder can be written to.",
};

let design = EMPTY;
/** Goes up when a design is thrown away, so that its late answers are too. */
let generation = 0;
const listeners = new Set<() => void>();

export function updateDesign(change: Partial<Design>): void {
  design = { ...design, ...change };
  listeners.forEach((listener) => listener());
}

export function useDesign(): Design {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => design,
  );
}

/** A new design takes `goal` from what was typed in the chat. One under way is left as it is. */
export function openDesign(goal: string): void {
  const fresh = design.stage === "goal" && !design.goal.trim() && !design.busy;
  updateDesign(fresh ? { open: true, goal } : { open: true });
}

/**
 * Forgets the design. Nothing was written for it. A save under way can't be taken back, so
 * nothing is discarded until it answers.
 */
export function discardDesign(): void {
  if (design.busy === "saving") {
    return;
  }
  generation += 1;
  design = EMPTY;
  updateDesign({});
}

/** Runs one request, and drops its outcome if the design was discarded meanwhile. */
async function run<T>(
  busy: NonNullable<Design["busy"]>,
  request: () => Promise<T>,
  done: (result: T) => Partial<Design>,
): Promise<void> {
  if (design.busy) {
    return;
  }
  const started = generation;
  updateDesign({ busy, error: null });
  try {
    const result = await request();
    if (started === generation) {
      updateDesign({ busy: null, ...done(result) });
    }
  } catch (error) {
    if (started === generation) {
      const code = error instanceof ApiError ? error.code : undefined;
      updateDesign({
        busy: null,
        error: reasonFor(code) ?? (code && REASONS[code]) ?? "Something went wrong. Try again.",
      });
    }
  }
}

export function askQuestions(): void {
  const { goal } = design;
  if (!goal.trim() || design.busy) {
    return;
  }
  void run(
    "asking",
    () => askDesignQuestions(goal),
    ({ questions }) => {
      // Nothing to ask: straight on to the draft.
      if (!questions.length) {
        queueMicrotask(() => makeDraft());
        return {};
      }
      return {
        stage: "questions",
        questions,
        answers: questions.map(() => ""),
        picked: questions.map(() => false),
      };
    },
  );
}

function request(): DraftRequest {
  const answers = design.questions
    .map(({ question }, index) => ({ question, answer: design.answers[index].trim() }))
    .filter(({ answer }) => answer);
  return { goal: design.goal, answers };
}

function draft(body: DraftRequest, after: Partial<Design> = {}): void {
  void run(
    "drafting",
    () => draftDesign(body),
    ({ draft, downgraded }) => ({ ...after, stage: "draft", draft, downgraded, change: "" }),
  );
}

/** A first draft. With `skip`, the answers are left out of it and of every revision. */
export function makeDraft(skip = false): void {
  if (design.goal.trim()) {
    if (skip) {
      // Forgotten only once the draft arrives, so that a failed request loses nothing typed.
      draft({ ...request(), answers: [] }, { questions: [], answers: [], picked: [] });
    } else {
      draft(request());
    }
  }
}

export function reviseDraft(): void {
  if (design.change.trim()) {
    draft({ ...request(), draft: design.draft, change: design.change });
  }
}

export function approveDraft(): void {
  if (design.stage !== "draft") {
    return;
  }
  const text = design.draft;
  void run(
    "saving",
    () => saveDesign(text),
    ({ file_name }) => ({ stage: "saved", fileName: file_name }),
  );
}
