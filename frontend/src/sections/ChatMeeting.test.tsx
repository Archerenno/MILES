/** Where questions in Chat meet retry, delete, older pages and pending re-reads. */
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChatMessage, Conversation } from "../api/chat";
import type { Question } from "../api/questions";
import App from "../App";
import { standInForModalDialogs } from "../test-dialogs";
import { stubFetchBesideTimer } from "../test-timer";
import { PENDING_REREAD_MS } from "./Chat";
import { REREAD_MS } from "./useQuestions";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

const BUDGET = {
  month: "2031-04",
  spend_nzd: "0.000000",
  cap_nzd: "30",
  percent_used: 0,
  state: "normal",
  hard_stop: false,
};

const CHOICES = [
  { number: 1, value: "2", label: "2 blocks" },
  { number: 2, value: "4", label: "4 blocks" },
  { number: 3, value: "Other", label: "Other" },
];

const at = (minute: number) => `2031-04-07T10:${String(minute).padStart(2, "0")}:00Z`;

function question(id: number, extra: Partial<Question> = {}): Question {
  return {
    id,
    source: "made_up",
    prompt: `Invented question ${id}?`,
    kind: "choice",
    choices: CHOICES,
    default_value: null,
    expires_at: null,
    status: "pending",
    answer_value: null,
    answer_text: null,
    answered_by: null,
    resolved_at: null,
    created_at: at(30 + id),
    matched_choice: null,
    ...extra,
  };
}

const free = (id: number, extra: Partial<Question> = {}) =>
  question(id, { kind: "free_text", choices: null, ...extra });

const answeredAt = (id: number, minute: number): Question =>
  question(id, {
    created_at: at(minute),
    status: "answered",
    answer_value: "2",
    matched_choice: CHOICES[0]!,
    answered_by: "owner",
  });

function message(id: number, text: string, extra: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id,
    conversation_id: 1,
    role: "owner",
    text,
    created_at: at(id),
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

const failed = (id: number, text: string) =>
  message(id, text, { reply_status: "failed", failure_code: "ai_unreachable" });

const page = (messages: ChatMessage[], olderBefore: number | null = null): Conversation => ({
  conversation_id: messages[0]?.conversation_id ?? null,
  messages,
  older_before: olderBefore,
});

let questions: Question[];
let conversation: Conversation;
/** Older pages, deletes, retries and sends wait here for the test to answer them. */
let waiting: { method: string; url: string; resolve: (response: Response) => void }[];
/** Every request but the section opens and the timer, in order. */
let asked: string[];
/** While set, that read gets no answer. */
let hang: { questions: boolean; conversation: boolean; since: boolean };
let held: (() => void)[];

function backend(url: string, init?: RequestInit): Response | Promise<Response> {
  const method = init?.method ?? "GET";
  if (url === "/api/activity/section-opens") {
    return json({ id: 1 }, 201);
  }
  asked.push(`${method} ${url}`);
  if (url === "/api/chat/status") {
    return json({ ai: "ready", document: "loaded", budget: BUDGET });
  }
  if (url === "/api/chat/conversations/current") {
    return hang.conversation ? new Promise<Response>(() => {}) : json(conversation);
  }
  if (url.startsWith("/api/questions?")) {
    const since = new URL(url, "http://x").searchParams.get("since");
    if (hang.questions) {
      return new Promise<Response>(() => {});
    }
    const listed = () =>
      json({
        questions: questions.filter((q) =>
          since ? Date.parse(q.created_at) >= Date.parse(since) : q.status === "pending",
        ),
        truncated: false,
      });
    if (since && hang.since) {
      return new Promise<Response>((resolve) => held.push(() => resolve(listed())));
    }
    return listed();
  }
  if (url.startsWith("/api/questions/")) {
    const id = Number(url.split("/")[3]);
    const found = questions.find((q) => q.id === id)!;
    if (method !== "POST") {
      return json(found);
    }
    const done: Question = { ...found, status: "answered", answer_value: "x", answered_by: "owner" };
    questions = questions.map((q) => (q.id === id ? done : q));
    return json(done);
  }
  return new Promise<Response>((resolve) => waiting.push({ method, url, resolve }));
}

let restoreDialogs: () => void;

beforeEach(() => {
  questions = [];
  conversation = page([]);
  waiting = [];
  asked = [];
  held = [];
  hang = { questions: false, conversation: false, since: false };
  restoreDialogs = standInForModalDialogs();
  stubFetchBesideTimer(((url: string, init?: RequestInit) =>
    Promise.resolve(backend(url, init))) as typeof fetch);
  vi.useFakeTimers();
});

afterEach(() => {
  restoreDialogs();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const pass = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
const flush = () => pass(0);

async function openChat() {
  render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await flush();
}

const box = () => screen.getByRole<HTMLTextAreaElement>("textbox");
const log = () => screen.getByRole("region", { name: "Conversation" });
const status = () => within(screen.getByRole("main")).getByRole("status");
const panel = () => screen.getByRole("region", { name: "Waiting question" });
const list = () => within(panel()).getByRole("listbox");
const highlighted = () => within(list()).getByRole("option", { selected: true });
const button = (name: string) => screen.getByRole("button", { name });
const dialog = () => screen.queryByRole("dialog", { name: "Clear chat" });
const rows = () =>
  within(log())
    .queryAllByRole("listitem")
    .map((row) => row.querySelector(".message-text")!.textContent);

async function press(key: string, extra: KeyboardEventInit = {}) {
  fireEvent.keyDown(document.activeElement!, { key, ...extra });
  await flush();
}

/** Ctrl+Enter, which sends from the text box. */
const ctrlEnter = () => press("Enter", { ctrlKey: true });

/** Enter on a focused button, which a browser turns into a click. */
async function pressButton(name: string) {
  button(name).focus();
  fireEvent.click(button(name));
  await flush();
}

async function reply(response: Response) {
  await act(async () => waiting.at(-1)!.resolve(response));
  await flush();
}

const posts = () => asked.filter((request) => !request.startsWith("GET"));

const retried = (text: string) =>
  json({
    owner_message: message(1, text),
    reply: message(2, "Invented reply", { role: "miles", reply_status: null }),
    failure_code: null,
    budget: BUDGET,
  });

async function clearChat() {
  await pressButton("Clear chat");
  conversation = page([]);
  fireEvent.click(button("Clear"));
  await reply(json({ cleared: true }));
}

describe("Try again with a question waiting", () => {
  beforeEach(() => {
    conversation = page([failed(1, "Invented message")]);
  });

  it("puts the focus on the choices, where a second press of Enter does nothing", async () => {
    questions = [question(1)];
    await openChat();
    await pressButton("Try again");
    expect(document.activeElement).toBe(list());

    await press("Enter");
    expect(posts()).toEqual(["POST /api/chat/messages/1/retry"]);

    await pass(500);
    await press("ArrowDown");
    await press("Enter");
    // The answer goes to the question's route, and nothing more goes to Claude.
    expect(posts()).toEqual(["POST /api/chat/messages/1/retry", "POST /api/questions/1/answer"]);
    await reply(retried("Invented message"));
    expect(rows()).toContain("Invented reply");
  });

  it("takes a number at once, as that is no second press", async () => {
    questions = [question(1)];
    await openChat();
    await pressButton("Try again");
    await press("2");
    expect(posts()).toContain("POST /api/questions/1/answer");
  });

  it("leaves typed words alone, and doesn't send them on a second press of Enter", async () => {
    questions = [free(1)];
    await openChat();
    fireEvent.change(box(), { target: { value: "Invented words" } });
    await pressButton("Try again");
    expect(document.activeElement).toBe(box());

    await ctrlEnter();
    expect(posts()).toEqual(["POST /api/chat/messages/1/retry"]);
    await reply(json({ detail: "Made up.", code: "no_api_key" }, 409));
    expect(box()).toHaveValue("Invented words");

    await pass(500);
    await ctrlEnter();
    expect(posts()).toEqual(["POST /api/chat/messages/1/retry", "POST /api/questions/1/answer"]);
  });

  it("holds the check too", async () => {
    questions = [free(1), free(2)];
    await openChat();
    fireEvent.change(box(), { target: { value: "one" } });
    await ctrlEnter();
    await press("ArrowRight");
    await pass(500);
    await pressButton("Try again");
    await press("Enter");
    expect(posts()).toEqual(["POST /api/chat/messages/1/retry"]);
  });

  it("isn't counted as the message that gives the box back after Esc", async () => {
    questions = [question(1)];
    await openChat();
    await press("Escape");
    await pressButton("Try again");
    expect(document.activeElement).toBe(box());
    expect(screen.getByRole("textbox", { name: "Message to MILES" })).toBeInTheDocument();
  });
});

describe("Focus on a button that retry or clear added", () => {
  it.each(["Try again", "Clear chat"])(
    "stays on '%s' when a question arrives, so Enter there answers nothing",
    async (name) => {
      conversation = page([failed(1, "Invented message")]);
      await openChat();
      button(name).focus();
      questions = [question(1)];
      await pass(REREAD_MS);

      expect(panel()).toBeInTheDocument();
      expect(document.activeElement).toBe(button(name));
      await press("Enter");
      await press("1");
      expect(posts()).toEqual([]);
    },
  );
});

describe("The clear dialog with a question", () => {
  beforeEach(() => {
    conversation = page([message(1, "Invented message")]);
  });

  it("keeps the focus and its keys when a question arrives under it", async () => {
    await openChat();
    await pressButton("Clear chat");
    questions = [question(1)];
    await pass(REREAD_MS);
    expect(document.activeElement).toBe(button("Cancel"));

    for (const key of ["1", "ArrowDown", "PageUp", "Enter"]) {
      await press(key);
    }
    expect(posts()).toEqual([]);
    expect(highlighted()).toHaveTextContent("2 blocks");
  });

  it("closes on Esc without leaving the question", async () => {
    questions = [question(1)];
    await openChat();
    await pressButton("Clear chat");
    await press("Escape");

    expect(dialog()).not.toBeInTheDocument();
    expect(document.activeElement).toBe(button("Clear chat"));
    expect(highlighted()).toHaveTextContent("2 blocks");
    expect(screen.getByLabelText("Choose an answer above")).toBeDisabled();
  });

  it("takes the resolved questions, keeps the waiting ones and their unsent picks", async () => {
    questions = [answeredAt(9, 2), question(1), question(2), free(3)];
    await openChat();
    expect(rows()).toEqual(["Invented message", "Invented question 9?"]);
    await press("2"); // picked for question 1, unsent
    await press("ArrowRight"); // question 2 untouched
    fireEvent.change(box(), { target: { value: "Invented words" } });

    await clearChat();

    expect(rows()).toEqual([]);
    expect(panel()).toHaveTextContent("question 3 of 3");
    expect(box()).toHaveValue("Invented words");
    expect(document.activeElement).toBe(box());
    box().setSelectionRange(0, 0);
    await press("ArrowLeft");
    expect(panel()).toHaveTextContent("question 2 of 3");
    expect(panel()).not.toHaveTextContent("picked, not sent");
    await press("ArrowLeft");
    expect(panel()).toHaveTextContent("Invented question 1?");
    expect(within(list()).getByRole("option", { name: /4 blocks/ })).toHaveTextContent(
      "picked, not sent",
    );
    expect(posts()).toEqual(["POST /api/chat/conversations"]);
  });

  it("gives the focus to the choices, where a second press of Enter does nothing", async () => {
    questions = [question(1)];
    await openChat();
    await clearChat();
    expect(document.activeElement).toBe(list());

    await press("Enter");
    expect(posts()).toEqual(["POST /api/chat/conversations"]);
    await pass(500);
    await press("Enter");
    expect(posts()).toContain("POST /api/questions/1/answer");
  });

  it("keeps a resolved question away when its read was already on the way", async () => {
    conversation = page([message(5, "Invented message")]);
    questions = [answeredAt(9, 6)];
    hang.since = true;
    await openChat();
    expect(held).toHaveLength(1);

    await clearChat();
    await act(async () => held[0]!());
    await flush();

    expect(rows()).toEqual([]);
  });

  it("drops the resolved questions of a conversation replaced from another window", async () => {
    conversation = page([message(1, "Invented message", { reply_status: "pending" })]);
    questions = [answeredAt(9, 2)];
    await openChat();
    expect(rows()).toContain("Invented question 9?");

    conversation = page([message(20, "Theirs", { conversation_id: 2 })]);
    await pass(PENDING_REREAD_MS);
    // The message awaited is looked for further back, and isn't there.
    await reply(json(page([])));

    expect(rows()).toEqual(["Theirs"]);
  });
});

describe("Typing /clear", () => {
  const type = (text: string) => fireEvent.change(box(), { target: { value: text } });

  beforeEach(() => {
    conversation = page([message(1, "Invented message")]);
  });

  it.each(["/clear", " /Clear \n"])("clears without asking or sending a message: %j", async (typed) => {
    await openChat();
    type(typed);
    await ctrlEnter();
    await ctrlEnter(); // a second press does nothing
    expect(dialog()).not.toBeInTheDocument();
    await reply(json({ cleared: true }));

    expect(posts()).toEqual(["POST /api/chat/conversations"]);
    expect(rows()).toEqual([]);
    expect(box()).toHaveValue("");
    expect(document.activeElement).toBe(box());
  });

  it.each(["clear", "/clear the table", "what does /clear do?"])(
    "sends other text as a message: %j",
    async (typed) => {
      await openChat();
      type(typed);
      await ctrlEnter();
      expect(posts()).toEqual(["POST /api/chat/messages"]);
    },
  );

  it.each([
    ["reply_in_progress", 409, "MILES is still answering. Try again once it has."],
    ["internal_error", 500, "Couldn't clear the chat."],
  ])("keeps the messages and the command after %s", async (code, httpStatus, text) => {
    await openChat();
    type("/clear");
    await ctrlEnter();
    await reply(json({ detail: "Made up.", code }, httpStatus));

    expect(status()).toHaveTextContent(text);
    expect(rows()).toEqual(["Invented message"]);
    expect(box()).toHaveValue("/clear");

    // It can be tried again.
    await ctrlEnter();
    await reply(json({ cleared: true }));
    expect(rows()).toEqual([]);
    expect(status()).not.toHaveTextContent(text);
  });

  it("waits while a message is being sent", async () => {
    await openChat();
    type("Invented second");
    await ctrlEnter();
    type("/clear");
    await ctrlEnter();
    expect(posts()).toEqual(["POST /api/chat/messages"]);
    expect(status()).toHaveTextContent("MILES is still answering.");
  });
});

describe("A message that couldn't be sent, with retry and clear", () => {
  it.each(["retry", "clear"])("still says it comes back after a %s", async (how) => {
    conversation = page([failed(1, "Old message")]);
    await openChat();
    fireEvent.change(box(), { target: { value: "Unsent words" } });
    await ctrlEnter();
    questions = [question(1)];
    await pass(REREAD_MS);
    await reply(json({ detail: "Made up.", code: "internal_error" }, 500));
    expect(status()).toHaveTextContent("It comes back when the box is free");

    if (how === "retry") {
      await pressButton("Try again");
      await reply(retried("Old message"));
    } else {
      await clearChat();
    }
    expect(status()).toHaveTextContent("It comes back when the box is free");
    await pass(500);
    await press("Escape");
    expect(box()).toHaveValue("Unsent words");
  });
});

/** Rows of 100px in a log 200px high, placed by its scroll position as a browser would. */
function layOut() {
  const inLog = (element: Element) => element.classList.contains("chat-log");
  const count = () => document.querySelectorAll(".message").length;
  vi.spyOn(Element.prototype, "scrollHeight", "get").mockImplementation(function (this: Element) {
    return inLog(this) ? count() * 100 : 0;
  });
  vi.spyOn(Element.prototype, "clientHeight", "get").mockImplementation(function (this: Element) {
    return inLog(this) ? 200 : 0;
  });
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
    let top = 0;
    if (this.classList.contains("message")) {
      top = [...this.parentElement!.children].indexOf(this) * 100 - log().scrollTop;
    }
    const height = this.classList.contains("message") ? 100 : 200;
    return { top, bottom: top + height, height } as DOMRect;
  });
}

function scrollTo(top: number) {
  log().scrollTop = top;
  fireEvent.scroll(log());
}

/** Where the message with this text is, from the top of the conversation's view. */
const placeOf = (text: string) =>
  within(log()).getByText(text).closest("li")!.getBoundingClientRect().top;

describe("Older pages with resolved questions", () => {
  const newest = () => page([message(10, "ten"), message(11, "eleven"), message(12, "twelve")], 10);
  const older = () => json(page([message(4, "four"), message(6, "six")]));

  beforeEach(() => {
    layOut();
    conversation = newest();
    // Raised between the older messages, so read only once those are loaded.
    questions = [answeredAt(91, 5), answeredAt(92, 7)];
  });

  it("appear among the older messages in time order, without moving the view", async () => {
    await openChat();
    expect(rows()).toEqual(["ten", "eleven", "twelve"]);
    scrollTo(0);
    hang.since = true;
    await reply(older());
    expect(placeOf("ten")).toBe(0);

    await act(async () => held[0]!());
    await flush();

    expect(rows()).toEqual([
      "four",
      "Invented question 91?",
      "six",
      "Invented question 92?",
      "ten",
      "eleven",
      "twelve",
    ]);
    expect(placeOf("ten")).toBe(0);
    expect(asked.some((r) => r.includes(`since=${encodeURIComponent(at(4))}`))).toBe(true);
  });

  it("leave a view that is further up where it was", async () => {
    await openChat();
    scrollTo(0);
    hang.since = true;
    await reply(older());
    scrollTo(0);
    await act(async () => held[0]!());
    await flush();
    expect(placeOf("four")).toBe(0);
  });
});

describe("The conversation's place and the question panel", () => {
  beforeEach(() => {
    layOut();
    conversation = page([1, 2, 3, 4, 5, 6].map((id) => message(id, `message ${id}`)));
  });

  it("stays where it is for a reader when questions arrive, change and resolve", async () => {
    await openChat();
    scrollTo(100);
    questions = [question(1), question(2)];
    await pass(REREAD_MS);
    expect(log().scrollTop).toBe(100);

    await press("ArrowRight");
    expect(log().scrollTop).toBe(100);

    // Raised before the newest message, so it comes in above the end.
    questions = [{ ...answeredAt(1, 0), created_at: at(0) }, question(2)];
    await pass(REREAD_MS);
    expect(placeOf("message 2")).toBe(0);
  });

  it("stays at the end as the room for it changes", async () => {
    let resized = () => {};
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback: () => void) {
          this.observe = (element: Element) => {
            if (element.classList.contains("chat-log")) {
              resized = callback;
            }
          };
        }
        observe: (element: Element) => void;
        disconnect() {}
      },
    );
    await openChat();
    expect(log().scrollTop).toBe(600);
    // The room shrinks, which moves nothing, though a scroll event may still follow.
    vi.spyOn(Element.prototype, "scrollHeight", "get").mockReturnValue(900);
    fireEvent.scroll(log());
    act(() => resized());
    expect(log().scrollTop).toBe(900);

    scrollTo(100);
    act(() => resized());
    expect(log().scrollTop).toBe(100);
  });
});

describe("Page Up with a question and an older page that failed", () => {
  it.each(["the choices", "the check"])("asks again from %s", async (where) => {
    conversation = page([message(10, "ten")], 10);
    questions = [question(1), question(2)];
    await openChat();
    if (where === "the check") {
      await press("1");
      await press("1");
    }
    fireEvent.scroll(log());
    await reply(json({ detail: "Made up.", code: "database_busy" }, 503));
    expect(status()).toHaveTextContent("Couldn't load older messages.");

    await press("PageUp");

    expect(waiting).toHaveLength(2);
  });
});

describe("The two re-reads", () => {
  const pending = () => page([message(1, "q", { reply_status: "pending" })]);
  const count = (path: string) => asked.filter((r) => r.includes(path)).length;

  it("goes on reading the pending message while the questions read hangs", async () => {
    conversation = pending();
    await openChat();
    hang.questions = true;
    await pass(REREAD_MS);
    const before = count("conversations/current");
    await pass(PENDING_REREAD_MS * 2);
    expect(count("conversations/current")).toBe(before + 2);
  });

  it("goes on reading the questions every 15 seconds while the message read hangs", async () => {
    conversation = pending();
    await openChat();
    hang.conversation = true;
    await pass(PENDING_REREAD_MS);
    const before = count("status=pending");
    questions = [question(1)];
    await pass(REREAD_MS - PENDING_REREAD_MS - 1);
    expect(count("status=pending")).toBe(before);
    await pass(1);
    expect(count("status=pending")).toBe(before + 1);
    expect(panel()).toBeInTheDocument();
  });
});

describe("A long question while it is paused", () => {
  it("says that Shift+Tab still reaches it", async () => {
    vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(function (
      this: HTMLElement,
    ) {
      return this.classList.contains("question-prompt") ? 100 : 0;
    });
    questions = [question(1)];
    await openChat();
    await press("Escape");
    expect(panel()).toHaveTextContent(
      "Esc on an empty box returns to the question. Shift+Tab reads the question.",
    );
  });
});
