import {
  type KeyboardEvent,
  type ReactNode,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import { Button } from "./Button";

interface ListEditorProps<T> {
  /** Names the list; shown above it. */
  label: string;
  /** Singular noun for the buttons' names, e.g. "item". */
  itemLabel: string;
  items: readonly T[];
  /** A stable key for each item, never its index: a moved row must keep its DOM and focus. */
  getKey: (item: T) => string;
  createItem: () => T;
  renderItem: (item: T, onItemChange: (item: T) => void, index: number) => ReactNode;
  onChange: (items: T[]) => void;
}

/** What gets focus once the parent has rendered the changed items. */
type FocusTarget =
  | { kind: "element"; element: Element | null }
  | { kind: "added"; key: string }
  | { kind: "removed"; index: number };

/** The row's own fields come before its buttons, so a row without fields gives "move up". */
function focusFirstControl(row: Element) {
  row
    .querySelector<HTMLElement>(":is(input, select, textarea, button):not(:disabled)")
    ?.focus();
}

/**
 * Edits an ordered list. Alt+Up and Alt+Down move the innermost row that holds focus.
 * The parent owns the items and must apply `onChange` in the same event.
 */
export function ListEditor<T>({
  label,
  itemLabel,
  items,
  getKey,
  createItem,
  renderItem,
  onChange,
}: ListEditorProps<T>) {
  const labelId = useId();
  const rowsRef = useRef<HTMLOListElement>(null);
  const addRef = useRef<HTMLButtonElement>(null);
  const [focusTarget, setFocusTarget] = useState<FocusTarget | null>(null);

  // Set together with the parent's items, so this runs when the changed rows are in the DOM. It
  // runs once for each action, so a later render never moves focus.
  useLayoutEffect(() => {
    if (focusTarget === null) {
      return;
    }
    if (focusTarget.kind === "element") {
      const { element } = focusTarget;
      if (element instanceof HTMLElement) {
        // A browser can drop focus when React moves the row's DOM node.
        if (element !== document.activeElement) {
          element.focus();
        }
        // Keeping focus doesn't scroll, so a row could move out of sight. jsdom has no scrolling.
        element.scrollIntoView?.({ block: "nearest" });
      }
      return;
    }
    const index =
      focusTarget.kind === "added"
        ? items.findIndex((item) => getKey(item) === focusTarget.key)
        : focusTarget.index;
    const row = rowsRef.current?.children[index];
    if (row) {
      focusFirstControl(row);
    } else {
      addRef.current?.focus();
    }
  }, [focusTarget]);

  function add() {
    const item = createItem();
    onChange([...items, item]);
    setFocusTarget({ kind: "added", key: getKey(item) });
  }

  function remove(index: number) {
    onChange(items.filter((_, position) => position !== index));
    setFocusTarget({ kind: "removed", index });
  }

  function move(from: number, to: number) {
    if (to < 0 || to >= items.length) {
      return;
    }
    const moved = [...items];
    moved.splice(to, 0, ...moved.splice(from, 1));
    onChange(moved);
    setFocusTarget({ kind: "element", element: document.activeElement });
  }

  function handleKeyDown(event: KeyboardEvent, index: number) {
    const { key, altKey, ctrlKey, shiftKey, metaKey } = event;
    if (!altKey || ctrlKey || shiftKey || metaKey || (key !== "ArrowUp" && key !== "ArrowDown")) {
      return;
    }
    // Also at the edge: the key must never step a number, open a select or move an outer row.
    event.preventDefault();
    event.stopPropagation();
    move(index, key === "ArrowUp" ? index - 1 : index + 1);
  }

  return (
    <div className="list-editor" role="group" aria-labelledby={labelId}>
      <div id={labelId} className="list-editor-label">
        {label}
      </div>
      <ol ref={rowsRef} className="list-editor-rows">
        {items.map((item, index) => {
          const name = `${itemLabel} ${index + 1}`;
          return (
            <li
              key={getKey(item)}
              className="list-editor-row"
              onKeyDown={(event) => handleKeyDown(event, index)}
            >
              <div className="list-editor-item">
                {renderItem(
                  item,
                  (changed) =>
                    onChange(items.map((other, position) => (position === index ? changed : other))),
                  index,
                )}
              </div>
              {/* aria-disabled, not disabled: a row that reaches the edge must keep focus. */}
              <div className="list-editor-controls">
                <Button
                  size="small"
                  aria-label={`Move ${name} up`}
                  aria-disabled={index === 0 ? true : undefined}
                  onClick={() => move(index, index - 1)}
                >
                  Up
                </Button>
                <Button
                  size="small"
                  aria-label={`Move ${name} down`}
                  aria-disabled={index === items.length - 1 ? true : undefined}
                  onClick={() => move(index, index + 1)}
                >
                  Down
                </Button>
                <Button size="small" aria-label={`Remove ${name}`} onClick={() => remove(index)}>
                  Remove
                </Button>
              </div>
            </li>
          );
        })}
      </ol>
      <Button ref={addRef} size="small" onClick={add}>
        Add {itemLabel}
      </Button>
    </div>
  );
}
