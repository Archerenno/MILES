import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import {
  answerQuestion,
  getQuestion,
  listPendingQuestions,
  listQuestionsSince,
  type Question,
} from "../api/questions";

/** How often pending questions are read again. A starting value. */
export const REREAD_MS = 15_000;

export type AnswerOutcome =
  | { kind: "answered" }
  /** The server wouldn't take it as an answer, which Chat's own picks shouldn't cause. */
  | { kind: "refused" }
  /** It had an outcome already, or no longer exists. Nothing was stored. */
  | { kind: "resolved" }
  | { kind: "failed"; detail?: string };

type Known = ReadonlyMap<number, Question>;

/** A resolved question never goes back to pending: a late list can't undo an answer. */
function merged(current: Known, incoming: readonly Question[]): Known {
  let next: Map<number, Question> | null = null;
  for (const question of incoming) {
    const old = current.get(question.id);
    if (old && old.status !== "pending" && question.status === "pending") {
      continue;
    }
    if (!old || JSON.stringify(old) !== JSON.stringify(question)) {
      next ??= new Map(current);
      next.set(question.id, question);
    }
  }
  return next ?? current;
}

const isGone = (error: unknown) => error instanceof ApiError && error.status === 404;

/**
 * The questions Chat shows: every pending one, and those raised since `since`. They are
 * read on opening and then every 15 seconds while the window is visible. A read that
 * fails leaves what is shown, and the next one tries again. Resolved ones go when the
 * conversation they were shown in is cleared, deleted or replaced. `beforeChange` is called while
 * what's on screen is still as it was.
 */
export function useQuestions(
  since: string | null,
  conversationId: number | null,
  onNew: (question: Question) => void,
  beforeChange: () => void,
) {
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [known, setKnown] = useState<Known>(new Map());
  const knownRef = useRef(known);
  const sinceRef = useRef(since);
  const conversationRef = useRef(conversationId);
  /** Goes up when the conversation goes, so that a read of its questions is thrown away. */
  const epoch = useRef(0);
  const beforeChangeRef = useRef(beforeChange);
  const onNewRef = useRef(onNew);
  const refresh = useRef<() => void>(() => {});
  /** Questions whose answer got no clear reply: read again before sending another. */
  const unsure = useRef(new Set<number>());

  const update = useCallback((change: (current: Known) => Known) => {
    const next = change(knownRef.current);
    if (next === knownRef.current) {
      return;
    }
    beforeChangeRef.current();
    knownRef.current = next;
    setKnown(next);
  }, []);

  const store = useCallback(
    (questions: readonly Question[]) => update((current) => merged(current, questions)),
    [update],
  );

  const forget = useCallback(
    (id: number) =>
      update((current) => {
        const next = new Map(current);
        next.delete(id);
        return next;
      }),
    [update],
  );

  useEffect(() => {
    onNewRef.current = onNew;
    beforeChangeRef.current = beforeChange;
  });

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let busy = false;
    let again = false;
    let loaded = false;
    let readSince: string | null = null;

    async function read() {
      const started = epoch.current;
      const pending = (await listPendingQuestions(signal)).questions;
      // One that has left the list has an outcome now: it is read by its id.
      const ids = new Set(pending.map((question) => question.id));
      const left = [...knownRef.current.values()].filter(
        (question) => question.status === "pending" && !ids.has(question.id),
      );
      const outcomes = await Promise.all(
        left.map((question) =>
          getQuestion(question.id, signal).catch((error: unknown) => {
            if (!isGone(error)) {
              throw error;
            }
            forget(question.id);
            return null;
          }),
        ),
      );
      const from = sinceRef.current;
      const earlier =
        from !== null && from !== readSince
          ? (await listQuestionsSince(from, signal)).questions
          : [];
      if (signal.aborted) {
        return;
      }
      const stale = started !== epoch.current;
      readSince = stale ? null : from;
      const added = loaded ? pending.filter((q) => !knownRef.current.has(q.id)) : [];
      store([...(stale ? [] : earlier), ...pending, ...outcomes.filter((q) => q !== null)]);
      loaded = true;
      setState("ready");
      added.forEach((question) => onNewRef.current(question));
    }

    async function run() {
      if (busy) {
        again = true;
        return;
      }
      busy = true;
      do {
        again = false;
        try {
          await read();
        } catch {
          if (!signal.aborted && !loaded) {
            setState("error");
          }
        }
      } while (again && !signal.aborted);
      busy = false;
    }

    const whenVisible = () => {
      if (document.visibilityState === "visible") {
        void run();
      }
    };

    refresh.current = () => void run();
    void run();
    const timer = window.setInterval(whenVisible, REREAD_MS);
    document.addEventListener("visibilitychange", whenVisible);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", whenVisible);
    };
  }, [store, forget]);

  useEffect(() => {
    const before = conversationRef.current;
    conversationRef.current = conversationId;
    if (before !== null && before !== conversationId) {
      epoch.current += 1;
      update((current) => new Map([...current].filter(([, q]) => q.status === "pending")));
    }
  }, [conversationId, update]);

  useEffect(() => {
    const before = sinceRef.current;
    sinceRef.current = since;
    if (since !== null && since !== before) {
      refresh.current();
    }
  }, [since]);

  /** Reads the question again, and says whether it has an outcome. */
  async function settled(id: number): Promise<boolean> {
    try {
      const question = await getQuestion(id);
      store([question]);
      return question.status !== "pending";
    } catch (error) {
      if (!isGone(error)) {
        throw error;
      }
      forget(id);
      return true;
    }
  }

  async function answer(id: number, text: string, other: boolean): Promise<AnswerOutcome> {
    try {
      if (unsure.current.has(id)) {
        const done = await settled(id);
        unsure.current.delete(id);
        if (done) {
          return { kind: "resolved" };
        }
      }
      store([await answerQuestion(id, text, other)]);
      return { kind: "answered" };
    } catch (error) {
      const code = error instanceof ApiError ? error.code : undefined;
      if (code === "no_matching_choice" || code === "other_needs_text") {
        return { kind: "refused" };
      }
      if (code === "already_resolved" || isGone(error)) {
        // Shows the outcome. If this read fails too, the next re-read does it.
        await settled(id).catch(() => {});
        return { kind: "resolved" };
      }
      unsure.current.add(id);
      await settled(id).catch(() => {});
      return { kind: "failed", detail: error instanceof ApiError ? error.detail : undefined };
    }
  }

  /** What a question that stopped waiting came to, as known now. "gone" was deleted. */
  const outcomeOf = (id: number) => {
    const status = knownRef.current.get(id)?.status;
    return status === "answered" || status === "timed_out" ? status : "gone";
  };

  const questions = [...known.values()].sort((a, b) => a.id - b.id);
  return { state, questions, answer, outcomeOf };
}
