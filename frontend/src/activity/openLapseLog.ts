/** The window event that asks the lapse log to open. */
export const OPEN_LAPSE_LOG = "miles:open-lapse-log";

/** The window event that says a lapse was stored, which can change the hours. */
export const LAPSE_LOGGED = "miles:lapse-logged";

/** Opens the lapse log. Only ever on the owner's own request. */
export function openLapseLog(): void {
  window.dispatchEvent(new Event(OPEN_LAPSE_LOG));
}
