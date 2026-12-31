import { act, createEvent, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { Section } from "../sections/registry";
import { standInForModalDialogs } from "../test-dialogs";
import { stubFetchBesideTimer } from "../test-timer";
import { LAPSE_LOGGED } from "./openLapseLog";

// A section that makes no request of its own.
const sections: readonly Section[] = [
  { id: "start", label: "Start", path: "/", component: () => <h1>Start</h1> },
];

const LAPSES = "/api/activity/lapses";
const consoleMethods = ["debug", "error", "info", "log", "trace", "warn"] as const;
const fetchMock = vi.fn<typeof fetch>();
let restoreDialogs: () => void;
let answer: () => Promise<Response>;

const stored = () => Promise.resolve(new Response('{"id": 1}', { status: 201 }));
const refused = () => Promise.resolve(new Response("{}", { status: 422 }));

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  answer = stored;
  fetchMock.mockReset();
  // The shell also posts section opens, which get their own answer.
  fetchMock.mockImplementation((url) =>
    url === LAPSES ? answer() : Promise.resolve(new Response('{"id": 9}', { status: 201 })),
  );
  stubFetchBesideTimer(fetchMock);
  for (const method of consoleMethods) {
    vi.spyOn(console, method);
  }
  // Only the clock: a fixed local day, a few minutes after midnight.
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2031, 2, 5, 0, 10));
});

afterEach(() => {
  restoreDialogs();
  for (const method of consoleMethods) {
    expect(console[method]).not.toHaveBeenCalled();
  }
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const sent = () =>
  fetchMock.mock.calls
    .filter(([url]) => url === LAPSES)
    .map(([, init]) => ({ method: init?.method, body: JSON.parse(String(init?.body)) as unknown }));
const only = (body: object) => [{ method: "POST", body }];

const opener = () => screen.getByRole("button", { name: "Log a lapse" });
const dialog = () => screen.queryByRole("dialog", { name: "Log a lapse" });
const inDialog = () => within(screen.getByRole("dialog"));
const cause = (name: string) => inDialog().getByRole("radio", { name });
const minutes = () => inDialog().getByLabelText("Minutes lost (optional)");
const day = () => inDialog().getByLabelText("Day");
const time = () => inDialog().getByLabelText("Time (optional)");
const note = () => inDialog().getByLabelText("Note (optional)");
const save = () => inDialog().getByRole("button", { name: "Save" });
const cancel = () => inDialog().getByRole("button", { name: "Cancel" });
// The header's own line: the dialog's choice list has a status region too.
const status = () => document.querySelector<HTMLElement>('.lapse-log > [role="status"]')!;

/** Renders the app and opens the log with the keyboard. */
async function openLog({ strict = false } = {}) {
  const app = (
    <MemoryRouter>
      <App sections={sections} />
    </MemoryRouter>
  );
  render(strict ? <StrictMode>{app}</StrictMode> : app);
  const user = userEvent.setup();
  await user.tab();
  await user.tab();
  expect(opener()).toHaveFocus();
  await user.keyboard("{Enter}");
  return user;
}

describe("the lapse log", () => {
  it("is closed until the owner opens it", () => {
    render(
      <MemoryRouter>
        <App sections={sections} />
      </MemoryRouter>,
    );
    expect(dialog()).not.toBeInTheDocument();
    expect(status()).toBeEmptyDOMElement();
  });

  it("opens with nothing chosen, today's date and everything else empty", async () => {
    await openLog({ strict: true });
    expect(dialog()).toBeInTheDocument();
    for (const radio of inDialog().getAllByRole("radio")) {
      expect(radio).not.toBeChecked();
    }
    expect(day()).toHaveValue("2031-03-05");
    expect(minutes()).toHaveValue(null);
    expect(time()).toHaveValue("");
    expect(note()).toHaveValue("");
  });

  it("goes through causes, minutes, day, time, note, Save and Cancel in that order", async () => {
    const user = await openLog();
    expect(cause("1 Tired")).toHaveFocus();
    for (const next of [minutes, day, time, note, save, cancel]) {
      await user.tab();
      expect(next()).toHaveFocus();
    }
  });

  it("sends only the cause for a digit and Enter, then closes and says so", async () => {
    const user = await openLog();
    await user.keyboard("3");
    expect(cause("3 Avoiding a task")).toBeChecked();
    expect(sent()).toEqual([]);

    await user.keyboard("{Enter}");

    expect(sent()).toEqual(only({ cause: "avoiding_task" }));
    await waitFor(() => expect(dialog()).not.toBeInTheDocument());
    expect(opener()).toHaveFocus();
    expect(status()).toHaveTextContent("Lapse logged");
  });

  it.each([
    ["1", "tired"],
    ["2", "low_mood"],
    ["3", "avoiding_task"],
    ["4", "someone_asked"],
    ["5", "distracted"],
    ["6", "forgot_rule"],
  ])("sends cause %s as %s", async (digit, value) => {
    const user = await openLog();
    await user.keyboard(`${digit}{Enter}`);
    expect(sent()).toEqual(only({ cause: value }));
  });

  it("sends an earlier day without a time", async () => {
    const user = await openLog();
    await user.keyboard("1");
    await user.tab();
    await user.tab();
    await user.keyboard("2031-03-02{Enter}");
    expect(sent()).toEqual(only({ cause: "tired", day: "2031-03-02" }));
  });

  it("sends an earlier day, a time and a trimmed note", async () => {
    const user = await openLog();
    await user.keyboard("2");
    await user.tab();
    await user.tab();
    await user.keyboard("2031-03-02");
    await user.tab();
    await user.keyboard("21:30");
    await user.tab();
    await user.keyboard("  invented note 4  {Enter}");
    expect(sent()).toEqual(
      only({ cause: "low_mood", day: "2031-03-02", time: "21:30", note: "invented note 4" }),
    );
  });

  it("sends today's date along with a time", async () => {
    const user = await openLog();
    await user.keyboard("1");
    await user.tab();
    await user.tab();
    await user.tab();
    await user.keyboard("00:05{Enter}");
    expect(sent()).toEqual(only({ cause: "tired", day: "2031-03-05", time: "00:05" }));
  });

  it("sends the shown day once midnight has made it an earlier one", async () => {
    vi.setSystemTime(new Date(2031, 2, 5, 23, 59));
    const user = await openLog();
    vi.setSystemTime(new Date(2031, 2, 6, 0, 1));
    await user.keyboard("1{Enter}");
    expect(sent()).toEqual(only({ cause: "tired", day: "2031-03-05" }));
  });

  it("sends no day for an emptied date field, and no note for blanks", async () => {
    const user = await openLog();
    await user.keyboard("1");
    await user.tab();
    await user.tab();
    await user.keyboard("{Backspace}");
    expect(day()).toHaveValue("");
    await user.tab();
    await user.tab();
    await user.keyboard("   {Enter}");
    expect(sent()).toEqual(only({ cause: "tired" }));
  });

  it.each(["2031-03-06", "0206-03-02"])("sends nothing for the day %s", async (value) => {
    const user = await openLog();
    await user.keyboard("1");
    await user.tab();
    await user.tab();
    await user.keyboard(`${value}{Enter}`);
    expect(sent()).toEqual([]);
    expect(dialog()).toBeInTheDocument();
  });

  it.each(["1", "20", "240"])("sends %s minutes lost, typed with the keyboard", async (value) => {
    const user = await openLog();
    await user.keyboard("3");
    await user.tab();
    await user.keyboard(`${value}{Enter}`);
    expect(sent()).toEqual(only({ cause: "avoiding_task", minutes: Number(value) }));
    await waitFor(() => expect(dialog()).not.toBeInTheDocument());
  });

  it.each(["0", "241", "1.5"])("sends nothing for %s minutes lost", async (value) => {
    const user = await openLog();
    await user.keyboard("1");
    await user.tab();
    await user.keyboard(`${value}{Enter}`);
    expect(sent()).toEqual([]);
    expect(dialog()).toBeInTheDocument();
  });

  it("doesn't let the wheel step the focused minutes field, and scrolls otherwise", async () => {
    const user = await openLog({ strict: true });

    // jsdom doesn't step numbers on wheel, so this checks that the browser is told not to.
    const unfocused = createEvent.wheel(minutes(), { deltaY: 100 });
    fireEvent(minutes(), unfocused);
    expect(unfocused.defaultPrevented).toBe(false);

    await user.tab();
    const focused = createEvent.wheel(minutes(), { deltaY: 100 });
    fireEvent(minutes(), focused);
    expect(focused.defaultPrevented).toBe(true);
    expect(minutes()).toHaveFocus();
  });

  it("shows why the backend refused a lapse, and keeps what was typed", async () => {
    const why = "An invented reason for refusing.";
    answer = () =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            detail: "invented",
            code: "validation_failed",
            errors: [{ loc: [], msg: why, type: "invalid_entry" }],
          }),
          { status: 422 },
        ),
      );
    const user = await openLog();
    await user.keyboard("1");
    await user.tab();
    await user.keyboard("45{Enter}");

    expect(await inDialog().findByRole("alert")).toHaveTextContent(
      `The lapse wasn't saved. ${why}`,
    );
    expect(cause("1 Tired")).toBeChecked();
    expect(minutes()).toHaveValue(45);
  });

  it.each([
    ["is stored", stored, 1],
    ["is refused", refused, 0],
  ])("says the hours changed only when the lapse %s", async (_name, result, times) => {
    answer = result;
    const heard = vi.fn();
    window.addEventListener(LAPSE_LOGGED, heard);
    const user = await openLog();
    await user.keyboard("1{Enter}");
    await act(async () => {});
    window.removeEventListener(LAPSE_LOGGED, heard);
    expect(heard).toHaveBeenCalledTimes(times);
  });

  it("limits the note to the backend's 500 characters", async () => {
    await openLog();
    expect(note()).toHaveAttribute("maxlength", "500");
  });

  it("leaves a digit typed in the note to the note", async () => {
    const user = await openLog();
    await user.keyboard("1");
    for (let stop = 0; stop < 4; stop += 1) {
      await user.tab();
    }
    await user.keyboard("5");
    expect(note()).toHaveValue("5");
    expect(cause("1 Tired")).toBeChecked();
  });

  it("sends nothing on Enter with no cause, and asks for one until it has it", async () => {
    const user = await openLog();
    await user.keyboard("{Enter}");
    expect(sent()).toEqual([]);
    expect(inDialog().getByRole("alert")).toHaveTextContent("Choose a cause.");

    await user.keyboard("1");

    expect(inDialog().queryByRole("alert")).not.toBeInTheDocument();
    expect(sent()).toEqual([]);
  });

  it("sends nothing on Esc and returns focus to the button", async () => {
    const user = await openLog();
    await user.keyboard("1{Escape}");
    expect(dialog()).not.toBeInTheDocument();
    expect(opener()).toHaveFocus();
    expect(sent()).toEqual([]);
  });

  it("sends nothing on Cancel, returns focus and starts empty the next time", async () => {
    const user = await openLog();
    await user.keyboard("1");
    for (let stop = 0; stop < 6; stop += 1) {
      await user.tab();
    }
    expect(cancel()).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(dialog()).not.toBeInTheDocument();
    expect(opener()).toHaveFocus();
    expect(sent()).toEqual([]);

    await user.keyboard("{Enter}");
    expect(cause("1 Tired")).not.toBeChecked();
  });

  // A click doesn't focus a button in every engine, so the browser can't be left to give it back.
  it("puts focus on the button even if it didn't have it when the dialog opened", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <App sections={sections} />
      </MemoryRouter>,
    );
    act(() => opener().click());
    expect(dialog()).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(opener()).toHaveFocus();
  });

  it.each([
    ["is refused", refused],
    ["gets no answer", () => Promise.reject(new TypeError("synthetic network failure"))],
  ])("keeps what was entered when the save %s", async (_name, failure) => {
    answer = failure;
    const user = await openLog();
    await user.keyboard("4");
    for (let stop = 0; stop < 4; stop += 1) {
      await user.tab();
    }
    await user.keyboard("invented note 7{Enter}");

    expect(await inDialog().findByRole("alert")).toHaveTextContent(
      "The lapse wasn't saved. Check the day and time, then try again.",
    );
    expect(cause("4 Someone asked")).toBeChecked();
    expect(note()).toHaveValue("invented note 7");
    expect(status()).toBeEmptyDOMElement();

    answer = stored;
    await user.keyboard("{Enter}");
    await waitFor(() => expect(dialog()).not.toBeInTheDocument());
    expect(sent()).toHaveLength(2);
    expect(status()).toHaveTextContent("Lapse logged");
  });

  it("sends once for a second Enter while the first save is going", async () => {
    answer = () => new Promise(() => {});
    const user = await openLog();
    await user.keyboard("1{Enter}{Enter}");
    expect(sent()).toHaveLength(1);
  });

  it("only opens while the Enter on its button is held", async () => {
    await openLog();
    const focused = document.activeElement!;
    const form = focused.closest("form")!;

    for (let repeat = 0; repeat < 3; repeat++) {
      // What the browser does with an Enter nobody took: it submits the form.
      if (fireEvent.keyDown(focused, { key: "Enter", code: "Enter", repeat: true })) {
        act(() => form.requestSubmit());
      }
    }

    expect(dialog()).toBeInTheDocument();
    expect(inDialog().queryByRole("alert")).not.toBeInTheDocument();
    expect(sent()).toHaveLength(0);
  });

  it("lets a held Tab or Shift+Tab move on past its button", async () => {
    await openLog();
    await userEvent.keyboard("{Escape}");
    const held = { key: "Tab", code: "Tab", repeat: true };

    fireEvent.keyDown(document.body, { key: "Tab", code: "Tab" });

    expect(fireEvent.keyDown(opener(), held)).toBe(true);
    expect(fireEvent.keyDown(opener(), { ...held, shiftKey: true })).toBe(true);
  });

  it("repeats a key that is typed in the dialog", async () => {
    await openLog();

    fireEvent.keyDown(note(), { key: "Backspace" });

    expect(fireEvent.keyDown(note(), { key: "Backspace", repeat: true })).toBe(true);
  });

  it("doesn't open again while the Enter that saved is still held", async () => {
    const user = await openLog();
    await user.keyboard("1{Enter}");
    await waitFor(() => expect(dialog()).not.toBeInTheDocument());

    // user-event marks no keydown as a repeat, so send one as the browser would.
    const repeat = new KeyboardEvent("keydown", {
      key: "Enter",
      repeat: true,
      bubbles: true,
      cancelable: true,
    });
    act(() => void opener().dispatchEvent(repeat));

    expect(repeat.defaultPrevented).toBe(true);
    expect(dialog()).not.toBeInTheDocument();
  });

  it.each([
    [true, "Lapse logged"],
    [false, "The lapse wasn't saved"],
  ])("reports a save that ends after Esc without reopening (stored: %s)", async (ok, text) => {
    let finish = () => {};
    answer = () =>
      new Promise((resolve) => {
        finish = () => resolve(new Response('{"id": 1}', { status: ok ? 201 : 500 }));
      });
    const user = await openLog();
    await user.keyboard("1{Enter}{Escape}");
    expect(status()).toBeEmptyDOMElement();

    await act(async () => finish());

    await waitFor(() => expect(status()).toHaveTextContent(text));
    expect(dialog()).not.toBeInTheDocument();

    await user.keyboard("{Enter}");
    expect(status()).toBeEmptyDOMElement();
  });

  it("keeps the dialog's plain keys from listeners on the page", async () => {
    const user = await openLog();
    const heard: string[] = [];
    const listener = (event: KeyboardEvent) => heard.push(event.key);
    document.addEventListener("keydown", listener);
    await user.keyboard("19n");
    document.removeEventListener("keydown", listener);
    expect(heard).toEqual([]);
  });
});
