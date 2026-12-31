import {
  type FormEvent,
  type KeyboardEvent,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import { ApiError } from "../api/client";
import {
  addPresessionItem,
  changePresessionItem,
  deletePresessionItem,
  getPresessionItems,
  ITEM_TEXT_MAX,
  type PresessionItem,
} from "../api/presession";
import { Button } from "../forms/Button";
import { TextField } from "../forms/fields";

const NOT_SAVED = "Couldn't save. Your text is still here. Press Enter to try again.";
const NOT_REMOVED = "Couldn't remove this item. Try again.";

/** Why `text` can't be an item, counted as the server counts it: in characters, ends cut off. */
function problemWith(text: string): string | undefined {
  const trimmed = text.trim();
  if (!trimmed) {
    return "The item is empty.";
  }
  if ([...trimmed].length > ITEM_TEXT_MAX) {
    return `The item is longer than ${ITEM_TEXT_MAX} characters.`;
  }
  return undefined;
}

/** The server's own words for a refused text, or ours for any other failure. */
function saveFailure(error: unknown): string {
  const refused =
    error instanceof ApiError ? error.errors?.find(({ loc }) => loc[0] === "text") : undefined;
  return refused?.msg ?? NOT_SAVED;
}

/** `record` without `key`. */
function without<T>(record: Record<number, T>, key: number): Record<number, T> {
  const rest = { ...record };
  delete rest[key];
  return rest;
}

/** A held or still composing Enter is not a second press. */
function isFreshEnter(event: KeyboardEvent): boolean {
  return event.key === "Enter" && !event.repeat && !event.nativeEvent.isComposing;
}


/** What to scroll back into view, clear of the command line, once a change is in the DOM. */
type Reveal = { key: number | "add"; part: "field" | "message" | "unsaved" };

/** The owner's pre-session checklist: add, change and remove, all by keyboard. */
export function ChecklistEditor() {
  const headingId = useId();
  const [items, setItems] = useState<PresessionItem[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [newText, setNewText] = useState("");
  const [addError, setAddError] = useState<string>();
  /** The typed text of each item being edited. */
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  const [errors, setErrors] = useState<Record<number, string>>({});
  const [sending, setSending] = useState<ReadonlySet<number | "add">>(new Set());
  /** The row that gets focus once a removal is in the DOM. */
  const [focusRow, setFocusRow] = useState<{ index: number } | null>(null);
  const [reveal, setReveal] = useState<Reveal | null>(null);

  /** The list on screen, readable by a request that is sent later. */
  const shown = useRef<PresessionItem[]>([]);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const rowsRef = useRef<HTMLOListElement>(null);
  const addRef = useRef<HTMLInputElement>(null);

  function show(next: PresessionItem[]) {
    shown.current = next;
    setItems(next);
  }

  /** One write at a time, so that they reach the server in the order they were made. */
  function enqueue(job: () => Promise<void>) {
    queue.current = queue.current.then(job).catch(() => {});
  }

  function setBusy(key: number | "add", busy: boolean) {
    setSending((keys) => {
      const next = new Set(keys);
      if (busy) {
        next.add(key);
      } else {
        next.delete(key);
      }
      return next;
    });
  }

  useEffect(() => {
    const controller = new AbortController();
    setLoadFailed(false);
    getPresessionItems(controller.signal).then(
      (answer) => {
        if (!controller.signal.aborted) {
          show(answer.items);
        }
      },
      () => {
        if (!controller.signal.aborted) {
          setLoadFailed(true);
        }
      },
    );
    return () => controller.abort();
  }, [attempt]);

  useLayoutEffect(() => {
    if (focusRow === null) {
      return;
    }
    const rows = rowsRef.current?.children;
    const row = rows?.[focusRow.index] ?? rows?.[focusRow.index - 1];
    (row?.querySelector("input") ?? addRef.current)?.focus();
  }, [focusRow]);

  useLayoutEffect(() => {
    if (reveal === null) {
      return;
    }
    const { key, part } = reveal;
    const input =
      key === "add"
        ? addRef.current
        : rowsRef.current?.children[
            shown.current.findIndex((item) => item.id === key)
          ]?.querySelector("input");
    // Never pulls the page back to a place the owner has left.
    const area = part === "field" ? input : input?.closest("li, form");
    if (!input || !area?.contains(document.activeElement)) {
      return;
    }
    const targets = {
      field: input,
      message: document.getElementById(input.getAttribute("aria-describedby") ?? ""),
      unsaved: area.querySelector(".checklist-unsaved"),
    };
    // jsdom has no scrolling.
    targets[part]?.scrollIntoView?.({ block: "nearest" });
  }, [reveal]);

  function add(event: FormEvent) {
    event.preventDefault();
    addRef.current?.focus();
    if (sending.has("add")) {
      return;
    }
    const problem = problemWith(newText);
    setAddError(problem);
    if (problem) {
      setReveal({ key: "add", part: "message" });
      return;
    }
    setBusy("add", true);
    enqueue(async () => {
      try {
        const item = await addPresessionItem(newText.trim());
        show([...shown.current, item]);
        setNewText("");
        setReveal({ key: "add", part: "field" });
      } catch (error) {
        setAddError(saveFailure(error));
        setReveal({ key: "add", part: "message" });
      } finally {
        setBusy("add", false);
      }
    });
  }

  function cancel(id: number) {
    setDrafts((all) => without(all, id));
    setErrors((all) => without(all, id));
  }

  function save(item: PresessionItem) {
    const draft = drafts[item.id];
    if (draft === undefined || sending.has(item.id)) {
      return;
    }
    const problem = problemWith(draft);
    if (problem) {
      setErrors((all) => ({ ...all, [item.id]: problem }));
      setReveal({ key: item.id, part: "message" });
      return;
    }
    if (draft.trim() === item.text) {
      cancel(item.id);
      return;
    }
    setErrors((all) => without(all, item.id));
    setBusy(item.id, true);
    enqueue(async () => {
      try {
        const saved = await changePresessionItem(item.id, draft.trim());
        const replace = (other: PresessionItem) => (other.id === saved.id ? saved : other);
        show(shown.current.map(replace));
        cancel(item.id);
      } catch (error) {
        setErrors((all) => ({ ...all, [item.id]: saveFailure(error) }));
        setReveal({ key: item.id, part: "message" });
      } finally {
        setBusy(item.id, false);
      }
    });
  }

  function remove(id: number) {
    if (sending.has(id)) {
      return;
    }
    setErrors((all) => without(all, id));
    setBusy(id, true);
    enqueue(async () => {
      try {
        await deletePresessionItem(id);
      } catch (error) {
        // Already gone, from another window: the row goes too.
        if (!(error instanceof ApiError && error.status === 404)) {
          setErrors((all) => ({ ...all, [id]: NOT_REMOVED }));
          setReveal({ key: id, part: "message" });
          return;
        }
      } finally {
        setBusy(id, false);
      }
      const index = shown.current.findIndex((item) => item.id === id);
      const focused = document.activeElement;
      // Focus moves only if the owner hasn't gone elsewhere in the meantime.
      const hadFocus =
        focused === document.body || rowsRef.current?.children[index]?.contains(focused);
      const keep = (item: PresessionItem) => item.id !== id;
      show(shown.current.filter(keep));
      cancel(id);
      if (hadFocus) {
        setFocusRow({ index });
      }
    });
  }

  return (
    <section className="card checklist" aria-labelledby={headingId}>
      <h2 id={headingId} className="tile-label">
        Checklist
      </h2>
      {items === null && !loadFailed && <p>Loading…</p>}
      {items === null && loadFailed && (
        <>
          <p role="status">Couldn't load the checklist.</p>
          <Button size="small" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </Button>
        </>
      )}
      {items !== null && (
        <>
          {items.length === 0 && (
            <p>No items yet. The timer starts without a checklist.</p>
          )}
          <ol ref={rowsRef} className="list-editor-rows">
            {items.map((item, index) => {
              const name = `item ${index + 1}`;
              const draft = drafts[item.id];
              return (
                <li key={item.id} className="list-editor-row">
                  <div className="list-editor-item">
                    <div>
                      <TextField
                        label={`Item ${index + 1}`}
                        value={draft ?? item.text}
                        error={errors[item.id]}
                        readOnly={sending.has(item.id)}
                        onChange={(text) => {
                          setDrafts((all) => ({ ...all, [item.id]: text }));
                          setErrors((all) => without(all, item.id));
                          setReveal({ key: item.id, part: "unsaved" });
                        }}
                        onKeyDown={(event) => {
                          if (isFreshEnter(event)) {
                            event.preventDefault();
                            save(item);
                          } else if (event.key === "Escape" && !sending.has(item.id)) {
                            event.preventDefault();
                            cancel(item.id);
                          }
                        }}
                      />
                      {draft !== undefined && draft !== item.text && (
                        <p className="checklist-unsaved">Not saved. Enter saves, Esc cancels.</p>
                      )}
                    </div>
                  </div>
                  <div className="list-editor-controls">
                    <Button size="small" aria-label={`Remove ${name}`} onClick={() => remove(item.id)}>
                      Remove
                    </Button>
                  </div>
                </li>
              );
            })}
          </ol>
          <form className="checklist-add" onSubmit={add} noValidate>
            <TextField
              ref={addRef}
              label="Add an item"
              value={newText}
              error={addError}
              readOnly={sending.has("add")}
              onChange={(text) => {
                setNewText(text);
                setAddError(undefined);
              }}
              onKeyDown={(event) => {
                // A held Enter would submit again and again.
                if (event.key === "Enter" && !isFreshEnter(event)) {
                  event.preventDefault();
                }
              }}
            />
            <Button size="small" type="submit">
              Add
            </Button>
          </form>
        </>
      )}
    </section>
  );
}
