/** The window event that asks the lapse log to open. */
export const OPEN_LAPSE_LOG = "miles:open-lapse-log";

/** Opens the lapse log. Only ever on the owner's own request. */
export function openLapseLog(): void {
  window.dispatchEvent(new Event(OPEN_LAPSE_LOG));
}
