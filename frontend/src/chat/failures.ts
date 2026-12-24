import type { FailureCode } from "../api/chat";

/** Why there is no reply, in plain words. Also used for a retry the server refuses. */
const REASONS: Record<FailureCode | "reply_in_progress", string> = {
  ai_auth_failed: "Claude didn't accept the API key. Check MILES_ANTHROPIC_API_KEY, then restart MILES.",
  ai_rate_limited: "Claude is limiting requests. Wait a minute, then try again.",
  ai_unreachable: "Claude couldn't be reached. Check your internet connection.",
  ai_rejected: "Claude rejected the request.",
  interrupted: "MILES was closed before the reply arrived.",
  budget_hard_stop: "This month's Claude budget is used up.",
  no_api_key: "MILES has no usable Claude API key. Check MILES_ANTHROPIC_API_KEY, then restart MILES.",
  internal_error: "Something went wrong inside MILES.",
  reply_in_progress: "MILES is still answering another message.",
};

/** The reason for `code`, or undefined for a code with no wording. */
export function reasonFor(code: string | null | undefined): string | undefined {
  return code && Object.hasOwn(REASONS, code) ? REASONS[code as keyof typeof REASONS] : undefined;
}
