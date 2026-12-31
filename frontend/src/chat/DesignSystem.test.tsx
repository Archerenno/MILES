import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { formatTime } from "../sections/formatTime";
import { stubFetchBesideTimer } from "../test-timer";
import { discardDesign } from "./design";

const BUDGET = {
  month: "2031-04",
  spend_nzd: "0.000000",
  cap_nzd: "30",
  percent_used: 0,
  state: "normal",
  hard_stop: false,
};

const QUESTIONS = [
  { question: "How often?", suggestions: ["Daily", "Weekly"] },
  { question: "How strict?", suggestions: ["Strict", "Flexible"] },
];

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

const fetchMock = vi.fn<typeof fetch>();
/** Every request to `/api/design/...`, as sent. */
let sent: { url: string; body: Record<string, unknown> }[];
/** The answers to those, in order. A test queues them. */
let answers: (Response | Promise<Response>)[];
/** What the chat status reports as the month's spend. */
let budget: typeof BUDGET;

beforeEach(() => {
  sent = [];
  answers = [];
  budget = BUDGET;
  fetchMock.mockReset();
  fetchMock.mockImplementation((input, init) => {
    const url = String(input);
    if (url.startsWith("/api/design/")) {
      sent.push({ url: url.slice("/api/design/".length), body: JSON.parse(init?.body as string) });
      return Promise.resolve(answers.shift()!);
    }
    if (url === "/api/activity/section-opens") {
      return Promise.resolve(json({ id: 1 }, 201));
    }
    if (url.startsWith("/api/questions")) {
      return Promise.resolve(json({ questions: [], truncated: false }));
    }
    if (url === "/api/chat/status") {
      return Promise.resolve(json({ ai: "ready", document: "loaded", budget }));
    }
    return Promise.resolve(json({ conversation_id: null, messages: [], older_before: null }));
  });
  stubFetchBesideTimer(fetchMock);
});

afterEach(() => {
  act(() => discardDesign());
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const composer = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Message to MILES" });
/** The design in the conversation. */
const entry = () => document.querySelector<HTMLElement>(".chat-log .design");
const NEXT = "{Control>}{Enter}{/Control}";
const draftOf = (draft: string, downgraded = false) => json({ draft, downgraded });
const asked = () => json({ questions: QUESTIONS });

async function openChat() {
  render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await waitFor(() => expect(screen.getByRole("main")).not.toHaveTextContent("Loading"));
  return userEvent.setup();
}

/** Sends "/design" and a goal, with `replies` queued for it. */
async function design(user: UserEvent, goal: string, ...replies: (typeof answers)[number][]) {
  answers.push(...replies);
  await user.type(composer(), `/design ${goal}${NEXT}`);
}

/** Designs a system up to its first draft, from the keyboard. */
async function openDraft(text = "# Lanterns") {
  const user = await openChat();
  await design(user, "Polish lanterns", asked(), draftOf(text));
  await screen.findByText("How often?");
  await user.keyboard(NEXT);
  await screen.findByText(text);
  return user;
}

describe("Design a system", () => {
  it.each(["Design a system for lanterns", "/designer lamps", "what does /design do?"])(
    "never starts from an ordinary message: %s",
    async (text) => {
      const user = await openChat();

      await user.type(composer(), text + NEXT);

      expect(entry()).toBeNull();
      expect(sent).toEqual([]);
      expect(fetchMock).toHaveBeenCalledWith("/api/chat/messages", expect.anything());
    },
  );

  it.each(["/design", " /Design  "])("asks for a goal when there is none: %j", async (text) => {
    const user = await openChat();

    await user.type(composer(), text + NEXT);

    screen.getByText(/Say what the system is for/);
    expect(composer()).toHaveValue(text);
    expect(sent).toEqual([]);
    expect(fetchMock).not.toHaveBeenCalledWith("/api/chat/messages", expect.anything());
  });

  it("says when the goal is too long, and keeps it", async () => {
    const user = await openChat();
    await user.click(composer());
    await user.paste(`/design ${"x".repeat(4001)}`);

    await user.keyboard(NEXT);

    screen.getByText(/too long\. Keep it under 4,000/);
    expect(composer().value).toHaveLength(4009);
    expect(sent).toEqual([]);
  });

  it("goes from a goal through questions, a change and approval by keyboard alone", async () => {
    const user = await openChat();
    await design(user, "Polish lanterns", asked());
    await screen.findByText("How often?");
    // In the conversation, with the chat still there.
    expect(entry()).toHaveTextContent("/design Polish lanterns");
    expect(composer()).toHaveValue("");
    expect(fetchMock).not.toHaveBeenCalledWith("/api/chat/messages", expect.anything());
    expect(sent[0]).toEqual({ url: "questions", body: { goal: "Polish lanterns" } });
    // The first question's own answer has the focus; its suggestions are one Shift+Tab back.
    const own = screen.getByRole("textbox", { name: "Your own answer to: How often?" });
    expect(own).toHaveFocus();
    await user.tab({ shift: true });
    await user.keyboard("{ArrowLeft}");
    await user.tab();
    await user.tab();
    await user.tab();
    await user.keyboard("Very");

    answers.push(draftOf("# Lanterns\n**one** a day"));
    await user.keyboard(NEXT);
    const draft = await screen.findByText(/one\*\* a day/);
    expect(sent[1].body).toEqual({
      goal: "Polish lanterns",
      answers: [
        { question: "How often?", answer: "Daily" },
        { question: "How strict?", answer: "Very" },
      ],
    });
    expect(draft).toHaveFocus();

    await user.tab();
    await user.keyboard("Weekly, a day");
    // Typing an "a" or a "d" in the box approves and discards nothing.
    expect(sent).toHaveLength(2);
    answers.push(draftOf("# Lanterns v2"));
    await user.keyboard(NEXT);
    const revised = await screen.findByText("# Lanterns v2");
    expect(sent[2].body).toMatchObject({
      draft: "# Lanterns\n**one** a day",
      change: "Weekly, a day",
    });
    expect(revised).toHaveFocus();

    answers.push(json({ file_name: "lanterns.md" }));
    await user.keyboard("a");
    await screen.findByText(/as lanterns\.md/);
    expect(sent[3]).toEqual({ url: "save", body: { text: "# Lanterns v2" } });
    expect(composer()).toHaveFocus();
    // Another can be started straight away, in place of the saved one.
    await design(user, "Trim wicks", asked());
    await screen.findByText("How often?");
    expect(entry()).not.toHaveTextContent("lanterns.md");
  });

  it("keeps every letter of a typed answer that begins with a suggestion", async () => {
    const user = await openChat();
    await design(user, "Polish", asked());
    await screen.findByText("How often?");

    await user.keyboard("Daily at eight");

    const own = screen.getByRole("textbox", { name: "Your own answer to: How often?" });
    expect(own).toHaveValue("Daily at eight");
    expect(screen.getByRole("radio", { name: "Daily" })).not.toBeChecked();
    answers.push(draftOf("# Typed"));
    await user.keyboard(NEXT);
    await screen.findByText("# Typed");
    expect(sent[1].body.answers).toEqual([{ question: "How often?", answer: "Daily at eight" }]);
  });

  it("drafts straight away when the questions are skipped", async () => {
    const user = await openChat();
    await design(user, "Polish lanterns", asked());
    await user.click(await screen.findByRole("radio", { name: "Daily" }));
    answers.push(draftOf("# Skipped"));

    await user.click(screen.getByRole("button", { name: "Skip the questions" }));

    await screen.findByText("# Skipped");
    expect(sent[1].body).toEqual({ goal: "Polish lanterns", answers: [] });

    // The skipped answer stays out of the revisions too.
    await user.tab();
    await user.keyboard("shorter");
    answers.push(draftOf("# Shorter"));
    await user.keyboard(NEXT);
    await screen.findByText("# Shorter");
    expect(sent[2].body).toMatchObject({ change: "shorter", answers: [] });
  });

  it("drafts when there is nothing to ask", async () => {
    const user = await openChat();

    await design(user, "Polish", json({ questions: [] }), draftOf("# Nothing asked"));

    await screen.findByText("# Nothing asked");
    expect(sent.map(({ url }) => url)).toEqual(["questions", "draft"]);
  });

  it("can try again or draft at once when the questions fail", async () => {
    const user = await openChat();
    const failed = () => json({ code: "design_bad_reply", detail: "no" }, 502);
    await design(user, "Polish", failed(), failed(), draftOf("# At once"));
    await screen.findByText(/reply couldn't be used/);
    await user.keyboard(NEXT);
    await waitFor(() => expect(sent).toHaveLength(2));

    await user.click(await screen.findByRole("button", { name: "Draft without questions" }));

    await screen.findByText("# At once");
    expect(sent.map(({ url }) => url)).toEqual(["questions", "questions", "draft"]);
  });

  it("writes nothing when discarded with one key", async () => {
    const user = await openDraft();

    await user.keyboard("d");

    expect(entry()).toBeNull();
    expect(composer()).toHaveFocus();
    expect(composer()).toHaveValue("");
    expect(sent.map(({ url }) => url)).toEqual(["questions", "draft"]);
  });

  it("can't be discarded while it is being saved", async () => {
    const user = await openDraft("# Saving");
    let answer: (response: Response) => void = () => {};
    answers.push(new Promise((resolve) => (answer = resolve)));
    await user.keyboard("a");
    screen.getByText("Saving…");

    await user.keyboard("d");
    const button = screen.getByRole("button", { name: /Discard/ });
    expect(button).toHaveAttribute("aria-disabled", "true");
    await user.click(button);

    expect(entry()).toBeInTheDocument();
    await act(async () => answer(json({ file_name: "saving.md" })));
    screen.getByText(/as saving\.md/);
  });

  it("goes back to the design with /design, also from another section", async () => {
    const user = await openDraft("# Kept");

    await user.keyboard("{Escape}");
    expect(composer()).toHaveFocus();
    screen.getByText("# Kept");
    await user.click(screen.getByRole("link", { name: "Home" }));
    await user.click(screen.getByRole("link", { name: "Chat" }));
    expect(composer()).toHaveFocus();
    await user.keyboard(`/design${NEXT}`);

    expect(screen.getByText("# Kept")).toHaveFocus();
    expect(composer()).toHaveValue("");
    expect(sent).toHaveLength(2);
  });

  it("never replaces a draft with another design", async () => {
    const user = await openDraft("# Kept");

    await user.type(composer(), `/design Trim wicks${NEXT}`);

    screen.getByText(/already under way/);
    screen.getByText("# Kept");
    expect(composer()).toHaveValue("/design Trim wicks");
    expect(sent).toHaveLength(2);
  });

  it("leaves the focus in the chat box when a draft arrives, so typing can't approve it", async () => {
    const user = await openChat();
    let answer: (response: Response) => void = () => {};
    await design(user, "Polish", asked(), new Promise((resolve) => (answer = resolve)));
    await screen.findByText("How often?");
    await user.keyboard(NEXT);
    screen.getByText(/MILES is drafting/);
    // A second press while busy sends nothing.
    await user.keyboard(NEXT);
    expect(sent).toHaveLength(2);
    await user.keyboard("{Escape}");
    await user.keyboard("a");

    await act(async () => answer(draftOf("# Late")));
    await user.keyboard("dad");

    screen.getByText("# Late");
    expect(composer()).toHaveFocus();
    expect(composer()).toHaveValue("adad");
    expect(sent).toHaveLength(2);
  });

  it("drops a draft that arrives after its design was discarded", async () => {
    const user = await openDraft("# First");
    let answer: (response: Response) => void = () => {};
    await user.tab();
    await user.keyboard("shorter");
    answers.push(new Promise((resolve) => (answer = resolve)));
    await user.keyboard(NEXT);
    await user.click(screen.getByRole("button", { name: /Discard/ }));

    await act(async () => answer(draftOf("# Discarded")));

    expect(entry()).toBeNull();
  });

  it("keeps a design under way when the chat is cleared, and not a saved one", async () => {
    const user = await openDraft("# Kept");
    await user.type(composer(), `/clear${NEXT}`);
    await waitFor(() => expect(composer()).toHaveValue(""));
    screen.getByText("# Kept");

    answers.push(json({ file_name: "kept.md" }));
    await user.click(screen.getByRole("button", { name: /Approve/ }));
    await screen.findByText(/as kept\.md/);
    await user.type(composer(), `/clear${NEXT}`);

    await waitFor(() => expect(entry()).toBeNull());
  });

  it("reads the month's spend again after each paid step", async () => {
    const before = "2031-04-02T09:00:00Z";
    const after = "2031-04-02T09:07:00Z";
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(before);
    budget = { ...BUDGET, spend_nzd: "24.000000", percent_used: 80, state: "warning" };
    const user = await openChat();
    await screen.findByText(/NZ\$24\.00 of NZ\$30/);
    screen.getByText(`updated ${formatTime(before)}`);

    vi.setSystemTime(after);
    budget = { ...budget, spend_nzd: "27.000000", percent_used: 90 };
    await design(user, "Polish", asked());

    await screen.findByText(/NZ\$27\.00 of NZ\$30/);
    screen.getByText(`updated ${formatTime(after)}`);
  });

  it("says when the smaller model wrote the draft", async () => {
    const user = await openChat();

    await design(user, "Polish", json({ questions: [] }), draftOf("# Small", true));

    await screen.findByText(/Haiku model wrote this draft/);
  });

  it.each([
    ["design_cut_off", /cut off, so none of it is shown/],
    ["ai_unreachable", /Claude couldn't be reached/],
    ["made_up", /Something went wrong/],
  ])("keeps the draft and says why after %s", async (code, words) => {
    const user = await openDraft("# Whole");
    await user.tab();
    await user.keyboard("longer");
    answers.push(json({ code, detail: "no" }, 502));

    await user.keyboard(NEXT);

    await screen.findByText(words);
    screen.getByText("# Whole");
    expect(screen.getByRole("textbox", { name: "What should change?" })).toHaveValue("longer");
  });
});
