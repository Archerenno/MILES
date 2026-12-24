import { shouldIgnoreKey, type KeyLike } from "../actions/shortcuts";

/** One option of a short numbered list. Its digit is its position, starting at 1. */
export interface Choice<T extends string = string> {
  value: T;
  label: string;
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
