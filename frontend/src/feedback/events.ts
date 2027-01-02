/** The window event that asks the feedback dialog to open. */
export const OPEN_FEEDBACK = "miles:open-feedback";

/** The window event that says a note was saved or sent. */
export const FEEDBACK_CHANGED = "miles:feedback-changed";

export function openFeedback(): void {
  window.dispatchEvent(new Event(OPEN_FEEDBACK));
}

export function announceFeedbackChange(): void {
  window.dispatchEvent(new Event(FEEDBACK_CHANGED));
}
