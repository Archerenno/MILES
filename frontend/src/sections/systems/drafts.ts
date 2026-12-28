// Unsaved editor work. It lives in memory only, never in browser storage, because definitions
// are private. It outlives the page that made it, so leaving and coming back restores it.

import { useSyncExternalStore } from "react";

import type { Definition } from "../../api/systems";

export interface Values {
  name: string;
  notes: string;
  definition: Definition;
}

export interface Draft extends Values {
  /** The `definition_version` the edits began from. Null for a new primitive. */
  baseVersion: number | null;
}

interface Entry {
  draft?: Draft;
  /** Set while a write is on its way, also if its page has been left. Resolves once answered. */
  saving?: Promise<void>;
}

const EMPTY: Entry = {};
const entries = new Map<string, Entry>();
const listeners = new Set<() => void>();

export const primitiveKey = (id: number) => `primitive:${id}`;
export const newKey = (systemId: number, kind: string) => `new:${systemId}:${kind}`;

function askBeforeLeaving(event: BeforeUnloadEvent) {
  event.preventDefault();
  // Older browsers and WebView2 ask only when this is set.
  event.returnValue = "";
}

function changed() {
  if ([...entries.values()].some((entry) => entry.draft !== undefined)) {
    // Adding the same listener twice adds it once.
    window.addEventListener("beforeunload", askBeforeLeaving);
  } else {
    window.removeEventListener("beforeunload", askBeforeLeaving);
  }
  listeners.forEach((listener) => listener());
}

function update(key: string, change: Partial<Entry>) {
  const next = { ...entries.get(key), ...change };
  if (next.draft === undefined && !next.saving) {
    entries.delete(key);
  } else {
    entries.set(key, next);
  }
  changed();
}

export const getEntry = (key: string): Entry => entries.get(key) ?? EMPTY;
export const setDraft = (key: string, draft: Draft | undefined) => update(key, { draft });
export const setSaving = (key: string, saving: Promise<void> | undefined) =>
  update(key, { saving });

/** Forgets everything, so that one test's drafts don't reach the next. */
export function clearDrafts() {
  entries.clear();
  changed();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useDraft(key: string): Draft | undefined {
  return useSyncExternalStore(subscribe, () => getEntry(key).draft);
}

export function sameValues(left: Values, right: Values): boolean {
  const text = ({ name, notes, definition }: Values) =>
    JSON.stringify([name, notes, definition]);
  return text(left) === text(right);
}
