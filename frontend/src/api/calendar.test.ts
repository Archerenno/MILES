import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getEvents, getStatus, refresh, signInToGoogle } from "./calendar";
import { ApiError } from "./client";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function answer(body: unknown, status = 200) {
  fetchMock.mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

function sentRequest() {
  expect(fetchMock).toHaveBeenCalledOnce();
  const [url, init] = fetchMock.mock.calls[0]!;
  return { url, init, headers: new Headers(init?.headers) };
}

describe("calendar API", () => {
  it("gets the events of a range of days", async () => {
    const body = { today: "2031-04-01", start: "2031-03-31", end: "2031-04-07", events: [] };
    answer(body);
    const { signal } = new AbortController();

    await expect(getEvents("2031-03-31", "2031-04-07", signal)).resolves.toEqual(body);

    const { url, init } = sentRequest();
    expect(url).toBe("/api/calendar/events?start=2031-03-31&end=2031-04-07");
    expect(init?.method).toBeUndefined();
    expect(init?.signal).toBe(signal);
  });

  it("gets the status", async () => {
    answer({ pulling: false });
    const { signal } = new AbortController();

    await expect(getStatus(signal)).resolves.toEqual({ pulling: false });

    const { url, init } = sentRequest();
    expect(url).toBe("/api/calendar/status");
    expect(init?.method).toBeUndefined();
    expect(init?.signal).toBe(signal);
  });

  describe.each([
    ["refresh", refresh, "/api/calendar/refresh"],
    ["signInToGoogle", signInToGoogle, "/api/calendar/google/sign-in"],
  ])("%s", (_name, call, path) => {
    it("posts {} as JSON and returns the 202 answer", async () => {
      answer({ pulling: true, started: true }, 202);
      const { signal } = new AbortController();

      await expect(call(signal)).resolves.toEqual({ pulling: true, started: true });

      const { url, init, headers } = sentRequest();
      expect(url).toBe(path);
      expect(init?.method).toBe("POST");
      expect(init?.body).toBe("{}");
      expect(headers.get("Content-Type")).toBe("application/json");
      expect(init?.signal).toBe(signal);
    });

    it("rejects with the status and code of a refusal", async () => {
      answer({ detail: "Synthetic sentence.", code: "calendar_not_configured" }, 409);

      const error: unknown = await call().catch((reason: unknown) => reason);

      expect(error).toBeInstanceOf(ApiError);
      expect(error).toMatchObject({ status: 409, code: "calendar_not_configured" });
    });
  });
});
