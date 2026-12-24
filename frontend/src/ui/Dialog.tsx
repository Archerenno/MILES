import {
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  useId,
  useLayoutEffect,
  useRef,
} from "react";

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
 * returns to where it was. `Tab` stays inside, and plain keys don't reach the page.
 */
export function Dialog({ title, onClose, initialFocus, children }: DialogProps) {
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const latestClose = useRef(onClose);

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
    initialFocus?.current?.focus();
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
    if (event.key === "Tab") wrapFocus(event);
  }

  return (
    <dialog ref={dialog} className="dialog" aria-labelledby={titleId} onKeyDown={onKeyDown}>
      <div className="dialog-body">
        <h2 id={titleId}>{title}</h2>
        {children}
      </div>
    </dialog>
  );
}

const CONTROLS = "a[href], button, input, select, textarea, [tabindex]";

/** A group of radios is one `Tab` stop. */
function sameStop(a: Element | null, b: Element) {
  return (
    a === b ||
    (a instanceof HTMLInputElement &&
      b instanceof HTMLInputElement &&
      a.type === "radio" &&
      b.type === "radio" &&
      a.name !== "" &&
      a.name === b.name)
  );
}

// The browser lets `Tab` leave a modal dialog for its own toolbar, so the ends are joined here.
function wrapFocus(event: KeyboardEvent<HTMLDialogElement>) {
  const dialog = event.currentTarget;
  const controls = [...dialog.querySelectorAll<HTMLElement>(CONTROLS)].filter(
    (control) =>
      control.tabIndex >= 0 && !control.matches(":disabled") && !control.closest("[hidden]"),
  );
  // In a radio group with a choice, only the choice is reached by `Tab`.
  const stops = controls.filter(
    (control) =>
      !controls.some(
        (other) =>
          other !== control && sameStop(control, other) && (other as HTMLInputElement).checked,
      ),
  );
  const first = stops[0];
  const last = stops[stops.length - 1];
  if (!first || !last) {
    event.preventDefault();
    return;
  }
  const [edge, next] = event.shiftKey ? [first, last] : [last, first];
  const active = document.activeElement;
  // The dialog itself has focus after a click on its text.
  if (active === dialog || sameStop(active, edge)) {
    event.preventDefault();
    next.focus();
  }
}
