/**
 * The waiting questions as one set: where the owner is in it, what they have picked and
 * not yet sent, and what the text box is for. Pure, so that each rule is tested directly.
 *
 * A pick or words belong to one question's entry and are never copied to another. The
 * message to MILES being typed is kept apart from all of them, by Chat.
 */
import type { Choice, Question } from "../api/questions";

export interface Entry {
  prompt: string;
  /** Null for a free-text question. The last one is "Other". */
  choices: readonly Choice[] | null;
  /** The index of the highlighted choice. */
  highlight: number;
  /** The unsent answer: a choice's number, or the words. */
  picked: number | "words" | null;
  /** The words in the box for this question, taken as the answer or not. */
  words: string;
}

export interface QuestionSet {
  /** Waiting questions, oldest first. */
  order: readonly number[];
  entries: ReadonlyMap<number, Entry>;
  /** The question on screen, or the confirm view. Null when nothing waits. */
  at: number | "confirm" | null;
  /** What the confirm view lists. A question that arrives there isn't added. */
  listed: readonly number[];
  /** The set has held more than one question, so nothing is sent before the confirm view. */
  several: boolean;
  /** Set by Esc: the next message goes to MILES. */
  left: boolean;
  /** Words that were in the box when their question stopped waiting. */
  gone: { prompt: string; words: string } | null;
  /** What happened to questions that stopped waiting. */
  notes: readonly string[];
  /** About the question, or confirm view, named by `at`. */
  error: { text: string; at: QuestionSet["at"] } | null;
}

export const EMPTY: QuestionSet = {
  order: [],
  entries: new Map(),
  at: null,
  listed: [],
  several: false,
  left: false,
  gone: null,
  notes: [],
  error: null,
};

/** What a question that no longer waits came to. "gone" means it was deleted. */
export type Outcome = "answered" | "timed_out" | "gone";

export type View =
  /** The box writes to MILES. */
  | "message"
  /** The box is off, and a choice is made above it. */
  | "choices"
  /** The box holds the answer to the question on screen. */
  | "words"
  /** The box is off, and the picks are checked above it. */
  | "confirm"
  /** The box holds words whose question stopped waiting. */
  | "gone";

export type Action =
  | {
      type: "sync";
      pending: readonly Question[];
      outcomeOf: (id: number) => Outcome;
      /** Answers on their way: the reply says what became of them. */
      sending: ReadonlySet<number>;
      messaging: boolean;
    }
  | { type: "highlight"; index: number }
  /** A choice was chosen, which also returns from Esc. "Other" only opens the box. */
  | { type: "choose"; index: number }
  | { type: "words"; text: string }
  /** The words in the box are the answer. */
  | { type: "take" }
  | { type: "step"; by: 1 | -1 }
  | { type: "leave" }
  | { type: "return" }
  | { type: "messageSent" }
  /** The words of a question that is gone were deleted. */
  | { type: "goneWords"; words: string }
  | { type: "sendStarted" }
  | { type: "sent"; id: number }
  | { type: "dropped"; id: number; outcome: Outcome; messaging: boolean }
  /** The server wouldn't take this pick. */
  | { type: "unpick"; id: number }
  /** Every listed answer is stored: what is left comes up again. */
  | { type: "sendDone" }
  | { type: "error"; text: string };

/** Only new lines and spaces count as nothing typed. */
export const isBlank = (text: string) => text.trim() === "";

export const isOther = (entry: Entry, index: number) =>
  entry.choices !== null && index === entry.choices.length - 1;

export const current = (set: QuestionSet): Entry | undefined =>
  typeof set.at === "number" ? set.entries.get(set.at) : undefined;

/** `messaging`: a message to MILES is in the box, which keeps the box. */
export function viewOf(set: QuestionSet, messaging: boolean): View {
  if (set.gone) {
    return "gone";
  }
  if (messaging || set.left || set.at === null) {
    return "message";
  }
  if (set.at === "confirm") {
    return "confirm";
  }
  const entry = current(set)!;
  return entry.choices === null || isOther(entry, entry.highlight) ? "words" : "choices";
}

const NOTES: Record<Outcome, string> = {
  timed_out: "Timed out, so the default was used and nothing of yours was sent",
  answered: "It already has an answer, so nothing more was sent",
  gone: "It was removed, so nothing was sent",
};

function remove(
  set: QuestionSet,
  ids: readonly number[],
  /** Null for an answer that was stored, which needs no note. */
  outcomeOf: ((id: number) => Outcome) | null,
  messaging: boolean,
): QuestionSet {
  const order = set.order.filter((id) => !ids.includes(id));
  const listed = set.listed.filter((id) => !ids.includes(id));
  const entries = new Map(set.entries);
  const notes = [...set.notes];
  let { at, gone } = set;

  for (const id of ids) {
    const entry = entries.get(id);
    if (!entry) {
      continue;
    }
    entries.delete(id);
    if (!outcomeOf) {
      continue;
    }
    if (id === set.at && viewOf(set, messaging) === "words" && !isBlank(entry.words)) {
      gone = { prompt: entry.prompt, words: entry.words };
    }
    const touched = entry.picked !== null || !isBlank(entry.words);
    if (touched || id === set.at || (set.at === "confirm" && set.listed.includes(id))) {
      notes.push(`${NOTES[outcomeOf(id)]}: ${entry.prompt}`);
    }
  }

  if (typeof at === "number" && ids.includes(at)) {
    // The one that took its place, or else the one before.
    const from = set.order.indexOf(at);
    at =
      set.order.slice(from + 1).find((id) => order.includes(id)) ??
      order[order.length - 1] ??
      null;
  } else if (at === "confirm" && listed.length === 0) {
    at = order[0] ?? null;
  }

  return {
    ...set,
    order,
    listed,
    entries,
    at,
    gone,
    notes,
    // A set ends when nothing waits.
    several: order.length > 0 && set.several,
  };
}

/** Arrivals join the end first, so that one arriving as another goes still makes a set. */
function sync(set: QuestionSet, action: Extract<Action, { type: "sync" }>): QuestionSet {
  const ids = new Set(action.pending.map((question) => question.id));
  const added = action.pending.filter((question) => !set.entries.has(question.id));
  const removed = set.order.filter((id) => !ids.has(id) && !action.sending.has(id));
  if (added.length === 0 && removed.length === 0) {
    return set;
  }
  let next = set;
  if (added.length > 0) {
    const entries = new Map(set.entries);
    for (const question of added) {
      entries.set(question.id, {
        prompt: question.prompt,
        choices: question.choices,
        highlight: 0,
        picked: null,
        words: "",
      });
    }
    const order = [...set.order, ...added.map((question) => question.id)];
    next = {
      ...set,
      entries,
      order,
      at: set.at ?? order[0]!,
      several: set.several || order.length > 1,
    };
  }
  return removed.length > 0 ? remove(next, removed, action.outcomeOf, action.messaging) : next;
}

function withEntry(set: QuestionSet, id: number, change: Partial<Entry>): QuestionSet {
  const entry = set.entries.get(id);
  if (!entry) {
    return set;
  }
  return { ...set, entries: new Map(set.entries).set(id, { ...entry, ...change }) };
}

/** On to the next question, or to the confirm view after the last. */
function advance(set: QuestionSet): QuestionSet {
  if (!set.several) {
    return set;
  }
  const next = set.order[set.order.indexOf(set.at as number) + 1];
  return next === undefined
    ? { ...set, at: "confirm", listed: set.order }
    : { ...set, at: next };
}

function step(set: QuestionSet, by: 1 | -1): QuestionSet {
  if (!set.several) {
    return set;
  }
  if (set.at === "confirm") {
    return by === -1 ? { ...set, at: set.listed[set.listed.length - 1]!, error: null } : set;
  }
  const index = set.order.indexOf(set.at as number) + by;
  if (index < 0) {
    return set;
  }
  if (index >= set.order.length) {
    return { ...set, at: "confirm", listed: set.order, error: null };
  }
  return { ...set, at: set.order[index]!, error: null };
}

export function reduce(set: QuestionSet, action: Action): QuestionSet {
  const entry = current(set);
  switch (action.type) {
    case "sync":
      return sync(set, action);
    case "highlight": {
      if (!entry?.choices) {
        return set;
      }
      const index = Math.max(0, Math.min(action.index, entry.choices.length - 1));
      return withEntry({ ...set, error: null }, set.at as number, { highlight: index });
    }
    case "choose": {
      const choice = entry?.choices?.[action.index];
      if (!entry || !choice) {
        return set;
      }
      const other = isOther(entry, action.index);
      // One change with the return from Esc, so that neither can overwrite the other.
      const back = { ...set, left: false, notes: [], error: null };
      const chosen = withEntry(back, set.at as number, {
        highlight: action.index,
        ...(other ? {} : { picked: choice.number }),
      });
      return other ? chosen : advance(chosen);
    }
    case "words":
      // Changed words are no longer the answer until they are taken again.
      return entry
        ? withEntry(set, set.at as number, {
            words: action.text,
            picked: entry.picked === "words" ? null : entry.picked,
          })
        : set;
    case "take":
      if (!entry || isBlank(entry.words)) {
        return set;
      }
      return advance(withEntry({ ...set, error: null }, set.at as number, { picked: "words" }));
    case "step":
      return step(set, action.by);
    case "leave":
      // Words in the box go with the owner, to the message. Chat puts them there.
      return {
        ...(entry && viewOf(set, false) === "words"
          ? withEntry(set, set.at as number, {
              words: "",
              picked: entry.picked === "words" ? null : entry.picked,
            })
          : set),
        left: true,
        gone: null,
        notes: [],
        error: null,
      };
    case "return":
      return { ...set, left: false, notes: [], error: null };
    case "messageSent":
      return { ...set, left: false, notes: [], error: null };
    case "goneWords":
      return set.gone
        ? {
            ...set,
            gone: isBlank(action.words) ? null : { ...set.gone, words: action.words },
            error: isBlank(action.words) ? null : set.error,
          }
        : set;
    case "sendStarted":
      return { ...set, notes: [], error: null };
    case "sent":
      return remove(set, [action.id], null, false);
    case "dropped":
      return set.entries.has(action.id)
        ? remove(set, [action.id], () => action.outcome, action.messaging)
        : set;
    case "unpick":
      return withEntry(set, action.id, { picked: null });
    case "sendDone":
      return { ...set, at: set.order[0] ?? null, listed: [] };
    case "error":
      return { ...set, error: { text: action.text, at: set.gone ? null : set.at } };
  }
}
