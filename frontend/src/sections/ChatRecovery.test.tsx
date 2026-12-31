import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChatMessage, Conversation, FailureCode, SendResult } from "../api/chat";
import App from "../App";
import { standInForModalDialogs } from "../test-dialogs";
import { stubFetchBesideTimer } from "../test-timer";
import { PENDING_REREAD_MS } from "./Chat";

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
    conversation_id: 7,
    role: "owner",
    text,
    created_at: "2031-04-07T09:05:00",
    reply_status: "answered",
    failure_code: null,
    reply_to_id: null,
    advisory: null,
    outcome: null,
    context_headings: null,
    recalled_dates: null,
    skipped_files: null,
    ...extra,
  };
}

const miles = (id: number, text: string, replyTo = id - 1) =>
  owner(id, text, {
    role: "miles",
    reply_status: null,
    reply_to_id: replyTo,
    advisory: true,
    outcome: "ok",
    context_headings: [],
  });

const failed = (id: number, text: string, code: FailureCode | null = "ai_unreachable") =>
  owner(id, text, { reply_status: "failed", failure_code: code });

const waiting = (id: number, text: string) => owner(id, text, { reply_status: "pending" });

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

const refusal = (code: string, status = 409) => json({ detail: "Made up.", code }, status);

const page = (messages: ChatMessage[], olderBefore: number | null = null): Conversation => ({
  conversation_id: messages[0]?.conversation_id ?? null,
  messages,
  older_before: olderBefore,
});

const answered = (message: ChatMessage, reply: ChatMessage): SendResult => ({
  owner_message: message,
  reply,
  failure_code: null,
  budget: BUDGET,
});

interface Request {
  method: string;
  url: string;
  body: unknown;
  resolve: (response: Response) => void;
  reject: (reason: unknown) => void;
}

/** Every chat request but the loads of the current conversation waits here for its answer. */
let requests: Request[];
/** What the current conversation holds now. */
let stored: Conversation;
let reads: number;
/** When set, loads of the current conversation wait in `requests` too. */
let holdReads: boolean;
let restoreDialogs: () => void;

beforeEach(() => {
  requests = [];
  stored = page([]);
  reads = 0;
  holdReads = false;
  restoreDialogs = standInForModalDialogs();
  stubFetchBesideTimer(((url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/api/activity/section-opens") {
      return Promise.resolve(json({ id: 1 }, 201));
    }
    if (url === "/api/chat/status") {
      return Promise.resolve(json({ ai: "ready", document: "loaded", budget: BUDGET }));
    }
    // No question waits. ChatMeeting.test.tsx has the two together.
    if (url.startsWith("/api/questions?")) {
      return Promise.resolve(json({ questions: [], truncated: false }));
    }
    if (url === "/api/chat/conversations/current") {
      reads += 1;
      if (!holdReads) {
        return Promise.resolve(json(stored));
      }
    }
    return new Promise<Response>((resolve, reject) => {
      const body: unknown = init?.body ? JSON.parse(init.body as string) : undefined;
      requests.push({ method, url, body, resolve, reject });
    });
  }) as typeof fetch);
});

afterEach(() => {
  restoreDialogs();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const answer = (response: Response) => act(async () => requests.at(-1)?.resolve(response));
const drop = () => act(async () => requests.at(-1)?.reject(new TypeError("offline")));

const box = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Message to MILES" });
const status = () => within(screen.getByRole("main")).getByRole("status");
const log = () => screen.getByRole("region", { name: "Conversation" });
const rows = () => within(log()).queryAllByRole("listitem");
const texts = () => rows().map((row) => row.querySelector(".message-text")?.textContent);
const tryAgain = () => screen.getByRole("button", { name: "Try again" });
const clearButton = () => screen.queryByRole("button", { name: "Clear chat" });
const dialog = () => screen.queryByRole("dialog", { name: "Clear chat" });

async function openChat() {
  const view = render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await waitFor(() => expect(status()).not.toHaveTextContent("Loading"));
  return { user: userEvent.setup(), ...view };
}

/** Opens Chat under fake timers, so that re-reads happen only when the test says. */
async function openChatOnFakeTimers() {
  vi.useFakeTimers();
  const view = render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await pass(0);
  return view;
}

const pass = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

describe("Chat: a failed message", () => {
  it.each([
    ["ai_auth_failed", "Claude didn't accept the API key."],
    ["ai_rate_limited", "Claude is limiting requests."],
    ["ai_unreachable", "Claude couldn't be reached."],
    ["ai_rejected", "Claude rejected the request."],
    ["interrupted", "MILES was closed before the reply arrived."],
    ["budget_hard_stop", "This month's Claude budget is used up."],
    ["no_api_key", "MILES has no usable Claude API key."],
    ["internal_error", "Something went wrong inside MILES."],
  ] as const)("says what %s means and offers to try again", async (code, words) => {
    stored = page([failed(1, "Invented question", code)]);
    await openChat();
    expect(rows()[0]).toHaveTextContent(`MILES couldn't reply. ${words}`);
    expect(within(rows()[0]!).getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("offers to try again under a failed message only", async () => {
    stored = page([owner(1, "a"), miles(2, "b"), failed(3, "c", null)]);
    await openChat();
    expect(screen.getAllByRole("button", { name: "Try again" })).toHaveLength(1);
    expect(rows()[2]).toHaveTextContent("MILES couldn't reply.");
  });

  it("is retried by keyboard and the failure gives way to the reply", async () => {
    stored = page([failed(1, "Invented question")]);
    const { user } = await openChat();
    await user.tab({ shift: true });
    expect(tryAgain()).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(requests).toHaveLength(1);
    expect(requests[0]).toMatchObject({
      method: "POST",
      url: "/api/chat/messages/1/retry",
      body: {},
    });
    expect(rows()[0]).not.toHaveTextContent("couldn't reply");
    expect(status()).toHaveTextContent("MILES is thinking…");
    expect(box()).toHaveFocus();

    await answer(json(answered(owner(1, "Invented question"), miles(2, "Invented reply"))));

    expect(texts()).toEqual(["Invented question", "Invented reply"]);
    expect(log()).not.toHaveTextContent("couldn't reply");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
    expect(status()).toHaveTextContent("MILES has replied.");
    expect(status()).not.toHaveTextContent("thinking");
  });

  it("updates the spend line with the budget a retry returns", async () => {
    stored = page([failed(1, "q")]);
    const { user } = await openChat();
    const spend = () => screen.getByRole("meter", { name: "Claude spend this month" });
    expect(screen.queryByRole("meter")).not.toBeInTheDocument();
    await user.click(tryAgain());
    await answer(
      json({
        ...answered(owner(1, "q"), miles(2, "a")),
        budget: { ...BUDGET, spend_nzd: "24.000000", percent_used: 80, state: "warning" },
      }),
    );
    expect(spend()).toHaveAttribute(
      "aria-valuetext",
      "NZ$24.00 of NZ$30 this month (estimated). Close to the cap: 80% used.",
    );
  });

  it("shows the new reason when the retry fails too", async () => {
    stored = page([failed(1, "q")]);
    const { user } = await openChat();
    await user.click(tryAgain());
    await answer(
      json({
        owner_message: failed(1, "q", "ai_rate_limited"),
        reply: null,
        failure_code: "ai_rate_limited",
        budget: BUDGET,
      }),
    );
    expect(rows()[0]).toHaveTextContent("Claude is limiting requests.");
    expect(tryAgain()).toBeInTheDocument();
    expect(status()).toHaveTextContent("MILES couldn't reply.");
  });

  it.each([
    ["budget_hard_stop", "This month's Claude budget is used up."],
    ["no_api_key", "MILES has no usable Claude API key."],
    ["something_new", "Couldn't try again."],
  ])("says so when the server refuses the retry with %s", async (code, words) => {
    stored = page([failed(1, "q")]);
    const { user } = await openChat();
    await user.click(tryAgain());
    await answer(refusal(code));
    expect(rows()[0]).toHaveTextContent(words);
    expect(status()).toHaveTextContent(words);
    expect(status()).not.toHaveTextContent("thinking");
    expect(tryAgain()).toBeInTheDocument();
  });

  it("keeps the message and the button when the retry gets no answer", async () => {
    stored = page([failed(1, "q")]);
    const { user } = await openChat();
    await user.click(tryAgain());
    await drop();
    expect(texts()).toEqual(["q"]);
    expect(rows()[0]).toHaveTextContent("Couldn't try again.");
    await user.click(tryAgain());
    expect(requests).toHaveLength(2);
    expect(rows()[0]).not.toHaveTextContent("Couldn't try again.");
  });

  it("waits for the reply already being made, when the server says there is one", async () => {
    stored = page([failed(1, "q")]);
    await openChatOnFakeTimers();
    fireEvent.click(tryAgain());
    stored = page([waiting(1, "q")]);
    await answer(refusal("reply_in_progress"));
    await pass(0);
    expect(status()).toHaveTextContent("MILES is thinking…");

    stored = page([failed(1, "q", "interrupted")]);
    await pass(PENDING_REREAD_MS);
    expect(rows()[0]).toHaveTextContent("MILES was closed before the reply arrived.");
    expect(rows()[0]).not.toHaveTextContent("another message");
  });

  it("isn't retried, and nothing is cleared, while a send is in flight", async () => {
    stored = page([failed(1, "q")]);
    const { user } = await openChat();
    await user.keyboard(`next${SEND}`);
    await user.click(tryAgain());
    await user.click(clearButton()!);
    expect(requests).toHaveLength(1);
    expect(dialog()).not.toBeInTheDocument();
  });
});

describe("Chat: clearing the chat", () => {
  const two = () => page([owner(1, "q"), miles(2, "a")]);

  it("has no button while there is nothing to clear", async () => {
    await openChat();
    expect(clearButton()).not.toBeInTheDocument();
  });

  it("asks first, with the focus on Cancel", async () => {
    stored = two();
    const { user } = await openChat();
    await user.tab({ shift: true });
    await user.tab({ shift: true });
    expect(clearButton()).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(dialog()).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(dialog()).not.toBeInTheDocument();
    expect(clearButton()).toHaveFocus();
    expect(requests).toHaveLength(0);
    expect(rows()).toHaveLength(2);
  });

  it("closes on Esc and clears nothing", async () => {
    stored = two();
    const { user } = await openChat();
    await user.click(clearButton()!);
    await user.keyboard("{Escape}");
    expect(dialog()).not.toBeInTheDocument();
    expect(clearButton()).toHaveFocus();
    expect(requests).toHaveLength(0);
    expect(rows()).toHaveLength(2);
  });

  it("clears once on confirm by keyboard, empties the view and starts afresh", async () => {
    stored = page(two().messages, 1);
    const { user } = await openChat();
    expect(dialog()).not.toBeInTheDocument();
    await user.tab({ shift: true });
    await user.tab({ shift: true });
    await user.keyboard("{Enter}");
    expect(dialog()).toHaveTextContent("The messages leave the screen and stay saved.");
    await user.tab({ shift: true });
    expect(screen.getByRole("button", { name: "Clear" })).toHaveFocus();
    await user.keyboard("{Enter}{Enter}");

    expect(requests).toHaveLength(1);
    expect(requests[0]).toMatchObject({
      method: "POST",
      url: "/api/chat/conversations",
      body: {},
    });
    await answer(json({ cleared: true }));

    expect(dialog()).not.toBeInTheDocument();
    expect(rows()).toHaveLength(0);
    expect(clearButton()).not.toBeInTheDocument();
    expect(box()).toHaveFocus();
    fireEvent.scroll(log());
    expect(requests).toHaveLength(1);

    await user.keyboard(`new${SEND}`);
    const fresh = { conversation_id: 8 };
    await answer(json(answered(owner(3, "new", fresh), { ...miles(4, "Hi"), ...fresh })));
    expect(texts()).toEqual(["new", "Hi"]);
    // The cleared conversation's older page isn't asked for in the new one.
    fireEvent.scroll(log());
    expect(requests).toHaveLength(2);
  });

  it("opens empty on a cleared chat", async () => {
    stored = { conversation_id: 8, messages: [], older_before: null };
    await openChat();
    expect(rows()).toHaveLength(0);
    expect(clearButton()).not.toBeInTheDocument();
  });

  it("throws away a read begun before clearing", async () => {
    holdReads = true;
    render(
      <MemoryRouter initialEntries={["/chat"]}>
        <App />
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await drop();
    await user.keyboard(`new${SEND}`);
    // After a failed first load, the send is followed by a read of the conversation.
    await answer(json(answered(owner(5, "new"), miles(6, "Hi"))));
    const read = requests.at(-1)!;
    await user.click(clearButton()!);
    await user.click(screen.getByRole("button", { name: "Clear" }));
    await answer(json({ cleared: true }));
    await act(async () => read.resolve(json(page([owner(5, "new"), miles(6, "Hi")]))));
    expect(rows()).toHaveLength(0);
  });

  it.each([
    ["reply_in_progress", "MILES is still answering."],
    ["internal_error", "Couldn't clear the chat."],
  ])("stays open and keeps the messages on %s", async (code, words) => {
    stored = two();
    const { user } = await openChat();
    await user.click(clearButton()!);
    await user.click(screen.getByRole("button", { name: "Clear" }));
    await answer(refusal(code));
    expect(screen.getByRole("alert")).toHaveTextContent(words);
    expect(rows()).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(requests).toHaveLength(2);
  });
});

describe("Chat: older messages", () => {
  const newest = () => page([owner(3, "three"), miles(4, "four")], 3);
  const older = () => json(page([owner(1, "one"), miles(2, "two")]));

  function scrollTo(top: number) {
    log().scrollTop = top;
    fireEvent.scroll(log());
  }

  it("loads them once at the top, keeping the place", async () => {
    // Each row is 300px high.
    vi.spyOn(Element.prototype, "scrollHeight", "get").mockImplementation(
      () => document.querySelectorAll(".message").length * 300,
    );
    stored = newest();
    await openChat();

    scrollTo(1);
    expect(requests).toHaveLength(0);
    scrollTo(0);
    scrollTo(0);
    expect(requests).toHaveLength(1);
    expect(requests[0]?.url).toBe("/api/chat/conversations/7/messages?before=3&limit=50");

    await answer(older());

    expect(texts()).toEqual(["one", "two", "three", "four"]);
    expect(log().scrollTop).toBe(600);
    scrollTo(0);
    expect(requests).toHaveLength(1);
  });

  it("asks again after a failure, from Page Up at the top", async () => {
    stored = newest();
    await openChat();
    scrollTo(0);
    await drop();
    expect(status()).toHaveTextContent("Couldn't load older messages.");

    fireEvent.keyDown(box(), { key: "PageUp" });
    expect(requests).toHaveLength(2);
    await answer(older());
    expect(status()).not.toHaveTextContent("older");
    expect(rows()).toHaveLength(4);
  });

  it("drops a page that arrives after the chat was cleared", async () => {
    stored = newest();
    const { user } = await openChat();
    scrollTo(0);
    await user.click(clearButton()!);
    await user.click(screen.getByRole("button", { name: "Clear" }));
    await answer(json({ cleared: true }));
    await act(async () => requests[0]?.resolve(older()));
    expect(rows()).toHaveLength(0);
  });

  it("keeps them when the newest page is read again", async () => {
    stored = page([waiting(3, "three")], 3);
    await openChatOnFakeTimers();
    scrollTo(0);
    await answer(older());
    log().scrollTop = 5;

    await pass(PENDING_REREAD_MS);
    expect(texts()).toEqual(["one", "two", "three"]);
    expect(log().scrollTop).toBe(5);

    stored = page([owner(3, "three"), miles(4, "four")], 3);
    await pass(PENDING_REREAD_MS);
    expect(texts()).toEqual(["one", "two", "three", "four"]);
    // The history is all here, so it isn't asked for again.
    scrollTo(0);
    expect(requests).toHaveLength(1);
  });

  it("keeps what's shown when the older page is empty", async () => {
    stored = newest();
    const { user } = await openChat();
    // The conversation was deleted in another window, and the reply had just arrived.
    scrollTo(0);
    await user.keyboard(`new${SEND}`);
    await answer(json(answered(owner(5, "new"), miles(6, "Hi"))));
    await act(async () => requests[0]?.resolve(json(page([]))));

    expect(texts()).toEqual(["three", "four", "new", "Hi"]);
    // The answer's `older_before` still counts.
    scrollTo(0);
    expect(requests).toHaveLength(2);
  });

  it("keeps its place in them when a send adds to the same conversation", async () => {
    stored = newest();
    const { user } = await openChat();
    scrollTo(0);
    await answer(json(page([owner(2, "two")], 2)));
    await user.keyboard(`new${SEND}`);
    await answer(json(answered(owner(5, "new"), miles(6, "Hi"))));
    scrollTo(0);
    expect(requests.at(-1)?.url).toBe("/api/chat/conversations/7/messages?before=2&limit=50");
  });
});

describe("Chat: a conversation replaced from another window", () => {
  const other = (message: ChatMessage): ChatMessage => ({ ...message, conversation_id: 8 });
  const replacement = () =>
    page([other(owner(20, "theirs")), other(miles(21, "their reply"))], 20);
  const olderUrl = "/api/chat/conversations/8/messages?before=20&limit=50";

  function scrollToTop() {
    log().scrollTop = 0;
    fireEvent.scroll(log());
  }

  function send(text: string) {
    fireEvent.change(box(), { target: { value: text } });
    fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });
  }

  const sent = () => json(answered(other(owner(20, "mine")), other(miles(21, "Hi"))));

  it("isn't paged with the old marker after a send", async () => {
    stored = page([owner(3, "three"), miles(4, "four")], 3);
    await openChatOnFakeTimers();
    send("mine");
    await answer(sent());
    expect(texts()).toEqual(["mine", "Hi"]);
    scrollToTop();
    expect(requests).toHaveLength(1);
  });

  it("isn't replaced back by an older page of the old one", async () => {
    stored = page([owner(3, "three"), miles(4, "four")], 3);
    await openChatOnFakeTimers();
    scrollToTop();
    send("mine");
    await answer(sent());
    await act(async () => requests[0]?.resolve(json(page([owner(1, "one")], 1))));
    expect(texts()).toEqual(["mine", "Hi"]);
    scrollToTop();
    expect(requests).toHaveLength(2);
  });

  it("is paged with its own marker after a refused retry", async () => {
    stored = page([failed(3, "three")], 3);
    await openChatOnFakeTimers();
    fireEvent.click(tryAgain());
    stored = replacement();
    await answer(refusal("not_found", 404));
    // The message retried is looked for further back, and isn't there.
    await answer(json(page([])));
    expect(texts()).toEqual(["theirs", "their reply"]);
    scrollToTop();
    expect(requests.at(-1)?.url).toBe(olderUrl);
  });

  it("is paged with its own marker after catching up on a refused send", async () => {
    stored = page([owner(3, "three"), miles(4, "four")], 3);
    await openChatOnFakeTimers();
    stored = replacement();
    send("mine");
    await answer(refusal("reply_in_progress"));
    expect(texts()).toEqual(["theirs", "their reply"]);
    scrollToTop();
    expect(requests.at(-1)?.url).toBe(olderUrl);
  });

  it("is paged with its own marker after a re-read", async () => {
    stored = page([waiting(3, "three")], 3);
    await openChatOnFakeTimers();
    stored = replacement();
    await pass(PENDING_REREAD_MS);
    await answer(json(page([])));
    expect(texts()).toEqual(["theirs", "their reply"]);
    scrollToTop();
    expect(requests.at(-1)?.url).toBe(olderUrl);
  });
});

describe("Chat: after a failed first load", () => {
  it("loads the conversation once a send succeeds, and can then page back", async () => {
    // Each row is 300px high.
    vi.spyOn(Element.prototype, "scrollHeight", "get").mockImplementation(
      () => document.querySelectorAll(".message").length * 300,
    );
    holdReads = true;
    render(
      <MemoryRouter initialEntries={["/chat"]}>
        <App />
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await drop();
    expect(status()).toHaveTextContent("Couldn't load the conversation.");
    await user.keyboard(`new${SEND}`);
    await answer(json(answered(owner(5, "new"), miles(6, "Hi"))));
    expect(log().scrollTop).toBe(600);
    const whole = [owner(3, "three"), miles(4, "four"), owner(5, "new"), miles(6, "Hi")];
    await answer(json(page(whole, 3)));

    expect(texts()).toEqual(["three", "four", "new", "Hi"]);
    expect(status()).not.toHaveTextContent("Couldn't load");
    // The newest messages stay in view.
    expect(log().scrollTop).toBe(1200);
    log().scrollTop = 0;
    fireEvent.scroll(log());
    expect(requests.at(-1)?.url).toBe("/api/chat/conversations/7/messages?before=3&limit=50");

    // A later send doesn't load it again.
    await user.keyboard(`more${SEND}`);
    await answer(json(answered(owner(7, "more"), miles(8, "ok"))));
    expect(reads).toBe(2);
  });
});

describe("Chat: a reply still being made", () => {
  it("is found on an older page when the newest page doesn't hold it", async () => {
    stored = page([owner(3, "three"), miles(4, "four")], 3);
    await openChatOnFakeTimers();
    fireEvent.scroll(log());
    await answer(json(page([waiting(2, "two")], 2)));
    expect(status()).toHaveTextContent("MILES is thinking…");

    stored = page([owner(3, "three"), miles(4, "four"), miles(5, "late reply", 2)], 3);
    await pass(PENDING_REREAD_MS);
    expect(requests.at(-1)?.url).toBe("/api/chat/conversations/7/messages?before=3&limit=50");
    await answer(json(page([owner(1, "one"), owner(2, "two")])));

    // Nothing else from that page is added.
    expect(texts()).toEqual(["two", "three", "four", "late reply"]);
    expect(status()).not.toHaveTextContent("thinking");
    expect(status()).toHaveTextContent("MILES has replied.");
    await pass(PENDING_REREAD_MS * 3);
    expect(requests).toHaveLength(2);
    fireEvent.change(box(), { target: { value: "next" } });
    fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });
    expect(requests.at(-1)?.url).toBe("/api/chat/messages");
  });

  it("is found on an older page when a retry of it is refused", async () => {
    stored = page([owner(3, "three"), miles(4, "four")], 3);
    await openChatOnFakeTimers();
    fireEvent.scroll(log());
    await answer(json(page([failed(2, "two")])));
    fireEvent.click(tryAgain());
    await answer(refusal("reply_in_progress"));
    await answer(json(page([waiting(2, "two")])));
    expect(status()).toHaveTextContent("MILES is thinking…");
  });

  it("is read when a send is refused because of it", async () => {
    stored = page([owner(1, "q"), miles(2, "a")]);
    await openChatOnFakeTimers();
    stored = page([...stored.messages, waiting(3, "unseen")]);
    fireEvent.change(box(), { target: { value: "mine" } });
    fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });
    await answer(refusal("reply_in_progress"));

    expect(texts()).toEqual(["q", "a", "unseen"]);
    expect(box()).toHaveValue("mine");
    expect(status()).toHaveTextContent("MILES is thinking…");

    stored = page([...stored.messages.slice(0, 2), owner(3, "unseen"), miles(4, "done")]);
    await pass(PENDING_REREAD_MS);
    expect(texts()).toEqual(["q", "a", "unseen", "done"]);
    expect(status()).not.toHaveTextContent("thinking");
  });

  it("isn't read for when a send fails some other way", async () => {
    await openChatOnFakeTimers();
    fireEvent.change(box(), { target: { value: "mine" } });
    fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });
    await answer(refusal("no_api_key"));
    expect(reads).toBe(1);
  });

  it("is read again on a timer until it arrives, then no more", async () => {
    stored = page([waiting(1, "q")]);
    await openChatOnFakeTimers();
    expect(reads).toBe(1);
    await pass(PENDING_REREAD_MS - 1);
    expect(reads).toBe(1);
    await pass(1);
    expect(reads).toBe(2);
    expect(status()).toHaveTextContent("MILES is thinking…");

    stored = page([owner(1, "q"), miles(2, "Invented reply")]);
    await pass(PENDING_REREAD_MS);

    expect(texts()).toEqual(["q", "Invented reply"]);
    expect(status()).toHaveTextContent("MILES has replied.");
    expect(status()).not.toHaveTextContent("thinking");
    await pass(PENDING_REREAD_MS * 3);
    expect(reads).toBe(3);
  });

  it("is not read while the window is hidden", async () => {
    const visibility = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    stored = page([waiting(1, "q")]);
    await openChatOnFakeTimers();
    await pass(PENDING_REREAD_MS * 3);
    expect(reads).toBe(1);
    visibility.mockReturnValue("visible");
    await pass(PENDING_REREAD_MS);
    expect(reads).toBe(2);
  });

  it("starts no new timer when a read ends after leaving the section", async () => {
    stored = page([waiting(1, "q")]);
    const { unmount } = await openChatOnFakeTimers();
    holdReads = true;
    await pass(PENDING_REREAD_MS);
    expect(requests).toHaveLength(1);
    unmount();
    await answer(json(stored));
    await pass(PENDING_REREAD_MS * 3);
    expect(reads).toBe(2);
  });

  it("stops being read on leaving the section, and nothing is cancelled", async () => {
    stored = page([waiting(1, "q")]);
    const { unmount } = await openChatOnFakeTimers();
    await pass(PENDING_REREAD_MS);
    unmount();
    await pass(PENDING_REREAD_MS * 3);
    expect(reads).toBe(2);
    expect(requests).toHaveLength(0);
  });
});
