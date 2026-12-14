import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Health } from "../api/health";
import Home from "./Home";

const health: Health = {
  status: "ok",
  name: "MILES",
  version: "0.1.0",
  db_revision: "abc123def456",
};

const loadingText = "Checking the backend…";
const fetchMock = vi.fn<typeof fetch>();

const status = () => within(screen.getByRole("status"));

function expectHeading() {
  expect(screen.getByRole("heading", { level: 1, name: "Home" })).toBeInTheDocument();
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Home", () => {
  it("shows loading, then the name, version and database revision", async () => {
    let answer: (response: Response) => void = () => {};
    fetchMock.mockReturnValue(
      new Promise((resolve) => {
        answer = resolve;
      }),
    );
    render(<Home />);

    expectHeading();
    expect(status().getByText(loadingText)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/health");
    const region = screen.getByRole("status");

    answer(new Response(JSON.stringify(health), { status: 200 }));

    expect(await status().findByText("Connected")).toBeInTheDocument();
    const values = status().getAllByRole("definition");
    expect(values.map((value) => value.textContent)).toEqual(["MILES", "0.1.0", "abc123def456"]);
    expect(status().queryByText(loadingText)).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toBe(region);
    expectHeading();
  });

  it("says there was no answer when the request fails", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    render(<Home />);

    expect(await status().findByText("Can't reach the backend")).toBeInTheDocument();
    expect(status().getByText("The request to /api/health got no answer.")).toBeInTheDocument();
    expect(status().queryByText(loadingText)).not.toBeInTheDocument();
    expectHeading();
  });

  it("gives the status when the backend answers with an error", async () => {
    fetchMock.mockResolvedValue(new Response("{}", { status: 500 }));
    render(<Home />);

    expect(await status().findByText("Can't reach the backend")).toBeInTheDocument();
    expect(
      status().getByText("The request to /api/health failed with status 500."),
    ).toBeInTheDocument();
    expect(status().queryByText(loadingText)).not.toBeInTheDocument();
    expectHeading();
  });

  it("aborts the request when it unmounts before the answer", async () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    fetchMock.mockImplementation(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => reject(init.signal?.reason));
        }),
    );
    const { unmount } = render(<Home />);
    const signal = fetchMock.mock.calls[0]?.[1]?.signal;
    expect(signal?.aborted).toBe(false);

    unmount();
    await Promise.resolve();

    expect(signal?.aborted).toBe(true);
    expect(consoleError).not.toHaveBeenCalled();
  });
});
