// The four chords and the fix dialog, through the whole app against a stand-in for the backend.

import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { TimerState } from "../api/timer";
import { sections as realSections, type Section } from "../sections/registry";
import { standInForModalDialogs } from "../test-dialogs";

const sections: readonly Section[] = [
  { id: "start", label: "Start", path: "/", component: () => <textarea aria-label="Box" /> },
  { id: "other", label: "Other", path: "/other", component: () => <h1>Other</h1> },
];

const BEGAN = new Date(2031, 3, 3, 14, 5).toISOString();

type Name = TimerState["state"];
type Kind = TimerState["pause_kind"];

/** The server's timer, synthetic. A second window is a change of these. */
let server: { state: Name; kind: Kind; max: number };
/** Every request to the timer, as "GET" or "pause {…}". */
let sent: string[];
/** When set, answers the next write instead of the state machine. */
let nextWrite: (() => Promise<Response>) | null;
let nextRead: (() => Promise<Response>) | null;

function body(): TimerState {
  const { state, kind, max } = server;
  const open = state !== "idle";
  return {
    state,
    as_of: BEGAN,
    run_id: open ? 1 : null,
    started_at: open ? BEGAN : null,
    pause_kind: kind,
    stretch_started_at: open ? BEGAN : null,
    on_task_seconds: open ? 65 : null,
    interval_seconds: open ? 65 : null,
    warn_in_seconds: null,
    flag_in_seconds: null,
    fix_max_minutes: max,
  };
}

const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
const refused = (code: string) => async () => json({ code, detail: "Refused." }, 409);

/** The backend's rules, as far as these tests need them. */
function write(action: string, asked: { kind?: Kind }): Response {
  const moves: Record<string, [Name[], Name]> = {
    start: [["idle"], "running"],
    pause: [["running"], "paused"],
    resume: [["paused"], "running"],
    stop: [["running", "paused"], "idle"],
    fix: [["flagged"], "idle"],
  };
  const [from, to] = moves[action]!;
  if (!from.includes(server.state)) {
    return json({ code: "timer_refused", detail: "Refused." }, 409);
  }
  server = { ...server, state: to, kind: action === "pause" ? asked.kind! : null };
  return json(body());
}

let restoreDialogs: () => void;

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  server = { state: "idle", kind: null, max: 240 };
  sent = [];
  nextWrite = null;
  nextRead = null;
  vi.stubGlobal("fetch", ((input, init) => {
    const url = String(input);
    // An empty checklist, so that a start goes straight ahead. ChecklistDialog.test.tsx has items.
    if (url === "/api/presession-items") {
      return Promise.resolve(json({ items: [] }));
    }
    if (!url.startsWith("/api/timer")) {
      return new Promise<Response>(() => {});
    }
    if (init?.method !== "POST") {
      sent.push("GET");
      const read = nextRead;
      nextRead = null;
      return read ? read() : Promise.resolve(json(body()));
    }
    const action = url.slice("/api/timer/".length);
    const asked = JSON.parse(String(init.body)) as { kind?: Kind };
    sent.push(`${action} ${String(init.body)}`);
    const answer = nextWrite;
    nextWrite = null;
    return answer ? answer() : Promise.resolve(write(action, asked));
  }) satisfies typeof fetch);
});

afterEach(() => {
  restoreDialogs();
  vi.unstubAllGlobals();
});

const flush = () => act(async () => {});

async function open({ list = sections } = {}) {
  const user = userEvent.setup();
  render(
    <StrictMode>
      <MemoryRouter>
        <App sections={list} />
      </MemoryRouter>
    </StrictMode>,
  );
  await flush();
  sent = [];
  return user;
}

const readout = () => document.querySelector<HTMLElement>(".command-dock .timer-readout")!;
const line = () => [...readout().childNodes].map((node) => node.textContent).join(" | ");
const announced = () => document.querySelector("[aria-live='polite'].visually-hidden");
const writes = () => sent.filter((request) => request !== "GET");
const dialog = () => screen.queryByRole("dialog", { name: "Fix the timer" });
const minutes = () => screen.getByRole<HTMLInputElement>("spinbutton", { name: "Minutes to keep" });

const KEY = { start: "s", need: "n", off: "o", stop: "x" } as const;

/** Presses Alt and `key` where focus is, and lets the answers arrive. */
async function chord(key: string) {
  let allowed = true;
  await act(async () => {
    allowed = fireEvent.keyDown(document.activeElement ?? document.body, { key, altKey: true });
  });
  return allowed;
}

async function openFix() {
  server.state = "flagged";
  const user = await open();
  const box = screen.getByRole("textbox", { name: "Box" });
  await user.click(box);
  await chord(KEY.start);
  return { user, box };
}

describe("the timer's chords", () => {
  it.each([
    ["start", "idle", null, ["start {}"], "1:05 | running"],
    ["start", "paused", "needs", ["resume {}"], "1:05 | running"],
    ["need", "running", null, ['pause {"kind":"needs"}'], "1:05 | paused · need"],
    ["off", "running", null, ['pause {"kind":"off_task"}'], "1:05 | paused · off task"],
    ["stop", "running", null, ["stop {}"], "timer idle | Alt S start"],
    ["stop", "paused", "off_task", ["stop {}"], "timer idle | Alt S start"],
  ] as const)("Alt %s when %s %s", async (name, state, kind, expected, shown) => {
    server = { ...server, state, kind };
    await open();

    const allowed = await chord(KEY[name]);

    expect(allowed).toBe(false);
    expect(sent).toEqual(["GET", ...expected]);
    expect(line()).toBe(shown);
  });

  it.each([
    ["start", "running", null],
    ["need", "idle", null],
    ["need", "paused", "needs"],
    ["need", "paused", "off_task"],
    ["off", "idle", null],
    ["off", "paused", "needs"],
    ["off", "paused", "off_task"],
    ["stop", "idle", null],
  ] as const)("Alt %s when %s %s only reloads", async (name, state, kind) => {
    server = { ...server, state, kind };
    await open();

    await chord(KEY[name]);

    expect(sent).toEqual(["GET"]);
    expect(server).toMatchObject({ state, kind });
    expect(readout()).not.toHaveTextContent("failed");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("works on every screen, also from a text field", async () => {
    const user = await open();
    await user.click(screen.getByRole("textbox", { name: "Box" }));
    await chord(KEY.start);
    expect(line()).toBe("1:05 | running");
    expect(screen.getByRole("textbox", { name: "Box" })).toHaveFocus();

    await user.click(screen.getByRole("link", { name: "Other" }));
    await chord(KEY.stop);
    expect(line()).toBe("timer idle | Alt S start");
  });

  it("acts on the server's state, not on a readout that is behind", async () => {
    await open();
    // A second window started and paused a run.
    server = { ...server, state: "paused", kind: "needs" };
    expect(line()).toBe("timer idle | Alt S start");

    await chord(KEY.need);
    expect(line()).toBe("1:05 | paused · need");
    expect(writes()).toEqual([]);
    await chord(KEY.start);
    expect(writes()).toEqual(["resume {}"]);
  });

  it("sends one request for a double press, and takes the next chord after it", async () => {
    await open();
    let release!: (response: Response) => void;
    nextWrite = () => new Promise((resolve) => (release = resolve));

    await chord(KEY.start);
    await chord(KEY.start);
    await chord(KEY.stop);
    expect(sent).toEqual(["GET", "start {}"]);

    await act(async () => release(write("start", {})));
    await chord(KEY.stop);
    expect(writes()).toEqual(["start {}", "stop {}"]);
  });

  it("doesn't let a load asked while a write was out undo it", async () => {
    await open();
    let release!: (response: Response) => void;
    nextWrite = () => new Promise((resolve) => (release = resolve));
    await chord(KEY.start);
    // The window gets focus, and this load is answered from before the write.
    let late!: (response: Response) => void;
    nextRead = () => new Promise((resolve) => (late = resolve));
    const stale = body();
    await act(async () => void fireEvent.focus(window));

    await act(async () => release(write("start", {})));
    await act(async () => late(json(stale)));

    expect(line()).toBe("1:05 | running");
  });

  it("reloads with no error when the write is refused", async () => {
    server.state = "running";
    await open();
    nextWrite = async () => {
      // Stopped elsewhere between the read and the write.
      server.state = "idle";
      return refused("timer_not_running")();
    };

    await chord(KEY.need);

    expect(sent).toEqual(["GET", 'pause {"kind":"needs"}', "GET"]);
    expect(line()).toBe("timer idle | Alt S start");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(announced()).not.toHaveTextContent("failed");
  });

  it.each([
    ["no answer to the write", "write", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["an error from the write", "write", async () => json({}, 500)],
    ["a write answered with no state", "write", async () => json({ id: 1 })],
    ["no answer to the read", "read", () => Promise.reject(new TypeError("Failed to fetch"))],
  ])("says so quietly after %s, and typing goes on", async (_name, which, failure) => {
    server.state = "running";
    const user = await open();
    const box = screen.getByRole("textbox", { name: "Box" });
    await user.click(box);
    if (which === "write") {
      nextWrite = failure;
    } else {
      nextRead = failure;
    }

    await chord(KEY.stop);

    expect(line()).toBe("1:05 | running | timer action failed");
    expect(announced()).toHaveTextContent("Timer action failed");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(box).toHaveFocus();
    await user.keyboard("ab");
    expect(box).toHaveValue("ab");

    await chord(KEY.stop);
    expect(line()).toBe("timer idle | Alt S start");
  });

  it("lists the four actions in the palette and the help, and runs one from the palette", async () => {
    const user = await open({ list: realSections });
    const rows = [
      "Start or resume the timerAlt S",
      "Pause the timer for a needAlt N",
      "Pause the timer off taskAlt O",
      "Stop the timerAlt X",
    ];
    await user.keyboard("?");
    const help = screen.getByRole("dialog", { name: "Keyboard shortcuts" });
    const listed = within(help).getAllByRole("listitem");
    expect(listed.map((row) => row.textContent)).toEqual(expect.arrayContaining(rows));
    // Behind a dialog the chord is kept from the browser and does nothing.
    expect(await chord(KEY.start)).toBe(false);
    expect(sent).toEqual([]);
    await user.keyboard("{Escape}{Control>}k{/Control}");
    expect(screen.getAllByRole("option").map((row) => row.textContent)).toEqual(
      expect.arrayContaining(rows),
    );

    await user.keyboard("start or resume{Enter}");
    expect(writes()).toEqual(["start {}"]);
  });
});

describe("the fix dialog", () => {
  it.each(Object.entries(KEY))("opens on the %s chord while flagged", async (_name, key) => {
    server.state = "flagged";
    await open();

    await chord(key);

    expect(writes()).toEqual([]);
    expect(dialog()).toHaveAccessibleDescription(
      /^This stretch began Thu,? 3 Apr,? (at )?14:05 and was left going\.$/,
    );
    expect(within(dialog()!).getAllByRole("spinbutton")).toEqual([minutes()]);
    expect(minutes()).toHaveValue(0);
    expect(minutes()).toHaveFocus();
  });

  it("confirms 0 with Enter, once, and gives focus back", async () => {
    const { user, box } = await openFix();
    let release!: (response: Response) => void;
    nextWrite = () => new Promise((resolve) => (release = resolve));

    await user.keyboard("{Enter}{Enter}");
    expect(writes()).toEqual(['fix {"minutes":0}']);
    await act(async () => release(write("fix", {})));

    expect(dialog()).not.toBeInTheDocument();
    expect(box).toHaveFocus();
    expect(line()).toBe("timer idle | Alt S start");
  });

  it("closes on Esc without fixing, and gives focus back", async () => {
    const { user, box } = await openFix();

    await user.keyboard("{Escape}");

    expect(dialog()).not.toBeInTheDocument();
    expect(box).toHaveFocus();
    expect(writes()).toEqual([]);
    expect(server.state).toBe("flagged");
    await chord(KEY.stop);
    expect(minutes()).toHaveValue(0);
  });

  it("leaves keys still held from the opening chord alone", async () => {
    const { user } = await openFix();

    for (const init of [
      { key: "s", altKey: true, repeat: true },
      { key: "s", repeat: true },
      { key: "Enter", repeat: true },
    ]) {
      expect(fireEvent.keyDown(minutes(), init)).toBe(false);
    }
    // Keys that edit the field may still be held.
    expect(fireEvent.keyDown(minutes(), { key: "ArrowUp", repeat: true })).toBe(true);
    expect(fireEvent.keyDown(minutes(), { key: "Backspace", repeat: true })).toBe(true);
    expect(writes()).toEqual([]);
    await user.keyboard("{Enter}");
    expect(writes()).toHaveLength(1);
  });

  it.each([
    ["1", '{"minutes":1}'],
    ["240", '{"minutes":240}'],
  ])("accepts %s", async (typed, asked) => {
    const { user } = await openFix();

    // Typing replaces the 0.
    await user.keyboard(`${typed}{Enter}`);

    expect(writes()).toEqual([`fix ${asked}`]);
  });

  it.each(["241", "-1", "1.5", "{Backspace}"])("refuses %s", async (typed) => {
    const { user } = await openFix();
    await user.keyboard(`${typed}{Enter}`);

    expect(writes()).toEqual([]);
    expect(within(dialog()!).getByRole("alert")).toHaveTextContent(
      "Enter a whole number from 0 to 240.",
    );
  });

  it("takes its limit from the server", async () => {
    server.max = 300;
    const { user } = await openFix();
    expect(minutes()).toHaveAttribute("max", "300");

    await user.keyboard("301{Enter}");
    expect(writes()).toEqual([]);
    await user.clear(minutes());
    await user.type(minutes(), "300{Enter}");
    expect(writes()).toEqual(['fix {"minutes":300}']);
  });

  it("stays open after a failed fix, and can be retried", async () => {
    const { user } = await openFix();
    nextWrite = async () => json({}, 500);

    await user.keyboard("{Enter}");
    expect(within(dialog()!).getByRole("alert")).toHaveTextContent("The run wasn't fixed");
    expect(server.state).toBe("flagged");

    await user.keyboard("{Enter}");
    expect(writes()).toHaveLength(2);
    expect(dialog()).not.toBeInTheDocument();
  });

  it("shows a fix that fails after Esc on the timer's line", async () => {
    const { user } = await openFix();
    let fail!: (error: Error) => void;
    nextWrite = () => new Promise((_resolve, reject) => (fail = reject));
    await user.keyboard("{Enter}{Escape}");

    await act(async () => fail(new TypeError("Failed to fetch")));

    expect(line()).toBe("flagged | Alt S fix | timer action failed");
  });

  it("closes with no message when something else fixed the run", async () => {
    const { user, box } = await openFix();
    server.state = "idle";

    await user.keyboard("{Enter}");

    expect(dialog()).not.toBeInTheDocument();
    expect(box).toHaveFocus();
    expect(line()).toBe("timer idle | Alt S start");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("doesn't open over a dialog opened since the chord", async () => {
    server.state = "flagged";
    const user = await open();
    let release!: (response: Response) => void;
    nextRead = () => new Promise((resolve) => (release = resolve));
    await chord(KEY.start);
    await user.keyboard("{Control>}k{/Control}");

    await act(async () => release(json(body())));

    expect(dialog()).not.toBeInTheDocument();
  });
});
