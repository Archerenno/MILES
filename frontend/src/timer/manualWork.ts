// The window events around work entered by hand.

/** Asks for the dialog that adds a block. */
export const OPEN_ADD_WORK = "miles:open-add-work";
/** Asks for the dialog that corrects a finished block. */
export const OPEN_CORRECT_WORK = "miles:open-correct-work";
/** Says a block was added or corrected, which changes the hours. */
export const WORK_CHANGED = "miles:work-changed";

export function openAddWork(): void {
  window.dispatchEvent(new Event(OPEN_ADD_WORK));
}

export function openCorrectWork(): void {
  window.dispatchEvent(new Event(OPEN_CORRECT_WORK));
}
