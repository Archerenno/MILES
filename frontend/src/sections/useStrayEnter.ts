import { useEffect, useRef, type KeyboardEvent, type RefObject } from "react";

/** How soon after an Enter elsewhere a second one is still the same press, doubled. */
const DOUBLED_MS = 500;

const MODIFIERS = new Set(["Control", "Shift", "Alt", "Meta"]);

/**
 * Enter starts a new line in `box`, so one meant for something else must not land there: an
 * Enter still held from a choice, a button or Ctrl+Enter, or the second of a quick double
 * press whose first was outside the box. Anything else done in the box ends the wait.
 */
export function useStrayEnter(box: RefObject<HTMLTextAreaElement | null>) {
  /** When Enter was last pressed outside the box, with nothing done in the box since. */
  const elsewhere = useRef(-DOUBLED_MS);
  /** The Enter now down was first pressed in the box, to start a line. */
  const own = useRef(false);

  useEffect(() => {
    function note(event: globalThis.KeyboardEvent) {
      if (event.key === "Enter" && !event.repeat && event.target !== box.current) {
        elsewhere.current = performance.now();
      }
    }
    // Before anything acts on the key and moves the focus.
    window.addEventListener("keydown", note, true);
    return () => window.removeEventListener("keydown", note, true);
  }, [box]);

  const acted = () => {
    elsewhere.current = -DOUBLED_MS;
  };

  return {
    /** For every key in the box. True for an Enter that must not add a line. */
    isStray(event: KeyboardEvent): boolean {
      if (event.key !== "Enter") {
        if (!MODIFIERS.has(event.key)) {
          acted();
        }
        return false;
      }
      const plain = !(event.ctrlKey || event.altKey || event.metaKey || event.shiftKey);
      // An Enter with a modifier, and one that ends composing, are left as they are.
      const left = !plain || event.nativeEvent.isComposing;
      const stray =
        !left &&
        (event.repeat ? !own.current : performance.now() - elsewhere.current < DOUBLED_MS);
      if (!event.repeat) {
        // The repeats of a stray press are as stray as it is.
        own.current = plain && !stray;
      }
      return stray;
    },
    /** The box was clicked, or its text changed. */
    acted,
    /** The focus left the box, so an Enter held on its return began elsewhere. */
    left: () => {
      own.current = false;
    },
  };
}
