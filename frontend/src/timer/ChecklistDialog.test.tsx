// The checklist before a work block, through the whole app against a stand-in for the backend.

import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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

const ITEMS = [
  { id: 7, text: "Fill the test kettle" },
  { id: 3, text: "Close the pretend window" },
  { id: 9, text: "Averyveryverylonginventedword".repeat(6) },
];

let state: TimerState["state"];
/** Every request but the reads of anything else: the timer's and the checklist's. */
let sent: string[];
let answerItems: (signal?: AbortSignal | null) => Promise<Response>;
let answerStart: (() => Promise<Response>) | null;
let answerRead: (() => Promise<Response>) | null;

const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
const items = (list: unknown) => async () => json({ items: list });

function body(): TimerState {
  const open = state !== "idle";
  return {
    state,
    as_of: "2031-04-03T02:05:00Z",
    run_id: open ? 1 : null,
    started_at: null,
    pause_kind: state === "paused" ? "needs" : null,
    stretch_started_at: null,
    on_task_seconds: open ? 0 : null,
    interval_seconds: open ? 0 : null,
    warn_in_seconds: null,
    flag_in_seconds: null,
    fix_max_minutes: 240,
  };
}

let restoreDialogs: () => void;

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  state = "idle";
  sent = [];
  answerItems = items(ITEMS);
  answerStart = null;
  answerRead = null;
  vi.stubGlobal("fetch", ((input, init) => {
    const url = String(input);
    if (url === "/api/presession-items") {
      sent.push("items");
      return answerItems(init?.signal);
    }
    if (!url.startsWith("/api/timer")) {
      return new Promise<Response>(() => {});
    }
    if (init?.method !== "POST") {
      sent.push("GET");
      return answerRead ? answerRead() : Promise.resolve(json(body()));
    }
    const action = url.slice("/api/timer/".length);
    sent.push(`${action} ${String(init.body)}`);
    if (answerStart) {
      return answerStart();
    }
    state = "running";
    return Promise.resolve(json(body()));
  }) satisfies typeof fetch);
});

afterEach(() => {
  restoreDialogs();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const flush = () => act(async () => {});
const writes = () => sent.filter((request) => request !== "GET" && request !== "items");
const dialog = () => screen.queryByRole("dialog", { name: "Before you start" });
const boxes = () => within(dialog()!).getAllByRole<HTMLInputElement>("checkbox");
const readout = () => document.querySelector<HTMLElement>(".command-dock .timer-readout")!;
const textBox = () => screen.getByRole("textbox", { name: "Box" });

async function open() {
  const user = userEvent.setup();
  render(
    <StrictMode>
      <MemoryRouter>
        <App sections={sections} />
      </MemoryRouter>
    </StrictMode>,
  );
  await flush();
  await user.click(textBox());
  sent = [];
  return user;
}

async function altS() {
  await act(async () => {
    fireEvent.keyDown(document.activeElement ?? document.body, { key: "s", altKey: true });
  });
}

async function openChecklist() {
  const user = await open();
  await altS();
  return user;
}

describe("the checklist before a work block", () => {
  it("opens on Alt S when idle, with the items in order and none ticked", async () => {
    await openChecklist();

    expect(boxes()).toHaveLength(3);
    ITEMS.forEach(({ text }, index) => expect(boxes()[index]).toHaveAccessibleName(text));
    expect(boxes().filter((box) => box.checked)).toEqual([]);
    expect(boxes()[0]).toHaveFocus();
    expect(writes()).toEqual([]);
  });

  it("puts focus on the first box, also where the browser picks the scrolling list", async () => {
    // Chrome takes a scroller for the dialog's first focusable part.
    HTMLDialogElement.prototype.showModal = function () {
      this.setAttribute("open", "");
      this.querySelector<HTMLElement>(".presession-list")?.focus();
    };

    await openChecklist();

    expect(boxes()[0]).toHaveFocus();
  });

  it("asks for the items without waiting for the timer's state", async () => {
    await open();
    answerRead = () => new Promise<Response>(() => {});

    await altS();

    expect(sent).toEqual(["items", "GET"]);
  });

  it("never shows when resuming", async () => {
    state = "paused";
    await openChecklist();

    expect(dialog()).not.toBeInTheDocument();
    expect(writes()).toEqual(["resume {}"]);
  });

  it("moves with the arrows and Tab, and ticks with Space, sending nothing", async () => {
    const user = await openChecklist();
    const [first, second, third] = boxes();

    await user.keyboard("{ArrowDown}");
    expect(second).toHaveFocus();
    await user.keyboard(" ");
    expect(second).toBeChecked();
    await user.keyboard("{ArrowRight}{ArrowDown}");
    expect(third).toHaveFocus();
    await user.keyboard("{ArrowUp}");
    expect(second).toHaveFocus();
    await user.keyboard("{ArrowLeft}{ArrowUp}");
    expect(first).toHaveFocus();
    await user.tab();
    expect(second).toHaveFocus();
    await user.keyboard(" ");
    expect(second).not.toBeChecked();
    expect(sent).toEqual(["items", "GET"]);

    // From a button the arrows go back into the list, at the nearer end.
    const start = within(dialog()!).getByRole("button", { name: /^Start/ });
    act(() => start.focus());
    await user.keyboard("{ArrowUp}");
    expect(third).toHaveFocus();
    act(() => start.focus());
    await user.keyboard("{ArrowDown}");
    expect(first).toHaveFocus();
  });

  it.each([
    ["with nothing ticked", ""],
    ["part way down, one ticked", " {ArrowDown}"],
    ["on the start button", "{Tab}{Tab}{Tab}"],
  ])("confirms with Enter %s, and gives focus back", async (_name, before) => {
    const user = await openChecklist();

    await user.keyboard(`${before}{Enter}`);

    expect(dialog()).not.toBeInTheDocument();
    expect(writes()).toEqual(["start {}"]);
    expect(textBox()).toHaveFocus();
    expect(textBox()).toHaveValue("");
    expect(readout()).toHaveTextContent("running");
  });

  it("starts from a click on the start button", async () => {
    const user = await openChecklist();

    await user.click(within(dialog()!).getByRole("button", { name: /^Start/ }));

    expect(writes()).toEqual(["start {}"]);
  });

  it.each([
    ["Esc", "{Escape}"],
    ["Enter on the cancel button", "{Tab}{Tab}{Tab}{Tab}{Enter}"],
  ])("starts nothing after %s, and opens unticked again", async (_name, keys) => {
    const user = await openChecklist();
    await user.keyboard(" ");

    await user.keyboard(keys);

    expect(dialog()).not.toBeInTheDocument();
    expect(writes()).toEqual([]);
    expect(textBox()).toHaveFocus();
    await altS();
    expect(boxes().filter((box) => box.checked)).toEqual([]);
  });

  it("sends one start for a double Enter", async () => {
    await openChecklist();
    const first = boxes()[0]!;

    // Both before the dialog has gone.
    await act(async () => {
      fireEvent.keyDown(first, { key: "Enter" });
      fireEvent.keyDown(first, { key: "Enter" });
    });

    expect(writes()).toEqual(["start {}"]);
  });

  describe.each([
    ["a box", 0, ["start {}"]],
    ["the start button", 3, ["start {}"]],
    ["the cancel button", 4, []],
  ])("after Enter on %s", (_name, tabs, expected) => {
    let pressed: number;

    /** Opens from a button, as on the Hours page, and closes the list with one Enter. */
    async function closeOverOpener() {
      const user = await open();
      pressed = 0;
      const opener = document.body.appendChild(document.createElement("button"));
      opener.addEventListener("click", () => pressed++);
      opener.focus();
      await altS();
      for (let i = 0; i < tabs; i++) {
        await user.tab();
      }
      const clock = vi.spyOn(performance, "now").mockReturnValue(1000);
      await user.keyboard("{Enter}");
      expect(dialog()).not.toBeInTheDocument();
      expect(opener).toHaveFocus();
      return { user, clock, opener };
    }

    afterEach(() => {
      document.querySelector("body > button")?.remove();
      vi.restoreAllMocks();
    });

    it("keeps a quick second Enter from the opener", async () => {
      const { user, clock } = await closeOverOpener();

      clock.mockReturnValue(1499);
      await user.keyboard("{Enter}");

      expect(pressed).toBe(0);
      expect(writes()).toEqual(expected);
    });

    it("keeps the held press from the opener, however long", async () => {
      const { clock, opener } = await closeOverOpener();
      clock.mockReturnValue(5000);

      // False: the browser's own press of the button is prevented.
      expect(fireEvent.keyDown(document.activeElement!, { key: "Enter", repeat: true })).toBe(false);
      expect(opener).toHaveFocus();
      expect(pressed).toBe(0);
    });

    it("lets a later Enter through", async () => {
      const { user, clock } = await closeOverOpener();

      clock.mockReturnValue(1500);
      await user.keyboard("{Enter}");

      expect(pressed).toBe(1);
    });

    it.each([
      ["another key", (user: ReturnType<typeof userEvent.setup>) => user.keyboard("a")],
      ["a click", (user: ReturnType<typeof userEvent.setup>) => user.click(document.body)],
    ])("stops waiting after %s", async (_what, doSomething) => {
      const { user, opener } = await closeOverOpener();

      await doSomething(user);
      act(() => opener.focus());
      await user.keyboard("{Enter}");

      expect(pressed).toBe(1);
    });
  });

  it("scrolls the whole row of the box that gets focus into view", async () => {
    const scrolled: [Element, unknown][] = [];
    Element.prototype.scrollIntoView = function (this: Element, options) {
      scrolled.push([this, options]);
    };
    const row = (index: number) => [boxes()[index]!.parentElement, { block: "nearest" }];
    try {
      const user = await openChecklist();
      expect(scrolled.at(-1)).toEqual(row(0));
      await user.keyboard("{ArrowDown}");
      expect(scrolled.at(-1)).toEqual(row(1));
      await user.tab();
      expect(scrolled.at(-1)).toEqual(row(2));
      await user.keyboard("{ArrowUp}");
      expect(scrolled.at(-1)).toEqual(row(1));
    } finally {
      Reflect.deleteProperty(Element.prototype, "scrollIntoView");
    }
  });

  it("ignores held and repeated keys", async () => {
    await openChecklist();
    const [first] = boxes();

    for (const init of [
      { key: "s", altKey: true, repeat: true },
      { key: "s", repeat: true },
      { key: "Enter", repeat: true },
      { key: "Enter", altKey: true, repeat: true },
      { key: " ", repeat: true },
    ]) {
      expect(fireEvent.keyDown(first!, init)).toBe(false);
    }
    await flush();

    expect(dialog()).toBeInTheDocument();
    expect(first).not.toBeChecked();
    expect(writes()).toEqual([]);
  });

  it("starts at once when there are no items", async () => {
    answerItems = items([]);

    await openChecklist();

    expect(dialog()).not.toBeInTheDocument();
    expect(writes()).toEqual(["start {}"]);
  });

  it.each([
    ["no answer", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["an error", async () => json({}, 500)],
    ["an answer with no list", async () => json({})],
    ["an empty answer", async () => json(null)],
  ])("starts at once after %s for the items", async (_name, answer) => {
    answerItems = answer;

    await openChecklist();

    expect(dialog()).not.toBeInTheDocument();
    expect(writes()).toEqual(["start {}"]);
    expect(readout()).not.toHaveTextContent("failed");
  });

  it("gives up on items that don't come, and starts", async () => {
    let signal: AbortSignal | null | undefined;
    answerItems = (given) => {
      signal = given;
      return new Promise<Response>(() => {});
    };
    await open();
    vi.useFakeTimers();

    await altS();
    await act(() => vi.advanceTimersByTimeAsync(1999));
    expect(writes()).toEqual([]);
    await act(() => vi.advanceTimersByTimeAsync(1));

    expect(writes()).toEqual(["start {}"]);
    expect(signal?.aborted).toBe(true);
    expect(dialog()).not.toBeInTheDocument();
  });

  it("opens nothing and starts nothing over a dialog opened while loading", async () => {
    let release!: (response: Response) => void;
    answerItems = () => new Promise((resolve) => (release = resolve));
    const user = await open();
    await altS();
    await user.keyboard("{Control>}k{/Control}");

    await act(async () => release(json({ items: ITEMS })));

    expect(dialog()).not.toBeInTheDocument();
    expect(writes()).toEqual([]);
  });

  it("says so on the timer's line when the start fails, and logs no item", async () => {
    const logged = (["log", "info", "warn", "error", "debug"] as const).map((name) =>
      vi.spyOn(console, name),
    );
    answerStart = async () => json({}, 500);
    const user = await openChecklist();

    await user.keyboard("{Enter}");

    expect(dialog()).not.toBeInTheDocument();
    expect(readout()).toHaveTextContent("timer action failed");
    expect(JSON.stringify(logged.map((spy) => spy.mock.calls))).not.toContain("pretend");
    logged.forEach((spy) => spy.mockRestore());
  });

  it("reloads with no note when the run was started elsewhere", async () => {
    const user = await openChecklist();
    answerStart = async () => {
      state = "running";
      return json({ code: "timer_refused", detail: "Refused." }, 409);
    };

    await user.keyboard("{Enter}");

    expect(readout()).toHaveTextContent("running");
    expect(readout()).not.toHaveTextContent("failed");
  });
});
