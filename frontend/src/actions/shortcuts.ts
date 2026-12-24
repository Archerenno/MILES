/** The keys of one shortcut. `key` is the event's `key`: a letter in lower case, or "?". */
export interface Shortcut {
  key: string;
  ctrl?: boolean;
  alt?: boolean;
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
 * True when `event` is the shortcut. One without Ctrl or Alt is a plain key, and is ignored
 * while typing. A letter doesn't match with Shift held; a character such as "?" may need it.
 */
export function matchesShortcut(shortcut: Shortcut, event: KeyLike & { shiftKey: boolean }): boolean {
  const { key, ctrl = false, alt = false } = shortcut;
  // Lower-cased for Caps Lock.
  if (event.key.toLowerCase() !== key || (event.shiftKey && /^[a-z]$/.test(key))) {
    return false;
  }
  if (!ctrl && !alt) {
    return !shouldIgnoreKey(event);
  }
  // Both are checked exactly: AltGr arrives as Ctrl and Alt together.
  return event.ctrlKey === ctrl && event.altKey === alt && !event.metaKey;
}

/** "Ctrl K", "L" or "?", as shown to the owner. */
export function formatShortcut({ key, ctrl, alt }: Shortcut): string {
  return [ctrl && "Ctrl", alt && "Alt", key.length === 1 ? key.toUpperCase() : key]
    .filter(Boolean)
    .join(" ");
}

interface Scoped {
  id: string;
  shortcut?: Shortcut;
  section?: string;
}

/**
 * The ids of each pair of actions that claim the same shortcut where both are live: two global
 * ones, two of one section, or a global one and a section's.
 */
export function shortcutClashes(actions: readonly Scoped[]): [string, string][] {
  const clashes: [string, string][] = [];
  actions.forEach((first, index) => {
    for (const second of actions.slice(index + 1)) {
      if (
        first.shortcut &&
        second.shortcut &&
        formatShortcut(first.shortcut) === formatShortcut(second.shortcut) &&
        (!first.section || !second.section || first.section === second.section)
      ) {
        clashes.push([first.id, second.id]);
      }
    }
  });
  return clashes;
}
