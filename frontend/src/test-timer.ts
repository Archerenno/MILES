import { vi } from "vitest";

/**
 * Stubs `fetch` with the shell's timer readout and parking card kept apart: their requests are never
 * answered and never reach `others`, so a test's calls and answers are those of what it tests.
 */
export function stubFetchBesideTimer(others: typeof fetch): void {
  vi.stubGlobal("fetch", ((input, init) =>
    input === "/api/timer" || input === "/api/parking"
      ? new Promise<Response>(() => {})
      : others(input, init)) satisfies typeof fetch);
}
