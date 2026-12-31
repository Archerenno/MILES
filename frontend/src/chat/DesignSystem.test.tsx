import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
const goalBox = () => screen.getByRole("textbox", { name: "What is the system for?" });
const designHeading = () => screen.queryByRole("heading", { name: "Design a system" });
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

/** Opens a design and drafts it at once from the keyboard. */
async function openDraft(text = "# Lanterns") {
  const user = await openChat();
  await user.keyboard("{Alt>}d{/Alt}");
  await user.keyboard("Polish lanterns");
  answers.push(asked(), draftOf(text));
  await user.keyboard("{Control>}{Enter}{/Control}");
  await screen.findByText("How often?");
  await user.keyboard("{Control>}{Enter}{/Control}");
  await screen.findByText(text);
  return user;
}

describe("Design a system", () => {
  it("never starts from an ordinary message", async () => {
    const user = await openChat();

    await user.type(composer(), "Design a system for lanterns{Control>}{Enter}{/Control}");

    expect(designHeading()).not.toBeInTheDocument();
    expect(sent).toEqual([]);
  });

  it("goes from a goal through questions, a change and approval by keyboard alone", async () => {
    const user = await openChat();
    await user.keyboard("{Alt>}d{/Alt}");
    expect(goalBox()).toHaveFocus();
    await user.keyboard("Polish lanterns");

    answers.push(asked());
    await user.keyboard("{Control>}{Enter}{/Control}");
    await screen.findByText("How often?");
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
    await user.keyboard("{Control>}{Enter}{/Control}");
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
    await user.keyboard("{Control>}{Enter}{/Control}");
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
    await user.keyboard("{Enter}");
    expect(designHeading()).not.toBeInTheDocument();
    expect(composer()).toHaveFocus();
  });

  it("keeps every letter of a typed answer that begins with a suggestion", async () => {
    const user = await openChat();
    await user.keyboard("{Alt>}d{/Alt}Polish");
    answers.push(asked());
    await user.keyboard("{Control>}{Enter}{/Control}");
    await screen.findByText("How often?");

    await user.keyboard("Daily at eight");

    const own = screen.getByRole("textbox", { name: "Your own answer to: How often?" });
    expect(own).toHaveValue("Daily at eight");
    expect(screen.getByRole("radio", { name: "Daily" })).not.toBeChecked();
    answers.push(draftOf("# Typed"));
    await user.keyboard("{Control>}{Enter}{/Control}");
    await screen.findByText("# Typed");
    expect(sent[1].body.answers).toEqual([{ question: "How often?", answer: "Daily at eight" }]);
  });

  it("drafts straight away when the questions are skipped", async () => {
    const user = await openChat();
    await user.click(screen.getByRole("button", { name: /Design a system/ }));
    await user.keyboard("Polish lanterns");
    answers.push(asked());
    await user.keyboard("{Control>}{Enter}{/Control}");
    await user.click(await screen.findByRole("radio", { name: "Daily" }));
    answers.push(draftOf("# Skipped"));

    await user.click(screen.getByRole("button", { name: "Skip the questions" }));

    await screen.findByText("# Skipped");
    expect(sent[1].body).toEqual({ goal: "Polish lanterns", answers: [] });

    // The skipped answer stays out of the revisions too.
    await user.tab();
    await user.keyboard("shorter");
    answers.push(draftOf("# Shorter"));
    await user.keyboard("{Control>}{Enter}{/Control}");
    await screen.findByText("# Shorter");
    expect(sent[2].body).toMatchObject({ change: "shorter", answers: [] });
  });

  it("can draft without asking, and drafts when there is nothing to ask", async () => {
    const user = await openChat();
    await user.keyboard("{Alt>}d{/Alt}Polish");
    answers.push(draftOf("# Now"));
    await user.click(screen.getByRole("button", { name: "Draft now" }));
    await screen.findByText("# Now");
    expect(sent.map(({ url }) => url)).toEqual(["draft"]);

    await user.keyboard("d");
    await user.keyboard("{Alt>}d{/Alt}Polish");
    answers.push(json({ questions: [] }), draftOf("# Nothing asked"));
    await user.keyboard("{Control>}{Enter}{/Control}");

    await screen.findByText("# Nothing asked");
  });

  it("writes nothing when discarded with one key", async () => {
    const user = await openDraft();

    await user.keyboard("d");

    expect(designHeading()).not.toBeInTheDocument();
    expect(sent.map(({ url }) => url)).toEqual(["questions", "draft"]);
    await user.keyboard("{Alt>}d{/Alt}");
    expect(goalBox()).toHaveValue("");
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

    expect(designHeading()).toBeInTheDocument();
    await act(async () => answer(json({ file_name: "saving.md" })));
    screen.getByText(/as saving\.md/);
  });

  it("starts from what was typed in the chat, and keeps it there", async () => {
    const user = await openChat();
    await user.type(composer(), "Read more books");

    await user.keyboard("{Alt>}d{/Alt}");

    expect(goalBox()).toHaveValue("Read more books");
    await user.keyboard("{Escape}");
    expect(composer()).toHaveValue("Read more books");
    expect(composer()).toHaveFocus();

    // A goal already there isn't replaced by what's in the chat box.
    await user.clear(composer());
    await user.type(composer(), "Something else");
    await user.keyboard("{Alt>}d{/Alt}");
    expect(goalBox()).toHaveValue("Read more books");
  });

  it.each(["Alt D", "the button"])(
    "doesn't take /clear as a goal when opened with %s, and /clear still works after",
    async (how) => {
      const user = await openChat();
      await user.type(composer(), "/clear");

      if (how === "Alt D") {
        await user.keyboard("{Alt>}d{/Alt}");
      } else {
        await user.click(screen.getByRole("button", { name: /Design a system/ }));
      }

      expect(goalBox()).toHaveValue("");
      await user.keyboard("{Escape}");
      expect(composer()).toHaveValue("/clear");
      expect(composer()).toHaveFocus();
      await user.keyboard("{Control>}{Enter}{/Control}");
      await waitFor(() => expect(composer()).toHaveValue(""));
      expect(fetchMock).toHaveBeenCalledWith("/api/chat/conversations", expect.anything());
      expect(sent).toEqual([]);
    },
  );

  it("keeps the design through Esc and another section", async () => {
    const user = await openDraft("# Kept");

    await user.keyboard("{Escape}");
    expect(designHeading()).not.toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Home" }));
    await user.click(screen.getByRole("link", { name: "Chat" }));
    expect(designHeading()).not.toBeInTheDocument();
    await user.keyboard("{Alt>}d{/Alt}");

    expect(screen.getByText("# Kept")).toHaveFocus();
  });

  it("keeps a draft that arrives while the chat is shown, and never one discarded", async () => {
    const user = await openChat();
    await user.keyboard("{Alt>}d{/Alt}Polish");
    let answer: (response: Response) => void = () => {};
    answers.push(new Promise((resolve) => (answer = resolve)));
    await user.click(screen.getByRole("button", { name: "Draft now" }));
    screen.getByText(/MILES is drafting/);
    // A second press while busy sends nothing.
    await user.keyboard("{Enter}");
    expect(sent).toHaveLength(1);
    await user.keyboard("{Escape}");

    await act(async () => answer(draftOf("# Late")));
    await user.keyboard("{Alt>}d{/Alt}");
    screen.getByText("# Late");

    await user.tab();
    await user.keyboard("shorter");
    answers.push(new Promise((resolve) => (answer = resolve)));
    await user.keyboard("{Control>}{Enter}{/Control}");
    await user.click(screen.getByRole("button", { name: /Discard/ }));
    await act(async () => answer(draftOf("# Discarded")));
    await user.keyboard("{Alt>}d{/Alt}");

    expect(goalBox()).toHaveValue("");
  });

  it("reads the month's spend again when the design closes", async () => {
    const before = "2031-04-02T09:00:00Z";
    const after = "2031-04-02T09:07:00Z";
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(before);
    budget = { ...BUDGET, spend_nzd: "24.000000", percent_used: 80, state: "warning" };
    const user = await openChat();
    await screen.findByText(/NZ\$24\.00 of NZ\$30/);
    screen.getByText(`updated ${formatTime(before)}`);
    await user.keyboard("{Alt>}d{/Alt}");

    vi.setSystemTime(after);
    budget = { ...budget, spend_nzd: "27.000000", percent_used: 90 };
    await user.keyboard("{Escape}");

    await screen.findByText(/NZ\$27\.00 of NZ\$30/);
    screen.getByText(`updated ${formatTime(after)}`);
  });

  it("says when the smaller model wrote the draft", async () => {
    const user = await openChat();
    await user.keyboard("{Alt>}d{/Alt}Polish");
    answers.push(draftOf("# Small", true));

    await user.click(screen.getByRole("button", { name: "Draft now" }));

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

    await user.keyboard("{Control>}{Enter}{/Control}");

    await screen.findByText(words);
    screen.getByText("# Whole");
    expect(screen.getByRole("textbox", { name: "What should change?" })).toHaveValue("longer");
  });
});
