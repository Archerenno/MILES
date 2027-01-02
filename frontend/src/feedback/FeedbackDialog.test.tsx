import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { FeedbackNote } from "../api/feedback";
import type { Section } from "../sections/registry";
import { standInForModalDialogs } from "../test-dialogs";
import { stubFetchBesideTimer } from "../test-timer";
import Feedback from "./Feedback";

const sections: readonly Section[] = [
  { id: "start", label: "Start", path: "/", component: () => <h1>Start</h1> },
  {
    id: "notes",
    label: "Notes",
    path: "/notes",
    component: () => (
      <>
        <h1>Notes page</h1>
        <input aria-label="Scratch" />
      </>
    ),
  },
  { id: "feedback", label: "Feedback", path: "/feedback", component: Feedback, unlisted: true },
];

function note(changes: Partial<FeedbackNote> = {}): FeedbackNote {
  return {
    id: 1,
    text: "An invented note",
    section: "notes",
    created_at: "2031-01-02T03:04:00Z",
    sent_at: null,
    issue_number: null,
    issue_url: null,
    failure_code: null,
    ...changes,
  };
}

const SENT = note({
  sent_at: "2031-01-02T03:05:00Z",
  issue_number: 101,
  issue_url: "https://github.com/example/repo/issues/101",
});

interface Call {
  method: string;
  path: string;
  body: unknown;
}

/** What the stand-in backend answers. Each test sets the parts it cares about. */
let calls: Call[];
let onSave: () => Promise<Response>;
let onSend: () => Promise<Response>;
let onList: () => Promise<Response>;
let restoreDialogs: () => void;

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));

function held() {
  let answer!: (body: unknown) => void;
  const promise = new Promise<Response>((resolve) => {
    answer = (body) => resolve(new Response(JSON.stringify(body)));
  });
  return { promise, answer };
}

beforeEach(() => {
  restoreDialogs = standInForModalDialogs();
  calls = [];
  onSave = () => json(note());
  onSend = () => json(SENT);
  onList = () => json({ notes: [] });
  stubFetchBesideTimer((input, init) => {
    const path = String(input);
    if (!path.startsWith("/api/feedback")) {
      return new Promise<Response>(() => {});
    }
    const method = init?.method ?? "GET";
    calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (method === "GET") {
      return onList();
    }
    return path.endsWith("/send") ? onSend() : onSave();
  });
});

afterEach(() => {
  restoreDialogs();
  vi.unstubAllGlobals();
});

function renderApp(path = "/notes") {
  const user = userEvent.setup();
  render(
    <StrictMode>
      <MemoryRouter initialEntries={[path]}>
        <App sections={sections} />
      </MemoryRouter>
    </StrictMode>,
  );
  return user;
}

const dialog = () => screen.queryByRole("dialog", { name: "Send feedback" });
const box = () => screen.getByRole("textbox", { name: /Note/ });
const button = (name: RegExp) => within(dialog()!).getByRole("button", { name });
const saves = () => calls.filter((c) => c.method === "POST" && c.path === "/api/feedback");
const sends = () => calls.filter((c) => c.path.endsWith("/send"));
type User = ReturnType<typeof userEvent.setup>;

describe("the feedback dialog", () => {
  it.each([
    ["/", null],
    ["/notes", "notes"],
    ["/feedback", "feedback"],
  ])("opens with Alt F on %s, and sends that section", async (path, typing) => {
    const user = renderApp(path);
    await user.keyboard("{Alt>}f{/Alt}");
    expect(box()).toHaveFocus();
    await user.keyboard("A title{Enter}and more{Control>}{Enter}{/Control}");
    await screen.findByRole("link", { name: "issue #101" });
    expect(saves()).toEqual([
      expect.objectContaining({
        body: {
          text: "A title\nand more",
          section: typing ?? "start",
          client_token: expect.any(String),
        },
      }),
    ]);
    expect(sends()).toEqual([{ method: "POST", path: "/api/feedback/1/send", body: {} }]);
  });

  it("has the text box focused before the key after Alt F arrives", () => {
    renderApp();
    // Outside act, which would draw the dialog before the next line however React scheduled it.
    vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", false);
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "f", altKey: true }));
    expect(box()).toHaveFocus();
  });

  it("works while typing, and gives focus back with the keyboard alone", async () => {
    const user = renderApp();
    await user.click(screen.getByRole("textbox", { name: "Scratch" }));
    await user.keyboard("{Alt>}f{/Alt}something{Control>}{Enter}{/Control}");
    await waitFor(() => expect(button(/Close/)).toHaveFocus());
    await user.keyboard("{Enter}");
    expect(dialog()).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Scratch" })).toHaveFocus();
  });

  it("opens from the command palette", async () => {
    const user = renderApp();
    await user.keyboard("{Control>}k{/Control}send feedback{Enter}");
    expect(box()).toHaveFocus();
  });

  it("says the issue is public, and Esc cancels without sending anything", async () => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}secret thought");
    expect(dialog()).toHaveTextContent("public issue on GitHub");
    await user.keyboard("{Escape}");
    expect(dialog()).not.toBeInTheDocument();
    expect(calls).toEqual([]);
    await user.keyboard("{Alt>}f{/Alt}");
    expect(box()).toHaveValue("");
  });

  it("sends nothing for an empty note", async () => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}   {Control>}{Enter}{/Control}");
    expect(screen.getByRole("alert")).toHaveTextContent("Write something first.");
    expect(calls).toEqual([]);
  });

  it("saves before it sends, and once however often the key is pressed", async () => {
    const saving = held();
    const sending = held();
    onSave = () => saving.promise;
    onSend = () => sending.promise;
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}twice");
    await user.keyboard("{Control>}{Enter}{Enter}{/Control}");
    await user.click(button(/Send/));
    expect(saves()).toHaveLength(1);
    expect(sends()).toHaveLength(0);
    await act(async () => saving.answer(note()));
    await user.keyboard("{Control>}{Enter}{/Control}");
    expect(sends()).toHaveLength(1);
    await act(async () => sending.answer(SENT));
    await user.keyboard("{Control>}{Enter}{/Control}");
    expect(sends()).toHaveLength(1);
    expect(dialog()).not.toBeInTheDocument();
  });

  it.each([
    ["Esc", (user: User) => user.keyboard("{Escape}")],
    ["the Cancel button", (user: User) => user.click(button(/Cancel/))],
  ])("never sends a note closed with %s while it's being saved", async (_, cancel) => {
    const saving = held();
    onSave = () => saving.promise;
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}regretted{Control>}{Enter}{/Control}");
    await cancel(user);
    expect(dialog()).not.toBeInTheDocument();
    onList = () => json({ notes: [note({ text: "regretted" })] });
    await act(async () => saving.answer(note({ text: "regretted" })));
    expect(saves()).toHaveLength(1);
    expect(sends()).toEqual([]);
    // Stored and unsent, so it can still be sent from past notes; the box starts empty.
    await user.keyboard("{Alt>}f{/Alt}");
    expect(box()).toHaveValue("");
    await followPastNotes(user);
    const list = await screen.findByRole("list", { name: "Notes" });
    const row = within(list).getByRole("listitem");
    expect(row).toHaveTextContent("regretted");
    expect(row).toHaveTextContent("not sent");
    expect(within(row).getByRole("button", { name: "Send" })).toBeInTheDocument();
    expect(sends()).toEqual([]);
  });

  it("doesn't send for a closed dialog when another is open by the time the save answers", async () => {
    const saving = held();
    onSave = () => saving.promise;
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}regretted{Control>}{Enter}{/Control}{Escape}{Alt>}f{/Alt}");
    await act(async () => saving.answer(note()));
    expect(sends()).toEqual([]);
  });

  it("lists a note cancelled during its save, and drops the text kept from before", async () => {
    onSave = () => json({}, 500);
    const user = renderApp("/feedback");
    await user.keyboard("{Alt>}f{/Alt}retried{Control>}{Enter}{/Control}");
    await screen.findByRole("alert");
    const saving = held();
    onSave = () => saving.promise;
    await user.keyboard("{Control>}{Enter}{/Control}{Escape}");
    onList = () => json({ notes: [note({ text: "retried" })] });
    await act(async () => saving.answer(note({ text: "retried" })));
    expect(await screen.findByText("retried")).toBeInTheDocument();
    await user.keyboard("{Alt>}f{/Alt}");
    expect(box()).toHaveValue("");
    expect(sends()).toEqual([]);
  });

  it("offers Cancel only until the send has started", async () => {
    const saving = held();
    const sending = held();
    onSave = () => saving.promise;
    onSend = () => sending.promise;
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}going{Control>}{Enter}{/Control}");
    expect(button(/Cancel/)).toBeInTheDocument();
    await act(async () => saving.answer(note()));
    expect(sends()).toHaveLength(1);
    expect(button(/Close/)).toBeInTheDocument();
    expect(within(dialog()!).queryByRole("button", { name: /Cancel/ })).not.toBeInTheDocument();
  });

  it("shows why a saved note wasn't sent, and sends the same note again", async () => {
    onSend = () => json(note({ failure_code: "gh_signed_out" }));
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}later{Control>}{Enter}{/Control}");
    await waitFor(() => expect(button(/Send again/)).toHaveFocus());
    expect(within(dialog()!).getByRole("status")).toHaveTextContent(
      "Saved, not sent. gh isn't signed in.",
    );
    onSend = () => json(SENT);
    await user.keyboard("{Enter}");
    await screen.findByRole("link", { name: "issue #101" });
    expect(saves()).toHaveLength(1);
    expect(sends()).toHaveLength(2);
  });

  it("says a note is saved when the send request itself fails", async () => {
    onSend = () => json({}, 500);
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}later{Control>}{Enter}{/Control}");
    await waitFor(() =>
      expect(within(dialog()!).getByRole("status")).toHaveTextContent(
        "Saved, not sent. MILES couldn't send it.",
      ),
    );
  });

  it("keeps text that couldn't be saved, also after closing", async () => {
    onSave = () => json({}, 500);
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}precious{Control>}{Enter}{/Control}");
    await screen.findByRole("alert");
    expect(box()).toHaveValue("precious");
    expect(sends()).toHaveLength(0);
    await user.keyboard("{Escape}{Alt>}f{/Alt}");
    expect(box()).toHaveValue("precious");

    onSave = () => json(note());
    await user.keyboard("{Control>}{Enter}{/Control}");
    await screen.findByRole("link", { name: "issue #101" });
    // The same text keeps its token, so a save whose answer was lost isn't stored twice.
    const [first, second] = saves().map((c) => (c.body as { client_token: string }).client_token);
    expect(second).toBe(first);
    await user.keyboard("{Escape}{Alt>}f{/Alt}");
    expect(box()).toHaveValue("");
  });

  it("uses a new token for changed text, so old text is never published", async () => {
    onSave = () => json({}, 500);
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}one{Control>}{Enter}{/Control}");
    await screen.findByRole("alert");
    fireEvent.change(box(), { target: { value: "two" } });
    await user.keyboard("{Control>}{Enter}{/Control}");
    await waitFor(() => expect(saves()).toHaveLength(2));
    const [first, second] = saves().map((c) => (c.body as { client_token: string }).client_token);
    expect(second).not.toBe(first);
  });
});

describe("held keys", () => {
  const enter = { key: "Enter", code: "Enter", repeat: true };

  it("doesn't send an old note with the Enter held on Cancel", async () => {
    onList = () => json({ notes: [note()] });
    const user = renderApp("/feedback");
    const send = await screen.findByRole("button", { name: "Send" });
    send.focus();
    await user.keyboard("{Alt>}f{/Alt}half a thought");
    button(/Cancel/).focus();
    await user.keyboard("{Enter>}");
    expect(dialog()).not.toBeInTheDocument();
    expect(send).toHaveFocus();
    // jsdom sends no repeats. As a browser does: each presses the button unless prevented.
    if (fireEvent.keyDown(send, enter)) {
      fireEvent.click(send);
    }
    expect(sends()).toEqual([]);
  });

  it("doesn't open the new issue link with the Enter held on Send", async () => {
    onList = () => json({ notes: [note()] });
    const user = renderApp("/feedback");
    (await screen.findByRole("button", { name: "Send" })).focus();
    await user.keyboard("{Enter>}");
    const link = await screen.findByRole("link", { name: "issue #101" });
    await waitFor(() => expect(link).toHaveFocus());
    // jsdom sends no repeats. Chromium ignores one on a link, but the guard doesn't count on that.
    expect(fireEvent.keyDown(link, enter)).toBe(false);
    expect(fireEvent.keyDown(link, enter)).toBe(false);
    // A new press still follows it.
    await user.keyboard("{/Enter}");
    expect(fireEvent.keyDown(link, { key: "Enter", code: "Enter" })).toBe(true);
  });

  it("keeps the issue's link in view while Ctrl Enter is still held", async () => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}held{Control>}{Enter>}");
    await waitFor(() => expect(button(/Close/)).toHaveFocus());
    expect(fireEvent.keyDown(button(/Close/), { ...enter, ctrlKey: true })).toBe(false);
    expect(dialog()).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "issue #101" })).toBeInTheDocument();
    // A new press still closes it.
    await user.keyboard("{/Enter}{Enter}{/Control}");
    expect(dialog()).not.toBeInTheDocument();
  });

  it("doesn't press Close with a held Enter once Ctrl is let go", async () => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}held{Control>}{Enter>}{/Control}");
    await waitFor(() => expect(button(/Close/)).toHaveFocus());
    expect(fireEvent.keyDown(button(/Close/), enter)).toBe(false);
  });

  it("types no lines with the Enter held on send feedback in the palette", async () => {
    const user = renderApp();
    await user.keyboard("{Control>}k{/Control}send feedback{Enter>}");
    expect(box()).toHaveFocus();
    expect(fireEvent.keyDown(box(), enter)).toBe(false);
  });

  it.each([
    ["Enter", "Enter"],
    ["a", "KeyA"],
    ["Backspace", "Backspace"],
  ])("still repeats %s first pressed in the text box", async (key, code) => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}");
    expect(fireEvent.keyDown(box(), { key, code })).toBe(true);
    expect(fireEvent.keyDown(box(), { key, code, repeat: true })).toBe(true);
  });
});

const pastNotes = () => within(dialog()!).queryByRole("link", { name: "Past notes" });
const pageHeading = () => screen.queryByRole("heading", { level: 1, name: "Feedback" });
const token = (call: Call) => (call.body as { client_token: string }).client_token;

/** Tabs to the dialog's "past notes" link and presses Enter. */
async function followPastNotes(user: ReturnType<typeof userEvent.setup>) {
  for (let presses = 0; presses < 5 && document.activeElement !== pastNotes(); presses++) {
    await user.tab();
  }
  expect(pastNotes()).toHaveFocus();
  await user.keyboard("{Enter}");
}

describe("past notes from the dialog", () => {
  it("is reached by keyboard alone, and keeps the typed text", async () => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}half a thought");
    await followPastNotes(user);
    expect(dialog()).not.toBeInTheDocument();
    expect(pageHeading()).toBeInTheDocument();
    expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
    await user.keyboard("{Alt>}f{/Alt}");
    expect(box()).toHaveValue("half a thought");
  });

  it("keeps the token of text whose save got no answer", async () => {
    onSave = () => json({}, 500);
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}same{Control>}{Enter}{/Control}");
    await screen.findByRole("alert");
    await followPastNotes(user);
    onSave = () => json(note());
    await user.keyboard("{Alt>}f{/Alt}{Control>}{Enter}{/Control}");
    await waitFor(() => expect(saves()).toHaveLength(2));
    expect(token(saves()[1])).toBe(token(saves()[0]));
  });

  it("uses a new token for text changed before leaving", async () => {
    onSave = () => json({}, 500);
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}one{Control>}{Enter}{/Control}");
    await screen.findByRole("alert");
    fireEvent.change(box(), { target: { value: "two" } });
    await followPastNotes(user);
    await user.keyboard("{Alt>}f{/Alt}{Control>}{Enter}{/Control}");
    await waitFor(() => expect(saves()).toHaveLength(2));
    expect(token(saves()[1])).not.toBe(token(saves()[0]));
  });

  it("doesn't bring a saved note's text back", async () => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}done{Control>}{Enter}{/Control}");
    await screen.findByRole("link", { name: "issue #101" });
    await followPastNotes(user);
    expect(pageHeading()).toBeInTheDocument();
    await user.keyboard("{Alt>}f{/Alt}");
    expect(box()).toHaveValue("");
  });

  it("isn't offered while a note is being saved or sent", async () => {
    const saving = held();
    const sending = held();
    onSave = () => saving.promise;
    onSend = () => sending.promise;
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}busy{Control>}{Enter}{/Control}");
    expect(pastNotes()).not.toBeInTheDocument();
    await act(async () => saving.answer(note()));
    expect(pastNotes()).not.toBeInTheDocument();
    await act(async () => sending.answer(SENT));
    expect(pastNotes()).toBeInTheDocument();
  });
});

describe("text kept for the next opening", () => {
  /** Sends what's in the box, closes the dialog and opens it again. */
  async function sendThenReopen(user: ReturnType<typeof userEvent.setup>) {
    await user.keyboard("{Control>}{Enter}{/Control}");
    await screen.findByRole("link", { name: "issue #101" });
    await user.keyboard("{Escape}{Alt>}f{/Alt}");
  }

  it.each([
    ["unchanged", "", "half a thought"],
    ["after finishing it", ", finished", "half a thought, finished"],
  ])("is gone once sent %s after past notes", async (_, more, sent) => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}half a thought");
    await followPastNotes(user);
    await user.keyboard("{Alt>}f{/Alt}");
    if (more) {
      await user.keyboard(more);
    }
    await sendThenReopen(user);
    expect(saves().map((c) => (c.body as { text: string }).text)).toEqual([sent]);
    expect(box()).toHaveValue("");
  });

  it("is gone once sent after a failed save and an edit", async () => {
    onSave = () => json({}, 500);
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}one{Control>}{Enter}{/Control}");
    await screen.findByRole("alert");
    onSave = () => json(note());
    await user.keyboard(" and two");
    await sendThenReopen(user);
    expect(box()).toHaveValue("");
  });

  it.each([
    ["nothing", ""],
    ["only spaces", "   "],
  ])("is discarded when the box is left with %s and Esc pressed", async (_, left) => {
    onSave = () => json({}, 500);
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}unwanted{Control>}{Enter}{/Control}");
    await screen.findByRole("alert");
    await user.keyboard("{Escape}{Alt>}f{/Alt}");
    expect(box()).toHaveValue("unwanted");
    fireEvent.change(box(), { target: { value: left } });
    await user.keyboard("{Escape}{Alt>}f{/Alt}");
    expect(box()).toHaveValue("");
  });

  it.each([
    ["nothing", ""],
    ["only spaces", "   "],
  ])("is discarded when the box is left with %s for past notes", async (_, left) => {
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}unwanted");
    await followPastNotes(user);
    await user.keyboard("{Alt>}f{/Alt}");
    fireEvent.change(box(), { target: { value: left } });
    await followPastNotes(user);
    await user.keyboard("{Alt>}f{/Alt}");
    expect(box()).toHaveValue("");
  });

  it("isn't cleared by an older save that answers late", async () => {
    const saving = held();
    onSave = () => saving.promise;
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}older{Control>}{Enter}{/Control}{Escape}{Alt>}f{/Alt}");
    expect(box()).toHaveValue("");
    await user.keyboard("newer");
    await followPastNotes(user);
    await act(async () => saving.answer(note()));
    await user.keyboard("{Alt>}f{/Alt}");
    expect(box()).toHaveValue("newer");
  });

  it("isn't discarded by clearing a box that showed other text", async () => {
    let fail!: () => void;
    onSave = () =>
      new Promise<Response>((_, reject) => {
        fail = () => reject(new Error("no answer"));
      });
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}unseen{Control>}{Enter}{/Control}{Escape}{Alt>}f{/Alt}");
    await user.keyboard("shown");
    await followPastNotes(user);
    await user.keyboard("{Alt>}f{/Alt}");
    await act(async () => fail());
    await user.clear(box());
    await user.keyboard("{Escape}{Alt>}f{/Alt}");
    expect(box()).toHaveValue("unseen");
  });

  it("isn't discarded by closing an empty box that never showed it", async () => {
    let fail!: () => void;
    onSave = () =>
      new Promise<Response>((_, reject) => {
        fail = () => reject(new Error("no answer"));
      });
    const user = renderApp();
    await user.keyboard("{Alt>}f{/Alt}unseen{Control>}{Enter}{/Control}{Escape}{Alt>}f{/Alt}");
    await act(async () => fail());
    await user.keyboard("{Escape}{Alt>}f{/Alt}");
    expect(box()).toHaveValue("unseen");
  });
});

describe("the past notes page", () => {
  it("has no navigation link and lists notes in the order given, newest first", async () => {
    onList = () =>
      json({
        notes: [
          note({ id: 2, text: "newer", failure_code: "offline" }),
          { ...SENT, text: "older" },
        ],
      });
    renderApp("/feedback");
    expect(screen.queryByRole("link", { name: "Feedback" })).not.toBeInTheDocument();
    const [newer, older] = within(await screen.findByRole("list", { name: "Notes" })).getAllByRole(
      "listitem",
    );
    expect(newer).toHaveTextContent("newer");
    expect(newer).toHaveTextContent("not sent. GitHub couldn't be reached.");
    expect(within(newer).getByRole("button", { name: "Send" })).toBeInTheDocument();
    expect(older).toHaveTextContent("older");
    expect(within(older).getByRole("link", { name: "issue #101" })).toHaveAttribute(
      "href",
      "https://github.com/example/repo/issues/101",
    );
    expect(within(older).queryByRole("button")).not.toBeInTheDocument();
  });

  it("sends an unsent note once, then focuses its link", async () => {
    const sending = held();
    onList = () => json({ notes: [note()] });
    onSend = () => sending.promise;
    const user = renderApp("/feedback");
    const send = await screen.findByRole("button", { name: "Send" });
    send.focus();
    await user.keyboard("{Enter}{Enter}");
    expect(sends()).toHaveLength(1);
    await act(async () => sending.answer(SENT));
    await waitFor(() => expect(screen.getByRole("link", { name: "issue #101" })).toHaveFocus());
  });

  it("focuses the link however soon a timer would run, as in a browser", async () => {
    const sending = held();
    onList = () => json({ notes: [note()] });
    onSend = () => sending.promise;
    const user = renderApp("/feedback");
    (await screen.findByRole("button", { name: "Send" })).focus();
    await user.keyboard("{Enter}");
    // Outside `act`, React draws when it gets to it. Every timer asked for here runs first.
    const environment = globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean };
    const realTimeout = window.setTimeout.bind(window);
    environment.IS_REACT_ACT_ENVIRONMENT = false;
    const timers = vi.spyOn(window, "setTimeout").mockImplementation(((run: () => void) => {
      queueMicrotask(run);
      return 0;
    }) as unknown as typeof window.setTimeout);
    try {
      sending.answer(SENT);
      await new Promise((resolve) => realTimeout(resolve, 50));
    } finally {
      timers.mockRestore();
      environment.IS_REACT_ACT_ENVIRONMENT = true;
    }
    expect(screen.getByRole("link", { name: "issue #101" })).toHaveFocus();
  });

  it("moves focus only from the button that went away, over two sends and a reload", async () => {
    const first = held();
    const second = held();
    const answers = [first.promise, second.promise];
    onList = () => json({ notes: [note({ id: 2, text: "newer" }), note()] });
    onSend = () => answers.shift()!;
    const user = renderApp("/feedback");
    const [newer, older] = await screen.findAllByRole("button", { name: "Send" });
    newer.focus();
    await user.keyboard("{Enter}");
    older.focus();
    await user.keyboard("{Enter}");
    expect(sends()).toHaveLength(2);
    await act(async () => first.answer({ ...SENT, id: 2, text: "newer" }));
    expect(older).toHaveFocus();
    // A reload while the second send is under way leaves its button where it was.
    onList = () => json({ notes: [{ ...SENT, id: 2, text: "newer" }, note()] });
    await act(async () => void window.dispatchEvent(new Event("miles:feedback-changed")));
    expect(older).toHaveFocus();
    await act(async () =>
      second.answer({
        ...SENT,
        issue_number: 102,
        issue_url: "https://github.com/example/repo/issues/102",
      }),
    );
    expect(screen.getByRole("link", { name: "issue #102" })).toHaveFocus();
  });

  it("says when a send or the list fails", async () => {
    onList = () => json({ notes: [note()] });
    onSend = () => json({}, 500);
    const user = renderApp("/feedback");
    await user.click(await screen.findByRole("button", { name: "Send" }));
    expect(await screen.findByText("MILES couldn't send the note.")).toBeInTheDocument();

    onList = () => json({}, 500);
    await act(async () => void window.dispatchEvent(new Event("miles:feedback-changed")));
    expect(screen.getByText("Couldn't load your notes.")).toBeInTheDocument();
    expect(screen.getByText("An invented note")).toBeInTheDocument();
  });

  it("shows a note saved from the dialog without a reload", async () => {
    const user = renderApp("/feedback");
    await screen.findByText("No notes yet.");
    onList = () => json({ notes: [SENT] });
    await user.keyboard("{Alt>}f{/Alt}something{Control>}{Enter}{/Control}{Escape}");
    expect(await screen.findByText("An invented note")).toBeInTheDocument();
  });
});
