import {
  type FocusEvent,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  useId,
  useLayoutEffect,
  useRef,
} from "react";

import { useHeldKeyGuard } from "./useHeldKeyGuard";

interface DialogProps {
  /** The heading, which also names the dialog. */
  title: string;
  /** Called when `Esc` or the browser closed it. Stop rendering the dialog here. */
  onClose: () => void;
  /** The control to focus on opening, instead of the first one. A confirmation gives its cancel. */
  initialFocus?: RefObject<HTMLElement | null>;
  children: ReactNode;
}

/**
 * The browser's modal `<dialog>`, open for as long as it is mounted. However it goes away, focus
 * returns to where it was. `Tab` stays inside, plain keys don't reach the page, and a held
 * `Enter` doesn't press what it opens on.
 */
export function Dialog({ title, onClose, initialFocus, children }: DialogProps) {
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const latestClose = useRef(onClose);
  const guardHeldKeys = useHeldKeyGuard();

  useLayoutEffect(() => {
    latestClose.current = onClose;
  });

  // A layout effect, so that `close()` runs while the element is still in the page: only then does
  // the browser give focus back.
  useLayoutEffect(() => {
    const element = dialog.current!;
    // `close` arrives late. StrictMode closes and reopens, and that one must not count.
    const closed = () => {
      if (!element.open) latestClose.current();
    };
    element.showModal();
    // Said outright, because the browser would start on the guard before the first control.
    (initialFocus?.current ?? tabStops(element)[0])?.focus();
    element.addEventListener("close", closed);
    return () => {
      element.removeEventListener("close", closed);
      element.close();
    };
    // Where focus starts matters only on opening.
  }, []);

  function onKeyDown(event: KeyboardEvent<HTMLDialogElement>) {
    if (event.ctrlKey || event.altKey || event.metaKey) return;
    // The dialog is modal: its plain keys aren't for anything listening on the page.
    event.stopPropagation();
    if (event.key !== "Tab") return;
    // The dialog itself has focus after a click on its text, which is outside the guards.
    const stops = tabStops(event.currentTarget);
    if (event.target === event.currentTarget || stops.length === 0) {
      event.preventDefault();
      stops.at(event.shiftKey ? -1 : 0)?.focus();
    }
  }

  // The browser lets `Tab` leave a modal dialog for its own toolbar. A guard at each end catches
  // focus on the way out and sends it to the other end. Watching the key on the first or last
  // control wouldn't do: a date input moves between its own parts with `Tab`.
  function wrapTo(end: 0 | -1) {
    return (event: FocusEvent) => {
      tabStops(event.currentTarget.parentElement!).at(end)?.focus();
    };
  }

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby={titleId}
      onKeyDown={onKeyDown}
      {...guardHeldKeys}
    >
      <span className="visually-hidden" tabIndex={0} data-guard onFocus={wrapTo(-1)} />
      <div className="dialog-body">
        <h2 id={titleId}>{title}</h2>
        {children}
      </div>
      <span className="visually-hidden" tabIndex={0} data-guard onFocus={wrapTo(0)} />
    </dialog>
  );
}

const CONTROLS = "a[href], button, input, select, textarea, [tabindex]:not([data-guard])";

/** What `Tab` reaches in the dialog, in order. A group of radios with a choice is one stop. */
function tabStops(dialog: Element) {
  const controls = [...dialog.querySelectorAll<HTMLElement>(CONTROLS)].filter(
    (control) =>
      control.tabIndex >= 0 && !control.matches(":disabled") && !control.closest("[hidden]"),
  );
  return controls.filter(
    (control) =>
      !(control instanceof HTMLInputElement && control.type === "radio" && !control.checked) ||
      !controls.some(
        (other) =>
          other instanceof HTMLInputElement &&
          other.type === "radio" &&
          other.name === control.name &&
          other.checked,
      ),
  );
}
