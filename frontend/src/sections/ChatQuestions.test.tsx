import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ChatMessage } from "../api/chat";
import type { Question } from "../api/questions";
import App from "../App";
import { stubFetchBesideTimer } from "../test-timer";
import { REREAD_MS } from "./useQuestions";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

const CHOICES = [
  { number: 1, value: "2", label: "2 blocks" },
  { number: 2, value: "4", label: "4 blocks" },
  { number: 3, value: "6", label: "6 blocks" },
  // The server adds this one to every choice question.
  { number: 4, value: "Other", label: "Other" },
];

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
    created_at: `2031-04-07T10:0${id}:00Z`,
    matched_choice: null,
    ...extra,
  };
}

const free = (id: number, extra: Partial<Question> = {}) =>
  question(id, { kind: "free_text", choices: null, ...extra });

const answered = (q: Question, number = 2, by: "owner" | "default" = "owner"): Question => ({
  ...q,
  status: by === "owner" ? "answered" : "timed_out",
  answer_value: CHOICES[number - 1]!.value,
  matched_choice: CHOICES[number - 1]!,
  answered_by: by,
});

function message(id: number, created_at: string, text: string): ChatMessage {
  return {
    id,
    conversation_id: 1,
    role: "owner",
    text,
    created_at,
    reply_status: "answered",
    failure_code: null,
    reply_to_id: null,
    advisory: null,
    outcome: null,
    context_headings: null,
  };
}

/** A made-up backend: `questions` is what it holds, and each test changes it. */
let questions: Question[];
let messages: ChatMessage[];
let onAnswer: (q: Question, text: string, other?: boolean) => Response | Promise<Response>;
let listFails: boolean;
let ai: "ready" | "no_key";

const fetchMock = vi.fn<typeof fetch>();

function backend(url: string, init?: RequestInit): Response | Promise<Response> {
  if (url === "/api/activity/section-opens") {
    return json({ id: 1 }, 201);
  }
  if (url === "/api/chat/status") {
    return json({
      ai,
      document: "loaded",
      budget: {
        month: "2031-04",
        spend_nzd: "0.000000",
        cap_nzd: "30",
        percent_used: 0,
        state: "normal",
        hard_stop: false,
      },
    });
  }
  if (url === "/api/chat/conversations/current") {
    return json({ conversation_id: messages.length ? 1 : null, messages, older_before: null });
  }
  if (url === "/api/chat/messages") {
    return json({ detail: "No Claude API key is set.", code: "no_api_key" }, 409);
  }
  if (url.startsWith("/api/questions?")) {
    if (listFails) {
      return json({ detail: "The database is busy.", code: "database_busy" }, 503);
    }
    const since = new URL(url, "http://x").searchParams.get("since");
    const listed = questions.filter((q) =>
      since ? Date.parse(q.created_at) >= Date.parse(since) : q.status === "pending",
    );
    return json({ questions: listed, truncated: false });
  }
  const id = Number(url.split("/")[3]);
  const found = questions.find((q) => q.id === id);
  if (!found) {
    return json({ detail: "No question has this id.", code: "not_found" }, 404);
  }
  if (init?.method === "POST") {
    const body = JSON.parse(init.body as string) as { text: string; other?: boolean };
    return onAnswer(found, body.text, body.other);
  }
  return json(found);
}

/** Stores the second choice, as the server would for "2". */
const accept = (q: Question) => {
  const done = answered(q);
  questions = questions.map((old) => (old.id === q.id ? done : old));
  return json(done);
};

let visibility: DocumentVisibilityState;

beforeEach(() => {
  questions = [];
  messages = [];
  onAnswer = accept;
  listFails = false;
  ai = "ready";
  visibility = "visible";
  vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibility);
  fetchMock.mockReset();
  fetchMock.mockImplementation((url, init) => Promise.resolve(backend(String(url), init)));
  stubFetchBesideTimer(fetchMock);
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const flush = () => act(async () => void (await vi.advanceTimersByTimeAsync(0)));
const later = (ms = REREAD_MS) =>
  act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

async function openChat() {
  const view = render(
    <MemoryRouter initialEntries={["/chat"]}>
      <App />
    </MemoryRouter>,
  );
  await flush();
  return view;
}

const box = () => screen.getByRole<HTMLTextAreaElement>("textbox");
const label = () => box().labels![0]!.textContent;
const status = () => within(screen.getByRole("main")).getByRole("status");
const log = () => screen.getByRole("region", { name: "Conversation" });

const type = (text: string) => fireEvent.change(box(), { target: { value: text } });
const press = async (key: string) => {
  fireEvent.keyDown(box(), { key });
  await flush();
};
async function enter(text: string) {
  type(text);
  await press("Enter");
}

const posts = () =>
  fetchMock.mock.calls
    .filter(([url, init]) => init?.method === "POST" && url !== "/api/activity/section-opens")
    .map(([url, init]) => ({ url, body: JSON.parse(init?.body as string) }));
const reads = (path: string) => fetchMock.mock.calls.filter(([url]) => url === path).length;

describe("Chat questions", () => {
  it("shows a choice question as waiting, numbered, and answers it from the box", async () => {
    questions = [question(1)];
    await openChat();

    expect(log()).toHaveTextContent("waiting for your answer");
    expect(log()).toHaveTextContent("Invented question 1?");
    const lines = ["[1] 2 blocks", "[2] 4 blocks", "[3] 6 blocks", "[4] Other"];
    const shown = within(log()).getAllByRole("listitem").map((item) => item.textContent);
    expect(shown.slice(-lines.length)).toEqual(lines);
    expect(label()).toBe("Answering: Invented question 1?");
    expect(box()).toHaveFocus();

    await enter("2");

    expect(posts()).toEqual([{ url: "/api/questions/1/answer", body: { text: "2" } }]);
    expect(log()).toHaveTextContent("Your answer: [2] 4 blocks");
    expect(log()).not.toHaveTextContent("waiting for your answer");
    expect(box()).toHaveValue("");
    expect(label()).toBe("Message to MILES");
    expect(status()).toHaveTextContent("Answer saved.");
  });

  it("still answers with no key, when MILES itself can't be sent messages", async () => {
    ai = "no_key";
    await openChat();
    const send = () => screen.getByRole("button", { name: "Send" });
    await enter("hello");
    expect(posts()).toHaveLength(0);
    expect(send()).toBeDisabled();

    type("");
    questions = [question(1)];
    await later();
    expect(send()).toBeEnabled();
    expect(box()).not.toHaveAccessibleDescription();
    type("2");
    fireEvent.click(send());
    await flush();
    expect(posts()).toEqual([{ url: "/api/questions/1/answer", body: { text: "2" } }]);
    expect(log()).toHaveTextContent("Your answer: [2] 4 blocks");
    expect(send()).toBeDisabled();
  });

  it("sends the text exactly as typed", async () => {
    questions = [free(1)];
    onAnswer = (q, text) => json({ ...q, status: "answered", answer_value: text.trim() });
    await openChat();
    await enter("  Two Words  ");
    expect(posts()[0]?.body).toEqual({ text: "  Two Words  " });
    expect(log()).toHaveTextContent("Your answer: Two Words");
  });

  it("answers the oldest waiting question, then the next", async () => {
    questions = [question(1), question(2)];
    await openChat();
    expect(label()).toBe("Answering: Invented question 1?");
    await enter("2");
    expect(label()).toBe("Answering: Invented question 2?");
    await enter("2");
    expect(posts().map((p) => p.url)).toEqual([
      "/api/questions/1/answer",
      "/api/questions/2/answer",
    ]);
  });

  it("shows the choices on a mismatch, keeps the question waiting and posts nothing else", async () => {
    questions = [question(1)];
    onAnswer = () => json({ detail: "No.", code: "no_matching_choice", choices: CHOICES }, 409);
    await openChat();
    await enter("9");

    expect(status()).toHaveTextContent("That isn't one of the choices.");
    expect(within(status()).getByText("[2] 4 blocks")).toBeInTheDocument();
    expect(log()).toHaveTextContent("waiting for your answer");
    expect(posts()).toHaveLength(1);
    expect(box()).toHaveValue("9");
    expect([box().selectionStart, box().selectionEnd]).toEqual([0, 1]);
    expect(label()).toBe("Answering: Invented question 1?");
  });

  const MISMATCH = "That isn't one of the choices.";
  const noMatch = () => json({ detail: "No.", code: "no_matching_choice", choices: CHOICES }, 409);

  it.each(["before", "after"])(
    "drops the choices when the box, emptied %s the timeout, moves to the next question",
    async (emptied) => {
      questions = [question(1), question(2)];
      onAnswer = noMatch;
      await openChat();
      await enter("9");
      if (emptied === "before") {
        type("");
        expect(status()).toHaveTextContent("[2] 4 blocks");
      }
      questions = [answered(question(1), 1, "default"), question(2)];
      await later();
      if (emptied === "after") {
        // The text still holds the box to the first question, so its choices stay.
        expect(status()).toHaveTextContent("[2] 4 blocks");
      }
      type("");

      expect(label()).toBe("Answering: Invented question 2?");
      expect(status()).not.toHaveTextContent(MISMATCH);
      expect(status()).not.toHaveTextContent("[2] 4 blocks");

      onAnswer = accept;
      await enter("2");
      expect(posts().at(-1)).toEqual({ url: "/api/questions/2/answer", body: { text: "2" } });
    },
  );

  it("leaves answer mode with Esc and returns with Esc on an empty box", async () => {
    questions = [question(1)];
    await openChat();

    await press("Escape");
    expect(label()).toBe("Message to MILES");
    expect(log()).toHaveTextContent("waiting for your answer");

    type("hello");
    await press("Escape");
    expect(label()).toBe("Message to MILES");
    type("");
    await press("Escape");
    expect(label()).toBe("Answering: Invented question 1?");
    expect(posts()).toHaveLength(0);
  });

  it("sends the next message to MILES after Esc, then answers again", async () => {
    questions = [question(1)];
    await openChat();
    await press("Escape");
    await enter("2");

    expect(posts().map((p) => p.url)).toEqual(["/api/chat/messages"]);
    type("");
    expect(label()).toBe("Answering: Invented question 1?");
  });

  it("keeps typed text aimed at MILES when a question arrives", async () => {
    await openChat();
    type("a message");
    questions = [question(1)];
    await later();

    expect(log()).toHaveTextContent("waiting for your answer");
    expect(label()).toBe("Message to MILES");
    await press("Enter");
    expect(posts().map((p) => p.url)).toEqual(["/api/chat/messages"]);
  });

  const GONE = "No longer waiting, so nothing is sent";
  const selection = () => [box().selectionStart, box().selectionEnd];

  it("doesn't pass an answer on to the next question when its own is resolved", async () => {
    questions = [question(1), question(2)];
    await openChat();
    type("2");
    questions = [answered(question(1), 1, "default"), question(2)];
    await later();

    await press("Enter");
    expect(posts()).toHaveLength(0);
    expect(status()).toHaveTextContent("That question already has an outcome.");
    expect(box()).toHaveValue("2");
    expect(selection()).toEqual([0, 1]);
    expect(label()).toBe(`${GONE}: Invented question 1?`);

    await press("Enter");
    expect(posts()).toHaveLength(0);

    type("");
    expect(label()).toBe("Answering: Invented question 2?");
  });

  it("doesn't send an answer to MILES when its question has timed out", async () => {
    questions = [free(1)];
    await openChat();
    type("something private");
    questions = [free(1, { status: "timed_out" })];
    await later();

    await press("Enter");
    await press("Enter");
    expect(posts()).toHaveLength(0);
    expect(box()).toHaveValue("something private");

    // Esc is the owner's own choice to send it to MILES instead.
    await press("Escape");
    expect(label()).toBe("Message to MILES");
    await press("Enter");
    expect(posts().map((p) => p.url)).toEqual(["/api/chat/messages"]);
  });

  it("sends nothing more after a lost reply to an answer that was stored", async () => {
    questions = [question(1), question(2)];
    onAnswer = (q) => {
      accept(q);
      return json({ detail: "The database is busy.", code: "database_busy" }, 503);
    };
    await openChat();
    await enter("2");
    await press("Enter");
    await press("Enter");

    expect(posts()).toHaveLength(1);
    expect(box()).toHaveValue("2");
    expect(label()).toBe(`${GONE}: Invented question 1?`);
  });

  it("sends nothing more once the server says there is an outcome already", async () => {
    questions = [question(1), question(2)];
    onAnswer = () => {
      questions = [answered(question(1), 1, "default"), question(2)];
      return json({ detail: "Done.", code: "already_resolved" }, 409);
    };
    await openChat();
    await enter("2");
    expect(selection()).toEqual([0, 1]);
    await press("Enter");

    expect(posts()).toHaveLength(1);
    expect(box()).toHaveValue("2");
  });

  it("sends nothing when the question was deleted, and says so in the label", async () => {
    questions = [question(1), question(2)];
    await openChat();
    type("2");
    questions = [question(2)];
    await later();
    expect(label()).toBe(GONE);

    await press("Enter");
    await press("Enter");
    expect(posts()).toHaveLength(0);
    expect(status()).toHaveTextContent("That question already has an outcome.");
    expect(box()).toHaveValue("2");
    expect(selection()).toEqual([0, 1]);
    expect(label()).toBe(GONE);
  });

  it("keeps an answer apart from a message that fails while it is typed", async () => {
    let reply: (response: Response) => void = () => {};
    fetchMock.mockImplementation((url, init) =>
      String(url) === "/api/chat/messages"
        ? new Promise<Response>((resolve) => (reply = resolve))
        : Promise.resolve(backend(String(url), init)),
    );
    await openChat();
    await enter("a message");
    questions = [question(1)];
    await later();
    type("2");
    await act(async () => reply(json({ detail: "No.", code: "no_api_key" }, 409)));

    expect(box()).toHaveValue("2");
    expect(label()).toBe("Answering: Invented question 1?");
    expect(status()).toHaveTextContent("It comes back when the box is empty.");

    await press("Enter");
    expect(posts().at(-1)).toEqual({ url: "/api/questions/1/answer", body: { text: "2" } });
    expect(box()).toHaveValue("a message");
    expect(label()).toBe("Message to MILES");
    expect(status()).not.toHaveTextContent("It comes back");
  });

  it("shows the default for a question that timed out", async () => {
    questions = [question(1)];
    await openChat();
    questions = [answered(question(1), 3, "default")];
    await later();

    expect(log()).toHaveTextContent("Timed out, so the default was used: [3] 6 blocks");
    expect(log()).not.toHaveTextContent("waiting for your answer");
    expect(label()).toBe("Message to MILES");
  });

  it("shows a question that appears on a later poll, and announces it", async () => {
    await openChat();
    expect(log()).not.toHaveTextContent("waiting");
    questions = [question(1)];
    // The owner's 15 seconds, written out so that changing the interval fails here.
    await later(14_999);
    expect(log()).not.toHaveTextContent("Invented question 1?");
    await later(1);

    expect(log()).toHaveTextContent("Invented question 1?");
    expect(status()).toHaveTextContent("MILES is waiting for your answer: Invented question 1?");
  });

  it("doesn't re-read while the window is hidden, and does when it shows again", async () => {
    await openChat();
    visibility = "hidden";
    await later(REREAD_MS * 3);
    fireEvent(document, new Event("visibilitychange"));
    await flush();
    expect(reads("/api/questions?status=pending")).toBe(1);

    visibility = "visible";
    fireEvent(document, new Event("visibilitychange"));
    await flush();
    expect(reads("/api/questions?status=pending")).toBe(2);
  });

  it("stops re-reading once Chat is left", async () => {
    const view = await openChat();
    view.unmount();
    await later(REREAD_MS * 3);
    expect(reads("/api/questions?status=pending")).toBe(1);
  });

  it("merges questions into the conversation by time, resolved ones since it began", async () => {
    messages = [
      message(1, "2031-04-07T10:02:00Z", "first"),
      message(2, "2031-04-07T10:04:00Z", "second"),
    ];
    questions = [
      answered(question(1)),
      answered(question(3)),
      question(5),
    ];
    await openChat();

    const text = log().textContent!;
    expect(text).not.toContain("Invented question 1?");
    const order = ["first", "Invented question 3?", "second", "Invented question 5?"];
    expect(order.map((part) => text.indexOf(part))).toEqual(
      order.map((part) => text.indexOf(part)).sort((a, b) => a - b),
    );
    expect(text).toContain("Invented question 3?");
  });

  it("shows a pending question older than the conversation", async () => {
    messages = [message(1, "2031-04-07T10:05:00Z", "first")];
    questions = [question(1)];
    await openChat();
    expect(log()).toHaveTextContent("Invented question 1?");
  });

  /** Opens Chat with the first read of the questions held back until released. */
  async function openUnread() {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    fetchMock.mockImplementation(async (url, init) => {
      if (String(url).startsWith("/api/questions?")) {
        await gate;
      }
      return backend(String(url), init);
    });
    await openChat();
    return async () => {
      await act(async () => release());
      await flush();
    };
  }

  /** The text is in the box before the first read of the questions ends. */
  async function typeUnread(text: string) {
    const read = await openUnread();
    type(text);
    await read();
  }

  it("holds Enter until the questions have been read", async () => {
    questions = [question(1)];
    const read = await openUnread();
    await enter("2");
    expect(posts()).toHaveLength(0);

    await read();
    await press("Enter");
    expect(posts()[0]?.url).toBe("/api/questions/1/answer");
  });

  const sentTo = () => posts().map((p) => p.url);

  it("aims the next message at MILES after Esc on an empty box before the read", async () => {
    questions = [question(1)];
    const read = await openUnread();
    await press("Escape");
    await read();

    expect(label()).toBe("Message to MILES");
    await enter("something private");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("aims text already typed at MILES with Esc before the read", async () => {
    questions = [question(1)];
    const read = await openUnread();
    type("something private");
    await press("Escape");
    await read();

    expect(label()).toBe("Message to MILES");
    expect(box()).toHaveValue("something private");
    await press("Enter");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("aims text typed after Esc at MILES, then answers again", async () => {
    questions = [question(1)];
    const read = await openUnread();
    await press("Escape");
    type("something private");
    await read();

    expect(label()).toBe("Message to MILES");
    await press("Enter");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
    type("");
    expect(label()).toBe("Answering: Invented question 1?");
  });

  it("returns to answering with a second Esc on an empty box before the read", async () => {
    questions = [question(1)];
    const read = await openUnread();
    await press("Escape");
    await press("Escape");
    await read();

    expect(label()).toBe("Answering: Invented question 1?");
  });

  it("stays with MILES on a second Esc while the box holds text before the read", async () => {
    questions = [question(1)];
    const read = await openUnread();
    type("something private");
    await press("Escape");
    await press("Escape");
    await read();

    expect(label()).toBe("Message to MILES");
  });

  it("stays with MILES when text aimed by Esc before the read is deleted", async () => {
    questions = [question(1)];
    const read = await openUnread();
    type("something");
    await press("Escape");
    type("");
    await read();

    expect(label()).toBe("Message to MILES");
    await enter("something private");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("keeps Esc from before a first read that fails", async () => {
    listFails = true;
    const read = await openUnread();
    await press("Escape");
    await read();
    listFails = false;
    questions = [question(1)];
    await later();

    expect(label()).toBe("Message to MILES");
    await enter("something private");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  it("keeps Esc from before a read that finds nothing waiting", async () => {
    const read = await openUnread();
    await press("Escape");
    await read();
    questions = [question(1)];
    await later();

    expect(label()).toBe("Message to MILES");
    await enter("something private");
    expect(sentTo()).toEqual(["/api/chat/messages"]);
  });

  const storedButLost = (q: Question) => {
    accept(q);
    return json({ detail: "The database is busy.", code: "database_busy" }, 503);
  };

  it("keeps text typed before the read aimed at its question when that times out", async () => {
    questions = [question(1), question(2)];
    await typeUnread("2");
    questions = [answered(question(1), 1, "default"), question(2)];
    await later();

    await press("Enter");
    expect(posts()).toHaveLength(0);
    expect(label()).toBe(`${GONE}: Invented question 1?`);
  });

  it("doesn't pass an answer typed before the read on after a lost reply", async () => {
    questions = [question(1), question(2)];
    onAnswer = storedButLost;
    await typeUnread("2");
    await press("Enter");
    await press("Enter");

    expect(posts().map((p) => p.url)).toEqual(["/api/questions/1/answer"]);
    expect(label()).toBe(`${GONE}: Invented question 1?`);
  });

  it("doesn't send an answer typed before the read to MILES after a lost reply", async () => {
    questions = [free(1)];
    onAnswer = storedButLost;
    await typeUnread("something private");
    await press("Enter");
    await press("Enter");

    expect(posts().map((p) => p.url)).toEqual(["/api/questions/1/answer"]);
    expect(box()).toHaveValue("something private");
  });

  it("doesn't pass on a mismatched answer typed before the read", async () => {
    questions = [question(1), question(2)];
    onAnswer = () => json({ detail: "No.", code: "no_matching_choice", choices: CHOICES }, 409);
    await typeUnread("9");
    await press("Enter");
    questions = [answered(question(1), 1, "default"), question(2)];
    await later();

    await press("Enter");
    expect(posts().map((p) => p.url)).toEqual(["/api/questions/1/answer"]);
    expect(label()).toBe(`${GONE}: Invented question 1?`);
  });

  it("keeps a message typed before the read aimed at MILES when a question arrives", async () => {
    await typeUnread("a message");
    questions = [question(1)];
    await later();

    expect(label()).toBe("Message to MILES");
    await press("Enter");
    expect(posts().map((p) => p.url)).toEqual(["/api/chat/messages"]);
  });

  it("keeps text typed before a failed first read aimed at MILES", async () => {
    listFails = true;
    await typeUnread("a message");
    listFails = false;
    questions = [question(1)];
    await later();

    expect(label()).toBe("Message to MILES");
    await press("Enter");
    expect(posts().map((p) => p.url)).toEqual(["/api/chat/messages"]);
  });

  it("says when the questions can't be read, and tries again", async () => {
    listFails = true;
    await openChat();
    expect(status()).toHaveTextContent("Couldn't load the questions.");

    listFails = false;
    questions = [question(1)];
    await later();
    expect(status()).not.toHaveTextContent("Couldn't load the questions.");
    expect(log()).toHaveTextContent("Invented question 1?");
  });

  it("keeps the list when a re-read fails", async () => {
    questions = [question(1)];
    await openChat();
    listFails = true;
    await later();
    expect(log()).toHaveTextContent("Invented question 1?");
    expect(status()).not.toHaveTextContent("Couldn't load");
  });

  it("answers once however often Enter is pressed", async () => {
    questions = [question(1)];
    let reply: (response: Response) => void = () => {};
    onAnswer = () => new Promise<Response>((resolve) => (reply = resolve));
    await openChat();
    await enter("2");
    await press("Enter");
    expect(posts()).toHaveLength(1);
    await act(async () => reply(json(answered(question(1)))));
    expect(box()).toHaveValue("");
  });

  it("reads the question again before re-sending after a failure", async () => {
    questions = [question(1)];
    onAnswer = () => json({ detail: "The database is busy. Try again.", code: "database_busy" }, 503);
    await openChat();
    await enter("2");
    expect(status()).toHaveTextContent("The database is busy. Try again.");
    expect(box()).toHaveValue("2");

    // The first answer was stored after all.
    questions = [answered(question(1))];
    await press("Enter");
    expect(posts()).toHaveLength(1);
    expect(status()).toHaveTextContent("That question already has an outcome.");
    expect(log()).toHaveTextContent("Your answer: [2] 4 blocks");
  });

  it("re-sends when the question is still waiting after a failure", async () => {
    questions = [question(1)];
    onAnswer = () => Promise.reject(new TypeError("offline"));
    await openChat();
    await enter("2");
    expect(status()).toHaveTextContent("Couldn't send the answer.");

    onAnswer = accept;
    await press("Enter");
    expect(posts()).toHaveLength(2);
    expect(log()).toHaveTextContent("Your answer: [2] 4 blocks");
  });

  it("shows the outcome when the server says there is one already", async () => {
    questions = [question(1)];
    onAnswer = () => {
      questions = [answered(question(1), 1, "default")];
      return json({ detail: "Done.", code: "already_resolved" }, 409);
    };
    await openChat();
    await enter("2");
    expect(status()).toHaveTextContent("That question already has an outcome.");
    expect(log()).toHaveTextContent("Timed out, so the default was used: [1] 2 blocks");
  });
});

describe("Chat questions: Other", () => {
  const needsText = () =>
    json({ detail: "Write your own answer for Other.", code: "other_needs_text" }, 409);
  const ownLabel = "Your own answer to: Invented question 1?";
  const ownPost = (text: string) => ({
    url: "/api/questions/1/answer",
    body: { text, other: true },
  });

  /** As the server: "4" or "other" asks for words, which are then stored as they are. */
  const server = (q: Question, text: string, other?: boolean) => {
    if (other) {
      const done: Question = {
        ...q,
        status: "answered",
        answer_value: text.trim(),
        answered_by: "owner",
      };
      questions = questions.map((old) => (old.id === q.id ? done : old));
      return json(done);
    }
    return text === "4" || text.toLowerCase() === "other" ? needsText() : accept(q);
  };

  beforeEach(() => {
    onAnswer = server;
  });

  async function pickOther(text = "4") {
    await openChat();
    await enter(text);
  }

  it.each(["4", "Other"])("picks Other with %s, then stores the owner's words", async (typed) => {
    questions = [question(1)];
    await pickOther(typed);

    expect(posts()).toEqual([{ url: "/api/questions/1/answer", body: { text: typed } }]);
    expect(label()).toBe(ownLabel);
    expect(box()).toHaveValue("");
    expect(box()).toHaveFocus();
    expect(log()).toHaveTextContent("waiting for your answer");
    expect(status()).toHaveTextContent("Other picked. Write your own answer.");

    await enter("Seven, after lunch");
    expect(posts().at(-1)).toEqual(ownPost("Seven, after lunch"));
    expect(log()).toHaveTextContent("Your own answer: Seven, after lunch");
    expect(log()).not.toHaveTextContent("Your answer:");
    expect(box()).toHaveValue("");
    expect(label()).toBe("Message to MILES");
  });

  it("sends a number written for Other as words, with no key", async () => {
    ai = "no_key";
    questions = [question(1)];
    await pickOther();
    expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();
    await enter("2");
    expect(posts().at(-1)).toEqual(ownPost("2"));
    expect(log()).toHaveTextContent("Your own answer: 2");
  });

  it("doesn't turn a typo into an own answer", async () => {
    questions = [question(1)];
    onAnswer = () => json({ detail: "No.", code: "no_matching_choice", choices: CHOICES }, 409);
    await openChat();
    await enter("Othr");
    expect(within(status()).getByText("[4] Other")).toBeInTheDocument();
    expect(label()).toBe("Answering: Invented question 1?");
    await press("Enter");
    expect(posts().map((p) => p.body)).toEqual([{ text: "Othr" }, { text: "Othr" }]);
  });

  it("doesn't answer anything when Enter is pressed again", async () => {
    questions = [question(1), question(2)];
    await pickOther();
    await press("Enter");
    expect(posts()).toHaveLength(1);
    await enter("Seven");
    await press("Enter");
    expect(posts()).toHaveLength(2);
    expect(label()).toBe("Answering: Invented question 2?");
  });

  it("keeps the box on the question while another arrives, even when emptied", async () => {
    questions = [question(1)];
    await pickOther();
    questions = [question(1), question(2)];
    await later();
    type("Sev");
    type("");
    expect(label()).toBe(ownLabel);
    await enter("Seven");
    expect(posts().at(-1)).toEqual(ownPost("Seven"));
  });

  it("aims at MILES after Esc, and starts from the choices again", async () => {
    questions = [question(1)];
    await pickOther();
    type("Seven");
    await press("Escape");
    expect(label()).toBe("Message to MILES");
    type("");
    await press("Escape");
    expect(label()).toBe("Answering: Invented question 1?");
    await enter("2");
    expect(posts().at(-1)).toEqual({ url: "/api/questions/1/answer", body: { text: "2" } });
  });

  it("leaves Other with one Esc on an empty box", async () => {
    questions = [question(1)];
    await pickOther();
    await press("Escape");
    expect(label()).toBe("Message to MILES");
    await press("Escape");
    expect(label()).toBe("Answering: Invented question 1?");
  });

  it("sends nothing once the question times out while the answer is written", async () => {
    questions = [question(1), question(2)];
    await pickOther();
    questions = [answered(question(1), 1, "default"), question(2)];
    await later();

    // Even with nothing typed yet, what is typed next doesn't go to the next question.
    expect(label()).toBe("No longer waiting, so nothing is sent: Invented question 1?");
    await enter("2");
    await press("Enter");
    expect(posts()).toHaveLength(1);
    expect(box()).toHaveValue("2");

    type("");
    expect(label()).toBe("Answering: Invented question 2?");
  });

  it("keeps the words after a failed send and re-reads before sending them again", async () => {
    questions = [question(1)];
    await pickOther();
    onAnswer = () => Promise.reject(new TypeError("offline"));
    await enter("Seven");
    expect(box()).toHaveValue("Seven");
    expect(label()).toBe(ownLabel);

    onAnswer = server;
    const before = reads("/api/questions/1");
    await press("Enter");
    expect(reads("/api/questions/1")).toBe(before + 1);
    expect(posts().at(-1)).toEqual(ownPost("Seven"));
    expect(log()).toHaveTextContent("Your own answer: Seven");
  });

  /** Sends "4" and holds the reply back until the returned function is called. */
  async function pickSlowly() {
    let reply: (response: Response) => void = () => {};
    onAnswer = () => new Promise<Response>((resolve) => (reply = resolve));
    await openChat();
    await enter("4");
    return () => act(async () => reply(needsText()));
  }

  it("doesn't undo an Esc pressed before the reply", async () => {
    questions = [question(1)];
    const reply = await pickSlowly();
    await press("Escape");
    type("");
    await reply();
    expect(label()).toBe("Message to MILES");
  });

  it("keeps what was typed before the reply, aimed at the own answer", async () => {
    questions = [question(1)];
    const reply = await pickSlowly();
    type("Seven");
    await reply();
    expect(box()).toHaveValue("Seven");
    expect(label()).toBe(ownLabel);
  });

  /** Sends `text` to question 1 and holds the reply back until the returned function is called. */
  async function sendSlowly(text: string) {
    let reply: (response: Response) => void = () => {};
    onAnswer = () => new Promise<Response>((resolve) => (reply = resolve));
    await openChat();
    await enter(text);
    return (response: Response) => act(async () => reply(response));
  }

  /** Empties the box, lets question 1 time out, and types for question 2. */
  async function moveOn(text: string) {
    type("");
    questions = [answered(question(1), 1, "default"), question(2)];
    await later();
    type(text);
    expect(label()).toBe("Answering: Invented question 2?");
  }

  it.each(["2", "4"])(
    "ignores a late request for own words once %s is typed for another question",
    async (typed) => {
      questions = [question(1), question(2)];
      const reply = await sendSlowly("4");
      await moveOn(typed);
      await reply(needsText());

      expect(box()).toHaveValue(typed);
      expect(label()).toBe("Answering: Invented question 2?");
      onAnswer = accept;
      await press("Enter");
      expect(posts().at(-1)).toEqual({ url: "/api/questions/2/answer", body: { text: typed } });
    },
  );

  it("ignores a late request for own words once its question has timed out", async () => {
    questions = [question(1)];
    const reply = await sendSlowly("4");
    questions = [answered(question(1), 1, "default")];
    await later();
    await reply(needsText());

    expect(box()).toHaveValue("4");
    expect(label()).toBe("No longer waiting, so nothing is sent: Invented question 1?");
    expect(status()).not.toHaveTextContent("Other picked.");
  });

  it("doesn't turn a returned message into an own answer on a late reply", async () => {
    let fail: (response: Response) => void = () => {};
    fetchMock.mockImplementation((url, init) =>
      String(url) === "/api/chat/messages"
        ? new Promise<Response>((resolve) => (fail = resolve))
        : Promise.resolve(backend(String(url), init)),
    );
    let reply: (response: Response) => void = () => {};
    onAnswer = () => new Promise<Response>((resolve) => (reply = resolve));
    await openChat();
    await enter("a private message");
    questions = [question(1)];
    await later();
    await enter("4");
    await act(async () => fail(json({ detail: "No.", code: "no_api_key" }, 409)));
    type("");
    expect(box()).toHaveValue("a private message");
    await act(async () => reply(needsText()));

    expect(label()).toBe("Message to MILES");
    expect(box()).toHaveValue("a private message");
    await press("Enter");
    expect(posts().at(-1)?.url).toBe("/api/chat/messages");
  });

  it.each(["2", "Seven"])(
    "doesn't select %s typed for another question when a late mismatch arrives",
    async (typed) => {
      const sent = "2";
      questions = [question(1), question(2)];
      const reply = await sendSlowly(sent);
      await moveOn(typed);
      await reply(json({ detail: "No.", code: "no_matching_choice", choices: CHOICES }, 409));

      expect(box()).toHaveValue(typed);
      expect(box().selectionStart).toBe(box().selectionEnd);
    },
  );

  const mismatch = () =>
    json({ detail: "No.", code: "no_matching_choice", choices: CHOICES }, 409);

  it.each(["", "2"])(
    "shows no choices for a late mismatch once the box has moved on (holding '%s')",
    async (typed) => {
      questions = [question(1), question(2)];
      const reply = await sendSlowly("9");
      await moveOn(typed);
      await reply(mismatch());

      expect(status()).not.toHaveTextContent("That isn't one of the choices.");
      expect(status()).not.toHaveTextContent("[2] 4 blocks");
      expect(box()).toHaveValue(typed);
      onAnswer = accept;
      await enter("2");
      expect(posts().at(-1)).toEqual({ url: "/api/questions/2/answer", body: { text: "2" } });
    },
  );

  it("shows the choices for a late mismatch only while the box answers that question", async () => {
    questions = [question(1)];
    const reply = await sendSlowly("9");
    await press("Escape");
    type("");
    await reply(mismatch());
    expect(label()).toBe("Message to MILES");
    expect(status()).not.toHaveTextContent("[2] 4 blocks");

    await press("Escape");
    expect(label()).toBe("Answering: Invented question 1?");
    expect(status()).toHaveTextContent("[2] 4 blocks");
  });

  it("doesn't select the same text typed for another question on a late refusal", async () => {
    questions = [question(1), question(2)];
    const reply = await sendSlowly("2");
    await moveOn("2");
    await reply(json({ detail: "Done.", code: "already_resolved" }, 409));

    expect(box()).toHaveValue("2");
    expect(box().selectionStart).toBe(box().selectionEnd);
  });

  it("doesn't erase the same text typed for another question on a late success", async () => {
    questions = [question(1), question(2)];
    const reply = await sendSlowly("2");
    await moveOn("2");
    await reply(json(answered(question(1))));

    expect(box()).toHaveValue("2");
    expect(label()).toBe("Answering: Invented question 2?");
  });

  it("releases a box emptied while the own answer is saved", async () => {
    questions = [question(1), question(2)];
    await pickOther();
    let reply: (response: Response) => void = () => {};
    onAnswer = () => new Promise<Response>((resolve) => (reply = resolve));
    await enter("Seven");
    type("");
    await act(async () => reply(server(question(1), "Seven", true)));

    expect(label()).toBe("Answering: Invented question 2?");
  });

  it("doesn't send a message that failed as the own answer", async () => {
    let fail: (response: Response) => void = () => {};
    fetchMock.mockImplementation((url, init) =>
      String(url) === "/api/chat/messages"
        ? new Promise<Response>((resolve) => (fail = resolve))
        : Promise.resolve(backend(String(url), init)),
    );
    await openChat();
    await enter("a message");
    questions = [question(1)];
    await later();
    await enter("4");
    await act(async () => fail(json({ detail: "No.", code: "no_api_key" }, 409)));

    expect(box()).toHaveValue("");
    expect(label()).toBe(ownLabel);
    expect(status()).toHaveTextContent("It comes back after your answer.");

    await enter("Seven");
    expect(posts().at(-1)).toEqual(ownPost("Seven"));
    expect(box()).toHaveValue("a message");
    expect(label()).toBe("Message to MILES");
  });
});
