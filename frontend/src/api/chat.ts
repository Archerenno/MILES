import { apiFetch, apiWrite } from "./client";

/** The month's Claude spend. Money is in NZ dollars, as strings so nothing is rounded. */
export interface BudgetStatus {
  month: string;
  spend_nzd: string;
  cap_nzd: string;
  percent_used: number;
  state: "normal" | "warning" | "degraded" | "stopped";
  hard_stop: boolean;
}

export interface ChatStatus {
  ai: "ready" | "no_key" | "bad_key";
  document: "loaded" | "missing" | "empty" | "unreadable" | "too_large" | "unsafe_location";
  budget: BudgetStatus;
}

export type FailureCode =
  | "no_api_key"
  | "budget_hard_stop"
  | "interrupted"
  | "internal_error"
  | "ai_auth_failed"
  | "ai_rate_limited"
  | "ai_unreachable"
  | "ai_rejected";

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: "owner" | "miles";
  text: string;
  created_at: string;
  /** Owner messages only, as is `failure_code`. */
  reply_status: "pending" | "answered" | "failed" | null;
  failure_code: FailureCode | null;
  /** MILES messages only, as are the fields below. */
  reply_to_id: number | null;
  advisory: boolean | null;
  outcome: "ok" | "truncated" | "refused" | null;
  context_headings: string[] | null;
  /** Names of the files left out of the reply. */
  skipped_files: string[] | null;
}

export interface Conversation {
  /** Null when there is no conversation yet. */
  conversation_id: number | null;
  /** Oldest first: the newest page only. */
  messages: ChatMessage[];
  older_before: number | null;
}

export interface SendResult {
  owner_message: ChatMessage;
  reply: ChatMessage | null;
  failure_code: FailureCode | null;
  budget: BudgetStatus;
}

/** Messages asked for at a time when reading further back. The server's largest page. */
export const PAGE_SIZE = 50;

export function getChatStatus(signal?: AbortSignal): Promise<ChatStatus> {
  return apiFetch<ChatStatus>("/chat/status", { signal });
}

export function getCurrentConversation(signal?: AbortSignal): Promise<Conversation> {
  return apiFetch<Conversation>("/chat/conversations/current", { signal });
}

/** `clientToken` is new for each message: repeating one never pays for a second reply. */
export function sendMessage(text: string, clientToken: string): Promise<SendResult> {
  return apiWrite<SendResult>("POST", "/chat/messages", { text, client_token: clientToken });
}

/** The page of messages before the message `before`. */
export function getOlderMessages(
  conversationId: number,
  before: number,
  signal?: AbortSignal,
): Promise<Conversation> {
  const query = `before=${before}&limit=${PAGE_SIZE}`;
  return apiFetch<Conversation>(`/chat/conversations/${conversationId}/messages?${query}`, {
    signal,
  });
}

/** Answers a failed owner message again, from the text the server holds. */
export function retryMessage(messageId: number): Promise<SendResult> {
  return apiWrite<SendResult>("POST", `/chat/messages/${messageId}/retry`, {});
}

export interface Parked {
  task: string;
  reason: string;
  /** Dates as YYYY-MM-DD. */
  parked: string;
  comes_back: string;
}

/** Writes a `/park` message to the journal. It is never sent to Claude. */
export function parkTask(text: string): Promise<Parked> {
  return apiWrite<Parked>("POST", "/chat/park", { text });
}

/** Empties the chat. The messages stay saved. */
export function clearChat(): Promise<{ cleared: true }> {
  return apiWrite<{ cleared: true }>("POST", "/chat/conversations", {});
}
