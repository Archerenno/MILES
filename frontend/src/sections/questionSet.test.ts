import { describe, expect, it } from "vitest";

import type { Question } from "../api/questions";
import { EMPTY, reduce, viewOf, type Action, type Outcome, type QuestionSet } from "./questionSet";

const CHOICES = ["Red", "Green", "Other"].map((label, index) => ({
  number: index + 1,
  value: label,
  label,
}));

function question(id: number, free = false): Question {
  return {
    id,
    source: "made_up",
    prompt: `Invented ${id}?`,
    kind: free ? "free_text" : "choice",
    choices: free ? null : CHOICES,
    default_value: null,
    expires_at: null,
    status: "pending",
    answer_value: null,
    answer_text: null,
    answered_by: null,
    resolved_at: null,
    created_at: "2031-04-07T10:00:00Z",
    matched_choice: null,
  };
}

const sync = (
  pending: Question[],
  { sending = [] as number[], messaging = false, outcome = "timed_out" as Outcome } = {},
): Action => ({
  type: "sync",
  pending,
  outcomeOf: () => outcome,
  sending: new Set(sending),
  messaging,
});

const run = (set: QuestionSet, ...actions: Action[]) => actions.reduce(reduce, set);
const open = (...pending: Question[]) => run(EMPTY, sync(pending));
const picks = (set: QuestionSet) => set.order.map((id) => set.entries.get(id)!.picked);
const choose = (index: number): Action => ({ type: "choose", index });
const words = (text: string): Action => ({ type: "words", text });

describe("questionSet", () => {
  it("starts at the oldest, and is the same object while nothing changes", () => {
    const set = open(question(1), question(2));
    expect([set.at, set.several]).toEqual([1, true]);
    expect(viewOf(set, false)).toBe("choices");
    expect(viewOf(set, true)).toBe("message");
    expect(reduce(set, sync([question(1), question(2)]))).toBe(set);
  });

  it("never sends on by itself with one question, and never has a confirm view", () => {
    const set = run(open(question(1)), choose(1), { type: "step", by: 1 });
    expect([set.at, set.several, picks(set)]).toEqual([1, false, [2]]);
  });

  it("opens Other without picking it", () => {
    const set = run(open(question(1), question(2)), choose(2));
    expect([set.at, viewOf(set, false), picks(set)]).toEqual([1, "words", [null, null]]);
  });

  it("goes on to the confirm view, and lists what it held then", () => {
    let set = run(open(question(1), question(2)), choose(0), choose(1));
    expect([set.at, set.listed]).toEqual(["confirm", [1, 2]]);
    set = run(set, sync([question(1), question(2), question(3)]));
    expect([set.at, set.listed, set.order]).toEqual(["confirm", [1, 2], [1, 2, 3]]);
  });

  it("drops a pick with its question and copies it to no other", () => {
    let set = run(open(question(1), question(2), question(3)), choose(1));
    set = run(set, { type: "step", by: -1 }, sync([question(2), question(3)]));
    expect([set.at, picks(set), set.several]).toEqual([2, [null, null], true]);
    expect(set.notes).toEqual([
      "Timed out, so the default was used and nothing of yours was sent: Invented 1?",
    ]);
  });

  it("leaves a question that is being sent to its reply", () => {
    const set = open(question(1), question(2));
    expect(reduce(set, sync([question(2)], { sending: [1] }))).toBe(set);
  });

  it("stays several when an arrival and a timeout come in one read", () => {
    const set = run(open(question(1)), sync([question(2)]));
    expect([set.at, set.several]).toEqual([2, true]);
  });

  it("ends the set once nothing waits", () => {
    const set = run(open(question(1), question(2)), sync([]), sync([question(3)]));
    expect([set.at, set.several]).toEqual([3, false]);
  });

  it("keeps words that were in the box, and releases it when they are deleted", () => {
    let set = run(open(question(1, true), question(2)), words("Mine"), sync([question(2)]));
    expect([viewOf(set, false), set.gone?.words, set.at]).toEqual(["gone", "Mine", 2]);
    set = run(set, { type: "goneWords", words: "" });
    expect([viewOf(set, false), set.entries.get(2)!.words]).toEqual(["choices", ""]);
  });

  it("keeps nothing in the box for an empty one, or for words out of sight", () => {
    expect(run(open(question(1, true)), sync([])).gone).toBeNull();
    const hidden = run(
      open(question(1)),
      choose(2),
      words("Mine"),
      { type: "highlight", index: 0 },
      sync([]),
    );
    expect(hidden.gone).toBeNull();
    const left = run(open(question(1, true)), words("Mine"), { type: "leave" }, sync([]));
    expect(left.gone).toBeNull();
  });

  it("takes only the words with Esc, and keeps a numbered pick", () => {
    const set = run(
      open(question(1), question(2)),
      choose(1),
      { type: "step", by: -1 },
      { type: "highlight", index: 2 },
      words("Mine"),
      { type: "leave" },
    );
    expect([picks(set)[0], set.entries.get(1)!.words]).toEqual([2, ""]);
  });
});
