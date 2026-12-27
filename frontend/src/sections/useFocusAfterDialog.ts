import { useEffect, useRef } from "react";

/**
 * A dialog opened from the text box can't give the focus back once a question has switched the
 * box off. Calls `focus` when a dialog closes and leaves the focus where no key does anything.
 * A control that has it, and a dialog that is still open, keep it.
 */
export function useFocusAfterDialog(focus: () => void) {
  const latest = useRef(focus);
  latest.current = focus;

  useEffect(() => {
    let timer: number | undefined;

    function check() {
      const active = document.activeElement;
      // Nothing has it, or it is still on a control of the dialog that closed. It can't be on
      // the switched-off box: a disabled box refuses it.
      const nowhere =
        !active || active === document.body || active.closest("dialog:not([open])") !== null;
      if (nowhere && !document.querySelector("dialog[open]")) {
        latest.current();
      }
    }

    // Watched, not the `close` event: a dialog can be removed before that fires.
    const observer = new MutationObserver((records) => {
      if (records.some(({ target }) => target instanceof HTMLDialogElement && !target.open)) {
        // Later, so that whoever closed it has had their say, and may have opened another.
        window.clearTimeout(timer);
        timer = window.setTimeout(check);
      }
    });
    observer.observe(document.body, { subtree: true, attributeFilter: ["open"] });
    return () => {
      observer.disconnect();
      window.clearTimeout(timer);
    };
  }, []);
}
