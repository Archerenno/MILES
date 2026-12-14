/** The backend answered with a non-2xx status. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number) {
    super(`Request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * The one way to call the backend. `path` starts with "/" and is relative to /api, e.g. "/health".
 * Throws ApiError on a non-2xx status. A network failure reaches the caller as fetch's own error.
 */
export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) {
    throw new ApiError(response.status);
  }
  return (await response.json()) as T;
}
