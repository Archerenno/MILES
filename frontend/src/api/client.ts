/** One entry of a 422 answer: `loc` is a path into the request's JSON. */
export interface ApiErrorItem {
  loc: readonly (string | number)[];
  msg: string;
  type: string;
}

/**
 * The backend answered with a non-2xx status.
 * `code`, `detail` and `errors` are set only from the MILES error body `{detail, code, errors?}`.
 * `message` never holds text from the body, so none reaches a console or stack trace.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly detail?: string;
  readonly errors?: readonly ApiErrorItem[];

  constructor(status: number, body?: unknown) {
    super(`Request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
    if (isRecord(body) && typeof body.detail === "string" && typeof body.code === "string") {
      this.detail = body.detail;
      this.code = body.code;
      this.errors = readErrorItems(body.errors);
    }
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

/** All entries or none, so a partial list is never shown as if it were complete. */
function readErrorItems(value: unknown): ApiErrorItem[] | undefined {
  if (!Array.isArray(value)) {
    return undefined;
  }
  const items: ApiErrorItem[] = [];
  for (const entry of value as unknown[]) {
    if (
      !isRecord(entry) ||
      !isLocation(entry.loc) ||
      typeof entry.msg !== "string" ||
      typeof entry.type !== "string"
    ) {
      return undefined;
    }
    // Copied key by key: FastAPI's own entries also carry the rejected input.
    items.push({ loc: entry.loc, msg: entry.msg, type: entry.type });
  }
  return items;
}

function isLocation(value: unknown): value is (string | number)[] {
  return (
    Array.isArray(value) &&
    value.every((part) => typeof part === "string" || typeof part === "number")
  );
}

/** The parsed error body, or undefined when it can't be read or isn't JSON. Never throws. */
async function readErrorBody(response: Response): Promise<unknown> {
  try {
    return JSON.parse(await response.text());
  } catch {
    return undefined;
  }
}

/**
 * The one way to call the backend. `path` starts with "/" and is relative to /api, e.g. "/health".
 * Throws ApiError on a non-2xx status. A network failure reaches the caller as fetch's own error.
 */
export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) {
    throw new ApiError(response.status, await readErrorBody(response));
  }
  return (await response.json()) as T;
}

export type WriteMethod = "POST" | "PUT" | "PATCH" | "DELETE";

/**
 * A write to the backend. Sends `body` as JSON unless it's undefined. Otherwise the same as
 * `apiFetch`, so the answer must be JSON too.
 */
export function apiWrite<T>(
  method: WriteMethod,
  path: string,
  body?: unknown,
  init?: Omit<RequestInit, "method" | "body">,
): Promise<T> {
  if (body === undefined) {
    return apiFetch<T>(path, { ...init, method });
  }
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  return apiFetch<T>(path, { ...init, method, headers, body: JSON.stringify(body) });
}
