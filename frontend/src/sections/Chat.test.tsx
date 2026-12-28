import { readFileSync } from "node:fs";

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChatMessage, ChatStatus, SendResult } from "../api/chat";
import App from "../App";
import { stubFetchBesideTimer } from "../test-timer";

const BUDGET: SendResult["budget"] = {
  month: "2031-04",
  spend_nzd: "0.000000",
  cap_nzd: "30",
  percent_used: 0,
  state: "normal",
  hard_stop: false,
};

/** Ctrl+Enter, which sends from the text box. */
const SEND = "{Control>}{Enter}{/Control}";

function owner(id: number, text: string, extra: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id,
    conversation_id: 1,
    role: "owner",
    text,
    created_at: "2031-04-07T09:05:00",
    reply_status: "answered",
    failure_code: null,
    reply_to_id: null,
    advisory: null,
    outcome: null,
    context_headings: null,
    skipped_files: null,
    ...extra,
  };
}

function miles(id: number, text: string, headings: string[] = []): ChatMessage {
  return owner(id, text, {
    role: "miles",
    created_at: "2031-04-07T21:30:00",
    reply_status: null,
    reply_to_id: id - 1,
    advisory: true,
    outcome: "ok",
    context_headings: headings,
  });
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

const history = (messages: ChatMessage[]) =>
  json({ conversation_id: messages.length ? 1 : null, messages, older_before: null });

const sent = (text: string, id = 1, reply = "A made-up reply.") =>
  json({
    owner_message: owner(id, text),
    reply: miles(id + 1, reply, ["Gears", "Tides"]),
    failure_code: null,
    budget: BUDGET,
  });

const fetchMock = vi.fn<typeof fetch>();

/** The shell posts each section open; chat's own requests are the rest. */
const isSectionOpen = (url: unknown) => url === "/api/activity/section-opens";

const isQuestions = (url: unknown) => String(url).startsWith("/api/questions");

const STATUS_URL = "/api/chat/status";

const chatStatus = (extra: Partial<ChatStatus> = {}): ChatStatus => ({
  ai: "ready",
  document: "loaded",
  budget: BUDGET,
  ...extra,
});

/** What the status route answers. A test may replace it before opening Chat. */
let answerStatus: () => Promise<Response>;

/** Answers chat's requests with `answer`, and the status, questions and section opens apart. */
function answerChat(answer: typeof fetch) {
  fetchMock.mockImplementation((url, init) => {
    if (isSectionOpen(url)) {
      return Promise.resolve(json({ id: 1 }, 201));
    }
    if (isQuestions(url)) {
      return Promise.resolve(json({ questions: [], truncated: false }));
    }
    return url === STATUS_URL ? answerStatus() : answer(url, init);
  });
}

beforeEach(() => {
  fetchMock.mockReset();
  answerStatus = () => Promise.resolve(json(chatStatus()));
  stubFetchBesideTimer(fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/** Answers the load with `messages`, and leaves each send for the test to answer. */
function serve(messages: ChatMessage[] = []) {
  const answers: ((response: Response) => void)[] = [];
  const failures: ((reason: unknown) => void)[] = [];
  answerChat((_url, init) => {
    if (init?.method !== "POST") {
      return Promise.resolve(history(messages));
    }
    return new Promise<Response>((resolve, reject) => {
      answers.push(resolve);
      failures.push(reject);
    });
  });
  return {
    answer: (response: Response) => act(async () => answers.shift()?.(response)),
    fail: () => act(async () => failures.shift()?.(new TypeError("offline"))),
  };
}

const posts = () =>
  fetchMock.mock.calls
    .filter(([url, init]) => init?.method === "POST" && !isSectionOpen(url))
    .map(([url, init]) => ({ url, body: JSON.parse(init?.body as string) }));

const box = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Message to MILES" });
// The shell has a status region of its own.
const status = () => within(screen.getByRole("main")).getByRole("status");
const rows = () => within(screen.getByRole("region", { name: "Conversation" })).queryAllByRole("listitem");

async function openChat() {
  render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await waitFor(() => expect(status()).not.toHaveTextContent("Loading"));
  return userEvent.setup();
}

describe("Chat", () => {
  it("opens from the keyboard with focus in the text box", async () => {
    serve();
    render(
      <MemoryRouter initialEntries={["/nowhere"]}>
        <App />
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await user.tab();
    await user.tab();
    await user.keyboard("{Enter}");

    expect(screen.getByRole("heading", { level: 1, name: "Chat" })).toBeInTheDocument();
    expect(box()).toHaveFocus();
    expect(fetchMock.mock.calls.map(([url]) => url)).toContain(
      "/api/chat/conversations/current",
    );
  });

  it("shows stored messages with speaker, time, advisory label and headings", async () => {
    serve([owner(1, "What now?"), miles(2, "Polish the brass.", ["Gears", "Rotation"])]);
    await openChat();

    const [question, reply] = rows();
    expect(question).toHaveTextContent("you09:05What now?");
    expect(within(question!).queryByText("advisory")).not.toBeInTheDocument();
    expect(question).not.toHaveTextContent("from:");
    expect(reply).toHaveTextContent("miles");
    expect(reply).toHaveTextContent("21:30");
    expect(within(reply!).getByText("advisory")).toHaveAccessibleDescription(
      "Reasoned from your rules text, not checked by the rules engine.",
    );
    expect(within(reply!).getByText("from: Gears, Rotation")).toBeInTheDocument();
  });

  it.each([
    [["broken.txt"], "1 file left out: broken.txt"],
    [["broken.txt", "huge.txt"], "2 files left out: broken.txt, huge.txt"],
  ])("says which files a reply left out: %j", async (skipped_files, note) => {
    serve([owner(1, "What now?"), { ...miles(2, "Polish.", ["Gears"]), skipped_files }]);
    await openChat();

    const reply = rows()[1]!;
    const titles = within(reply).getByText("from: Gears");
    expect(titles.nextElementSibling).toHaveTextContent(note);
    expect(titles.nextElementSibling).toHaveClass("message-note");
    expect(rows()[0]).not.toHaveTextContent("left out");
  });

  it("says which files were left out when a reply used none", async () => {
    serve([owner(1, "Hello"), { ...miles(2, "Hello."), skipped_files: ["broken.txt"] }]);
    await openChat();
    expect(rows()[1]).toHaveTextContent("1 file left out: broken.txt");
  });

  it.each([[[]], [null]])("says nothing when no file was left out: %j", async (skipped_files) => {
    serve([owner(1, "Hello"), { ...miles(2, "Hello."), skipped_files }]);
    await openChat();
    expect(rows()[1]).not.toHaveTextContent("left out");
  });

  it("leaves out the headings line when a reply used none", async () => {
    serve([owner(1, "Hello"), miles(2, "Hello.")]);
    await openChat();
    expect(rows()[1]).not.toHaveTextContent("from:");
  });

  it("sends with Ctrl+Enter, showing the message and the waiting line at once", async () => {
    const server = serve();
    const user = await openChat();
    const region = status();
    expect(region).not.toHaveTextContent("thinking");

    await user.keyboard(`What gear am I in?${SEND}`);

    expect(posts()).toHaveLength(1);
    expect(posts()[0]?.url).toBe("/api/chat/messages");
    expect(posts()[0]?.body.text).toBe("What gear am I in?");
    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("What gear am I in?");
    expect(box()).toHaveValue("");
    expect(region).toHaveTextContent("MILES is thinking…");

    await server.answer(sent("What gear am I in?"));

    expect(rows()).toHaveLength(2);
    expect(rows()[1]).toHaveTextContent("A made-up reply.");
    expect(rows()[1]).toHaveTextContent("advisory");
    expect(rows()[1]).toHaveTextContent("from: Gears, Tides");
    expect(status()).toBe(region);
    expect(region).not.toHaveTextContent("thinking");
    expect(region).toHaveTextContent("MILES has replied.");
    expect(box()).toHaveFocus();
  });

  it("adds a line with Enter and keeps it in the message sent and shown", async () => {
    const server = serve();
    const user = await openChat();

    await user.keyboard("one{Enter}two");
    expect(box()).toHaveValue("one\ntwo");
    expect(posts()).toHaveLength(0);

    await user.keyboard(SEND);
    expect(posts()[0]?.body.text).toBe("one\ntwo");
    await server.answer(sent("one\ntwo"));
    expect(rows()[0]?.querySelector(".message-text")?.textContent).toBe("one\ntwo");
  });

  it("sends nothing on Ctrl+Enter while the box is empty or blank", async () => {
    serve();
    const user = await openChat();

    await user.keyboard(SEND);
    expect(box()).toHaveValue("");
    await user.keyboard(`   ${SEND}`);
    expect(box()).toHaveValue("   ");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(posts()).toHaveLength(0);
  });

  it("sends once however often Ctrl+Enter is pressed while a reply is pending", async () => {
    const server = serve();
    const user = await openChat();

    await user.keyboard(`first${SEND}${SEND}`);
    await user.keyboard(`second${SEND}`);
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(posts()).toHaveLength(1);
    expect(box()).toHaveValue("second");
    await server.answer(sent("first"));
    await user.keyboard(SEND);
    expect(posts()).toHaveLength(2);
    expect(posts()[1]?.body.client_token).not.toBe(posts()[0]?.body.client_token);
    expect(posts()[1]?.body.client_token).toBeTruthy();
  });

  it("sends from the button and puts focus back in the text box", async () => {
    serve();
    const user = await openChat();
    await user.keyboard("hello");
    await user.tab();
    expect(screen.getByRole("button", { name: "Send" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(posts()).toHaveLength(1);
    expect(box()).toHaveFocus();
  });

  it("counts a stored pending message as a pending reply", async () => {
    serve([owner(1, "Still waiting", { reply_status: "pending" })]);
    const user = await openChat();
    expect(status()).toHaveTextContent("MILES is thinking…");
    await user.keyboard(`more${SEND}`);
    expect(posts()).toHaveLength(0);
    expect(box()).toHaveValue("more");
  });

  it("holds the message back until the conversation has loaded", async () => {
    let load: (response: Response) => void = () => {};
    answerChat(() => new Promise<Response>((resolve) => (load = resolve)));
    render(
      <MemoryRouter initialEntries={["/chat"]}>
        <App />
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await user.keyboard(`early${SEND}`);
    expect(posts()).toHaveLength(0);
    expect(box()).toHaveValue("early");
    await act(async () => load(history([])));
    await user.keyboard(SEND);
    expect(posts()).toHaveLength(1);
  });

  it("says when the conversation can't be loaded, and can still send", async () => {
    answerChat((_url, init) =>
      Promise.resolve(init?.method === "POST" ? sent("hello") : json({}, 500)),
    );
    const user = await openChat();
    expect(status()).toHaveTextContent("Couldn't load the conversation.");
    await user.keyboard(`hello${SEND}`);
    await waitFor(() => expect(rows()).toHaveLength(2));
  });

  it("marks a message MILES couldn't answer", async () => {
    const server = serve();
    const user = await openChat();
    await user.keyboard(`hello${SEND}`);
    await server.answer(
      json({
        owner_message: owner(1, "hello", {
          reply_status: "failed",
          failure_code: "ai_unreachable",
        }),
        reply: null,
        failure_code: "ai_unreachable",
        budget: BUDGET,
      }),
    );

    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("MILES couldn't reply.");
    expect(status()).toHaveTextContent("MILES couldn't reply.");
    expect(status()).not.toHaveTextContent("thinking");
    expect(box()).toHaveValue("");
  });

  it.each([
    ["the request gets no answer", null],
    ["the server refuses", json({ detail: "No key.", code: "no_api_key" }, 409)],
  ])("keeps the text and says so when %s", async (_name, response) => {
    const server = serve();
    const user = await openChat();
    await user.keyboard(`keep me${SEND}`);
    await (response ? server.answer(response) : server.fail());

    expect(status()).toHaveTextContent("Couldn't send the message.");
    expect(status()).not.toHaveTextContent("thinking");
    expect(rows()).toHaveLength(0);
    expect(box()).toHaveValue("keep me");

    await user.keyboard(SEND);
    expect(posts()).toHaveLength(2);
    expect(status()).not.toHaveTextContent("Couldn't send");
  });

  it("puts a failed message ahead of what was typed since", async () => {
    const server = serve();
    const user = await openChat();
    await user.keyboard(`first${SEND}`);
    await user.keyboard("next");
    await server.fail();
    expect(box()).toHaveValue("first\nnext");
  });

  it("shows HTML and Markdown from the model as literal text", async () => {
    const text = '<img src=x onerror="alert(1)"> **bold** [link](https://example.invalid)';
    serve([owner(1, "Hi"), miles(2, text, ["<b>Gears</b>"])]);
    await openChat();

    const reply = rows()[1]!;
    expect(reply.querySelector(".message-text")?.textContent).toBe(text);
    expect(reply).toHaveTextContent("from: <b>Gears</b>");
    expect(reply.querySelector("img, a, strong, b")).toBeNull();
  });

  it("opens at the newest message and scrolls with Page Up and Page Down", async () => {
    const height = vi.spyOn(Element.prototype, "scrollHeight", "get").mockReturnValue(1000);
    const view = vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(200);
    serve([owner(1, "Hi"), miles(2, "Hello.")]);
    await openChat();
    const log = screen.getByRole("region", { name: "Conversation" });
    expect(log.scrollTop).toBe(1000);

    // Cancelled, so that the text box doesn't move its caret as well.
    expect(fireEvent.keyDown(box(), { key: "PageUp" })).toBe(false);
    expect(log.scrollTop).toBe(820);
    fireEvent.keyDown(box(), { key: "PageUp" });
    expect(log.scrollTop).toBe(640);
    expect(fireEvent.keyDown(box(), { key: "PageDown" })).toBe(false);
    expect(log.scrollTop).toBe(820);
    expect(fireEvent.keyDown(box(), { key: "PageDown", ctrlKey: true })).toBe(true);
    expect(log.scrollTop).toBe(820);
    height.mockRestore();
    view.mockRestore();
  });

  it("follows a new message to the bottom", async () => {
    const height = vi.spyOn(Element.prototype, "scrollHeight", "get").mockReturnValue(1000);
    serve([owner(1, "Hi"), miles(2, "Hello.")]);
    const user = await openChat();
    const log = screen.getByRole("region", { name: "Conversation" });
    log.scrollTop = 0;
    height.mockReturnValue(1100);
    await user.keyboard(`more${SEND}`);
    expect(log.scrollTop).toBe(1100);
    height.mockRestore();
  });

  it("holds the page at the window's height, so only the conversation scrolls", () => {
    // jsdom loads no stylesheets, so the rules are read from the file.
    const styles = readFileSync("src/styles.css", "utf8").replaceAll("\r\n", "\n");
    expect(styles).toMatch(/\.shell:has\(\.chat\) \{\n  height: 100vh;\n  min-height: 0;/);
    expect(styles).toMatch(/\.shell:has\(\.chat\) \.shell-main,\n\.chat \{\n  min-height: 0;/);
    expect(styles).toMatch(/\.chat-log \{[^}]*min-height: 0;[^}]*overflow-y: auto;/);
    // Without it, each message's visually hidden text stretches the page.
    expect(styles).toMatch(/\.chat-log \{[^}]*position: relative;/);
    expect(styles).toMatch(/\.card p\.message-text \{[^}]*white-space: pre-wrap;/);
  });

  describe("spend line", () => {
    const budget = (extra: Partial<SendResult["budget"]>) => ({ ...BUDGET, ...extra });
    const withBudget = (extra: Partial<SendResult["budget"]>) => {
      answerStatus = () => Promise.resolve(json(chatStatus({ budget: budget(extra) })));
    };
    const meter = () => screen.getByRole("meter", { name: "Claude spend this month" });
    const line = () => meter().parentElement!;

    it.each([
      [
        "normal",
        { spend_nzd: "4.100000", percent_used: 13 },
        "NZ$4.10 of NZ$30 this month (estimated)",
        "13",
      ],
      [
        "warning",
        { spend_nzd: "24.000000", percent_used: 80 },
        "NZ$24.00 of NZ$30 this month (estimated). Close to the cap: 80% used.",
        "80",
      ],
      [
        "degraded",
        { spend_nzd: "30.000000", percent_used: 100 },
        "NZ$30.00 of NZ$30 this month (estimated). Cap reached: replies are shorter.",
        "100",
      ],
      [
        "stopped",
        { spend_nzd: "31.504000", percent_used: 105, hard_stop: true },
        "NZ$31.50 of NZ$30 this month (estimated). Cap reached: MILES is paused until next month.",
        "100",
      ],
    ] as const)("shows the %s state in words and on the meter", async (state, extra, text, used) => {
      withBudget({ ...extra, state });
      serve();
      await openChat();

      expect(line()).toHaveAttribute("data-state", state);
      expect(line().querySelector("p")?.textContent).toBe(text);
      expect(meter()).toHaveAttribute("aria-valuenow", used);
      expect(meter()).toHaveAttribute("aria-valuemin", "0");
      expect(meter()).toHaveAttribute("aria-valuemax", "100");
      expect(meter()).toHaveAttribute("aria-valuetext", text);
      expect(meter().querySelector<HTMLElement>(".spend-used")?.style.width).toBe(`${used}%`);
    });

    it("keeps the cents of a cap that has them", async () => {
      withBudget({ cap_nzd: "12.5" });
      serve();
      await openChat();
      expect(line()).toHaveTextContent("NZ$0.00 of NZ$12.50 this month");
    });

    it("updates from the budget a send returns", async () => {
      const server = serve();
      const user = await openChat();
      await user.keyboard(`hello${SEND}`);
      await server.answer(
        json({
          owner_message: owner(1, "hello"),
          reply: miles(2, "Hi."),
          failure_code: null,
          budget: budget({ spend_nzd: "24.500000", percent_used: 81, state: "warning" }),
        }),
      );
      expect(line()).toHaveTextContent("NZ$24.50 of NZ$30");
      expect(line()).toHaveAttribute("data-state", "warning");
    });

    it("keeps a send's budget when the status answers after it", async () => {
      let readStatus: (response: Response) => void = () => {};
      answerStatus = () => new Promise<Response>((resolve) => (readStatus = resolve));
      const server = serve();
      const user = await openChat();
      await user.keyboard(`hello${SEND}`);
      await server.answer(
        json({
          owner_message: owner(1, "hello"),
          reply: miles(2, "Hi."),
          failure_code: null,
          budget: budget({ spend_nzd: "5.000000" }),
        }),
      );
      await act(async () => readStatus(json(chatStatus())));
      expect(line()).toHaveTextContent("NZ$5.00 of NZ$30");
    });

    it("sends as usual once the cap is reached", async () => {
      withBudget({ state: "stopped", percent_used: 100, hard_stop: true });
      serve();
      const user = await openChat();
      await user.keyboard(`hello${SEND}`);
      expect(posts()).toHaveLength(1);
    });

    it("colours the line for every state but normal", () => {
      const styles = readFileSync("src/styles.css", "utf8").replaceAll("\r\n", "\n");
      expect(styles).toMatch(
        /\.card \.spend:not\(\[data-state="normal"\]\) \.spend-text \{\n  color: var\(--color-attention\);/,
      );
    });
  });

  describe("notices", () => {
    const NOTICE = /MILES has no|key looks wrong|system document|private folder/;

    it("shows none, and lets Enter send, when all is well", async () => {
      serve();
      await openChat();
      expect(status()).not.toHaveTextContent(NOTICE);
      expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();
      expect(box()).not.toHaveAccessibleDescription();
    });

    it.each([
      ["no_key", "MILES has no Claude key", "Set MILES_ANTHROPIC_API_KEY"],
      ["bad_key", "The Claude key looks wrong", "Fix MILES_ANTHROPIC_API_KEY"],
    ] as const)("with %s, says why and sends nothing", async (ai, what, variable) => {
      answerStatus = () => Promise.resolve(json(chatStatus({ ai })));
      serve([owner(1, "Earlier question"), miles(2, "Earlier answer.")]);
      const user = await openChat();

      for (const part of [what, variable, "restart MILES", "docs/setup/claude-api-key.md"]) {
        expect(status()).toHaveTextContent(part);
        expect(box()).toHaveAccessibleDescription(expect.stringContaining(part));
      }
      expect(rows()).toHaveLength(2);
      const button = screen.getByRole("button", { name: "Send" });
      expect(button).toBeDisabled();
      expect(button).toHaveAccessibleDescription(expect.stringContaining(what));
      await user.keyboard(`hello${SEND}`);
      expect(posts()).toHaveLength(0);
      expect(box()).toHaveValue("hello");
    });

    it.each([
      ["missing", "MILES has no system document"],
      ["empty", "Your system document is empty"],
      ["unreadable", "MILES can't read your system document"],
      ["too_large", "Your system document is too large"],
      ["unsafe_location", "inside the repository"],
    ] as const)("for a %s document, says what and where, and still sends", async (document, what) => {
      answerStatus = () => Promise.resolve(json(chatStatus({ document })));
      serve();
      const user = await openChat();

      expect(status()).toHaveTextContent(what);
      expect(status()).toHaveTextContent("active-system.md, in the systems folder");
      expect(status().textContent).not.toMatch(/[\\/]/);
      await user.keyboard(`hello${SEND}`);
      expect(posts()).toHaveLength(1);
    });

    it("says when the status can't be read, and can still send", async () => {
      answerStatus = () => Promise.resolve(json({}, 500));
      serve();
      const user = await openChat();
      expect(status()).toHaveTextContent("Couldn't check MILES's status.");
      expect(screen.queryByRole("meter")).not.toBeInTheDocument();
      await user.keyboard(`hello${SEND}`);
      expect(posts()).toHaveLength(1);
    });
  });
});
