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

async function failedCall(body: string | null, status: number): Promise<unknown> {
  fetchMock.mockResolvedValue(new Response(body, { status }));
  return apiFetch("/things").catch((reason: unknown) => reason);
}

function expectNoDetails(error: unknown, status: number) {
  expect(error).toBeInstanceOf(ApiError);
  const { code, detail, errors, status: actual } = error as ApiError;
  expect({ code, detail, errors, status: actual }).toEqual({
    code: undefined,
    detail: undefined,
    errors: undefined,
    status,
  });
}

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

  it("fills code, detail and errors from the MILES body, copying only the known keys", async () => {
    const item = { loc: ["definition", "items", 1, "id"], msg: "Used twice.", type: "duplicate_id" };
    const body = {
      detail: "The definition isn't valid.",
      code: "validation_failed",
      errors: [{ ...item, input: "synthetic input" }],
    };

    const error = await failedCall(JSON.stringify(body), 422);

    expect(error).toBeInstanceOf(ApiError);
    const { status, code, detail, errors } = error as ApiError;
    expect({ status, code, detail }).toEqual({
      status: 422,
      code: "validation_failed",
      detail: "The definition isn't valid.",
    });
    expect(errors).toStrictEqual([item]);
  });

  it("leaves errors undefined when the MILES body has none", async () => {
    const body = { detail: "Changed since you opened it.", code: "stale_write" };

    const error = (await failedCall(JSON.stringify(body), 409)) as ApiError;

    expect(error).toMatchObject({ status: 409, ...body });
    expect(error.errors).toBeUndefined();
  });

  it.each([
    ["not a list", "nope"],
    ["an entry that isn't an object", [null]],
    ["an entry without msg", [{ loc: ["a"], type: "t" }]],
    [
      "one bad loc beside a good entry",
      [
        { loc: ["a"], msg: "m", type: "t" },
        { loc: [true], msg: "m", type: "t" },
      ],
    ],
  ])("drops only errors when it is malformed: %s", async (_case, errors) => {
    const body = { detail: "Not valid.", code: "validation_failed", errors };

    const error = (await failedCall(JSON.stringify(body), 422)) as ApiError;

    expect(error).toMatchObject({ status: 422, detail: "Not valid.", code: "validation_failed" });
    expect(error.errors).toBeUndefined();
  });

  it.each([
    ["FastAPI's default text", '{"detail":"Not Found"}', 404],
    ["FastAPI's default 422", '{"detail":[{"loc":["a"],"msg":"m","type":"t","input":"x"}]}', 422],
    ["a detail that is an object", '{"detail":{"code":"c","message":"m"}}', 400],
    ["a code that isn't a string", '{"detail":"d","code":7}', 400],
    ["text that isn't JSON", "Internal Server Error", 500],
    ["an empty body", "", 500],
    ["no body", null, 500],
    ["JSON null", "null", 500],
    ["a JSON list", "[1]", 500],
    ["a JSON string", '"oops"', 500],
  ])("leaves the details undefined for %s", async (_case, body, status) => {
    expectNoDetails(await failedCall(body, status), status);
  });

  it("still throws an ApiError when the error body can't be read", async () => {
    const response = new Response("{}", { status: 502 });
    vi.spyOn(response, "text").mockRejectedValue(new TypeError("connection lost"));
    fetchMock.mockResolvedValue(response);

    expectNoDetails(await apiFetch("/things").catch((reason: unknown) => reason), 502);
  });
});

describe("ApiError", () => {
  it("never puts the body's text in message", () => {
    const error = new ApiError(409, { detail: "Synthetic sentence.", code: "stale_write" });
    expect(error.message).toBe("Request failed with status 409");
  });

  it("can be built without a body", () => {
    expectNoDetails(new ApiError(404), 404);
  });
});
