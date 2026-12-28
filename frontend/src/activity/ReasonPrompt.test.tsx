import { readFileSync } from "node:fs";

import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { Link, MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { Section } from "../sections/registry";
import { useAskReason } from "./reason";
import { stubFetchBesideTimer } from "../test-timer";

/** Stands for a later feature. Its buttons "skip" something and ask why. */
function SyntheticSection() {
  const askReason = useAskReason();
  return (
    <>
      <button type="button" onClick={() => askReason(7)}>
        Skip
      </button>
      <button type="button" onClick={() => askReason(8)}>
        Skip another
      </button>
      <button type="button" onClick={() => askReason(null)}>
        Skip unrecorded
      </button>
      <button type="button" onClick={() => askReason(undefined)}>
        Skip without id
      </button>
      {/* The answer arrives later, as from a route, while focus is wherever the owner put it. */}
      <button type="button" onClick={() => setTimeout(() => askReason(9), 1000)}>
        Skip slowly
      </button>
      <input aria-label="Field" />
      <select aria-label="Picker">
        <option>One</option>
      </select>
      <div onKeyDown={(event) => event.key !== "Tab" && event.preventDefault()}>
        <button type="button">Takes its keys</button>
      </div>
      <dialog open>
        <button type="button">In a dialog</button>
      </dialog>
      <Link to="/other">Leave</Link>
    </>
  );
}

const sections: readonly Section[] = [
  { id: "synthetic", label: "Synthetic", path: "/", component: SyntheticSection },
  { id: "other", label: "Other", path: "/other", component: () => <h1>Other</h1> },
];

const fetchMock = vi.fn<typeof fetch>();
const consoleMethods = ["debug", "error", "info", "log", "trace", "warn"] as const;

/** Every request except the shell's section opens. */
const answers = () =>
  fetchMock.mock.calls.filter(([url]) => url !== "/api/activity/section-opens");

function expectSent(entryId: number, body: object) {
  expect(answers()).toHaveLength(1);
  const [url, init] = answers()[0] ?? [];
  expect(url).toBe(`/api/activity/${entryId}/reason`);
  expect(init?.method).toBe("POST");
  expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
  expect(JSON.parse(String(init?.body))).toEqual(body);
}

const prompt = () => screen.queryByRole("form", { name: "Reason prompt" });
const inPrompt = () => within(screen.getByRole("form", { name: "Reason prompt" }));
const button = (name: string) => screen.getByRole("button", { name });
const noteField = () => screen.getByRole("textbox", { name: "Note" });
const radio = (name: string) => screen.getByRole("radio", { name });
/** The prompt's own announcement; its choice list and the header have a status too. */
const announcement = () =>
  screen.getAllByRole("status").find((region) => !region.closest("header, form")) as HTMLElement;

function setup({ strict = false, advanceTimers = false } = {}) {
  const user = userEvent.setup(
    advanceTimers ? { advanceTimers: (ms) => vi.advanceTimersByTime(ms) } : {},
  );
  const app = (
    <MemoryRouter>
      <App sections={sections} />
    </MemoryRouter>
  );
  render(strict ? <StrictMode>{app}</StrictMode> : app);
  return user;
}

/** Tabs to the button and presses Enter. */
async function press(user: ReturnType<typeof userEvent.setup>, name: string) {
  for (let stop = 0; stop < 20 && document.activeElement !== button(name); stop += 1) {
    await user.tab();
  }
  expect(button(name)).toHaveFocus();
  await user.keyboard("{Enter}");
}

function fakeTimers() {
  vi.useFakeTimers();
  // Testing Library only advances fake timers that it takes for Jest's.
  vi.stubGlobal("jest", { advanceTimersByTime: (ms: number) => vi.advanceTimersByTime(ms) });
}

const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockImplementation(async () => new Response('{"id":1}'));
  stubFetchBesideTimer(fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("reason prompt", () => {
  it("shows nothing, and takes no keys, until it is asked for", async () => {
    const user = setup();
    expect(announcement()).toBeEmptyDOMElement();

    await user.keyboard("1n{Escape}");

    expect(prompt()).not.toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it.each(["Skip unrecorded", "Skip without id"])("shows nothing with no id: %s", async (name) => {
    const user = setup();

    await press(user, name);
    await user.keyboard("1");

    expect(prompt()).not.toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it("appears outside the section's content, announced, without moving focus", async () => {
    const user = setup();
    const region = announcement();

    await press(user, "Skip");

    expect(prompt()).toBeInTheDocument();
    expect(screen.getByRole("main")).not.toContainElement(prompt());
    expect(button("Skip")).toHaveFocus();
    // The same element as before the prompt, so the change is announced.
    expect(announcement()).toBe(region);
    expect(region).toHaveTextContent(
      "Why? Press 1 for No time, 2 for Not feeling it, 3 for Wrong timing, " +
        "4 for The rule is wrong, N for a note, or Escape to dismiss.",
    );
  });

  it("leaves focus where it is when the answer arrives late", async () => {
    fakeTimers();
    const user = setup({ advanceTimers: true });
    await press(user, "Skip slowly");
    const field = screen.getByRole("textbox", { name: "Field" });
    field.focus();

    await wait(1000);

    expect(prompt()).toBeInTheDocument();
    expect(field).toHaveFocus();
  });

  it.each([
    ["1", "no_time"],
    ["2", "not_feeling_it"],
    ["3", "wrong_timing"],
    ["4", "rule_wrong"],
  ])("answers %s with one request and closes", async (digit, reason) => {
    const user = setup();
    await press(user, "Skip");

    await user.keyboard(digit);
    await user.keyboard(digit);

    expectSent(7, { reason });
    expect(prompt()).not.toBeInTheDocument();
    expect(announcement()).toBeEmptyDOMElement();
  });

  it("answers once under StrictMode", async () => {
    const user = setup({ strict: true });
    await press(user, "Skip");

    await user.keyboard("1");

    expectSent(7, { reason: "no_time" });
  });

  it("ignores a digit beyond the four reasons", async () => {
    const user = setup();
    await press(user, "Skip");

    await user.keyboard("05");

    expect(prompt()).toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it.each(["Control", "Alt", "Meta"])("ignores keys pressed with %s", async (modifier) => {
    const user = setup();
    await press(user, "Skip");

    await user.keyboard(`{${modifier}>}1n{Escape}{/${modifier}}`);

    expect(answers()).toHaveLength(0);
    expect(prompt()).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Note" })).not.toBeInTheDocument();
  });

  it("ignores a held key", async () => {
    const user = setup();
    await press(user, "Skip");

    fireEvent.keyDown(document.body, { key: "1", repeat: true });

    expect(answers()).toHaveLength(0);
    expect(prompt()).toBeInTheDocument();
  });

  it("opens an empty note field however long N is held", async () => {
    const user = setup();
    await press(user, "Skip");

    await user.keyboard("{n>}");
    for (let repeat = 0; repeat < 3; repeat++) {
      // What the browser does with a letter nobody took: it types it.
      if (fireEvent.keyDown(noteField(), { key: "n", code: "KeyN", repeat: true })) {
        fireEvent.change(noteField(), { target: { value: `${(noteField() as HTMLInputElement).value}n` } });
      }
    }
    await user.keyboard("{/n}");

    expect(noteField()).toHaveValue("");
  });

  it("types nothing when N is held to get back to the note field", async () => {
    const user = setup();
    await press(user, "Skip");
    // The note ends in the letter that is held later.
    await user.keyboard("nplan");
    await user.click(radio("1 No time"));

    await user.keyboard("{n>}");
    expect(noteField()).toHaveFocus();
    for (let repeat = 0; repeat < 3; repeat++) {
      const typed = fireEvent.keyDown(noteField(), { key: "n", code: "KeyN", repeat: true });
      expect(typed).toBe(false);
      // What the browser does with a letter nobody took: it types it.
      if (typed) {
        fireEvent.change(noteField(), { target: { value: `${(noteField() as HTMLInputElement).value}n` } });
      }
    }
    await user.keyboard("{/n}");

    expect(noteField()).toHaveValue("plan");
  });

  it("repeats a key first pressed in the note field", async () => {
    const user = setup();
    await press(user, "Skip");
    await user.keyboard("n");
    const repeats = (key: string, code: string) =>
      fireEvent.keyDown(noteField(), { key, code, repeat: true });

    await user.keyboard("{Backspace>}");
    expect(repeats("Backspace", "Backspace")).toBe(true);
    await user.keyboard("{/Backspace}n");
    expect(repeats("n", "KeyN")).toBe(true);
    // Shift pressed during the hold is still the same key.
    expect(repeats("N", "KeyN")).toBe(true);
  });

  it("doesn't send with the held Enter that opened the note field", async () => {
    const user = setup();
    await press(user, "Skip");
    await user.click(radio("1 No time"));
    button("Add a note N").focus();

    await user.keyboard("{Enter>}");
    if (fireEvent.keyDown(noteField(), { key: "Enter", code: "Enter", repeat: true })) {
      act(() => noteField().closest("form")!.requestSubmit());
    }

    expect(answers()).toHaveLength(0);
    expect(prompt()).toBeInTheDocument();
  });

  it("leaves typing in a section's text field alone", async () => {
    const user = setup();
    await press(user, "Skip");
    const field = screen.getByRole("textbox", { name: "Field" });
    field.focus();

    await user.keyboard("12n{Escape}");

    expect(field).toHaveValue("12n");
    expect(prompt()).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Note" })).not.toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it("leaves keys on a select alone", async () => {
    const user = setup();
    await press(user, "Skip");
    screen.getByRole("combobox", { name: "Picker" }).focus();

    await user.keyboard("1{Escape}");

    expect(answers()).toHaveLength(0);
    expect(prompt()).toBeInTheDocument();
  });

  it.each(["Takes its keys", "In a dialog"])(
    "leaves keys meant for something else: %s",
    async (name) => {
      const user = setup();
      await press(user, "Skip");
      button(name).focus();

      await user.keyboard("1n{Escape}");

      expect(answers()).toHaveLength(0);
      expect(prompt()).toBeInTheDocument();
      expect(screen.queryByRole("textbox", { name: "Note" })).not.toBeInTheDocument();
    },
  );

  it.each(["n", "N"])("opens the note on %s, and Enter sends a note alone", async (key) => {
    const user = setup();
    await press(user, "Skip");

    await user.keyboard(key);
    expect(noteField()).toHaveFocus();
    expect(noteField()).toHaveValue("");
    expect(noteField()).toHaveAttribute("maxlength", "500");
    await user.keyboard("  12 synthetic words  {Enter}");

    expectSent(7, { note: "12 synthetic words" });
    expect(prompt()).not.toBeInTheDocument();
  });

  it("sends nothing on Enter in an empty note", async () => {
    const user = setup();
    await press(user, "Skip");

    await user.keyboard("n   {Enter}");

    expect(answers()).toHaveLength(0);
    expect(prompt()).toBeInTheDocument();
  });

  it("sends a note with a reason chosen by Tab and the arrow keys", async () => {
    const user = setup();
    await press(user, "Skip");
    await user.keyboard("nsynthetic note");

    // Backwards, Tab enters a group with nothing chosen at its last option.
    await user.tab({ shift: true });
    expect(radio("4 The rule is wrong")).toHaveFocus();
    await user.keyboard("{ArrowLeft}");
    // An arrow key chooses; it never sends.
    expect(answers()).toHaveLength(0);
    await user.keyboard("{Enter}");

    expectSent(7, { reason: "wrong_timing", note: "synthetic note" });
  });

  it("sends a typed note along with a digit", async () => {
    const user = setup();
    await press(user, "Skip");
    await user.keyboard("nsynthetic note");

    await user.tab({ shift: true });
    await user.keyboard("2");

    expectSent(7, { reason: "not_feeling_it", note: "synthetic note" });
  });

  it("reaches the prompt's buttons with Tab from a text field", async () => {
    const user = setup();
    await press(user, "Skip");
    screen.getByRole("textbox", { name: "Field" }).focus();

    for (let stop = 0; stop < 20 && !prompt()?.contains(document.activeElement); stop += 1) {
      await user.tab();
    }
    expect(radio("1 No time")).toHaveFocus();
    await user.keyboard(" ");
    expect(answers()).toHaveLength(0);
    await user.tab();
    expect(inPrompt().getByRole("button", { name: /^Send/ })).toHaveFocus();
    await user.tab();
    expect(inPrompt().getByRole("button", { name: /^Add a note/ })).toHaveFocus();
    await user.tab();
    expect(inPrompt().getByRole("button", { name: /^Dismiss/ })).toHaveFocus();
    await user.tab({ shift: true });
    await user.tab({ shift: true });
    await user.keyboard("{Enter}");

    expectSent(7, { reason: "no_time" });
  });

  it("opens the note from its button", async () => {
    const user = setup();
    await press(user, "Skip");

    await user.click(inPrompt().getByRole("button", { name: /^Add a note/ }));

    expect(noteField()).toHaveFocus();
  });

  it("returns to the note on N once it is open", async () => {
    const user = setup();
    await press(user, "Skip");
    await user.keyboard("n");
    await user.tab({ shift: true });

    await user.keyboard("n");

    expect(noteField()).toHaveFocus();
    expect(noteField()).toHaveValue("");
  });

  it("leaves the timer's Alt chords alone, also from inside", async () => {
    const user = setup();
    await press(user, "Skip");

    // Alt N is the timer's, and N alone opens the note.
    await user.keyboard("{Alt>}n{/Alt}{Alt>}s{/Alt}");
    expect(screen.queryByRole("textbox", { name: "Note" })).not.toBeInTheDocument();
    await user.tab({ shift: true });
    await user.keyboard("{Alt>}n{/Alt}{Alt>}o{/Alt}{Alt>}x{/Alt}");

    expect(screen.queryByRole("textbox", { name: "Note" })).not.toBeInTheDocument();
    expect(prompt()).toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it("is dismissed by Esc, sending nothing", async () => {
    const user = setup();
    await press(user, "Skip");

    await user.keyboard("{Escape}1");

    expect(prompt()).not.toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it("is dismissed by Esc from its own note field", async () => {
    const user = setup();
    await press(user, "Skip");
    await user.keyboard("nsynthetic note");

    await user.keyboard("{Escape}");

    expect(prompt()).not.toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it("is dismissed by its button", async () => {
    const user = setup();
    await press(user, "Skip");

    await user.click(inPrompt().getByRole("button", { name: /^Dismiss/ }));

    expect(prompt()).not.toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it("goes away after 30 seconds, sending nothing", async () => {
    fakeTimers();
    const user = setup({ advanceTimers: true });
    await press(user, "Skip");

    await wait(29_900);
    expect(prompt()).toBeInTheDocument();
    await wait(100);

    expect(prompt()).not.toBeInTheDocument();
    await user.keyboard("1");
    expect(answers()).toHaveLength(0);
  });

  it("stops the time while focus is inside, then runs what was left", async () => {
    fakeTimers();
    const user = setup({ advanceTimers: true });
    await press(user, "Skip");
    await wait(20_000);
    await user.keyboard("n");

    await wait(60_000);
    // Moving within the prompt, and the window losing focus, keep it stopped.
    await user.tab({ shift: true });
    await wait(60_000);
    fireEvent.focusOut(document.activeElement as Element);
    await wait(60_000);
    expect(prompt()).toBeInTheDocument();

    screen.getByRole("textbox", { name: "Field" }).focus();
    await wait(9_800);
    expect(prompt()).toBeInTheDocument();
    await wait(200);

    expect(prompt()).not.toBeInTheDocument();
    expect(answers()).toHaveLength(0);
  });

  it("is replaced by a newer prompt, which starts fresh", async () => {
    fakeTimers();
    const user = setup({ advanceTimers: true });
    await press(user, "Skip");
    await user.keyboard("nold note");
    screen.getByRole("textbox", { name: "Field" }).focus();
    await wait(20_000);
    const spoken = announcement().firstChild;

    await press(user, "Skip another");

    expect(screen.queryByRole("textbox", { name: "Note" })).not.toBeInTheDocument();
    // A new node, so that the same words are announced again.
    expect(announcement().firstChild).not.toBe(spoken);
    await wait(29_000);
    expect(prompt()).toBeInTheDocument();
    expect(answers()).toHaveLength(0);
    await user.keyboard("1");
    expectSent(8, { reason: "no_time" });
  });

  it("stays while the owner changes section", async () => {
    const user = setup();
    await press(user, "Skip");

    await user.click(screen.getByRole("link", { name: "Leave" }));
    await user.keyboard("4");

    expectSent(7, { reason: "rule_wrong" });
  });

  it.each([
    ["no answer", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["already answered", async () => new Response('{"detail":"x","code":"y"}', { status: 409 })],
    ["a server error", async () => new Response("{}", { status: 500 })],
    ["an answer that isn't JSON", async () => new Response("oops")],
  ])("closes and stays silent on %s", async (_name, answer) => {
    const spies = consoleMethods.map((method) => vi.spyOn(console, method));
    const unhandled = vi.fn();
    process.on("unhandledRejection", unhandled);
    const user = setup();
    await press(user, "Skip");
    fetchMock.mockImplementation(answer);

    await user.keyboard("nsynthetic note{Enter}");
    await act(() => new Promise((resolve) => setTimeout(resolve, 10)));
    process.off("unhandledRejection", unhandled);

    expect(prompt()).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(unhandled).not.toHaveBeenCalled();
    for (const spy of spies) {
      expect(spy).not.toHaveBeenCalled();
    }
  });

  it("stays in view, with controls 44px high", () => {
    // Read from disk: vitest replaces imported stylesheets with empty ones.
    const styles = readFileSync("src/styles.css", "utf8").replaceAll("\r\n", "\n");
    const rule = (selector: string) => styles.split(`\n${selector} {`)[1]?.split("}")[0];
    expect(rule(".reason-dock")).toContain("position: sticky;");
    expect(rule(".reason-note input")).toContain("min-height: 2.75rem;");
    expect(rule(".reason-actions .button")).toContain("min-height: 2.75rem;");
  });
});
