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
