import { useRef, type FocusEvent, type KeyboardEvent } from "react";

/**
 * Makes one press do one thing, however long the key is held. Spread the result on whatever a
 * key press opens or moves focus to, such as a dialog.
 *
 * A repeat is dropped unless this element also saw the key's first press, so holding a key to
 * type still works. A repeated Enter is always dropped outside a textarea, because it would
 * press or submit again. A repeated `Tab`, with or without Shift, is never dropped: it only moves
 * focus, and its first press is normally on an earlier control.
 *
 * The key is forgotten when focus leaves the element, since it can be released elsewhere.
 */
export function useHeldKeyGuard() {
  // Only the key pressed last repeats, so one is enough to remember.
  const pressedHere = useRef<string | null>(null);

  function onKeyDownCapture(event: KeyboardEvent) {
    // `code` stays the same when Shift or another modifier changes during the hold.
    const key = event.code || event.key;
    if (!event.repeat) {
      pressedHere.current = key;
      return;
    }
    if (event.key === "Tab") {
      return;
    }
    const pressesAgain = event.key === "Enter" && !(event.target instanceof HTMLTextAreaElement);
    if (pressesAgain || key !== pressedHere.current) {
      event.preventDefault();
    }
  }

  function onBlurCapture(event: FocusEvent) {
    // Focus moving between the element's own controls isn't leaving it.
    if (!event.currentTarget.contains(event.relatedTarget)) {
      pressedHere.current = null;
    }
  }

  return { onKeyDownCapture, onBlurCapture };
}
