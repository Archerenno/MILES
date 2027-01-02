import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LAPSE_LOGGED } from "../activity/openLapseLog";
import App from "../App";
import type { Hours } from "../api/hours";
import { standInForModalDialogs } from "../test-dialogs";
import { RELOAD_MS } from "./useReloaded";

const synthetic: Hours = {
  day: "2030-01-09",
  week_start: "2030-01-07",
  today_seconds: 3 * 3600 + 5 * 60 + 59,
  week_seconds: 37 * 3600 + 45 * 60,
  working_days: 3,
  average_seconds: 12 * 3600 + 35 * 60,
  off_task_today_seconds: 59,
  flagged: false,
};

let answer: () => Promise<Response>;
let asked: number;
let visibility: DocumentVisibilityState;
let restoreDialogs: () => void;

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));
const serve = (hours: Partial<Hours>) => {
  answer = () => json({ ...synthetic, ...hours });
};
const fail = () => {
  answer = () => json({ detail: "synthetic", code: "synthetic" }, 500);
};

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  asked = 0;
  visibility = "visible";
  serve({});
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => {
      if (url !== "/api/hours") {
        return new Promise<Response>(() => {});
      }
      asked += 1;
      return answer();
    }),
  );
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  restoreDialogs();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const pass = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

async function open(path = "/hours") {
  render(
    <StrictMode>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </StrictMode>,
  );
  await pass();
}

const tile = (name: string) => within(screen.getByRole("region", { name }));
const see = async (state: DocumentVisibilityState) => {
  visibility = state;
  fireEvent(document, new Event("visibilitychange"));
  await pass();
};

describe("the Hours section", () => {
  it("shows the four totals in hours and minutes, rounded down", async () => {
    await open();
    expect(screen.getByRole("heading", { level: 1, name: "Hours" })).toBeInTheDocument();
    expect(tile("Today").getByText("3h 05m")).toBeInTheDocument();
    expect(tile("This week").getByText("37h 45m")).toBeInTheDocument();
    expect(tile("Average per day").getByText("12h 35m")).toBeInTheDocument();
    expect(tile("Off task today").getByText("0h 00m")).toBeInTheDocument();
    expect(screen.queryByText(/flagged/)).not.toBeInTheDocument();
  });

  it("shows the tiles and the checklist, and nothing about days off", async () => {
    await open();
    const cards = [...document.querySelectorAll(".hours .card h2")].map((h) => h.textContent);
    expect(cards).toEqual(["Today", "This week", "Average per day", "Off task today", "Checklist"]);
    expect(screen.queryByText(/days? off/i)).not.toBeInTheDocument();
    const asks = vi.mocked(fetch).mock.calls.map(([url]) => String(url));
    expect(asks.filter((url) => url.includes("days-off"))).toEqual([]);
  });

  it("loads the totals again when a lapse is logged", async () => {
    await open();
    serve({ today_seconds: 60 });

    act(() => void window.dispatchEvent(new Event(LAPSE_LOGGED)));
    await pass();

    expect(tile("Today").getByText("0h 01m")).toBeInTheDocument();
  });

  it("shows a dash for no average", async () => {
    serve({ average_seconds: null });
    await open();
    expect(tile("Average per day").getByText("–")).toBeInTheDocument();
  });

  it("shows an average of zero as a time, not a dash", async () => {
    serve({ average_seconds: 0 });
    await open();
    expect(tile("Average per day").getByText("0h 00m")).toBeInTheDocument();
  });

  it("says in words that a flagged run is left out", async () => {
    serve({ flagged: true });
    await open();
    expect(screen.getByText(/left out of these totals/)).toBeInTheDocument();
  });

  it("opens from another screen with Alt H, also while typing", async () => {
    await open("/chat");
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "h", altKey: true });
    await pass();
    expect(screen.getByRole("heading", { level: 1, name: "Hours" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Hours" })).toHaveAttribute("aria-current", "page");
  });

  it("reloads once a minute, not each second, and stops when left", async () => {
    await open();
    const first = asked;
    serve({ today_seconds: 4 * 3600 });
    await pass(RELOAD_MS - 1);
    expect(asked).toBe(first);
    await pass(1);
    expect(asked).toBe(first + 1);
    expect(tile("Today").getByText("4h 00m")).toBeInTheDocument();
    expect(RELOAD_MS).toBe(60_000);

    fireEvent.click(screen.getByRole("link", { name: "Home" }));
    await pass(3 * RELOAD_MS);
    fireEvent(window, new Event("focus"));
    await see("visible");
    expect(asked).toBe(first + 1);
  });

  it("asks for nothing while hidden, and at once when seen again", async () => {
    await open();
    const first = asked;
    await see("hidden");
    await pass(3 * RELOAD_MS);
    expect(asked).toBe(first);
    await see("visible");
    expect(asked).toBe(first + 1);
    await pass(RELOAD_MS);
    expect(asked).toBe(first + 2);
  });

  it("reloads when the window gets focus", async () => {
    await open();
    const first = asked;
    fireEvent(window, new Event("focus"));
    await pass();
    expect(asked).toBe(first + 1);
  });

  it("ignores an old answer that arrives after a newer one", async () => {
    let late: (response: Response) => void = () => {};
    answer = () => new Promise((resolve) => (late = resolve));
    await open();
    serve({ today_seconds: 2 * 3600 });
    fireEvent(window, new Event("focus"));
    await pass();
    late(new Response(JSON.stringify(synthetic)));
    await pass();
    expect(tile("Today").getByText("2h 00m")).toBeInTheDocument();
  });

  it("says quietly that a load failed, leaves the shell working, and recovers", async () => {
    fail();
    await open();
    expect(screen.getByText("Couldn't load hours.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Today" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Home" })).toBeInTheDocument();

    serve({});
    await pass(RELOAD_MS);
    expect(screen.queryByText("Couldn't load hours.")).not.toBeInTheDocument();
    expect(tile("Today").getByText("3h 05m")).toBeInTheDocument();
  });

  it("keeps the last numbers, and says so, when a reload fails", async () => {
    await open();
    fail();
    await pass(RELOAD_MS);
    expect(screen.getByText(/may be out of date/)).toBeInTheDocument();
    expect(tile("Today").getByText("3h 05m")).toBeInTheDocument();
  });

  it("keeps the shell when the page can't be drawn", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const broken = {
      get flagged(): boolean {
        throw new Error("synthetic");
      },
    };
    answer = () => Promise.resolve({ ok: true, json: async () => broken } as Response);
    await open();
    expect(screen.getByRole("alert")).toHaveTextContent("This page couldn't be shown.");
    expect(screen.getByRole("link", { name: "Home" })).toBeInTheDocument();
  });
});
