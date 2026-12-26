import { apiFetch, apiWrite } from "./client";

/** A stored note. `sent_at`, `issue_number` and `issue_url` are set together. */
export interface FeedbackNote {
  id: number;
  text: string;
  section: string | null;
  created_at: string;
  sent_at: string | null;
  issue_number: number | null;
  issue_url: string | null;
  /** Why the last send didn't work: a code from `miles.feedback.github`. */
  failure_code: string | null;
}

export interface NewFeedbackNote {
  text: string;
  section: string | null;
  /** Saving again with the same token stores nothing new. */
  client_token: string;
}

/** Newest first. */
export function getNotes(signal?: AbortSignal): Promise<{ notes: FeedbackNote[] }> {
  return apiFetch("/feedback", { signal });
}

/** Stores a note. Nothing is sent. */
export function saveNote(note: NewFeedbackNote): Promise<FeedbackNote> {
  return apiWrite("POST", "/feedback", note);
}

/** Makes the public GitHub issue. A note that has one is returned as it is. */
export function sendNote(id: number): Promise<FeedbackNote> {
  return apiWrite("POST", `/feedback/${id}/send`, {});
}
