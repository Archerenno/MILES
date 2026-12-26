// The warning before a run is flagged, through the whole app against a stand-in for the backend.

import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { TimerState } from "../api/timer";
import type { Section } from "../sections/registry";
import { standInForModalDialogs } from "../test-dialogs";

const sections: readonly Section[] = [
  { id: "start", label: "Start", path: "/", component: () => <textarea aria-label="Box" /> },
];

const MINUTE = 60;
/** Synthetic. */
const BEGAN = new Date(2031, 3, 3, 14, 5);

/**
 * The server's timer, on the faked clock: a stretch that is `age()` seconds old, warned about from
 * 210 minutes and flagged past 240.
 */
let server: { state: "idle" | "running" | "paused"; stretch: number; startedAt: number };
let down: boolean;
let reads: number;
let writes: string[];
let visibility: DocumentVisibilityState;

const age = () => (Date.now() - server.startedAt) / 1000;

function body(): TimerState {
  const flagged = server.state !== "idle" && age() > 240 * MINUTE;
  const state = flagged ? "flagged" : server.state;
  const counting = state === "running" || state === "paused";
  const open = state !== "idle";
  const stretch = new Date(BEGAN.getTime() + server.stretch * 3600_000).toISOString();
  return {
    state,
    as_of: BEGAN.toISOString(),
    run_id: open ? 1 : null,
    started_at: open ? BEGAN.toISOString() : null,
    pause_kind: state === "paused" ? "needs" : null,
    stretch_started_at: open ? stretch : null,
    on_task_seconds: open ? 0 : null,
    interval_seconds: open ? 0 : null,
    warn_in_seconds: counting ? 210 * MINUTE - age() : null,
    flag_in_seconds: counting ? 240 * MINUTE - age() : null,
    fix_max_minutes: 240,
  };
}

/** A start, pause or resume from another window: a new stretch. */
function change(state: typeof server.state) {
  server = { state, stretch: server.stretch + 1, startedAt: Date.now() };
}

let restoreDialogs: () => void;

beforeEach(() => {
  vi.useFakeTimers();
  restoreDialogs = standInForModalDialogs();
  server = { state: "running", stretch: 0, startedAt: Date.now() };
  down = false;
  reads = 0;
  writes = [];
  visibility = "visible";
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  vi.stubGlobal("fetch", (async (input, init) => {
    const url = String(input);
    if (!url.startsWith("/api/timer")) {
      return new Promise<Response>(() => {});
    }
    if (down) {
      throw new TypeError("Failed to fetch");
    }
    if (init?.method === "POST") {
      writes.push(url.slice("/api/timer/".length));
      change(url.endsWith("pause") ? "paused" : url.endsWith("stop") ? "idle" : "running");
    } else {
      reads += 1;
    }
    return new Response(JSON.stringify(body()));
  }) satisfies typeof fetch);
});

afterEach(() => {
  restoreDialogs();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const minutes = (count: number) => pass(count * MINUTE * 1000);

async function open() {
  render(
    <StrictMode>
      <MemoryRouter>
        <App sections={sections} />
      </MemoryRouter>
    </StrictMode>,
  );
  await pass(0);
}

/** Loads the page with a stretch that already is `old` minutes old. */
async function openAt(old: number, state: typeof server.state = "running") {
  server = { state, stretch: 0, startedAt: Date.now() - old * MINUTE * 1000 };
  await open();
}

const popup = () => screen.queryByRole("dialog", { name: "Timer warning" });
const says = () => popup()!.textContent;
const time = () => popup()!.querySelector(".timer-warning-time")?.textContent;
const closeButton = () => within(popup()!).getByRole("button", { name: /^Close/ });
const announced = () => document.querySelector("[aria-live='polite'].visually-hidden")!;

async function chord(key: string) {
  fireEvent.keyDown(document.activeElement ?? document.body, { key, altKey: true });
  await pass(0);
}

async function comeBack() {
  act(() => void window.dispatchEvent(new Event("focus")));
  await pass(0);
}

describe("when the warning shows", () => {
  it.each(["running", "paused"] as const)(
    "shows at 3 h 30 min of a %s stretch, not before, with the time left",
    async (state) => {
      await openAt(0, state);

      await pass(210 * MINUTE * 1000 - 1000);
      expect(popup()).toBeNull();

      await pass(1000);
      expect(time()).toBe("30:00");
      expect(says()).toContain("since Thu 3 Apr, 14:05");
      expect(says()).toContain("will be flagged in");
      expect(announced()).toHaveTextContent("Timer warning");

      await pass(1000);
      expect(time()).toBe("29:59");
      await minutes(10);
      expect(time()).toBe("19:59");
    },
  );

  it("shows at the point, without waiting for the next reload", async () => {
    await openAt(209.5);

    await pass(30_250);

    expect(popup()).not.toBeNull();
  });

  it("shows at once for a stretch that began before the page loaded", async () => {
    await openAt(225.5);

    expect(time()).toBe("14:30");
  });

  it("takes the point from the server, not from a copy", async () => {
    const real = body;
    vi.stubGlobal("fetch", (async (input) =>
      input === "/api/timer"
        ? new Response(JSON.stringify({ ...real(), warn_in_seconds: 0, flag_in_seconds: 2700 }))
        : new Promise<Response>(() => {})) satisfies typeof fetch);
    await openAt(1);

    expect(time()).toBe("45:00");
  });

  it("doesn't show on an idle or a flagged timer", async () => {
    await openAt(241);

    expect(popup()).toBeNull();
  });

  it("doesn't warn about a run that was stopped while the window was away", async () => {
    await openAt(0);
    visibility = "hidden";
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
    change("idle");
    await minutes(220);

    visibility = "visible";
    await comeBack();

    expect(popup()).toBeNull();
  });
});

describe("closing it", () => {
  it("stays through Esc, clicks outside and time", async () => {
    await openAt(210);

    for (let press = 0; press < 3; press += 1) {
      fireEvent.keyDown(closeButton(), { key: "Escape" });
      fireEvent.keyDown(document.body, { key: "Escape" });
    }
    fireEvent.mouseDown(document.body);
    fireEvent.click(document.body);
    await minutes(2);

    expect(time()).toBe("28:00");
  });

  it("takes no focus, so keys being typed stay where they were", async () => {
    await openAt(209);
    const box = screen.getByLabelText("Box");
    box.focus();

    await minutes(1);

    expect(popup()).not.toBeNull();
    expect(box).toHaveFocus();
  });

  it.each(["its button", "Alt W"])("closes with %s and changes nothing", async (way) => {
    await openAt(210);

    if (way === "Alt W") {
      await chord("w");
    } else {
      fireEvent.click(closeButton());
      await pass(0);
    }

    expect(popup()).toBeNull();
    expect(writes).toEqual([]);
    expect(document.querySelector(".timer-readout")).toHaveAttribute("data-state", "running");
  });

  it("shows once for each stretch", async () => {
    await openAt(210);
    fireEvent.click(closeButton());

    await minutes(5);
    await comeBack();
    expect(popup()).toBeNull();

    change("paused");
    await comeBack();
    await minutes(210);
    expect(time()).toBe("30:00");
  });
});

describe("while it is open", () => {
  it("leaves the timer's chords working, and then says that it no longer applies", async () => {
    await openAt(210);

    await chord("n");

    expect(writes).toEqual(["pause"]);
    expect(says()).toContain("no longer applies");
    expect(time()).toBeUndefined();
  });

  it("says that the run has ended after a stop", async () => {
    await openAt(210);

    change("idle");
    await comeBack();

    expect(says()).toContain("The run has ended");
  });

  it("says that the run was flagged only once the server says so", async () => {
    await openAt(239);
    const before = reads;

    await pass(MINUTE * 1000);
    // Exactly the limit: not flagged yet.
    expect(says()).toContain("Checking the timer");
    expect(says()).not.toContain("has been flagged");

    await pass(250);
    expect(says()).toContain("The run has been flagged. Press Alt S to fix it.");
    expect(reads).toBeLessThanOrEqual(before + 3);
    await chord("s");
    expect(screen.getByRole("dialog", { name: "Fix the timer" })).toBeInTheDocument();
  });

  it("asks the server again at the limit of a run that was warned about earlier", async () => {
    await openAt(239.5);

    await pass(30_250);

    expect(says()).toContain("has been flagged");
  });

  it("says that it may be out of date when the timer can't be read", async () => {
    await openAt(210);

    down = true;
    await minutes(1);

    expect(time()).toBe("29:00");
    expect(says()).toContain("may be out of date");
  });

  it("shows a later stretch's warning in place of an old one", async () => {
    await openAt(210);

    change("running");
    await comeBack();
    await minutes(210);

    expect(time()).toBe("30:00");
  });

  it("waits under another dialog, which keeps the keyboard", async () => {
    await openAt(209);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const search = screen.getByRole("combobox");

    await minutes(1);

    expect(search).toHaveFocus();
    expect(popup()).not.toBeNull();
    await chord("w");
    expect(popup()).not.toBeNull();
  });
});
