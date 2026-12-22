/** One option of a short numbered list. Its digit is its position, starting at 1. */
export interface Choice<T extends string = string> {
  value: T;
  label: string;
}

/** The parts of a key event the helpers read. Both React's and the DOM's event fit. */
export interface KeyLike {
  key: string;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
  target: EventTarget | null;
}

/** Inputs that take no typed text. Every other type, also date and number, does. */
const NON_TEXT_INPUTS: ReadonlySet<string> = new Set([
  "radio",
  "checkbox",
  "button",
  "submit",
  "reset",
  "image",
  "range",
  "color",
  "file",
]);

/**
 * True when a plain key isn't meant as a shortcut: a modifier is held, or the
 * key goes to something that takes typing. Shift alone doesn't count.
 */
export function shouldIgnoreKey(event: KeyLike): boolean {
  if (event.ctrlKey || event.altKey || event.metaKey) {
    return true;
  }
  const { target } = event;
  if (!(target instanceof Element)) {
    return false;
  }
  if (target instanceof HTMLInputElement) {
    return !NON_TEXT_INPUTS.has(target.type);
  }
  if (target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement) {
    return true;
  }
  // Not isContentEditable: jsdom doesn't implement it.
  const editable = target.closest("[contenteditable]");
  return editable !== null && editable.getAttribute("contenteditable") !== "false";
}

/**
 * A key handler that picks the option whose number is pressed. The parent
 * attaches it where the digits should work; nothing listens by itself.
 */
export function digitHandler<T extends string>(
  options: readonly Choice<T>[],
  onPick: (value: T) => void,
): (event: KeyLike & { preventDefault(): void }) => void {
  return (event) => {
    if (!/^[1-9]$/.test(event.key) || shouldIgnoreKey(event)) {
      return;
    }
    const option = options[Number(event.key) - 1];
    if (option) {
      event.preventDefault();
      onPick(option.value);
    }
  };
}
