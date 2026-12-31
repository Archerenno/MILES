// The window events that tie the parking card to the action registry and the timer.

export const OPEN_PARK = "miles:open-park";
/** The timer's state has arrived, so the card should load again. */
export const PARKING_CHANGED = "miles:parking-changed";
/** A line for the card to show in the attention colour, in `detail`; null clears it. */
export const PARKING_NOTICE = "miles:parking-notice";

export function openPark(): void {
  window.dispatchEvent(new Event(OPEN_PARK));
}

export function parkingChanged(): void {
  window.dispatchEvent(new Event(PARKING_CHANGED));
}

export function parkingNotice(text: string | null): void {
  window.dispatchEvent(new CustomEvent<string | null>(PARKING_NOTICE, { detail: text }));
}
