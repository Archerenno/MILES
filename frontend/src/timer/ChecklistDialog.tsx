// The checklist shown before a work block. Ticking is for the owner's eyes: nothing keeps it.

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import type { PresessionItem } from "../api/presession";
import { Checkbox } from "../forms/fields";

interface ChecklistDialogProps {
  items: readonly PresessionItem[];
  /** The list was confirmed, and the dialog then closes. A second call must do no harm. */
  onConfirm: () => void;
  onClose: () => void;
}

/** Keys that may repeat. Any other held key is left over, or would tick or confirm again. */
const REPEATABLE = /^(Arrow|Tab$)/;

const STEPS: Record<string, number> = {
  ArrowUp: -1,
  ArrowLeft: -1,
  ArrowDown: 1,
  ArrowRight: 1,
};

/** How soon after the Enter that closed the dialog a second one is still the same press. */
const DOUBLED_MS = 500;

const MODIFIERS = new Set(["Control", "Shift", "Alt", "Meta"]);

/**
 * The browser gives focus back as the dialog closes, so the rest of that Enter, or a quick second
 * one, would press whatever opened it, such as a button that removes an item. Drops them. Anything
 * else done ends the wait, which outlives the dialog.
 */
function swallowStrayEnter() {
  const closedAt = performance.now();

  function onKeyDown(event: globalThis.KeyboardEvent) {
    if (event.key === "Enter" && (event.repeat || performance.now() - closedAt < DOUBLED_MS)) {
      event.preventDefault();
      event.stopPropagation();
    } else if (!MODIFIERS.has(event.key)) {
      stop();
    }
  }

  function stop() {
    window.removeEventListener("keydown", onKeyDown, true);
    window.removeEventListener("pointerdown", stop, true);
  }

  // Capture: before the element with focus, or anything on the page, acts on the key.
  window.addEventListener("keydown", onKeyDown, true);
  window.addEventListener("pointerdown", stop, true);
}

/** Mounted only while open, so each opening starts unticked. The browser gives focus back. */
export function ChecklistDialog({ items, onConfirm, onClose }: ChecklistDialogProps) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const [ticked, setTicked] = useState<ReadonlySet<number>>(new Set());

  useEffect(() => {
    // StrictMode runs this twice.
    if (!dialog.current?.open) {
      dialog.current?.showModal();
      // Chrome would pick the scrolling list itself, where Space scrolls and ticks nothing.
      dialog.current?.querySelector("input")?.focus();
    }
  }, []);

  function confirm() {
    onConfirm();
    dialog.current?.close();
  }

  /** Focuses the next or previous box, stopping at the ends. */
  function move(step: number) {
    const boxes = [...dialog.current!.querySelectorAll<HTMLInputElement>("input")];
    const from = boxes.indexOf(document.activeElement as HTMLInputElement);
    // From a button, up goes to the last item and down to the first.
    const to = from === -1 ? (step > 0 ? 0 : boxes.length - 1) : from + step;
    boxes[Math.max(0, Math.min(boxes.length - 1, to))]?.focus();
  }

  function onKeyDown(event: KeyboardEvent) {
    const plain = !event.ctrlKey && !event.altKey && !event.metaKey;
    // The dialog is modal: its plain keys aren't for anything listening on the page.
    if (plain) {
      event.stopPropagation();
    }
    if (event.repeat && !REPEATABLE.test(event.key)) {
      event.preventDefault();
      return;
    }
    // Every Enter in here closes the dialog: from a box below, or by pressing a button.
    if (event.key === "Enter") {
      swallowStrayEnter();
    }
    const step = STEPS[event.key];
    if (plain && step !== undefined) {
      event.preventDefault();
      move(step);
    } else if (event.key === "Enter" && !(event.target instanceof HTMLButtonElement)) {
      // A button does its own thing with Enter.
      event.preventDefault();
      confirm();
    }
  }

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby={`${id}-title`}
      onClose={onClose}
      onKeyDown={onKeyDown}
    >
      <div className="dialog-body">
        <h2 id={`${id}-title`}>Before you start</h2>
        {/* Not a Tab stop of its own: the boxes are. */}
        <div
          className="presession-list"
          tabIndex={-1}
          // The browser scrolls only as far as the box, cutting off its outline and long text.
          onFocus={(event) => {
            if (event.target instanceof HTMLInputElement) {
              event.target.parentElement?.scrollIntoView?.({ block: "nearest" });
            }
          }}
        >
          {items.map((item) => (
            <Checkbox
              key={item.id}
              label={item.text}
              checked={ticked.has(item.id)}
              onChange={(checked) =>
                setTicked((last) => {
                  const next = new Set(last);
                  if (checked) {
                    next.add(item.id);
                  } else {
                    next.delete(item.id);
                  }
                  return next;
                })
              }
            />
          ))}
        </div>
        <div className="dialog-actions">
          <button type="button" className="button button-main" onClick={confirm}>
            Start <kbd className="button-key">Enter</kbd>
          </button>
          <button type="button" className="button" onClick={() => dialog.current?.close()}>
            Cancel <kbd className="button-key">Esc</kbd>
          </button>
        </div>
      </div>
    </dialog>
  );
}
