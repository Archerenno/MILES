import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiFetch } from "./client";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("apiFetch", () => {
  it("requests a relative /api URL and returns the parsed JSON", async () => {
    const body = { name: "MILES" };
    fetchMock.mockResolvedValue(new Response(JSON.stringify(body), { status: 200 }));

    await expect(apiFetch<{ name: string }>("/health")).resolves.toEqual(body);

    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/health");
  });

  it("passes the request options to fetch", async () => {
    fetchMock.mockResolvedValue(new Response("{}", { status: 200 }));
    const init = { signal: new AbortController().signal };

    await apiFetch("/health", init);

    expect(fetchMock).toHaveBeenCalledWith("/api/health", init);
  });

  it.each([404, 500])("throws an ApiError carrying the status on a %i", async (status) => {
    fetchMock.mockResolvedValue(new Response("{}", { status }));

    const error: unknown = await apiFetch("/health").catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ name: "ApiError", status });
  });

  it("surfaces a network failure as fetch's own error, not an ApiError", async () => {
    const failure = new TypeError("Failed to fetch");
    fetchMock.mockRejectedValue(failure);

    const error: unknown = await apiFetch("/health").catch((reason: unknown) => reason);

    expect(error).toBe(failure);
    expect(error).not.toBeInstanceOf(ApiError);
  });
});
