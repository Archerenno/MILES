import { vi } from "vitest";

/**
 * Stubs `fetch` with the shell's timer readout kept apart: its request is never answered and never
 * reaches `others`, so a test's calls and answers are those of what it tests.
 */
export function stubFetchBesideTimer(others: typeof fetch): void {
  vi.stubGlobal("fetch", ((input, init) =>
    input === "/api/timer"
      ? new Promise<Response>(() => {})
      : others(input, init)) satisfies typeof fetch);
}
