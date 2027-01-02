import { readFileSync } from "node:fs";

import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { StrictMode } from "react";
import { Link, MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LAPSE_LOGGED } from "../activity/openLapseLog";
import App from "../App";
import type { TimerState } from "../api/timer";
import type { Section } from "../sections/registry";

const sections: readonly Section[] = [
  {
    id: "start",
    label: "Start",
    path: "/",
    component: () => (
      <>
        <input aria-label="Box" autoFocus />
        <Link to="/other">Other</Link>
      </>
    ),
  },
  { id: "other", label: "Other section", path: "/other", component: () => <h1>Other</h1> },
];

/** Synthetic: the server's clock is far from the browser's, which must not matter. */
const timer = (state: TimerState["state"], more: Partial<TimerState> = {}): TimerState => ({
  state,
  as_of: "2001-02-03T04:05:06Z",
  run_id: state === "idle" ? null : 1,
  started_at: null,
  pause_kind: null,
  stretch_started_at: null,
  on_task_seconds: null,
  interval_seconds: state === "idle" ? null : 0,
  warn_in_seconds: null,
  flag_in_seconds: null,
  fix_max_minutes: 240,
  ...more,
});

const running = (seconds: number) => timer("running", { interval_seconds: seconds });

let answer: () => Promise<Response>;
const serve = (body: unknown, status = 200) => {
  answer = async () => new Response(JSON.stringify(body), { status });
};
let requests: AbortSignal[];
let visibility: DocumentVisibilityState;

beforeEach(() => {
  vi.useFakeTimers();
  requests = [];
  visibility = "visible";
  serve(timer("idle"));
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  vi.stubGlobal("fetch", ((input, init) => {
    if (input !== "/api/timer") {
      return new Promise<Response>(() => {});
    }
    requests.push(init!.signal!);
    return answer();
  }) satisfies typeof fetch);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

async function open({ strict = false } = {}) {
  const app = (
    <MemoryRouter>
      <App sections={sections} />
    </MemoryRouter>
  );
  const view = render(strict ? <StrictMode>{app}</StrictMode> : app);
  await pass(0);
  return view;
}

const readout = () => document.querySelector<HTMLElement>(".command-dock .timer-readout");
const line = () => [...(readout()?.childNodes ?? [])].map((node) => node.textContent).join(" | ");
const announced = () => document.querySelector("[aria-live='polite'].visually-hidden");

async function look(state: DocumentVisibilityState) {
  visibility = state;
  await act(async () => {
    fireEvent(document, new Event("visibilitychange"));
  });
}

/** The next load, a minute on, answers with `state`. */
async function next(state: TimerState) {
  serve(state);
  await pass(60_000);
}

describe("timer readout", () => {
  it("shows one muted line with the start chord when idle, and never ticks", async () => {
    await open();

    expect(line()).toBe("timer idle | Alt S start");
    expect(readout()).toHaveAttribute("data-state", "idle");
    await pass(59_000);
    expect(line()).toBe("timer idle | Alt S start");
    // Only the minute reload is waiting.
    expect(vi.getTimerCount()).toBe(1);
  });

  it.each([
    ["running", null, "running"],
    ["paused", "needs", "paused · need"],
    ["paused", "off_task", "paused · off task"],
  ] as const)("shows the time and the state in words when %s %s", async (state, kind, words) => {
    serve(timer(state, { pause_kind: kind, interval_seconds: 65 }));
    await open();

    expect(line()).toBe(`1:05 | ${words}`);
  });

  it("loads again when a lapse is logged, without waiting for the minute", async () => {
    serve(running(600));
    await open();
    serve(running(0));

    act(() => void window.dispatchEvent(new Event(LAPSE_LOGGED)));
    await pass(0);

    expect(line()).toBe("0:00 | running");
  });

  it("counts on from the answer only while running", async () => {
    serve(running(10));
    await open();
    await pass(5_000);
    expect(line()).toBe("0:15 | running");

    await next(timer("paused", { pause_kind: "needs", interval_seconds: 70 }));
    await pass(30_000);
    expect(line()).toBe("1:10 | paused · need");
  });

  it("starts each answer from its own seconds", async () => {
    serve(running(10));
    await open();
    await pass(30_000);
    serve(running(500));
    await look("visible");
    await pass(0);

    expect(line()).toBe("8:20 | running");
  });

  it.each([
    ["the computer slept, so only the wall clock moved", 600_000],
    ["the clock was set back, so only the elapsed timer moved", -3_600_000],
  ])("is right when %s", async (_name, jump) => {
    serve(running(0));
    await open();
    vi.setSystemTime(Date.now() + jump);
    await pass(2_000);

    expect(line()).toBe(jump > 0 ? "10:02 | running" : "0:02 | running");
  });

  it("is right at once when seen again, before the new answer", async () => {
    serve(running(0));
    await open();
    await look("hidden");
    const before = requests.length;
    answer = () => new Promise<Response>(() => {});
    await pass(300_000);
    expect(requests).toHaveLength(before);

    await look("visible");

    expect(line()).toContain("5:00 | running");
    expect(requests).toHaveLength(before + 1);
  });

  it("marks 15 minutes in words and the highlight colour", async () => {
    serve(running(898));
    await open();
    await pass(1_000);
    expect(line()).toBe("14:59 | running");
    expect(readout()).not.toHaveAttribute("data-mark");

    await pass(1_000);

    expect(line()).toBe("15:00 | running | 15 min reached");
    expect(readout()).toHaveAttribute("data-mark");
    const styles = readFileSync("src/styles.css", "utf8");
    expect(styles).toMatch(/\.timer-mark \{\s*color: var\(--color-highlight\);/);
  });

  it("doesn't count paused time towards the mark", async () => {
    serve(timer("paused", { pause_kind: "needs", interval_seconds: 899 }));
    await open();
    await pass(50_000);

    expect(line()).toBe("14:59 | paused · need");
  });

  it("warns in the attention colour when flagged, with when the stretch began", async () => {
    const began = new Date(2031, 3, 3, 14, 5);
    serve(
      timer("flagged", { stretch_started_at: began.toISOString(), interval_seconds: 4_000 }),
    );
    await open();

    expect(line()).toMatch(/^flagged · left going since Thu,? 3 Apr,? (at )?14:05 \| Alt S fix$/);
    expect(readout()).toHaveAttribute("data-state", "flagged");
    const styles = readFileSync("src/styles.css", "utf8");
    expect(styles).toMatch(
      /\.timer-readout\[data-state="flagged"\] \{\s*color: var\(--color-attention\);/,
    );
  });

  it("loads on mount, about once a minute, and when the window gets focus", async () => {
    await open();
    expect(requests).toHaveLength(1);
    await pass(59_999);
    expect(requests).toHaveLength(1);
    await pass(1);
    expect(requests).toHaveLength(2);
    await act(async () => {
      fireEvent.focus(window);
    });
    expect(requests).toHaveLength(3);
  });

  it("ignores a slow old answer once a newer one is asked for", async () => {
    let release!: (response: Response) => void;
    answer = () => new Promise((resolve) => (release = resolve));
    await open();
    const first = release;
    let second!: (response: Response) => void;
    answer = () => new Promise((resolve) => (second = resolve));
    await look("visible");
    // The old one first, while the newer one is still out, then again after it.
    await act(async () => first(new Response(JSON.stringify(timer("idle")))));
    expect(readout()).toBeNull();
    await act(async () => second(new Response(JSON.stringify(running(60)))));

    expect(requests[0]!.aborted).toBe(true);
    expect(line()).toBe("1:00 | running");
  });

  it.each([
    ["no answer", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["an error status", async () => new Response("{}", { status: 500 })],
    ["an answer with no known state", async () => new Response('{"id":1}')],
  ])("says it is unavailable after %s, and recovers", async (_name, failure) => {
    serve(running(5));
    await open();
    answer = failure;
    await pass(60_000);

    expect(line()).toBe("timer unavailable");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await next(running(9));
    expect(line()).toBe("0:09 | running");
  });

  it("breaks only itself when it can't render, and tries again on another screen", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    serve(timer("flagged", { stretch_started_at: "no such time" }));
    await open();

    expect(line()).toBe("timer unavailable");
    expect(screen.getByRole("textbox", { name: "Box" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Command palette" })).toBeInTheDocument();

    serve(timer("idle"));
    fireEvent.click(screen.getByRole("link", { name: "Other" }));
    await pass(0);
    expect(line()).toBe("timer idle | Alt S start");
  });

  it("never takes focus and holds nothing that can", async () => {
    serve(running(899));
    await open();
    await pass(2_000);

    expect(screen.getByRole("textbox", { name: "Box" })).toHaveFocus();
    expect(readout()!.querySelectorAll("a, button, input, [tabindex]")).toHaveLength(0);
  });

  it("keeps the ticking value out of every live region", async () => {
    serve(running(5));
    await open();

    const value = within(readout()!).getByText("0:05");
    expect(value.closest("[aria-live], [role='status'], [role='alert'], [role='timer']")).toBeNull();
    expect(announced()).toBeEmptyDOMElement();
  });

  it("announces each change of state once, and not the first answer", async () => {
    serve(running(5));
    await open({ strict: true });
    expect(announced()).toBeEmptyDOMElement();

    await next(timer("paused", { pause_kind: "off_task", interval_seconds: 65 }));
    expect(announced()).toHaveTextContent(/^Timer paused · off task$/);
    await next(timer("idle"));
    expect(announced()).toHaveTextContent(/^Timer idle$/);
  });

  it("announces the mark once, and again only after the interval starts over", async () => {
    const heard: string[] = [];
    serve(running(899));
    await open();
    const watch = new MutationObserver(() => heard.push(announced()!.textContent!));
    watch.observe(announced()!, { childList: true, characterData: true, subtree: true });

    await pass(2_000);
    expect(heard).toEqual(["15 minutes reached"]);
    await next(running(961));
    await next(timer("paused", { pause_kind: "needs", interval_seconds: 970 }));
    await next(running(970));
    await next(running(1_030));
    expect(heard).toEqual(["15 minutes reached", "Timer paused · need", "Timer running"]);

    await next(timer("paused", { pause_kind: "off_task", interval_seconds: 1_040 }));
    await next(running(0));
    await next(running(900));
    expect(heard.slice(3)).toEqual([
      "Timer paused · off task",
      "Timer running",
      "15 minutes reached",
    ]);
    watch.disconnect();
  });

  it("announces the mark for a new run that arrives past it", async () => {
    serve(running(900));
    await open();
    expect(announced()).toBeEmptyDOMElement();

    await next({ ...running(1_000), run_id: 2 });

    expect(announced()).toHaveTextContent(/^15 minutes reached$/);
  });

  it("sits in the command dock, on one line of the dock's height", async () => {
    await open();
    expect(readout()).not.toBeNull();

    const styles = readFileSync("src/styles.css", "utf8");
    const rule = /\n\.timer-readout \{[^}]*\}/.exec(styles)![0];
    expect(rule).toContain("height: 2.75rem;");
    expect(rule).toContain("white-space: nowrap;");
    expect(rule).not.toMatch(/position: (fixed|absolute|sticky)/);
  });
});
