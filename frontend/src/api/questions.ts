import { apiFetch, apiWrite } from "./client";

export interface Choice {
  /** The position in the list, from 1. */
  number: number;
  value: string;
  label: string;
}

export interface Question {
  id: number;
  source: string;
  prompt: string;
  kind: "choice" | "free_text";
  choices: Choice[] | null;
  default_value: string | null;
  expires_at: string | null;
  status: "pending" | "answered" | "timed_out";
  answer_value: string | null;
  /** What the owner typed. Null after a timeout. */
  answer_text: string | null;
  answered_by: "owner" | "default" | null;
  resolved_at: string | null;
  created_at: string;
  /** The choice that is the outcome. */
  matched_choice: Choice | null;
}

export interface QuestionList {
  /** Oldest first. */
  questions: Question[];
  truncated: boolean;
}

export function listPendingQuestions(signal?: AbortSignal): Promise<QuestionList> {
  return apiFetch<QuestionList>("/questions?status=pending", { signal });
}

/** Every question raised at or after `since`, whatever its status. */
export function listQuestionsSince(since: string, signal?: AbortSignal): Promise<QuestionList> {
  return apiFetch<QuestionList>(`/questions?${new URLSearchParams({ since })}`, { signal });
}

export function getQuestion(id: number, signal?: AbortSignal): Promise<Question> {
  return apiFetch<Question>(`/questions/${id}`, { signal });
}

/** `text` is what the owner typed, as is: the server does the matching. */
export function answerQuestion(id: number, text: string): Promise<Question> {
  return apiWrite<Question>("POST", `/questions/${id}/answer`, { text });
}
